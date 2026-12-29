"""Aggregation: baut API-Antworten aus dem SQLite-Store."""

from __future__ import annotations

import time
from datetime import date, timedelta
from typing import Any

from .config import (
    CATEGORIES,
    CATEGORY_NAMES,
    FUTURES_MARKETS,
    LEAD_PRODUCTS,
    PREFERRED_MARKETS,
    PRODUCT_CATEGORY_OVERRIDES,
    PRODUCT_NAMES,
    RANGE_DAYS,
    SOURCES,
    Settings,
)
from .outlook import load_outlook
from .sources.common import resolve_product
from .store import Store
from .util import utc_now_iso

COUNTRY_SCORE = {"DE": 20, "AT": 15, "CH": 12, "EU": 8, "DK": 5, "NL": 5, "FR": 5, "PL": 5}
SOURCE_SCORE = {"vezg": 9, "husfarm": 10, "eu_agridata": 8, "worldbank": 0}


def source_status(sid: str, state: dict | None, now: float | None = None) -> str:
    now = now or time.time()
    if not state or not state.get("last_attempt_unix"):
        return "pending"
    last_success = state.get("last_success_unix")
    spec = SOURCES.get(sid, {})
    stale_after = int(spec.get("stale_after", 24 * 3600))
    if not last_success:
        return "error"
    if now - last_success > stale_after:
        return "stale"
    if not state.get("ok"):
        return "stale"
    return "ok"


def _days_since(iso_date: str | None, ref: date | None = None) -> int:
    if not iso_date:
        return 99999
    ref = ref or date.today()
    try:
        d = date.fromisoformat(iso_date[:10])
    except ValueError:
        return 99999
    return max(0, (ref - d).days)


def _yoy_target(iso_date: str | None) -> str | None:
    if not iso_date:
        return None
    try:
        d = date.fromisoformat(str(iso_date)[:10])
    except ValueError:
        return None
    try:
        return d.replace(year=d.year - 1).isoformat()
    except ValueError:  # 29.02. → 28.02.
        return d.replace(year=d.year - 1, day=28).isoformat()


def _yoy_fields(store: Store, series_id: int | None, last_value, last_date) -> dict:
    """Vorjahresvergleich: nächstgelegene Beobachtung um last_date − 1 Jahr (± 45 Tage)."""
    empty = {"yoy_value": None, "yoy_date": None, "yoy_abs": None, "yoy_pct": None}
    if series_id is None or last_value is None or not last_date:
        return empty
    target = _yoy_target(last_date)
    if not target:
        return empty
    prev = store.get_observation_near(int(series_id), target)
    if not prev or not prev.get("value"):
        return empty
    yoy_value = float(prev["value"])
    yoy_abs = float(last_value) - yoy_value
    yoy_pct = (yoy_abs / yoy_value) * 100.0
    return {
        "yoy_value": yoy_value,
        "yoy_date": prev["date"],
        "yoy_abs": yoy_abs,
        "yoy_pct": yoy_pct,
    }


def _lead_spec_for(product_slug: str) -> dict | None:
    for spec in LEAD_PRODUCTS:
        if spec["product"] == product_slug:
            return spec
    return None


def _series_score(s: dict, lead_spec: dict | None = None) -> float:
    score = 0.0
    market_slug = s.get("market_slug") or ""
    score += PREFERRED_MARKETS.get(market_slug, 0)
    country = s.get("country") or ""
    score += COUNTRY_SCORE.get(country, 0)
    if country not in COUNTRY_SCORE:
        if market_slug.startswith(("berlin", "munich", "vienna", "ama-", "statistik-", "proviande")):
            score += 35
    source_id = s.get("source_id") or ""
    score += SOURCE_SCORE.get(source_id, 0)
    name_low = (s.get("name") or "").lower()
    if lead_spec:
        hints = lead_spec.get("hints") or []
        matched = False
        for idx, hint in enumerate(hints):
            if hint.lower() in name_low:
                score += 45 - idx * 10
                matched = True
                break
        if matched and ("organic" in name_low or "bio-" in name_low or name_low.startswith("bio")):
            hints_have_bio = any("bio" in h.lower() or "organic" in h.lower() for h in hints)
            if not hints_have_bio:
                score -= 35
    age = _days_since(s.get("last_date"))
    if age > 400:
        score -= 200
    score -= min(age, 360) * 0.08
    return score


def choose_primary(series_list: list[dict], product_slug: str) -> dict | None:
    candidates = [s for s in series_list if s.get("last_value") is not None and s.get("last_date")]
    if not candidates:
        return None
    lead_spec = _lead_spec_for(product_slug)
    return max(candidates, key=lambda s: (_series_score(s, lead_spec), s.get("last_date") or ""))


def series_summary(s: dict, status_by_source: dict[str, str] | None = None) -> dict:
    last_value = s.get("last_value")
    prev_value = s.get("prev_value")
    change_abs = None
    change_pct = None
    if last_value is not None and prev_value is not None:
        change_abs = last_value - prev_value
        if prev_value:
            change_pct = (change_abs / prev_value) * 100.0
    elif last_value is not None:
        # Quellen wie VEZG melden die Veränderung zum Vorwert direkt (ohne zweite Beobachtung).
        hint = (s.get("meta") or {}).get("change")
        if isinstance(hint, (int, float)) and not isinstance(hint, bool):
            change_abs = float(hint)
            base = last_value - change_abs
            if base:
                change_pct = (change_abs / base) * 100.0
    src = s.get("source_id") or ""
    src_status = (status_by_source or {}).get(src, "pending")
    stale = src_status in {"stale", "error"} or _days_since(s.get("last_date")) > 120
    return {
        "slug": s.get("slug"),
        "product_slug": s.get("product_slug"),
        "product_name": s.get("product_name"),
        "category": s.get("category"),
        "name": s.get("name"),
        "market_slug": s.get("market_slug"),
        "market_name": s.get("market_name"),
        "country": s.get("country"),
        "unit": s.get("unit"),
        "currency": s.get("currency"),
        "value": last_value,
        "min": s.get("last_min"),
        "max": s.get("last_max"),
        "eur_per_kg": s.get("last_eur_per_kg"),
        "date": s.get("last_date"),
        "prev_date": s.get("prev_date"),
        "prev_value": prev_value,
        "change_abs": change_abs,
        "change_pct": change_pct,
        "source_id": src,
        "source_url": s.get("source_url"),
        "is_futures": (s.get("market_slug") or "") in FUTURES_MARKETS,
        "exchange": FUTURES_MARKETS.get(s.get("market_slug") or ""),
        "stale": stale,
    }


def _status_map(store: Store) -> dict[str, str]:
    states = store.get_sources()
    return {sid: source_status(sid, states.get(sid)) for sid in SOURCES}


def _product_summaries(
    store: Store, status_by_source: dict[str, str], rows: list[dict] | None = None
) -> list[dict]:
    rows = rows if rows is not None else store.list_series_latest()
    by_product: dict[str, list[dict]] = {}
    for r in rows:
        if r.get("last_value") is None:
            continue
        by_product.setdefault(r["product_slug"], []).append(r)
    products = []
    for slug, series_list in by_product.items():
        primary = choose_primary(series_list, slug)
        if not primary:
            continue
        # Produktname/Kategorie: kanonische Zuordnung aus config, sonst aus Serie
        product_name = PRODUCT_NAMES.get(slug) or primary.get("product_name") or series_list[0].get("product_name") or slug
        category = PRODUCT_CATEGORY_OVERRIDES.get(slug) or primary.get("category") or series_list[0].get("category") or "sonstiges"
        # Falls eine Serie einen anderen deutschen Namen hat, ist der primäre maßgeblich.
        summary = series_summary(primary, status_by_source)
        summary.update(_yoy_fields(store, primary.get("id"), summary.get("value"), summary.get("date")))
        latest_dates = [s.get("last_date") for s in series_list if s.get("last_date")]
        futures_count = sum(
            1 for s in series_list
            if (s.get("market_slug") or "") in FUTURES_MARKETS and s.get("last_value") is not None
        )
        summary.update({
            "slug": slug,
            "name": product_name,
            "category": category,
            "series_count": len(series_list),
            "latest_date": max(latest_dates) if latest_dates else summary.get("date"),
            "markets": len({s.get("market_slug") for s in series_list if s.get("market_slug")}),
            "futures_count": futures_count,
            "has_futures": futures_count > 0,
        })
        products.append(summary)
    products.sort(key=lambda p: (p.get("name") or "").lower())
    return products


def _spark(store: Store, series_id: int, limit: int = 30) -> list[list]:
    rows = store.get_observations(series_id)
    if not rows:
        return []
    tail = [r for r in rows if r.get("value") is not None][-limit:]
    return [[r["date"], r["value"]] for r in tail]


def _best_chart_series(store: Store, series_list: list[dict], primary: dict) -> dict:
    """Primäre Serie, außer sie hat (noch) zu wenig Historie – dann beste Serie mit Verlauf."""
    if store.count_observations(int(primary["id"])) >= 3:
        return primary
    best = primary
    best_count = store.count_observations(int(primary["id"]))
    candidates = sorted(
        [s for s in series_list if s.get("id") != primary.get("id") and s.get("last_value") is not None],
        key=lambda x: (-_series_score(x), x.get("last_date") or ""),
    )
    for cand in candidates[:20]:
        c = store.count_observations(int(cand["id"]))
        # bevorzugt gleiche Einheit wie primär, sonst trotzdem nehmen wenn deutlich mehr Historie
        if c > best_count and (cand.get("unit") == primary.get("unit") or c >= 5):
            best, best_count = cand, c
            if c >= 30:
                break
    return best


def build_overview(store: Store, settings: Settings) -> dict:
    status_by_source = _status_map(store)
    rows = store.list_series_latest()
    products = _product_summaries(store, status_by_source, rows=rows)
    by_product = {p["slug"]: p for p in products}
    rows_by_product: dict[str, list[dict]] = {}
    for r in rows:
        if r.get("last_value") is not None:
            rows_by_product.setdefault(r["product_slug"], []).append(r)

    kpis: list[dict] = []
    used: set[str] = set()
    for spec in LEAD_PRODUCTS:
        p = by_product.get(spec["product"])
        if not p:
            continue
        kpi = dict(p)
        kpi["label"] = spec.get("label") or p["name"]
        prim = choose_primary(rows_by_product.get(spec["product"], []), spec["product"])
        if prim:
            chart_row = _best_chart_series(store, rows_by_product.get(spec["product"], []), prim)
            kpi["spark"] = _spark(store, int(chart_row["id"]))
            kpi["series_slug"] = prim["slug"]
            kpi["chart_series_slug"] = chart_row["slug"]
        kpis.append(kpi)
        used.add(spec["product"])
    if len(kpis) < 8:
        for p in sorted(products, key=lambda x: -(x.get("series_count") or 0)):
            if len(kpis) >= 8:
                break
            if p["slug"] in used:
                continue
            kpi = dict(p)
            kpi["label"] = p["name"]
            kpi["spark"] = []
            used.add(p["slug"])
            kpis.append(kpi)

    categories = []
    for key, name in CATEGORIES:
        items = [p for p in products if p["category"] == key]
        if not items:
            continue
        categories.append({"key": key, "name": name, "count": len(items), "products": items})

    # Prognose-Teaser: Leitsorten zuerst, je Produkt nur eine Prognose (vielfältiger Überblick).
    forecasts = store.list_forecasts()
    lead_order = {spec["product"]: idx for idx, spec in enumerate(LEAD_PRODUCTS)}

    def _teaser_order(f: dict) -> tuple:
        p = f.get("product_slug") or ""
        return (0 if p in lead_order else 1, lead_order.get(p, 99),
                f.get("product_name") or "", f.get("name") or "", f.get("market_slug") or "")

    forecast_teaser = []
    seen_products: set[str] = set()
    for f in sorted(forecasts, key=_teaser_order):
        product_key = f.get("product_slug") or f.get("name") or f.get("series_key")
        if product_key in seen_products:
            continue
        seen_products.add(product_key)
        forecast_teaser.append({
            "product_slug": f.get("product_slug"),
            "product_name": f.get("product_name"),
            "name": f.get("name"),
            "market_name": f.get("market_name"),
            "frequency": f.get("frequency"),
            "last_price": f.get("last_price"),
            "unit": f.get("unit"),
            "change_end_pct": f.get("change_end_pct"),
            "points": f.get("points") or [],
        })
        if len(forecast_teaser) >= 6:
            break

    outlook = load_outlook(settings.outlook_path)
    outlook_teaser = [
        {
            "id": e.get("id"), "title": e.get("title"), "publisher": e.get("publisher"),
            "date": e.get("date"), "horizon": e.get("horizon"), "url": e.get("url"),
            "facts": (e.get("facts") or [])[:2],
        }
        for e in (outlook.get("entries") or [])[:2]
    ]

    dates = [p.get("latest_date") or p.get("date") for p in products if p.get("latest_date") or p.get("date")]
    return {
        "generated_at": utc_now_iso(),
        "as_of": max(dates) if dates else None,
        "sources": _sources_payload(store, status_by_source),
        "kpis": kpis,
        "categories": categories,
        "forecast_teaser": forecast_teaser,
        "outlook_teaser": outlook_teaser,
        "forecast_meta": _forecast_meta(store),
    }


def _forecast_meta(store: Store) -> dict:
    meta = store.get_meta_json("husfarm_forecast_index") or {}
    return {
        "as_of": meta.get("as_of"),
        "week": meta.get("week"),
        "method": meta.get("method"),
        "accuracy": meta.get("accuracy"),
        "count": meta.get("count"),
        "count_monthly": meta.get("count_monthly"),
        "backtest": meta.get("backtest"),
        "backtest_monthly": meta.get("backtest_monthly"),
        "record": meta.get("record"),
        "tested": meta.get("tested"),
    }


def _sources_payload(store: Store, status_by_source: dict[str, str]) -> list[dict]:
    states = store.get_sources()
    totals = store.source_totals()
    out = []
    for sid, spec in SOURCES.items():
        st = states.get(sid) or {}
        tot = totals.get(sid) or {}
        out.append({
            "id": sid,
            "name": spec.get("name"),
            "url": spec.get("url"),
            "license": spec.get("license"),
            "status": status_by_source.get(sid, "pending"),
            "last_success_unix": st.get("last_success_unix"),
            "last_attempt_unix": st.get("last_attempt_unix"),
            "last_error": st.get("last_error"),
            "last_count": st.get("last_count"),
            "total_series": tot.get("series", 0),
            "total_observations": tot.get("observations", 0),
        })
        if sid == "ecb_fx":
            fx = store.get_meta_json("fx_rates") or {}
            out[-1]["fx_date"] = fx.get("date")
            out[-1]["fx_count"] = len(fx.get("rates") or {})
    return out


def build_meta(store: Store) -> dict:
    status_by_source = _status_map(store)
    counts = store.counts()
    sources = _sources_payload(store, status_by_source)
    fx = store.get_meta_json("fx_rates") or {}
    return {
        "generated_at": utc_now_iso(),
        "counts": counts,
        "sources": sources,
        "fx": {
            "date": fx.get("date"),
            "base": fx.get("base", "EUR"),
            "count": len(fx.get("rates") or {}),
        },
        "forecast_meta": _forecast_meta(store),
        "version": None,  # wird in main.py gesetzt
    }


def build_products(store: Store, *, category: str | None = None, q: str | None = None,
                   country: str | None = None, futures: bool = False) -> dict:
    status_by_source = _status_map(store)
    products = _product_summaries(store, status_by_source)
    if category:
        products = [p for p in products if p.get("category") == category]
    if futures:
        products = [p for p in products if p.get("has_futures")]
    if q:
        ql = q.strip().lower()
        products = [
            p for p in products
            if ql in (p.get("name") or "").lower() or ql in (p.get("slug") or "").lower()
            or ql in (p.get("market_name") or "").lower()
        ]
    if country:
        c = country.upper()
        allowed = set()
        for r in store.list_series_latest():
            if (r.get("country") or "").upper() == c and r.get("last_value") is not None:
                allowed.add(r.get("product_slug"))
        products = [p for p in products if p.get("slug") in allowed]
    return {
        "generated_at": utc_now_iso(),
        "categories": [{"key": k, "name": n} for k, n in CATEGORIES],
        "count": len(products),
        "products": products,
    }


def build_product_detail(store: Store, product_slug: str, range_key: str = "1y") -> dict | None:
    rows = [r for r in store.list_series_latest() if r.get("product_slug") == product_slug]
    if not rows:
        return None
    status_by_source = _status_map(store)
    primary = choose_primary(rows, product_slug)
    if not primary:
        # alle Serien ohne aktuellen Wert
        products = _product_summaries(store, status_by_source)
        return None
    product_name = PRODUCT_NAMES.get(product_slug) or primary.get("product_name") or product_slug

    # Chartdaten: primäre Serie, bei zu wenig Historie Fallback auf beste Verlaufsreihe
    chart_row = _best_chart_series(store, rows, primary)
    days = RANGE_DAYS.get(range_key, RANGE_DAYS["1y"])
    since = None
    if days is not None:
        since = (date.today() - timedelta(days=days)).isoformat()
    obs = store.get_observations(int(chart_row["id"]), since=since)
    points = [
        {"date": o["date"], "value": o["value"], "min": o["min"], "max": o["max"]}
        for o in obs if o.get("value") is not None
    ]

    series_list = []
    for r in sorted(rows, key=lambda x: (-(_series_score(x, _lead_spec_for(product_slug))), x.get("name") or "")):
        s = series_summary(r, status_by_source)
        s.update(_yoy_fields(store, r.get("id"), s.get("value"), s.get("date")))
        s["is_primary"] = r["slug"] == primary["slug"]
        s["observations"] = None
        series_list.append(s)

    forecasts = [f for f in store.list_forecasts() if f.get("product_slug") == product_slug]
    for f in forecasts:
        f["category"] = resolve_product(f.get("product_slug") or "", None)[1]

    return {
        "generated_at": utc_now_iso(),
        "product": {
            "slug": product_slug,
            "name": product_name,
            "category": PRODUCT_CATEGORY_OVERRIDES.get(product_slug) or primary.get("category"),
            "category_name": CATEGORY_NAMES.get(
                PRODUCT_CATEGORY_OVERRIDES.get(product_slug) or primary.get("category") or "", "Sonstiges"
            ),
            "series_count": len(rows),
        },
        "primary": {
            **series_summary(primary, status_by_source),
            **_yoy_fields(store, primary.get("id"), primary.get("last_value"), primary.get("last_date")),
        },
        "chart": {
            "range": range_key if range_key in RANGE_DAYS else "1y",
            "series_slug": chart_row.get("slug"),
            "series_name": chart_row.get("name"),
            "source_id": chart_row.get("source_id"),
            "source_url": chart_row.get("source_url"),
            "market_name": chart_row.get("market_name"),
            "unit": chart_row.get("unit"),
            "is_fallback": chart_row.get("slug") != primary.get("slug"),
            "points": points,
        },
        "series": series_list,
        "forecasts": forecasts,
    }


def build_forecasts(store: Store, *, q: str | None = None, frequency: str | None = None,
                    category: str | None = None) -> dict:
    items = store.list_forecasts()
    out = []
    for f in items:
        product_slug = f.get("product_slug") or ""
        _, cat = resolve_product(product_slug, None)
        name = f.get("product_name") or product_slug
        if frequency and f.get("frequency") != frequency:
            continue
        if category and cat != category:
            continue
        if q:
            ql = q.strip().lower()
            hay = " ".join(str(x or "") for x in (f.get("name"), name, f.get("market_name"), product_slug)).lower()
            if ql not in hay:
                continue
        d = dict(f)
        d["category"] = cat
        d["category_name"] = CATEGORY_NAMES.get(cat, "Sonstiges")
        d["product_name"] = name
        # Endpunkt der Prognose (letzter Punkt) für schnelle Anzeige
        pts = d.get("points") or []
        if pts:
            first, last = pts[0], pts[-1]
            d["horizon_periods"] = len(pts)
            d["end_period"] = last.get("period")
            d["end_mid"] = last.get("mid")
            d["end_low"] = last.get("low")
            d["end_high"] = last.get("high")
            d["start_mid"] = first.get("mid")
        out.append(d)
    out.sort(key=lambda x: ((x.get("category") or ""), (x.get("product_name") or ""), (x.get("name") or "")))
    return {
        "generated_at": utc_now_iso(),
        "count": len(out),
        "forecast_meta": _forecast_meta(store),
        "forecasts": out,
    }


def build_sources(store: Store) -> dict:
    status_by_source = _status_map(store)
    return {
        "generated_at": utc_now_iso(),
        "sources": [
            {**s, "description": SOURCES.get(s["id"], {}).get("description"),
             "attribution": SOURCES.get(s["id"], {}).get("attribution")}
            for s in _sources_payload(store, status_by_source)
        ],
        "fetch_runs": store.recent_fetch_runs(20),
        "counts": store.counts(),
        "forecast_meta": _forecast_meta(store),
    }


def build_outlook(settings: Settings) -> dict:
    return load_outlook(settings.outlook_path)
