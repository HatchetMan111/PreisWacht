"""Tests für Store, Statuslogik und Aggregation."""

from __future__ import annotations

import time

import pytest

from preiswacht.aggregation import (
    choose_primary,
    series_summary,
    source_status,
)
from preiswacht.sources.common import make_series
from preiswacht.store import Store


def test_upsert_series_is_idempotent(store):
    s = make_series(
        slug="test:a", source_id="husfarm", product_slug="wheat", name="Weizen",
        market_slug="berlin-market", market_name="Großmarkt Berlin", country="DE", unit="EUR/t",
    )
    sid1 = store.upsert_series(s)
    s2 = dict(s, name="Weizen neu", unit="EUR/t")
    sid2 = store.upsert_series(s2)
    assert sid1 == sid2
    assert store.counts()["series"] == 1
    assert store.get_series("test:a")["name"] == "Weizen neu"


def test_upsert_observations_updates_and_keeps_eur_per_kg(store):
    s = make_series(slug="test:b", source_id="husfarm", product_slug="wheat", name="Weizen", unit="EUR/t")
    sid = store.upsert_series(s)
    assert store.upsert_observations(sid, [("2026-12-01", 100.0, 110.0, 105.0, 0.105)]) == 1
    # Update ohne eur_per_kg: COALESCE hält den alten Wert
    store.upsert_observations(sid, [("2026-12-01", 100.0, 120.0, 110.0, None)])
    obs = store.get_observations(sid)
    assert len(obs) == 1
    assert obs[0]["value"] == 110.0
    assert obs[0]["eur_per_kg"] == 0.105
    # leerer Punkt wird ignoriert
    assert store.upsert_observations(sid, [("", 1, 1, 1, 1), None]) == 0


def test_refresh_latest_computes_last_and_prev(store):
    s = make_series(slug="test:c", source_id="husfarm", product_slug="wheat", name="Weizen", unit="EUR/t")
    sid = store.upsert_series(s)
    store.upsert_observations(sid, [
        ("2026-12-01", 100.0, 100.0, 100.0, 0.1),
        ("2026-12-08", 105.0, 105.0, 105.0, 0.105),
        ("2026-12-15", 110.0, 110.0, 110.0, 0.11),
    ])
    store.refresh_latest([sid])
    row = store.get_series("test:c")
    assert row["last_date"] == "2026-12-15"
    assert row["last_value"] == 110.0
    assert row["prev_date"] == "2026-12-08"
    assert row["prev_value"] == 105.0
    # get_observations mit since
    assert [o["date"] for o in store.get_observations(sid, since="2026-12-08")] == ["2026-12-08", "2026-12-15"]


def test_series_summary_change_and_stale():
    row = {
        "slug": "x", "source_id": "husfarm", "product_slug": "wheat", "product_name": "Weizen",
        "category": "getreide", "name": "Weizen", "market_name": "Test", "unit": "EUR/t",
        "last_value": 110.0, "prev_value": 100.0, "last_date": "2026-12-15", "prev_date": "2026-12-08",
    }
    s = series_summary(row, {"husfarm": "ok"})
    assert round(s["change_abs"], 4) == 10.0
    assert round(s["change_pct"], 4) == 10.0
    assert s["stale"] is False
    # Quelle veraltet → stale
    assert series_summary(row, {"husfarm": "stale"})["stale"] is True
    # alter Meldetag > 120 Tage → stale
    old = dict(row, last_date="2025-01-01")
    assert series_summary(old, {"husfarm": "ok"})["stale"] is True
    # Quelle mit direkt gemeldeter Veränderung (VEZG): ein Punkt + meta.change
    v = {
        "slug": "vezg:schlachtschwein", "source_id": "vezg", "product_slug": "pork",
        "product_name": "Schwein", "category": "vieh", "name": "VEZG", "market_name": "VEZG",
        "unit": "EUR/kg", "last_value": 1.35, "prev_value": None, "last_date": "2026-12-21",
        "meta": {"change": 0.03},
    }
    sv = series_summary(v, {"vezg": "ok"})
    assert round(sv["change_abs"], 4) == 0.03
    assert round(sv["change_pct"], 2) == 2.27  # 0,03 / (1,35-0,03) * 100
    # Unplausibler/fehlender Hinweis → keine Änderung
    assert series_summary(dict(v, meta={"change": "x"}), {"vezg": "ok"})["change_abs"] is None
    assert series_summary(dict(v, meta={}), {"vezg": "ok"})["change_abs"] is None


def test_choose_primary_prefers_german_official_and_penalizes_bio():
    rows = [
        {"id": 1, "slug": "h", "source_id": "husfarm", "market_slug": "berlin-market", "country": "DE",
         "name": "Organic raw milk", "last_value": 0.67, "last_date": "2026-12-10", "unit": "EUR/kg"},
        {"id": 2, "slug": "e", "source_id": "eu_agridata", "market_slug": "eu-agridata-de", "country": "DE",
         "name": "Rohmilch (amtlich)", "last_value": 0.47, "last_date": "2026-12-01", "unit": "EUR/100 kg"},
        {"id": 3, "slug": "w", "source_id": "worldbank", "market_slug": "worldbank-pink-sheet", "country": "WLT",
         "name": "Milch (Weltmarkt)", "last_value": 1.0, "last_date": "2026-11-01", "unit": "USD/t"},
    ]
    prim = choose_primary(rows, "milk")
    assert prim["slug"] == "e"
    # Ohne Kandidaten mit Wert → None
    assert choose_primary([{"last_value": None}], "wheat") is None


def test_source_status_transitions():
    now = 1_800_000_000
    assert source_status("husfarm", None, now) == "pending"
    assert source_status("husfarm", {}, now) == "pending"
    # nie erfolgreich, aber versucht → error
    assert source_status("husfarm", {"last_attempt_unix": now - 10, "last_success_unix": None}, now) == "error"
    # frisch ok
    assert source_status("husfarm", {"last_attempt_unix": now - 10, "last_success_unix": now - 10, "ok": 1}, now) == "ok"
    # letzter Abruf fehlgeschlagen, aber kürzlich erfolgreich → stale
    assert source_status("husfarm", {"last_attempt_unix": now - 10, "last_success_unix": now - 60, "ok": 0}, now) == "stale"
    # zu alt (> stale_after 3h) → stale
    assert source_status("husfarm", {"last_attempt_unix": now - 99999, "last_success_unix": now - 4 * 3600, "ok": 1}, now) == "stale"
    # unbekannte Quelle nutzt 24h-Default
    assert source_status("unbekannt", {"last_attempt_unix": now - 10, "last_success_unix": now - 10, "ok": 1}, now) == "ok"


def test_set_source_result_preserves_last_success(store):
    store.set_source_result("husfarm", True, 12)
    first = store.get_sources()["husfarm"]
    assert first["ok"] == 1 and first["last_success_unix"]
    store.set_source_result("husfarm", False, 0, "HTTP 503")
    second = store.get_sources()["husfarm"]
    assert second["ok"] == 0
    assert second["last_error"] == "HTTP 503"
    assert second["last_success_unix"] == first["last_success_unix"]


def test_fetch_runs_and_http_cache(store):
    store.add_fetch_run("husfarm", 1, 2, True, 10, None)
    store.add_fetch_run("vezg", 2, 3, False, 0, "kaputt")
    runs = store.recent_fetch_runs(10)
    assert [r["source_id"] for r in runs] == ["vezg", "husfarm"]
    assert runs[0]["ok"] == 0 and runs[0]["error"] == "kaputt"
    store.http_cache_set("https://x.test/a", '"etag1"', "Mon, 01 Dec 2026 00:00:00 GMT")
    cache = store.http_cache_get("https://x.test/a")
    assert cache["etag"] == '"etag1"'
    assert cache["last_modified"].startswith("Mon")
    store.http_cache_set("https://x.test/a", '"etag2"', None)
    assert store.http_cache_get("https://x.test/a")["etag"] == '"etag2"'
    assert store.http_cache_get("https://x.test/fehlt") is None


def test_forecasts_replace_and_list(store):
    items = [
        {"series_key": "k1", "product_slug": "milk", "product_name": "Milch", "name": "Rohmilch",
         "market_slug": "m", "market_name": "Markt", "country": "DE", "frequency": "monthly",
         "currency": "EUR", "unit": "EUR/kg", "base_period": "2026-11-01", "last_price": 0.47,
         "change_end_pct": 2.0, "error_1m_pct": 0.7, "error_3m_pct": 1.2, "tests": 30,
         "points": [{"period": "2026-12-01", "mid": 0.48, "low": 0.45, "high": 0.51}], "history": []},
    ]
    assert store.replace_forecasts("husfarm", items) == 1
    assert store.replace_forecasts("husfarm", items) == 1
    rows = store.list_forecasts()
    assert len(rows) == 1
    assert rows[0]["points"][0]["mid"] == 0.48
    store.replace_forecasts("husfarm", [])
    assert store.list_forecasts() == []


def test_empty_store_counts(store):
    assert store.is_empty() is True
    assert store.counts() == {"series": 0, "products": 0, "observations": 0, "forecasts": 0}


def test_schema_init_is_idempotent(settings):
    a = Store(settings.db_path)
    a.init_schema()
    a.init_schema()
    b = Store(settings.db_path)
    b.init_schema()
    assert b.is_empty()


def test_source_totals(store):
    from preiswacht.store import Store
    tots = store.source_totals()
    assert tots == {}
    sid = store.upsert_series({
        "slug": "s1", "source_id": "husfarm", "product_slug": "wheat", "product_name": "Weizen", "category": "getreide", "name": "Weizen",
        "market_slug": "m", "market_name": "M", "country": "DE", "unit": "EUR/t", "currency": "EUR",
    })
    store.upsert_observations(sid, [("2026-12-01", 1.0, 1.0, 1.0, 0.001), ("2026-12-08", 2.0, 2.0, 2.0, 0.002)])
    sid2 = store.upsert_series({
        "slug": "s2", "source_id": "vezg", "product_slug": "pork", "product_name": "Schwein", "category": "vieh", "name": "Schwein",
        "market_slug": "v", "market_name": "V", "country": "DE", "unit": "EUR/kg", "currency": "EUR",
    })
    store.upsert_observations(sid2, [("2026-12-21", 1.3, 1.3, 1.3, 1.3)])
    tots = store.source_totals()
    assert tots["husfarm"] == {"series": 1, "observations": 2}
    assert tots["vezg"] == {"series": 1, "observations": 1}
    assert tots.get("worldbank") is None


def test_normalize_stored_units_is_idempotent(store):
    sid = store.upsert_series({
        "slug": "alt:holz", "source_id": "husfarm", "product_slug": "firewood",
        "product_name": "Brennholz", "category": "forst", "name": "Brennholz",
        "market_slug": "m", "market_name": "M", "country": "DE",
        "unit": "EUR/1 stacked m³", "currency": "EUR",
    })
    assert store.normalize_stored_units() == 1
    row = next(r for r in store.list_series_latest() if r["id"] == sid)
    assert row["unit"] == "EUR/Ster"
    assert store.normalize_stored_units() == 0


def test_recompute_eur_per_kg_for_foreign_currency(store):
    sid = store.upsert_series({
        "slug": "wb:mais", "source_id": "worldbank", "product_slug": "corn", "product_name": "Mais",
        "category": "getreide", "name": "Mais (Weltmarkt)", "market_slug": "worldbank-pink-sheet",
        "market_name": "Weltbank", "country": "WLT", "unit": "USD/t", "currency": "USD",
        "meta": {"kg_per_unit": 1000},
    })
    store.upsert_observations(sid, [
        ("2026-11-01", 244.0, 244.0, 244.0, None),
        ("2026-12-01", 610.0, 610.0, 610.0, None),
    ])
    store.refresh_latest()
    # ohne FX-Kurse keine Umrechnung
    assert store.recompute_eur_per_kg() == 0
    store.set_meta("fx_rates", {"date": "2026-12-29", "base": "EUR", "rates": {"USD": 1.22}})
    assert store.recompute_eur_per_kg() == 2
    row = store.get_series("wb:mais")
    assert row["last_value"] == 610.0 and row["last_eur_per_kg"] == pytest.approx(0.5)
    obs = store.get_observations(sid)
    assert obs[-1]["eur_per_kg"] == pytest.approx(0.5)
    assert obs[0]["eur_per_kg"] == pytest.approx(0.2)
    # idempotent
    assert store.recompute_eur_per_kg() == 0
