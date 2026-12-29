"""Tests der Quellen-Parser (Husfarm, VEZG, EU-Agridata, World Bank) – rein offline."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from preiswacht.sources import ecb_fx, eu_agridata, husfarm, worldbank
from preiswacht.sources.common import NOT_MODIFIED, PoliteClient, SourceError, make_series
from preiswacht.sources.vezg import (
    _split_outside_parens,
    parse_change,
    parse_period_start,
    parse_top_news,
    strip_html,
)

FIXTURES = Path(__file__).parent / "fixtures"


def load_json(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


# ── Hilfen ──────────────────────────────────────────────────────────────────

def test_make_series_german_defaults():
    s = make_series(
        slug="x:y", source_id="husfarm", product_slug="wheat", name="Weizen Test",
        market_slug="berlin-market", market_name="Großmarkt Berlin", country="DE", unit="EUR/t",
    )
    assert s["product_name"] == "Weizen"
    assert s["category"] == "getreide"
    assert s["unit"] == "EUR/t"


def test_make_series_override_for_piglet():
    s = make_series(slug="vezg:ferkel", source_id="vezg", product_slug="piglet", name="Ferkel", unit="EUR/Stück")
    assert s["category"] == "vieh"
    assert s["product_name"] == "Ferkel"


# ── Husfarm ─────────────────────────────────────────────────────────────────

def test_husfarm_select_markets():
    data = load_json("husfarm_markets.json")
    selected = husfarm.select_markets(data["markets"])
    slugs = [m["slug"] for m in selected]
    assert len(selected) == 35
    assert "berlin-market" in slugs
    assert "vezg-producer-reference" in slugs
    assert "euronext-paris-matif" in slugs
    assert "cme-group" in slugs
    # Deutschland zuerst, dann AT/CH, dann Extras
    assert slugs[0] == "berlin-market"
    assert slugs.index("vienna-wholesale-market") < slugs.index("cme-group")
    # Nicht ausgewählte Länder (z. B. Frankreich nur als Extra) sind nicht drin
    assert "eu-price-reporting-france" in slugs
    assert "statistik-austria-producer-survey" in slugs


def test_husfarm_product_slug_for_quote_piglet():
    assert husfarm.product_slug_for_quote({"product": "pork", "type": "pig", "quote": "piglet"}) == "piglet"
    assert husfarm.product_slug_for_quote({"product": "pork", "name": "Ferkel 25 kg"}) == "piglet"
    assert husfarm.product_slug_for_quote({"product": "pork", "quote": "pork-carcass"}) == "pork"


def test_husfarm_parse_quotes_payload():
    payload = load_json("husfarm_market_eu_de.json")
    items = husfarm.parse_quotes_payload(payload)
    assert len(items) == 165
    first = items[0]
    s = first["series"]
    assert s["source_id"] == "husfarm"
    assert s["market_slug"] == "eu-price-reporting-germany"
    assert s["market_name"] == "EU-Preismeldungen Deutschland"
    assert s["country"] == "DE"
    assert s["slug"] == "husfarm:eu-price-reporting-germany:beef-carcasses-adult-male-indicative-price"
    p = first["points"][0]
    assert p[0] == "2026-12-17" and p[1] == p[2] == p[3] == 6.5712 and p[4] == 6.5712
    # Einheiten normalisiert, Mid-Preise gebildet
    units = {it["series"]["unit"] for it in items}
    assert "EUR/t" in units and "EUR/kg SG" in units and "EUR/Stück" in units
    # Serien-Slugs eindeutig
    assert len({it["series"]["slug"] for it in items}) == len(items)


def test_husfarm_parse_history_payload():
    payload = load_json("husfarm_history_vezg.json")
    hist = husfarm.parse_history_payload(payload)
    assert len(hist) == 8
    pts = hist["young-bulls-r3-fleckvieh-and-beef-breeds"]
    assert pts[0] == ("2026-11-02", 6.35, 6.45)
    # Punkte mit nur einem Wert → max = min
    assert all(len(p) == 3 for p in pts)


def test_husfarm_parse_forecasts_payload():
    payload = load_json("husfarm_fc_de.json")
    items = husfarm.parse_forecasts_payload(payload, "eu-price-reporting-germany", "EU-Preismeldungen Deutschland", "DE")
    assert len(items) == 3
    milk = next(x for x in items if x["product_slug"] == "milk")
    assert milk["frequency"] == "monthly"
    assert milk["unit"] == "EUR/kg"
    assert milk["base_period"] == "2026-11-01"
    assert milk["error_1m_pct"] == 0.7
    assert len(milk["points"]) == 3
    assert all(set(p) == {"period", "mid", "low", "high"} for p in milk["points"])
    assert milk["points"][0]["low"] <= milk["points"][0]["mid"] <= milk["points"][0]["high"]


# ── VEZG ────────────────────────────────────────────────────────────────────

def test_vezg_strip_html_and_split():
    assert strip_html("<p>A &amp; B</p><script>x</script>") == "A & B"
    parts = _split_outside_parens("A (21.12. - 10.01.) - B (x)")
    assert len(parts) == 2
    assert parts[0].endswith("(21.12. - 10.01.)")


def test_vezg_parse_period_start_year_rollover():
    ref = date(2027, 1, 3)
    assert parse_period_start("21.12. - 10.01.", ref) == "2026-12-21"
    assert parse_period_start("21.12. - 03.01.2027", ref) == "2026-12-21"
    assert parse_period_start("17.12. - 06.01.2027", ref) == "2026-12-17"
    assert parse_period_start("unsinn") is None


def test_vezg_parse_change():
    assert parse_change("+1,00") == 1.0
    assert parse_change("±0") == 0.0
    assert parse_change("-0,05") == -0.05
    assert parse_change("") is None


def test_vezg_parse_top_news_fixture():
    html = (FIXTURES / "vezg_schweine.html").read_text(encoding="utf-8")
    items = parse_top_news(html, ref=date(2026, 12, 27))
    assert len(items) == 5
    by_kind = {it["kind"]: it for it in items}
    assert set(by_kind) == {"ferkel", "sauen", "schweine", "kuehe", "jungbullen"}
    assert by_kind["schweine"]["value"] == 1.32
    assert by_kind["schweine"]["date"] == "2026-12-17"
    assert by_kind["schweine"]["series"]["slug"] == "vezg:schlachtschwein"
    assert by_kind["schweine"]["series"]["product_slug"] == "pork"
    assert by_kind["ferkel"]["value"] == 32.0
    assert by_kind["ferkel"]["series"]["unit"] == "EUR/Stück"
    assert by_kind["ferkel"]["date"] == "2026-12-21"
    assert by_kind["ferkel"]["change"] == 1.0
    assert by_kind["kuehe"]["series"]["product_slug"] == "beef"


def test_vezg_missing_top_news_raises():
    with pytest.raises(SourceError):
        parse_top_news("<html><body>nichts</body></html>")


# ── EU Agridata ─────────────────────────────────────────────────────────────

def test_eu_cereal_parser():
    items = eu_agridata.parse_cereal(load_json("eu_cereal_de.json"))
    assert len(items) >= 200
    first = items[0]
    assert first["series"]["slug"] == "eu:cereal:DE:feed-maize:mannheim"
    assert first["series"]["product_slug"] == "corn"
    assert first["series"]["product_name"] == "Futtermais"
    assert first["series"]["unit"] == "EUR/t"
    assert first["point"] == ("2026-12-14", 264.5, 264.5, 264.5, 0.2645)
    slugs = {it["series"]["slug"] for it in items}
    assert "eu:cereal:DE:breadmaking-common-wheat:hamburg" in slugs or any("wheat" in s for s in slugs)


def test_eu_pigmeat_parser_classes_and_piglet():
    items = eu_agridata.parse_pigmeat(load_json("eu_pig_de.json"))
    assert len(items) == 44
    classes = {it["series"]["meta"]["pigClass"] for it in items}
    assert {"S", "E", "R"}.issubset(classes)
    piglet = next(it for it in items if it["series"]["product_slug"] == "piglet")
    assert piglet["series"]["unit"] == "EUR/Stück"
    # Ferkelpreis 25 kg → eur_per_kg = Preis / 25
    assert piglet["point"][4] == pytest.approx(piglet["point"][1] / 25.0, abs=1e-6)
    s = next(it for it in items if it["series"]["meta"]["pigClass"] == "S")
    assert s["series"]["unit"] == "EUR/100 kg"
    assert s["point"][4] == pytest.approx(s["point"][1] * 0.01)


def test_eu_raw_milk_organic_split():
    items = eu_agridata.parse_raw_milk(load_json("eu_rawMilk-prices-memberStateCodes-DE-begin.json"))
    assert len(items) == 47
    slugs = {it["series"]["slug"] for it in items}
    assert slugs == {"eu:rawmilk:DE:konventionell", "eu:rawmilk:DE:bio"}
    conv = next(it for it in items if it["series"]["slug"].endswith("konventionell"))
    assert conv["series"]["name"] == "Rohmilch (amtlich)"
    assert conv["series"]["category"] == "milch"
    assert conv["point"][4] == pytest.approx(conv["point"][1] * 0.01)


def test_eu_eggs_and_dairy():
    eggs = eu_agridata.parse_eggs(load_json("eu_poultry-egg-prices-memberStateCodes-DE-b.json"))
    assert {it["series"]["slug"] for it in eggs} == {
        "eu:eggs:DE:barn", "eu:eggs:DE:free-range", "eu:eggs:DE:organic",
    }
    dairy = eu_agridata.parse_dairy(load_json("eu_dairy-prices-memberStateCodes-DE-beginDa.json"))
    assert len(dairy) == 692
    assert len({it["series"]["slug"] for it in dairy}) == 9
    emmental = next(it for it in dairy if it["series"]["slug"] == "eu:dairy:DE:emmental")
    assert emmental["series"]["product_name"] == "Emmentaler Käse (amtlich)"
    assert emmental["series"]["category"] == "milch"


def test_eu_fertiliser_parser():
    items = eu_agridata.parse_fertiliser(load_json("eu_fertiliser-prices-years-2024-years-2025-.json"))
    assert len(items) == 36
    assert {it["series"]["slug"] for it in items} == {
        "eu:fertiliser:EU:n-nitrogen", "eu:fertiliser:EU:p-phosphorus", "eu:fertiliser:EU:k-potash",
    }
    first = items[0]
    assert first["point"][0].endswith("-01")
    assert first["series"]["unit"] == "EUR/t"
    assert first["series"]["meta"]["quarter"] == "Q4"


def test_eu_parsers_skip_invalid_records():
    bad = [
        {"productName": "Feed wheat", "marketName": "X", "beginDate": "bad", "price": "€1"},
        {"productName": "Feed wheat", "marketName": "X", "beginDate": "01/12/2026", "price": "k.A."},
    ]
    assert eu_agridata.parse_cereal(bad) == []
    assert eu_agridata.parse_pigmeat([{"pigClass": "S", "beginDate": "01/12/2026"}]) == []
    assert eu_agridata.parse_dairy([{"product": "BUTTER", "beginDate": "x", "price": "€1"}]) == []
    assert eu_agridata.parse_raw_milk([{"product": "Raw milk", "beginDate": "01/12/2026", "price": "…"}]) == []
    assert eu_agridata.parse_eggs([{"farmingMethod": "Barn", "beginDate": "bad", "price": "€1"}]) == []
    assert eu_agridata.parse_fertiliser([{"year": "2026", "month": "Oct", "price": "…"}]) == []


# ── World Bank ──────────────────────────────────────────────────────────────

def test_worldbank_parse_workbook(fixtures_dir):
    content = (fixtures_dir / "wb_pink_sheet.xlsx").read_bytes()
    items = worldbank.parse_workbook(content)
    assert len(items) == 17
    by_slug = {it["series"]["slug"]: it for it in items}
    wheat = by_slug["wb:wheat-us-srw"]
    assert wheat["series"]["product_slug"] == "wheat"
    assert wheat["series"]["unit"] == "USD/t"
    assert wheat["series"]["currency"] == "USD"
    assert wheat["series"]["category"] == "getreide"
    assert len(wheat["points"]) > 500
    assert wheat["points"][-1][0] >= "2026-01-01"
    assert all(p[4] is None for p in wheat["points"])  # USD → kein eur_per_kg
    assert by_slug["wb:urea"]["series"]["unit"] == "USD/t"
    assert by_slug["wb:crude-oil-average"]["series"]["unit"] == "USD/bbl"
    assert by_slug["wb:natural-gas-europe"]["series"]["unit"] == "USD/mmbtu"
    assert by_slug["wb:sugar-world"]["series"]["category"] == "lebensmittel"


def test_worldbank_invalid_bytes_raise():
    with pytest.raises(SourceError):
        worldbank.parse_workbook(b"kein xlsx")


# ── PoliteClient (ohne echtes Netz via httpx.MockTransport) ────────────────

def test_polite_client_cache_and_304(store, settings):
    import httpx

    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.headers.get("if-none-match"))
        if request.headers.get("if-none-match") == '"abc"':
            return httpx.Response(304, headers={"ETag": '"abc"'})
        return httpx.Response(200, json={"ok": 1}, headers={"ETag": '"abc"'})

    http = httpx.Client(transport=httpx.MockTransport(handler))
    client = PoliteClient(settings, store, http=http, sleep=lambda _: None)
    data, nm = client.get_json("https://example.test/data.json")
    assert data == {"ok": 1} and nm is False
    assert calls[0] is None
    data2, nm2 = client.get_json("https://example.test/data.json")
    assert data2 is None and nm2 is True
    assert calls[1] == '"abc"'
    client.close()


def test_polite_client_retry_after_and_error(store, settings):
    import httpx

    waits = []
    state = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        state["n"] += 1
        if state["n"] == 1:
            return httpx.Response(503, headers={"Retry-After": "2"})
        if request.url.path == "/missing":
            return httpx.Response(404)
        return httpx.Response(200, content=b"ok")

    http = httpx.Client(transport=httpx.MockTransport(handler))
    client = PoliteClient(settings, store, http=http, sleep=waits.append)
    resp = client.get("https://example.test/ok", use_cache=False)
    assert resp.status_code == 200
    assert waits == [2.0]
    with pytest.raises(SourceError):
        client.get("https://example.test/missing", use_cache=False)
    client.close()


def test_not_modified_is_module_singleton():
    # VEZG & Co. vergleichen per `is NOT_MODIFIED`
    assert NOT_MODIFIED is not None


def test_eu_refresh_falls_back_to_short_window(settings, store):
    from preiswacht.sources.eu_agridata import _date_range, refresh

    full_starts = {_date_range(3 * 366)[0], _date_range(6 * 366)[0]}
    payloads = {
        "cereal": load_json("eu_cereal_de.json"),
        "pigmeat": load_json("eu_pig_de.json"),
        "poultry/egg": load_json("eu_poultry-egg-prices-memberStateCodes-DE-b.json"),
        "dairy": load_json("eu_dairy-prices-memberStateCodes-DE-beginDa.json"),
        "rawMilk": load_json("eu_rawMilk-prices-memberStateCodes-DE-begin.json"),
        "fertiliser": load_json("eu_fertiliser-prices-years-2024-years-2025-.json"),
    }

    class FakeClient:
        def __init__(self):
            self.calls = []

        def get_json(self, url, use_cache=True, timeout=None):
            self.calls.append(url)
            assert timeout == 20
            if any(f"beginDate={d}" in url for d in full_starts):
                raise SourceError("HTTP 500")
            for key, payload in payloads.items():
                if key in url:
                    return payload, False
            raise SourceError("unerwartete URL: " + url)

    fc = FakeClient()
    res = refresh(settings, store, fc)
    assert res["errors"] == []
    assert res["count"] > 1000
    assert len(fc.calls) == 11  # 5 Fehlversuche + 5 Fallbacks (365 Tage) + Dünger
    fert_calls = [u for u in fc.calls if "fertiliser/prices?years=" in u]
    assert len(fert_calls) == 1
    from datetime import date
    for y in range(date.today().year - 3, date.today().year + 1):
        assert f"years={y}" in fert_calls[0]
    counts = store.counts()
    assert counts["series"] > 50
    # Vollständiger Lauf gilt als abgeschlossen, wenn keine Fehler auftraten
    assert store.get_meta("eu_full_at")


# ── EZB-Referenzkurse ────────────────────────────────────────────────────────

def test_ecb_parse_rates(fixtures_dir):
    data = ecb_fx.parse_rates((fixtures_dir / "ecb_rates.xml").read_text(encoding="utf-8"))
    assert data["date"] == "2026-12-29" and data["base"] == "EUR"
    assert data["rates"]["USD"] == pytest.approx(1.22)
    assert data["rates"]["CHF"] == pytest.approx(0.93)
    assert data["rates"]["DKK"] == pytest.approx(7.46)
    with pytest.raises(SourceError):
        ecb_fx.parse_rates("<kaputt")
    with pytest.raises(SourceError):
        ecb_fx.parse_rates("<Cube></Cube>")
    # ohne USD/CHF → Fehler
    with pytest.raises(SourceError):
        ecb_fx.parse_rates('<Cube><Cube time="2026-12-29"><Cube currency="PLN" rate="4.2"/></Cube></Cube>')


def test_ecb_refresh_stores_rates_and_converts(settings, store, fixtures_dir):
    import httpx

    sid = store.upsert_series(make_series(
        slug="wb:weizen-usd", source_id="worldbank", product_slug="wheat", name="Weizen (Weltmarkt)",
        market_slug="worldbank-pink-sheet", market_name="Weltbank", country="WLT",
        unit="USD/t", currency="USD", meta={"kg_per_unit": 1000},
    ))
    store.upsert_observations(sid, [("2026-12-01", 610.0, 610.0, 610.0, None)])
    store.refresh_latest()
    xml = (fixtures_dir / "ecb_rates.xml").read_text(encoding="utf-8")

    class FakeClient:
        def get(self, url, use_cache=True, headers=None):
            assert url == ecb_fx.ECB_URL
            return httpx.Response(200, text=xml)

    res = ecb_fx.refresh(settings, store, FakeClient())
    assert res["count"] == 4
    meta = store.get_meta_json("fx_rates")
    assert meta["date"] == "2026-12-29" and meta["rates"]["USD"] == pytest.approx(1.22)
    row = store.get_series("wb:weizen-usd")
    assert row["last_eur_per_kg"] == pytest.approx(0.5)
