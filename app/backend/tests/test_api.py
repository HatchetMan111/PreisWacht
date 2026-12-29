"""API- und HTTP-Tests mit FastAPI-TestClient (kein Netzwerk)."""

from __future__ import annotations

import csv
import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from preiswacht.config import Settings
from preiswacht.main import create_app

DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "ok"
    assert data["app"] == "PreisWacht"
    assert data["db_ok"] is True and data["ready"] is True
    assert data["counts"]["series"] >= 3
    assert data["sources"]["husfarm"] == "ok"
    assert data["sources"]["worldbank"] == "pending"
    assert client.get("/api/health").json()["status"] == "ok"


def test_api_meta(client):
    r = client.get("/api/meta")
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-store"
    data = r.json()
    assert data["version"] == "1.1.0"
    assert data["counts"]["products"] == 3
    assert {s["id"] for s in data["sources"]} == {"ecb_fx", "husfarm", "eu_agridata", "vezg", "worldbank"}
    status = {s["id"]: s["status"] for s in data["sources"]}
    assert data["fx"]["date"] == "2026-12-29" and data["fx"]["count"] == 3
    assert status["husfarm"] == "ok" and status["eu_agridata"] == "ok" and status["vezg"] == "ok" and status["ecb_fx"] == "ok"


def test_overview(client):
    r = client.get("/api/overview")
    assert r.status_code == 200
    data = r.json()
    assert data["as_of"] is not None
    kpis = {k["product"] if "product" in k else k["slug"]: k for k in data["kpis"]}
    assert "wheat" in kpis and "pork" in kpis
    wheat = kpis["wheat"]
    assert wheat["value"] == 264.5
    assert wheat["label"] == "Weizen"
    assert wheat["spark"] and wheat["spark"][-1] == ["2026-12-14", 264.5]
    assert isinstance(wheat["change_pct"], float)
    assert wheat["yoy_value"] == 230.0 and wheat["yoy_pct"] == 15.0  # (264,5-230)/230*100
    assert wheat["yoy_date"] == "2025-12-09"
    assert wheat["has_futures"] is True and wheat["futures_count"] == 1
    cats = {c["key"]: c for c in data["categories"]}
    assert cats["getreide"]["count"] == 2  # Weizen + Raps
    assert cats["vieh"]["count"] == 1
    assert len(data["outlook_teaser"]) == 2
    assert len(data["forecast_teaser"]) >= 1
    teaser_products = [f["product_slug"] for f in data["forecast_teaser"]]
    assert len(teaser_products) == len(set(teaser_products))  # je Produkt nur eine Prognose
    assert all(f["points"] for f in data["forecast_teaser"])
    assert len(data["kpis"]) == 3 and all("spark" in k for k in data["kpis"])


def test_products_listing_filters(client):
    data = client.get("/api/products").json()
    assert data["count"] == 3
    slugs = {p["slug"] for p in data["products"]}
    assert slugs == {"wheat", "rapeseed", "pork"}
    names = {p["slug"]: p["name"] for p in data["products"]}
    assert names["rapeseed"] == "Raps"
    # Kategorie
    cat = client.get("/api/products?category=getreide").json()
    assert cat["count"] == 2
    assert {p["slug"] for p in cat["products"]} == {"wheat", "rapeseed"}
    # Suche (Name)
    q = client.get("/api/products?q=raps").json()
    assert [p["slug"] for p in q["products"]] == ["rapeseed"]
    # Suche (Marktname)
    q2 = client.get("/api/products?q=vezg").json()
    assert [p["slug"] for p in q2["products"]] == ["pork"]
    # Land
    de = client.get("/api/products?country=de").json()
    assert de["count"] == 3
    fr = {p["slug"] for p in client.get("/api/products?country=FR").json()["products"]}
    assert fr == {"wheat"}  # nur der MATIF-Weizen-Terminkurs liegt in FR
    none = client.get("/api/products?country=XX").json()
    assert none["count"] == 0
    assert len(data["categories"]) >= 10
    # Vorjahresvergleich + Terminmärkte
    wheat = next(p for p in data["products"] if p["slug"] == "wheat")
    assert wheat["yoy_pct"] == 15.0 and wheat["has_futures"] is True
    fut = client.get("/api/products?futures=true").json()
    assert fut["count"] == 1 and fut["products"][0]["slug"] == "wheat"
    # USD-Weltmarktpreis über EZB-Kurs in EUR/kg umgerechnet (610 / 1,22 / 1000)
    raps = next(p for p in data["products"] if p["slug"] == "rapeseed")
    assert raps["series_count"] == 2
    raps_detail = client.get("/api/products/rapeseed").json()
    wb = next(s for s in raps_detail["series"] if s["source_id"] == "worldbank")
    assert wb["eur_per_kg"] == pytest.approx(0.5)
    assert raps_detail["product"]["category"] == "getreide"


def test_product_detail_wheat(client):
    r = client.get("/api/products/wheat")
    assert r.status_code == 200
    d = r.json()
    assert d["product"]["slug"] == "wheat"
    assert d["product"]["name"] == "Weizen"
    assert d["primary"]["value"] == 264.5
    assert d["chart"]["range"] == "1y"
    assert d["chart"]["is_fallback"] is False
    assert d["chart"]["source_id"] == "eu_agridata"
    assert d["chart"]["market_name"] == "EU-Agridata (Deutschland, amtlich)"
    assert d["product"]["category_name"] == "Getreide & Ölsaaten"
    assert [p["date"] for p in d["chart"]["points"]] == ["2026-12-07", "2026-12-14"]
    assert len(d["series"]) == 2
    assert d["primary"]["yoy_pct"] == 15.0 and d["primary"]["yoy_value"] == 230.0
    fut = next(s for s in d["series"] if s["source_id"] == "husfarm")
    assert fut["is_futures"] is True and fut["exchange"] == "MATIF"
    assert any(s["is_futures"] is False and s["exchange"] is None for s in d["series"])
    assert d["forecasts"] == []
    # Zeitraum abweichend
    alltime = client.get("/api/products/wheat?range=max").json()
    assert alltime["chart"]["range"] == "max"
    assert len(alltime["chart"]["points"]) == 3
    # ungültiger Bereich fällt auf 1y zurück
    assert client.get("/api/products/wheat?range=quatsch").json()["chart"]["range"] == "1y"


def test_product_detail_pork_single_point(client):
    d = client.get("/api/products/pork").json()
    assert d["primary"]["value"] == 1.32
    assert d["primary"]["unit"] == "EUR/Indexpunkt"
    assert len(d["chart"]["points"]) == 1
    assert d["chart"]["is_fallback"] is False


def test_product_detail_unknown_404(client):
    r = client.get("/api/products/gibtsnicht")
    assert r.status_code == 404
    assert "nicht gefunden" in r.json()["detail"]


def test_forecasts(client):
    data = client.get("/api/forecasts").json()
    assert data["count"] == 3
    assert data["forecast_meta"]["method"] is not None
    by_product = {f["product_slug"] for f in data["forecasts"]}
    assert "milk" in by_product and "rapeseed-meal" in by_product
    milk = next(f for f in data["forecasts"] if f["product_slug"] == "milk")
    assert milk["end_period"] and milk["end_mid"] is not None
    assert milk["horizon_periods"] == 3
    assert milk["category"] == "milch"
    assert milk["category_name"] == "Milch & Eier"
    # Filter
    assert client.get("/api/forecasts?frequency=monthly").json()["count"] == 3
    assert client.get("/api/forecasts?frequency=weekly").json()["count"] == 0
    raps = client.get("/api/forecasts?q=raps").json()
    assert raps["count"] == 2
    cat = client.get("/api/forecasts?category=milch").json()
    assert cat["count"] == 1


def test_outlook(client):
    data = client.get("/api/outlook").json()
    assert data["as_of"] == "2026-12-27"
    assert len(data["entries"]) == 4
    ids = {e["id"] for e in data["entries"]}
    assert "eu-outlook-2026-2035" in ids and "thuenen-baseline-2034" in ids
    for e in data["entries"]:
        assert e["title"] and e["facts"] and e["url"].startswith("https://")


def test_sources(client):
    data = client.get("/api/sources").json()
    assert len(data["sources"]) == 5
    hus = next(s for s in data["sources"] if s["id"] == "husfarm")
    assert hus["status"] == "ok" and hus["last_count"] == 42
    assert hus["license"] == "CC BY 4.0"
    assert hus["total_series"] == 2 and hus["total_observations"] == 3
    eu = next(s for s in data["sources"] if s["id"] == "eu_agridata")
    assert eu["total_observations"] == 3
    vezg = next(s for s in data["sources"] if s["id"] == "vezg")
    assert vezg["total_series"] == 1 and vezg["total_observations"] == 1
    wb = next(s for s in data["sources"] if s["id"] == "worldbank")
    assert wb["total_series"] == 1 and wb["total_observations"] == 1
    ecb = next(s for s in data["sources"] if s["id"] == "ecb_fx")
    assert ecb["status"] == "ok" and ecb["fx_date"] == "2026-12-29" and ecb["fx_count"] == 3
    assert data["counts"]["forecasts"] == 3


def test_export_csv(client):
    r = client.get("/api/export.csv")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert "preiswacht-preise.csv" in r.headers["content-disposition"]
    assert r.content.startswith(b"\xef\xbb\xbf")
    rows = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig")), delimiter=";"))
    assert rows[0][0] == "Produkt" and rows[0][-1] == "Status"
    assert "Vorwert-Datum" in rows[0] and "Änderung %" in rows[0]
    body = rows[1:]
    names = {row[0] for row in body}
    assert {"Weizen", "Raps", "Schweinefleisch"} <= names
    weizen = next(row for row in body if row[0] == "Weizen" and row[11] == "eu_agridata")
    assert weizen[6] == "264,5" and weizen[7] == "2026-12-14"
    assert weizen[8] == "250,0" and weizen[9] == "2026-12-07"
    assert weizen[10] == "5,80"  # (264,5-250,0)/250,0*100
    assert weizen[13] == "ok"
    raps = next(row for row in body if row[0] == "Raps" and row[11] == "husfarm")
    assert raps[6] == "525,0"
    assert raps[8] == "505,0" and raps[9] == "2026-12-01"
    # Weltmarkt-Raps (USD) ist als eigene Zeile enthalten; Wert bleibt native USD
    wb = next(row for row in body if row[0] == "Raps" and row[11] == "worldbank")
    assert wb[5] == "USD/t" and wb[6] == "610,0"


def test_security_headers(client):
    r = client.get("/api/products")
    assert "default-src 'self'" in r.headers["content-security-policy"]
    assert "script-src 'self'" in r.headers["content-security-policy"]
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "SAMEORIGIN"
    assert r.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "camera=()" in r.headers["permissions-policy"]
    # Cross-Origin-POST wird blockiert
    blocked = client.post("/api/meta", headers={"Origin": "http://evil.example"})
    assert blocked.status_code == 403
    assert "blockiert" in blocked.json()["detail"]


def test_api_404_and_fallback_without_frontend(client):
    assert client.get("/api/gibtsnicht").status_code == 404
    r = client.get("/preise")
    assert r.status_code == 200
    assert r.json()["name"] == "PreisWacht"
    assert "Frontend" in r.json()["message"]


@pytest.mark.skipif(not (DIST / "index.html").is_file(), reason="Frontend nicht gebaut")
def test_frontend_served_with_pwa_assets(settings):
    s = Settings(
        data_dir=settings.data_dir,
        frontend_dist=DIST,
        outlook_path=settings.outlook_path,
        scheduler_enabled=False,
        fetch_delay=0,
    )
    app = create_app(s)
    with TestClient(app) as client:
        root = client.get("/")
        assert root.status_code == 200
        assert root.headers["content-type"].startswith("text/html")
        assert "PreisWacht" in root.text
        assert root.headers["content-security-policy"].startswith("default-src 'self'")
        # SPA-Fallback für Client-Routen
        assert client.get("/produkt/wheat").status_code == 200
        assert client.get("/quellen").status_code == 200
        # Manifest & Service Worker
        man = client.get("/manifest.webmanifest")
        assert man.status_code == 200
        assert man.headers["content-type"].startswith("application/manifest+json")
        assert man.json()["display"] == "standalone"
        sw = client.get("/sw.js")
        assert sw.status_code == 200
        assert sw.headers["service-worker-allowed"] == "/"
        assert "preiswacht" in sw.text.lower() or "pw-" in sw.text.lower()
        # Icons
        for icon in ("/icons/icon-192.png", "/icons/icon-512.png", "/icons/icon-maskable-512.png"):
            assert client.get(icon).status_code == 200, icon
        # Gehashtes Asset laden
        index = (DIST / "index.html").read_text(encoding="utf-8")
        assert "/assets/" in index
        asset = index.split('/assets/', 1)[1].split('"', 1)[0]
        assert client.get(f"/assets/{asset}").status_code == 200
