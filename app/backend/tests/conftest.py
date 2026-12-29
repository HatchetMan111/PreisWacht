"""Gemeinsame Fixtures für die PreisWacht-Tests (ohne Netzwerk)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from preiswacht.config import Settings
from preiswacht.scheduler import Scheduler
from preiswacht.sources.common import make_series
from preiswacht.sources.husfarm import parse_forecasts_payload, parse_history_payload, parse_quotes_payload
from preiswacht.store import Store

FIXTURES = Path(__file__).parent / "fixtures"
REPO_ROOT = Path(__file__).resolve().parents[3]


def load_json(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.fixture
def fixtures_dir() -> Path:
    return FIXTURES


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        data_dir=tmp_path,
        frontend_dist=tmp_path / "dist",
        outlook_path=REPO_ROOT / "data" / "outlook.json",
        scheduler_enabled=False,
        fetch_delay=0,
    )


@pytest.fixture
def store(settings: Settings) -> Store:
    st = Store(settings.db_path)
    st.init_schema()
    return st


@pytest.fixture
def populated_store(store: Store) -> Store:
    """Kleiner, realistischer Datenbestand aus den Fixtures."""
    # Weizen: zwei Beobachtungen über EU-Agridata-Format (frei erzeugt)
    wheat = make_series(
        slug="eu:cereal:DE:feed-wheat:mannheim",
        source_id="eu_agridata",
        product_slug="wheat",
        name="Futterweizen, Mannheim",
        market_slug="eu-agridata-de",
        market_name="EU-Agridata (Deutschland, amtlich)",
        country="DE",
        unit="EUR/t",
        currency="EUR",
    )
    wid = store.upsert_series(wheat)
    store.upsert_observations(wid, [
        ("2025-12-09", 230.0, 230.0, 230.0, 0.23),  # Vorjahr für YoY
        ("2026-12-07", 250.0, 250.0, 250.0, 0.25),
        ("2026-12-14", 264.5, 264.5, 264.5, 0.2645),
    ])

    # Weizen-Terminkurs (MATIF) für Terminmarkt-Filter
    wheat_fut = make_series(
        slug="husfarm:euronext-paris-matif:wheat-march",
        source_id="husfarm", product_slug="wheat", name="Milling wheat, March 2027",
        market_slug="euronext-paris-matif", market_name="Euronext Paris (MATIF)", country="FR",
        unit="EUR/t", currency="EUR",
    )
    wfid = store.upsert_series(wheat_fut)
    store.upsert_observations(wfid, [("2026-12-23", 226.25, 226.25, 226.25, 0.22625)])

    # Raps: Husfarm-Historie (zwei Punkte)
    rape = make_series(
        slug="husfarm:berlin-market:rapeseed",
        source_id="husfarm",
        product_slug="rapeseed",
        name="Raps",
        market_slug="berlin-market",
        market_name="Großmarkt Berlin",
        country="DE",
        unit="EUR/t",
        currency="EUR",
        meta={"quote": "rapeseed", "kg_per_unit": 1000},
    )
    rid = store.upsert_series(rape)
    store.upsert_observations(rid, [
        ("2026-12-01", 500.0, 510.0, 505.0, 0.505),
        ("2026-12-08", 520.0, 530.0, 525.0, 0.525),
    ])

    # Raps-Weltmarkt in USD (für EZB-Umrechnung)
    rape_wb = make_series(
        slug="worldbank:rapeseed", source_id="worldbank", product_slug="rapeseed",
        name="Raps (Weltmarkt)", market_slug="worldbank-pink-sheet", market_name="Weltbank Pink Sheet",
        country="WLT", unit="USD/t", currency="USD", meta={"kg_per_unit": 1000},
    )
    rwid = store.upsert_series(rape_wb)
    store.upsert_observations(rwid, [("2026-12-01", 610.0, 610.0, 610.0, None)])

    # Schwein: VEZG-Beobachtung
    pork = make_series(
        slug="vezg:schlachtschwein",
        source_id="vezg",
        product_slug="pork",
        name="Schweinepreis (VEZG Vereinigungspreis)",
        market_slug="vezg-producer-reference",
        market_name="VEZG (Vereinigungspreis)",
        country="DE",
        unit="EUR/Indexpunkt",
        currency="EUR",
        meta={"kg_per_unit": 1.0},
    )
    pid = store.upsert_series(pork)
    store.upsert_observations(pid, [("2026-12-21", 1.32, 1.32, 1.32, 1.32)])

    # Prognosen aus Husfarm-Fixture
    fc_payload = load_json("husfarm_fc_de.json")
    items = parse_forecasts_payload(fc_payload, "eu-price-reporting-germany", "EU-Preismeldungen Deutschland", "DE")
    store.replace_forecasts("husfarm", items)
    idx = load_json("husfarm_forecasts.json")
    store.set_meta("husfarm_forecast_index", {
        k: idx.get(k)
        for k in ("as_of", "week", "method", "accuracy", "count", "count_monthly",
                  "backtest", "backtest_monthly", "record", "tested")
    })

    store.set_source_result("husfarm", True, 42)
    store.set_source_result("eu_agridata", True, 7)
    store.set_source_result("vezg", True, 5)
    store.set_meta("fx_rates", {"date": "2026-12-29", "base": "EUR", "rates": {"USD": 1.22, "CHF": 0.93, "DKK": 7.46}})
    store.set_source_result("ecb_fx", True, 8)
    store.refresh_latest()
    store.recompute_eur_per_kg()
    return store


@pytest.fixture
def client(settings: Settings, populated_store: Store):
    from fastapi.testclient import TestClient

    from preiswacht.main import create_app

    app = create_app(settings)
    with TestClient(app) as tc:
        yield tc
