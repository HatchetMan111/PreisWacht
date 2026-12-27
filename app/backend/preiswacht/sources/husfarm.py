"""Husfarm-Adapter (API v1, CC BY 4.0): Katalog, Preise, Historien, Prognosen."""

from __future__ import annotations

import logging
import time
from typing import Any

from ..config import COUNTRY_NAMES, HUSFARM_COUNTRIES, HUSFARM_EXTRA_MARKETS, Settings
from ..store import Store
from ..util import eur_per_kg_from, normalize_unit
from .common import PoliteClient, SourceError, country_code, make_series, resolve_product

logger = logging.getLogger("preiswacht.husfarm")

BASE = "https://husfarm.com/v1"

MARKET_NAMES_DE = {
    "berlin-market": "Großmarkt Berlin",
    "munich-wholesale-market": "Großmarkt München",
    "european-energy-exchange": "EEX Leipzig (Terminmarkt)",
    "vezg-producer-reference": "VEZG (Erzeugerpreise)",
    "eu-price-reporting-germany": "EU-Preismeldungen Deutschland",
    "eu-price-reporting-austria": "EU-Preismeldungen Österreich",
    "vienna-wholesale-market": "Großmarkt Wien",
    "vlv-austrian-pig-exchange": "VLV Schweinebörse Linz",
    "statistik-austria-producer-survey": "Statistik Austria (Erzeugerpreise)",
    "statistik-austria-roundwood-burgenland": "Statistik Austria (Rundholz Burgenland)",
    "statistik-austria-roundwood-carinthia": "Statistik Austria (Rundholz Kärnten)",
    "statistik-austria-roundwood-lower-austria": "Statistik Austria (Rundholz Niederösterreich)",
    "statistik-austria-roundwood-upper-austria": "Statistik Austria (Rundholz Oberösterreich)",
    "statistik-austria-roundwood-salzburg": "Statistik Austria (Rundholz Salzburg)",
    "statistik-austria-roundwood-styria": "Statistik Austria (Rundholz Steiermark)",
    "statistik-austria-roundwood-tyrol": "Statistik Austria (Rundholz Tirol)",
    "statistik-austria-roundwood-vorarlberg": "Statistik Austria (Rundholz Vorarlberg)",
    "ama-austria-apple-prices": "AMA Apfelpreise Österreich",
    "ama-austria-wholesale-prices": "AMA Großhandelspreise Obst/Gemüse",
    "ama-austria-grain-prices-lower-austria": "AMA Getreide & Ölsaaten Niederösterreich",
    "ama-austria-grain-prices-upper-austria": "AMA Getreide & Ölsaaten Oberösterreich",
    "ama-austria-grain-prices-styria": "AMA Getreide & Ölsaaten Steiermark",
    "ama-austria-grain-prices-burgenland": "AMA Getreide & Ölsaaten Burgenland",
    "ama-austria-organic-grain-prices": "AMA Bio-Getreide & Ölsaaten",
    "ama-austria-milk-prices": "AMA Milch & Milchviehfutter",
    "ama-austria-fertiliser-prices": "AMA Düngemittelpreise",
    "proviande-swiss-slaughter-livestock-prices": "Proviande Schlachtvieh Schweiz",
    "euronext-paris-matif": "Euronext Paris (MATIF)",
    "cme-group": "CME Group (CBOT)",
    "ice-futures-europe": "ICE Futures Europe",
    "denmark-producer-prices-dst": "Dänemark Erzeugerpreise (DST)",
    "world-bank-benchmarks-netherlands": "Weltbank-Benchmarks (NL)",
    "eu-price-reporting-france": "EU-Preismeldungen Frankreich",
    "eu-price-reporting-netherlands": "EU-Preismeldungen Niederlande",
    "eu-price-reporting-poland": "EU-Preismeldungen Polen",
}


def select_markets(markets: list[dict]) -> list[dict]:
    selected = []
    for m in markets:
        slug = m.get("slug")
        if not slug:
            continue
        if m.get("country") in HUSFARM_COUNTRIES or slug in HUSFARM_EXTRA_MARKETS:
            selected.append(m)
    selected.sort(key=lambda m: (0 if m.get("country") == "germany" else 1, m.get("country") or "", m.get("slug") or ""))
    return selected


def _mid(min_v: float | None, max_v: float | None) -> float | None:
    if min_v is None:
        return max_v
    if max_v is None:
        return min_v
    return (min_v + max_v) / 2.0


def product_slug_for_quote(q: dict) -> str:
    product = (q.get("product") or "sonstiges").strip().lower()
    quote = str(q.get("quote") or "").lower()
    name = str(q.get("name") or "").lower()
    if product == "pork" and (q.get("type") == "pig" or "piglet" in quote or "piglet" in name or "ferkel" in name):
        return "piglet"
    return product


def parse_quotes_payload(payload: dict) -> list[dict]:
    """Wandelt eine Husfarm-Marktantwort in Serien + Beobachtungen um."""
    market = payload.get("market") or {}
    market_slug = market.get("slug") or ""
    market_name = MARKET_NAMES_DE.get(market_slug) or market.get("name") or market_slug
    country = country_code(market.get("country") or "")
    items: list[dict] = []
    for q in payload.get("quotes") or []:
        quote_slug = q.get("quote")
        if not quote_slug:
            continue
        product_slug = product_slug_for_quote(q)
        product_name, category = resolve_product(product_slug, q.get("group"), fallback_name=q.get("name"))
        unit_raw = q.get("unit") or ""
        currency = (q.get("currency") or "EUR").upper()
        unit = normalize_unit(unit_raw, currency)
        min_v = q.get("min")
        max_v = q.get("max")
        min_v = float(min_v) if isinstance(min_v, (int, float)) else None
        max_v = float(max_v) if isinstance(max_v, (int, float)) else None
        value = _mid(min_v, max_v)
        kg_per_unit = q.get("kg_per_unit")
        eur_kg = q.get("eur_per_kg")
        if eur_kg is None:
            eur_kg = eur_per_kg_from(value, currency, unit, kg_per_unit)
        date = q.get("date")
        if not date:
            continue
        series = make_series(
            slug=f"husfarm:{market_slug}:{quote_slug}",
            source_id="husfarm",
            product_slug=product_slug,
            product_name=product_name,
            product_category=category,
            name=q.get("name") or quote_slug,
            market_slug=market_slug,
            market_name=market_name,
            country=country,
            unit=unit,
            currency=currency,
            native_unit=unit_raw,
            quote_key=q.get("key") or f"{market_slug}/{quote_slug}",
            source_url=q.get("url") or market.get("url") or "https://husfarm.com/",
            group=q.get("group"),
            meta={
                "quote": quote_slug,
                "type": q.get("type"),
                "group": q.get("group"),
                "contract": q.get("contract"),
                "specification": q.get("specification"),
                "price_basis": q.get("price_basis"),
                "notes": q.get("notes"),
                "source": q.get("source"),
                "kg_per_unit": kg_per_unit,
                "previous": q.get("previous"),
            },
        )
        items.append({
            "series": series,
            "points": [(date, min_v, max_v, value, eur_kg)],
        })
    return items


def parse_history_payload(payload: dict) -> dict[str, list[tuple]]:
    """Liefert quote_slug → [(date, min, max), ...]."""
    out: dict[str, list[tuple]] = {}
    for quote_slug, s in (payload.get("series") or {}).items():
        pts = []
        for p in s.get("points") or []:
            if not p or len(p) < 2:
                continue
            date = p[0]
            min_v = float(p[1]) if len(p) > 1 and isinstance(p[1], (int, float)) else None
            max_v = float(p[2]) if len(p) > 2 and isinstance(p[2], (int, float)) else min_v
            if date:
                pts.append((date, min_v, max_v))
        out[quote_slug] = pts
    return out


def parse_forecasts_payload(payload: dict, market_slug: str, market_name: str, country: str | None) -> list[dict]:
    items: list[dict] = []
    for x in payload.get("forecasts") or []:
        freq = x.get("frequency") or "weekly"
        points = []
        for p in x.get("forecast") or []:
            period = p.get("month") or p.get("week") or p.get("date")
            if not period:
                continue
            points.append({
                "period": period,
                "mid": p.get("mid"),
                "low": p.get("low80"),
                "high": p.get("high80"),
            })
        product_slug = (x.get("product") or "sonstiges").strip().lower()
        product_name, _ = resolve_product(product_slug, None)
        if freq == "weekly":
            error_1 = x.get("error_4w_pct")
            error_3 = x.get("error_12w_pct")
        else:
            error_1 = x.get("error_1m_pct")
            error_3 = x.get("error_3m_pct")
        items.append({
            "series_key": x.get("key"),
            "product_slug": product_slug,
            "product_name": product_name,
            "name": x.get("name") or x.get("key"),
            "market_slug": x.get("market") or market_slug,
            "market_name": market_name,
            "country": country,
            "frequency": freq,
            "currency": (x.get("currency") or "EUR").upper(),
            "unit": normalize_unit(x.get("unit"), x.get("currency") or "EUR"),
            "base_period": x.get("month") or x.get("week") or x.get("date"),
            "last_price": x.get("price"),
            "change_end_pct": x.get("change_end_pct"),
            "error_1m_pct": error_1,
            "error_3m_pct": error_3,
            "tests": x.get("tests"),
            "points": points,
            "history": x.get("history") or [],
        })
    return items


def _series_rows_for_market(store: Store, market_slug: str) -> dict[str, dict]:
    rows = store.list_series_latest()
    return {r["slug"]: r for r in rows if r.get("source_id") == "husfarm" and r.get("market_slug") == market_slug}


def refresh(settings: Settings, store: Store, client: PoliteClient, *, full: bool = False) -> dict:
    """Aktualisiert Husfarm-Daten (Katalog, Quotes, Historien, Prognosen)."""
    store.touch_source("husfarm")
    errors: list[str] = []
    count = 0

    # 1) Marktkatalog
    markets_payload = store.get_meta_json("husfarm_markets_catalog")
    try:
        data, not_modified = client.get_json(f"{BASE}/markets.json")
        if not not_modified and isinstance(data, dict):
            selected = select_markets(data.get("markets") or [])
            markets_payload = {"as_of": data.get("as_of"), "markets": selected}
            store.set_meta("husfarm_markets_catalog", markets_payload)
    except SourceError as exc:
        errors.append(f"Katalog: {exc}")
        logger.warning("Husfarm-Katalog nicht abrufbar: %s", exc)
    markets = (markets_payload or {}).get("markets") or []
    if not markets:
        raise SourceError("Husfarm: kein Marktkatalog verfügbar")

    # 2) Aktuelle Quotes je Markt
    quotes_ok = 0
    for m in markets:
        slug = m["slug"]
        market_name = MARKET_NAMES_DE.get(slug) or m.get("name") or slug
        try:
            data, not_modified = client.get_json(f"{BASE}/markets/{slug}.json")
            if not_modified or not isinstance(data, dict):
                quotes_ok += 1
                continue
            items = parse_quotes_payload(data)
            for item in items:
                sid = store.upsert_series(item["series"])
                count += store.upsert_observations(sid, item["points"])
            quotes_ok += 1
        except SourceError as exc:
            errors.append(f"{slug}: {exc}")
            logger.warning("Husfarm-Markt %s fehlgeschlagen: %s", slug, exc)

    # 3) Historien (beim ersten Lauf oder täglich)
    hist_at = int(store.get_meta("husfarm_histories_at", "0") or 0)
    do_hist = full or (time.time() - hist_at > 24 * 3600)
    if do_hist:
        hist_ok = 0
        for m in markets:
            slug = m["slug"]
            try:
                data, not_modified = client.get_json(f"{BASE}/markets/{slug}/history.json")
                if not_modified or not isinstance(data, dict):
                    hist_ok += 1
                    continue
                rows = _series_rows_for_market(store, slug)
                by_quote = {}
                for r in rows.values():
                    meta = r.get("meta") or {}
                    qs = meta.get("quote") or r["slug"].split(":", 2)[-1]
                    by_quote[qs] = r
                history = parse_history_payload(data)
                for quote_slug, pts in history.items():
                    row = by_quote.get(quote_slug)
                    if not row:
                        continue
                    unit = row.get("unit") or ""
                    currency = row.get("currency") or "EUR"
                    meta = row.get("meta") or {}
                    kg = meta.get("kg_per_unit")
                    obs = []
                    for (date, min_v, max_v) in pts:
                        val = _mid(min_v, max_v)
                        obs.append((date, min_v, max_v, val, eur_per_kg_from(val, currency, unit, kg)))
                    count += store.upsert_observations(int(row["id"]), obs)
                hist_ok += 1
            except SourceError as exc:
                errors.append(f"Historie {slug}: {exc}")
                logger.warning("Husfarm-Historie %s fehlgeschlagen: %s", slug, exc)
        if hist_ok > 0:
            store.set_meta("husfarm_histories_at", str(int(time.time())))

    # 4) Prognosen
    forecast_index = store.get_meta_json("husfarm_forecast_index")
    try:
        data, not_modified = client.get_json(f"{BASE}/forecasts.json")
        if not not_modified and isinstance(data, dict):
            forecast_index = {
                "as_of": data.get("as_of"),
                "week": data.get("week"),
                "method": data.get("method"),
                "accuracy": data.get("accuracy"),
                "count": data.get("count"),
                "count_monthly": data.get("count_monthly"),
                "backtest": data.get("backtest"),
                "backtest_monthly": data.get("backtest_monthly"),
                "record": data.get("record"),
                "tested": data.get("tested"),
                "markets": [m.get("market") for m in data.get("markets") or []],
                "products": [
                    {
                        "product": p.get("product"),
                        "name": p.get("name"),
                        "series": p.get("series"),
                        "markets": p.get("markets"),
                        "countries": p.get("countries"),
                        "median_change_end_pct": p.get("median_change_end_pct"),
                        "median_error_12w_pct": p.get("median_error_12w_pct"),
                    }
                    for p in data.get("products") or []
                ],
            }
            store.set_meta("husfarm_forecast_index", forecast_index)
    except SourceError as exc:
        errors.append(f"Prognose-Index: {exc}")
        logger.warning("Husfarm-Prognose-Index nicht abrufbar: %s", exc)
    forecast_markets = set((forecast_index or {}).get("markets") or [])
    all_forecasts: list[dict] = []
    fc_errors = 0
    for m in markets:
        slug = m["slug"]
        if slug not in forecast_markets:
            continue
        market_name = MARKET_NAMES_DE.get(slug) or m.get("name") or slug
        country = country_code(m.get("country") or "")
        try:
            data, not_modified = client.get_json(f"{BASE}/forecasts/{slug}.json")
            if not_modified or not isinstance(data, dict):
                continue
            all_forecasts.extend(parse_forecasts_payload(data, slug, market_name, country))
        except SourceError as exc:
            fc_errors += 1
            errors.append(f"Prognose {slug}: {exc}")
            logger.warning("Husfarm-Prognose %s fehlgeschlagen: %s", slug, exc)
    if all_forecasts:
        store.replace_forecasts("husfarm", all_forecasts)
    elif fc_errors:
        errors.append("Prognosen: keine neuen Daten")

    store.refresh_latest()
    if quotes_ok == 0 and markets:
        raise SourceError("Husfarm: kein Markt konnte geladen werden")
    return {"count": count, "errors": errors, "markets": len(markets), "forecasts": len(all_forecasts)}
