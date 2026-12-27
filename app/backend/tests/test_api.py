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
    assert data["version"] == "1.0.0"
    assert data["counts"]["products"] == 3
    assert {s["id"] for s in data["sources"]} == {"husfarm", "eu_agridata", "vezg", "worldbank"}
    status = {s["id"]: s["status"] for s in data["sources"]}
    assert status["husfarm"] == "ok" and status["eu_agridata"] == "ok" and status["vezg"] == "ok"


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
    cats = {c["key"]: c for c in data["categories"]}
    assert cats["getreide"]["count"] == 2  # Weizen + Raps
    assert cats["vieh"]["count"] == 1
    assert len(data["outlook_teaser"]) == 2
    assert len(data["forecast_teaser"]) >= 1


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
    none = client.get("/api/products?country=FR").json()
    assert none["count"] == 0
    assert len(data["categories"]) >= 10


def test_product_detail_wheat(client):
    r = client.get("/api/products/wheat")
    assert r.status_code == 200
    d = r.json()
    assert d["product"]["slug"] == "wheat"
    assert d["product"]["name"] == "Weizen"
    assert d["primary"]["value"] == 264.5
    assert d["chart"]["range"] == "1y"
    assert d["chart"]["is_fallback"] is False
    assert [p["date"] for p in d["chart"]["points"]] == ["2026-12-07", "2026-12-14"]
    assert len(d["series"]) == 1
    assert d["forecasts"] == []
    # Zeitraum abweichend
    alltime = client.get("/api/products/wheat?range=max").json()
    assert alltime["chart"]["range"] == "max"
    assert len(alltime["chart"]["points"]) == 2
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
    assert len(data["sources"]) == 4
    hus = next(s for s in data["sources"] if s["id"] == "husfarm")
    assert hus["status"] == "ok" and hus["last_count"] == 42
    assert hus["license"] == "CC BY 4.0"
    assert data["counts"]["forecasts"] == 3


def test_export_csv(client):
    r = client.get("/api/export.csv")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert "preiswacht-preise.csv" in r.headers["content-disposition"]
    assert r.content.startswith(b"\xef\xbb\xbf")
    rows = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig")), delimiter=";"))
    assert rows[0][0] == "Produkt" and rows[0][-1] == "Status"
    body = {row[0]: row for row in rows[1:]}
    assert "Weizen" in body and "Raps" in body and "Schweinefleisch" in body
    assert body["Weizen"][9] == "5,80"  # (264,5-250,0)/250,0*100
    assert body["Raps"][6] == "525,0"
    assert body["Weizen"][-1] == "ok"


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
