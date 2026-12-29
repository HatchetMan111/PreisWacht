"""SQLite-Speicher für PreisWacht (Serien, Beobachtungen, Prognosen, Quellenstatus)."""

from __future__ import annotations

import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable, Iterator

from .util import eur_per_kg_from, normalize_unit

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT
);
CREATE TABLE IF NOT EXISTS sources (
    id TEXT PRIMARY KEY,
    last_attempt_unix INTEGER,
    last_success_unix INTEGER,
    last_error TEXT,
    last_count INTEGER DEFAULT 0,
    ok INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS series (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    source_id TEXT NOT NULL,
    product_slug TEXT NOT NULL,
    product_name TEXT NOT NULL,
    category TEXT NOT NULL,
    market_slug TEXT,
    market_name TEXT,
    country TEXT,
    region TEXT,
    name TEXT NOT NULL,
    unit TEXT NOT NULL,
    currency TEXT,
    native_unit TEXT,
    quote_key TEXT,
    source_url TEXT,
    meta_json TEXT
);
CREATE INDEX IF NOT EXISTS idx_series_product ON series(product_slug);
CREATE INDEX IF NOT EXISTS idx_series_source ON series(source_id);
CREATE INDEX IF NOT EXISTS idx_series_category ON series(category);

CREATE TABLE IF NOT EXISTS observations (
    series_id INTEGER NOT NULL,
    date TEXT NOT NULL,
    min REAL,
    max REAL,
    value REAL,
    eur_per_kg REAL,
    PRIMARY KEY (series_id, date)
) WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS series_latest (
    series_id INTEGER PRIMARY KEY,
    last_date TEXT,
    last_value REAL,
    last_min REAL,
    last_max REAL,
    last_eur_per_kg REAL,
    prev_date TEXT,
    prev_value REAL
);

CREATE TABLE IF NOT EXISTS forecasts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id TEXT NOT NULL,
    series_key TEXT,
    product_slug TEXT,
    product_name TEXT,
    name TEXT,
    market_slug TEXT,
    market_name TEXT,
    country TEXT,
    frequency TEXT,
    currency TEXT,
    unit TEXT,
    base_period TEXT,
    last_price REAL,
    change_end_pct REAL,
    error_1m_pct REAL,
    error_3m_pct REAL,
    tests INTEGER,
    points_json TEXT,
    history_json TEXT
);
CREATE INDEX IF NOT EXISTS idx_forecasts_product ON forecasts(product_slug);
CREATE INDEX IF NOT EXISTS idx_forecasts_source ON forecasts(source_id);

CREATE TABLE IF NOT EXISTS fetch_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id TEXT NOT NULL,
    started_unix INTEGER,
    finished_unix INTEGER,
    ok INTEGER,
    count INTEGER,
    error TEXT
);

CREATE TABLE IF NOT EXISTS http_cache (
    url TEXT PRIMARY KEY,
    etag TEXT,
    last_modified TEXT,
    fetched_unix INTEGER
);
"""


class Store:
    def __init__(self, path: Path | str):
        self.path = Path(path)

    @contextmanager
    def conn(self) -> Iterator[sqlite3.Connection]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(str(self.path), timeout=30.0)
        con.row_factory = sqlite3.Row
        try:
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()

    def init_schema(self) -> None:
        with self.conn() as con:
            con.execute("PRAGMA journal_mode=WAL")
            con.execute("PRAGMA synchronous=NORMAL")
            con.executescript(SCHEMA)
            con.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    def normalize_stored_units(self) -> int:
        """Bereinigt gespeicherte Einheiten idempotent (z. B. 'EUR/1 m³' → 'EUR/m³')."""
        with self.conn() as con:
            rows = con.execute("SELECT id, unit, currency FROM series WHERE unit IS NOT NULL").fetchall()
            changed = 0
            for r in rows:
                unit = normalize_unit(r["unit"], r["currency"] or "EUR")
                if unit and unit != r["unit"]:
                    con.execute("UPDATE series SET unit = ? WHERE id = ?", (unit, r["id"]))
                    changed += 1
            return changed

    def get_fx_rates(self) -> dict[str, float]:
        """EZB-Referenzkurse (Fremdwährung je 1 EUR) aus dem Meta-Speicher."""
        data = self.get_meta_json("fx_rates") or {}
        if isinstance(data, dict):
            rates = data.get("rates") if isinstance(data.get("rates"), dict) else data
            if isinstance(rates, dict):
                return {str(k).upper(): v for k, v in rates.items() if isinstance(v, (int, float))}
        return {}

    def recompute_eur_per_kg(self, fx_rates: dict | None = None) -> int:
        """Rechnet eur_per_kg für Fremdwährungs-Serien mit EZB-Kursen neu (idempotent)."""
        rates = fx_rates if fx_rates is not None else self.get_fx_rates()
        if not rates:
            return 0
        changed = 0
        touched: list[int] = []
        with self.conn() as con:
            series_rows = con.execute(
                "SELECT id, currency, unit, meta_json FROM series "
                "WHERE currency IS NOT NULL AND UPPER(currency) != 'EUR'"
            ).fetchall()
            for sr in series_rows:
                try:
                    meta = json.loads(sr["meta_json"] or "{}")
                except Exception:
                    meta = {}
                kg = meta.get("kg_per_unit")
                obs = con.execute(
                    "SELECT date, value, eur_per_kg FROM observations WHERE series_id = ?", (sr["id"],)
                ).fetchall()
                updates = []
                for o in obs:
                    if o["value"] is None:
                        continue
                    val = eur_per_kg_from(o["value"], sr["currency"], sr["unit"], kg, rates)
                    if val is None:
                        continue
                    if o["eur_per_kg"] is None or abs(float(val) - float(o["eur_per_kg"])) > 1e-9:
                        updates.append((val, sr["id"], o["date"]))
                if updates:
                    con.executemany(
                        "UPDATE observations SET eur_per_kg = ? WHERE series_id = ? AND date = ?", updates
                    )
                    changed += len(updates)
                    touched.append(int(sr["id"]))
        if touched:
            self.refresh_latest(touched)
        return changed

    # ── Meta ────────────────────────────────────────────────────────────────
    def get_meta(self, key: str, default: str | None = None) -> str | None:
        with self.conn() as con:
            row = con.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
            return row["value"] if row else default

    def set_meta(self, key: str, value: Any) -> None:
        text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
        with self.conn() as con:
            con.execute(
                "INSERT INTO meta(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, text),
            )

    def get_meta_json(self, key: str, default: Any = None) -> Any:
        raw = self.get_meta(key)
        if raw is None:
            return default
        try:
            return json.loads(raw)
        except Exception:
            return default

    # ── Quellenstatus ───────────────────────────────────────────────────────
    def touch_source(self, source_id: str) -> None:
        with self.conn() as con:
            con.execute(
                "INSERT INTO sources(id, last_attempt_unix) VALUES(?, ?) "
                "ON CONFLICT(id) DO UPDATE SET last_attempt_unix = excluded.last_attempt_unix",
                (source_id, int(time.time())),
            )

    def set_source_result(self, source_id: str, ok: bool, count: int = 0, error: str | None = None) -> None:
        now = int(time.time())
        with self.conn() as con:
            con.execute(
                "INSERT INTO sources(id, last_attempt_unix, last_success_unix, last_error, last_count, ok) "
                "VALUES(?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET "
                " last_attempt_unix = excluded.last_attempt_unix,"
                " last_success_unix = COALESCE(excluded.last_success_unix, sources.last_success_unix),"
                " last_error = excluded.last_error,"
                " last_count = excluded.last_count,"
                " ok = excluded.ok",
                (
                    source_id,
                    now,
                    now if ok else None,
                    None if ok else (error or "Unbekannter Fehler")[:500],
                    int(count),
                    1 if ok else 0,
                ),
            )

    def get_sources(self) -> dict[str, dict]:
        with self.conn() as con:
            rows = con.execute("SELECT * FROM sources").fetchall()
        return {r["id"]: dict(r) for r in rows}

    def add_fetch_run(self, source_id: str, started: int, finished: int, ok: bool, count: int, error: str | None) -> None:
        with self.conn() as con:
            con.execute(
                "INSERT INTO fetch_runs(source_id, started_unix, finished_unix, ok, count, error) VALUES(?,?,?,?,?,?)",
                (source_id, started, finished, 1 if ok else 0, count, (error or "")[:500] or None),
            )
            con.execute(
                "DELETE FROM fetch_runs WHERE id NOT IN (SELECT id FROM fetch_runs ORDER BY id DESC LIMIT 250)"
            )

    def recent_fetch_runs(self, limit: int = 30) -> list[dict]:
        with self.conn() as con:
            rows = con.execute("SELECT * FROM fetch_runs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    # ── HTTP-Cache (ETag/Last-Modified) ─────────────────────────────────────
    def http_cache_get(self, url: str) -> dict | None:
        with self.conn() as con:
            row = con.execute("SELECT * FROM http_cache WHERE url = ?", (url,)).fetchone()
        return dict(row) if row else None

    def http_cache_set(self, url: str, etag: str | None, last_modified: str | None) -> None:
        with self.conn() as con:
            con.execute(
                "INSERT INTO http_cache(url, etag, last_modified, fetched_unix) VALUES(?,?,?,?) "
                "ON CONFLICT(url) DO UPDATE SET etag=excluded.etag, last_modified=excluded.last_modified, "
                " fetched_unix=excluded.fetched_unix",
                (url, etag, last_modified, int(time.time())),
            )

    # ── Serien & Beobachtungen ──────────────────────────────────────────────
    def upsert_series(self, s: dict[str, Any]) -> int:
        with self.conn() as con:
            con.execute(
                """
                INSERT INTO series(slug, source_id, product_slug, product_name, category, market_slug,
                                   market_name, country, region, name, unit, currency, native_unit,
                                   quote_key, source_url, meta_json)
                VALUES(:slug, :source_id, :product_slug, :product_name, :category, :market_slug,
                       :market_name, :country, :region, :name, :unit, :currency, :native_unit,
                       :quote_key, :source_url, :meta_json)
                ON CONFLICT(slug) DO UPDATE SET
                    source_id=excluded.source_id, product_slug=excluded.product_slug,
                    product_name=excluded.product_name, category=excluded.category,
                    market_slug=excluded.market_slug, market_name=excluded.market_name,
                    country=excluded.country, region=excluded.region, name=excluded.name,
                    unit=excluded.unit, currency=excluded.currency, native_unit=excluded.native_unit,
                    quote_key=excluded.quote_key, source_url=excluded.source_url, meta_json=excluded.meta_json
                """,
                {
                    "slug": s["slug"],
                    "source_id": s["source_id"],
                    "product_slug": s["product_slug"],
                    "product_name": s["product_name"],
                    "category": s["category"],
                    "market_slug": s.get("market_slug"),
                    "market_name": s.get("market_name"),
                    "country": s.get("country"),
                    "region": s.get("region"),
                    "name": s["name"],
                    "unit": s["unit"],
                    "currency": s.get("currency"),
                    "native_unit": s.get("native_unit"),
                    "quote_key": s.get("quote_key"),
                    "source_url": s.get("source_url"),
                    "meta_json": json.dumps(s.get("meta") or {}, ensure_ascii=False),
                },
            )
            row = con.execute("SELECT id FROM series WHERE slug = ?", (s["slug"],)).fetchone()
            return int(row["id"])

    def upsert_observations(self, series_id: int, points: Iterable[tuple]) -> int:
        """points: (date, min, max, value, eur_per_kg)."""
        rows = [(series_id, *p) for p in points if p and p[0]]
        if not rows:
            return 0
        with self.conn() as con:
            con.executemany(
                "INSERT INTO observations(series_id, date, min, max, value, eur_per_kg) VALUES(?,?,?,?,?,?) "
                "ON CONFLICT(series_id, date) DO UPDATE SET min=excluded.min, max=excluded.max, "
                " value=excluded.value, eur_per_kg=COALESCE(excluded.eur_per_kg, observations.eur_per_kg)",
                rows,
            )
        return len(rows)

    def refresh_latest(self, series_ids: Iterable[int] | None = None) -> None:
        ids = list(series_ids) if series_ids is not None else None
        with self.conn() as con:
            if ids is None:
                ids = [r["id"] for r in con.execute("SELECT id FROM series").fetchall()]
            for sid in ids:
                obs = con.execute(
                    "SELECT date, value, min, max, eur_per_kg FROM observations "
                    "WHERE series_id = ? ORDER BY date DESC LIMIT 2",
                    (sid,),
                ).fetchall()
                if not obs:
                    con.execute("DELETE FROM series_latest WHERE series_id = ?", (sid,))
                    continue
                last = obs[0]
                prev = obs[1] if len(obs) > 1 else None
                con.execute(
                    "INSERT INTO series_latest(series_id, last_date, last_value, last_min, last_max, last_eur_per_kg, prev_date, prev_value) "
                    "VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(series_id) DO UPDATE SET "
                    " last_date=excluded.last_date, last_value=excluded.last_value, last_min=excluded.last_min,"
                    " last_max=excluded.last_max, last_eur_per_kg=excluded.last_eur_per_kg,"
                    " prev_date=excluded.prev_date, prev_value=excluded.prev_value",
                    (
                        sid,
                        last["date"], last["value"], last["min"], last["max"], last["eur_per_kg"],
                        prev["date"] if prev else None,
                        prev["value"] if prev else None,
                    ),
                )

    def list_series_latest(self) -> list[dict]:
        with self.conn() as con:
            rows = con.execute(
                "SELECT s.*, l.last_date, l.last_value, l.last_min, l.last_max, l.last_eur_per_kg, "
                " l.prev_date, l.prev_value "
                "FROM series s LEFT JOIN series_latest l ON l.series_id = s.id"
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            try:
                d["meta"] = json.loads(d.get("meta_json") or "{}")
            except Exception:
                d["meta"] = {}
            out.append(d)
        return out

    def get_series(self, slug: str) -> dict | None:
        with self.conn() as con:
            row = con.execute(
                "SELECT s.*, l.last_date, l.last_value, l.last_min, l.last_max, l.last_eur_per_kg, "
                " l.prev_date, l.prev_value "
                "FROM series s LEFT JOIN series_latest l ON l.series_id = s.id WHERE s.slug = ?",
                (slug,),
            ).fetchone()
        if not row:
            return None
        d = dict(row)
        try:
            d["meta"] = json.loads(d.get("meta_json") or "{}")
        except Exception:
            d["meta"] = {}
        return d

    def get_observations(self, series_id: int, since: str | None = None) -> list[dict]:
        q = "SELECT date, min, max, value, eur_per_kg FROM observations WHERE series_id = ?"
        params: list[Any] = [series_id]
        if since:
            q += " AND date >= ?"
            params.append(since)
        q += " ORDER BY date ASC"
        with self.conn() as con:
            rows = con.execute(q, params).fetchall()
        return [dict(r) for r in rows]

    def get_observation_near(self, series_id: int, target_date: str, tolerance_days: int = 45) -> dict | None:
        """Nächstgelegene Beobachtung um target_date (± tolerance_days) – für Vorjahresvergleiche."""
        from datetime import date, timedelta

        try:
            target = date.fromisoformat(str(target_date)[:10])
        except ValueError:
            return None
        start = (target - timedelta(days=tolerance_days)).isoformat()
        end = (target + timedelta(days=tolerance_days)).isoformat()
        with self.conn() as con:
            rows = con.execute(
                "SELECT date, value FROM observations WHERE series_id = ? AND value IS NOT NULL "
                "AND date BETWEEN ? AND ? ORDER BY date",
                (series_id, start, end),
            ).fetchall()
        if not rows:
            return None
        # nächstgelegenes Datum; bei Gleichstand das frühere
        best = min(rows, key=lambda r: (abs((date.fromisoformat(r["date"]) - target).days), r["date"]))
        return {"date": best["date"], "value": best["value"]}

    def count_observations(self, series_id: int) -> int:
        with self.conn() as con:
            row = con.execute(
                "SELECT COUNT(*) AS c FROM observations WHERE series_id = ?", (series_id,)
            ).fetchone()
        return int(row["c"]) if row else 0

    def observation_count_since(self, series_id: int, since: str | None = None) -> int:
        if not since:
            return self.count_observations(series_id)
        with self.conn() as con:
            row = con.execute(
                "SELECT COUNT(*) AS c FROM observations WHERE series_id = ? AND date >= ?", (series_id, since)
            ).fetchone()
        return int(row["c"]) if row else 0

    # ── Prognosen ───────────────────────────────────────────────────────────
    def replace_forecasts(self, source_id: str, items: list[dict]) -> int:
        with self.conn() as con:
            con.execute("DELETE FROM forecasts WHERE source_id = ?", (source_id,))
            con.executemany(
                "INSERT INTO forecasts(source_id, series_key, product_slug, product_name, name, market_slug, "
                " market_name, country, frequency, currency, unit, base_period, last_price, change_end_pct, "
                " error_1m_pct, error_3m_pct, tests, points_json, history_json) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                [
                    (
                        source_id, f.get("series_key"), f.get("product_slug"), f.get("product_name"),
                        f.get("name"), f.get("market_slug"), f.get("market_name"), f.get("country"),
                        f.get("frequency"), f.get("currency"), f.get("unit"), f.get("base_period"),
                        f.get("last_price"), f.get("change_end_pct"), f.get("error_1m_pct"),
                        f.get("error_3m_pct"), f.get("tests"),
                        json.dumps(f.get("points") or [], ensure_ascii=False),
                        json.dumps(f.get("history") or [], ensure_ascii=False),
                    )
                    for f in items
                ],
            )
        return len(items)

    def list_forecasts(self) -> list[dict]:
        with self.conn() as con:
            rows = con.execute("SELECT * FROM forecasts ORDER BY product_name, market_name, name").fetchall()
        out = []
        for r in rows:
            d = dict(r)
            try:
                d["points"] = json.loads(d.pop("points_json") or "[]")
            except Exception:
                d["points"] = []
            try:
                d["history"] = json.loads(d.pop("history_json") or "[]")
            except Exception:
                d["history"] = []
            out.append(d)
        return out

    # ── Zahlen ──────────────────────────────────────────────────────────────
    def counts(self) -> dict:
        with self.conn() as con:
            return {
                "series": con.execute("SELECT COUNT(*) AS c FROM series").fetchone()["c"],
                "products": con.execute("SELECT COUNT(DISTINCT product_slug) AS c FROM series").fetchone()["c"],
                "observations": con.execute("SELECT COUNT(*) AS c FROM observations").fetchone()["c"],
                "forecasts": con.execute("SELECT COUNT(*) AS c FROM forecasts").fetchone()["c"],
            }

    def source_totals(self) -> dict[str, dict]:
        """Gespeicherter Datenbestand je Quelle: Reihen und Beobachtungen."""
        with self.conn() as con:
            rows = con.execute(
                "SELECT s.source_id AS source_id, COUNT(DISTINCT s.id) AS series, "
                " COUNT(o.series_id) AS observations "
                "FROM series s LEFT JOIN observations o ON o.series_id = s.id "
                "GROUP BY s.source_id"
            ).fetchall()
        return {
            r["source_id"]: {"series": int(r["series"]), "observations": int(r["observations"])}
            for r in rows
        }

    def is_empty(self) -> bool:
        return self.counts()["series"] == 0
