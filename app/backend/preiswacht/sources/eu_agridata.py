"""EU-Agridata-Adapter (DG AGRI / api.tech.ec.europa.eu): amtliche Preise für Deutschland."""

from __future__ import annotations

import logging
import time
from datetime import date, timedelta

from ..config import Settings
from ..store import Store
from ..util import eur_per_kg_from, normalize_unit, parse_eu_date, parse_number, parse_period_date, slugify
from .common import PoliteClient, SourceError, make_series

logger = logging.getLogger("preiswacht.eu_agridata")

API_BASE = "https://api.tech.ec.europa.eu/agrifood/api"

CEREAL_NAMES = {
    "Feed wheat": ("Futterweizen", "wheat", "getreide"),
    "Milling wheat": ("Brotweizen", "wheat", "getreide"),
    "Feed barley": ("Futtergerste", "barley", "getreide"),
    "Malting barley": ("Braugerste", "barley", "getreide"),
    "Feed maize": ("Futtermais", "corn", "getreide"),
    "Feed oats": ("Futterhafer", "oats", "getreide"),
    "Feed rye": ("Futterroggen", "rye", "getreide"),
    "Milling rye": ("Brotroggen", "rye", "getreide"),
    "Triticale": ("Triticale", "triticale", "getreide"),
    "Wheat bran": ("Weizenkleie", "wheat-bran", "futtermittel"),
    "Breadmaking common wheat": ("Brotweizen", "wheat", "getreide"),
    "Durum wheat": ("Durumweizen", "durum-wheat", "getreide"),
    "Rye of breadmaking quality": ("Brotroggen", "rye", "getreide"),
}

DAIRY_NAMES = {
    "BUTTER": ("Butter (amtlich)", "butter", "milch"),
    "CREAM": ("Sahne (amtlich)", "cream", "milch"),
    "DRINKING MILK": ("Trinkmilch (amtlich)", "milk", "milch"),
    "EDAM": ("Edamer Käse (amtlich)", "cheese", "milch"),
    "EMMENTAL": ("Emmentaler Käse (amtlich)", "cheese", "milch"),
    "GOUDA": ("Gouda Käse (amtlich)", "cheese", "milch"),
    "SMP": ("Magermilchpulver SMP (amtlich)", "milk-powder", "milch"),
    "WHEYPOWDER": ("Molkenpulver (amtlich)", "whey", "milch"),
    "WMP": ("Vollmilchpulver WMP (amtlich)", "milk-powder", "milch"),
}

EGG_NAMES = {
    "Barn": "Eier (Bodenhaltung, amtlich)",
    "Free range": "Eier (Freiland, amtlich)",
    "Organic": "Eier (Bio, amtlich)",
}

FERT_NAMES = {
    "N (Nitrogen)": ("Stickstoff N (EU-Ø, amtlich)", "nitrogen"),
    "P (Phosphorus)": ("Phosphor P (EU-Ø, amtlich)", "phosphorus"),
    "K (Potash)": ("Kali K (EU-Ø, amtlich)", "potash"),
}


def _mid_label(value: float) -> float:
    return value


def _obs_date(d: str | None) -> str | None:
    return parse_eu_date(d)


def parse_cereal(records: list[dict]) -> list[dict]:
    out = []
    for r in records:
        product_name = r.get("productName") or ""
        market = r.get("marketName") or ""
        gname = CEREAL_NAMES.get(product_name)
        if gname:
            name_de, product_slug, category = gname
        else:
            name_de, product_slug, category = product_name, slugify(product_name), "getreide"
        obs_date = _obs_date(r.get("beginDate"))
        price = parse_number(r.get("price"))
        if not obs_date or price is None:
            continue
        unit = normalize_unit(r.get("unit"), "EUR")
        stage = r.get("stageName") or ""
        series = make_series(
            slug=f"eu:cereal:DE:{slugify(product_name)}:{slugify(market)}",
            source_id="eu_agridata",
            product_slug=product_slug,
            product_name=name_de,
            product_category=category,
            name=f"{name_de}, {market}",
            market_slug="eu-agridata-de",
            market_name="EU-Agridata (Deutschland, amtlich)",
            country="DE",
            unit=unit,
            currency="EUR",
            native_unit=r.get("unit"),
            quote_key=f"cereal|{product_name}|{market}|{stage}",
            source_url="https://agridata.ec.europa.eu/extensions/dataportal/agricultural_markets.html",
            group="grains-and-cereals" if category == "getreide" else "animal-feed",
            meta={"productName": product_name, "market": market, "stage": stage, "week": r.get("weekNumber")},
        )
        out.append({
            "series": series,
            "point": (obs_date, price, price, price, eur_per_kg_from(price, "EUR", unit)),
        })
    return out


def parse_pigmeat(records: list[dict]) -> list[dict]:
    out = []
    for r in records:
        pig_class = r.get("pigClass") or ""
        obs_date = _obs_date(r.get("beginDate"))
        price = parse_number(r.get("price"))
        if not obs_date or price is None:
            continue
        if pig_class == "Piglet":
            product_slug, name_de, category = "piglet", "Ferkel (amtlich)", "vieh"
            unit = "EUR/Stück"
            kg = 25.0
            name = "Ferkel, 25 kg (amtlich)"
        else:
            product_slug, name_de, category = "pork", "Schweinefleisch", "vieh"
            unit = normalize_unit(r.get("unit"), "EUR")
            kg = 1.0
            name = f"Schlachtschwein Klasse {pig_class} (amtlich)"
        series = make_series(
            slug=f"eu:pigmeat:DE:{slugify(pig_class)}",
            source_id="eu_agridata",
            product_slug=product_slug,
            product_name=name_de,
            product_category=category,
            name=name,
            market_slug="eu-agridata-de",
            market_name="EU-Agridata (Deutschland, amtlich)",
            country="DE",
            unit=unit,
            currency="EUR",
            native_unit=r.get("unit"),
            quote_key=f"pigmeat|{pig_class}",
            source_url="https://agridata.ec.europa.eu/extensions/DashboardPigmeat/PigmeatPricesCarcases.html",
            group="meat-and-poultry",
            meta={"pigClass": pig_class, "week": r.get("weekNumber"), "kg_per_unit": kg},
        )
        out.append({
            "series": series,
            "point": (obs_date, price, price, price, eur_per_kg_from(price, "EUR", unit, kg)),
        })
    return out


def parse_raw_milk(records: list[dict]) -> list[dict]:
    out = []
    for r in records:
        product = r.get("product") or ""
        obs_date = _obs_date(r.get("beginDate"))
        price = parse_number(r.get("price"))
        if not obs_date or price is None:
            continue
        is_organic = "organic" in product.lower()
        unit = normalize_unit(r.get("unit"), "EUR")
        series = make_series(
            slug=f"eu:rawmilk:DE:{'bio' if is_organic else 'konventionell'}",
            source_id="eu_agridata",
            product_slug="milk",
            product_name="Milch",
            product_category="milch",
            name="Bio-Rohmilch (amtlich)" if is_organic else "Rohmilch (amtlich)",
            market_slug="eu-agridata-de",
            market_name="EU-Agridata (Deutschland, amtlich)",
            country="DE",
            unit=unit,
            currency="EUR",
            native_unit=r.get("unit"),
            quote_key=f"rawmilk|{product}",
            source_url="https://agridata.ec.europa.eu/extensions/DashboardRawMilk/RawMilkPrices.html",
            group="dairy-and-eggs",
            meta={"product": product, "month": r.get("month"), "year": r.get("year")},
        )
        out.append({
            "series": series,
            "point": (obs_date, price, price, price, eur_per_kg_from(price, "EUR", unit)),
        })
    return out


def parse_eggs(records: list[dict]) -> list[dict]:
    out = []
    for r in records:
        method = r.get("farmingMethod") or ""
        obs_date = _obs_date(r.get("beginDate"))
        price = parse_number(r.get("price"))
        if not obs_date or price is None:
            continue
        unit = normalize_unit(r.get("unit"), "EUR")
        name = EGG_NAMES.get(method, f"Eier ({method}, amtlich)")
        series = make_series(
            slug=f"eu:eggs:DE:{slugify(method)}",
            source_id="eu_agridata",
            product_slug="chicken-egg",
            product_name="Eier",
            product_category="milch",
            name=name,
            market_slug="eu-agridata-de",
            market_name="EU-Agridata (Deutschland, amtlich)",
            country="DE",
            unit=unit,
            currency="EUR",
            native_unit=r.get("unit"),
            quote_key=f"eggs|{method}",
            source_url="https://agridata.ec.europa.eu/extensions/DashboardEggs/EggsPrice.html",
            group="dairy-and-eggs",
            meta={"farmingMethod": method, "week": r.get("weekNumber")},
        )
        out.append({
            "series": series,
            "point": (obs_date, price, price, price, eur_per_kg_from(price, "EUR", unit)),
        })
    return out


def parse_dairy(records: list[dict]) -> list[dict]:
    out = []
    for r in records:
        product = r.get("product") or ""
        obs_date = _obs_date(r.get("beginDate"))
        price = parse_number(r.get("price"))
        if not obs_date or price is None:
            continue
        name_de, product_slug, category = DAIRY_NAMES.get(
            product, (product.title(), slugify(product), "milch")
        )
        unit = normalize_unit(r.get("unit"), "EUR")
        series = make_series(
            slug=f"eu:dairy:DE:{slugify(product)}",
            source_id="eu_agridata",
            product_slug=product_slug,
            product_name=name_de,
            product_category=category,
            name=name_de,
            market_slug="eu-agridata-de",
            market_name="EU-Agridata (Deutschland, amtlich)",
            country="DE",
            unit=unit,
            currency="EUR",
            native_unit=r.get("unit"),
            quote_key=f"dairy|{product}",
            source_url="https://agridata.ec.europa.eu/extensions/DashboardDairy/DairyPrices.html",
            group="dairy-and-eggs",
            meta={"product": product, "week": r.get("weekNumber"), "year": r.get("year")},
        )
        out.append({
            "series": series,
            "point": (obs_date, price, price, price, eur_per_kg_from(price, "EUR", unit)),
        })
    return out


def parse_fertiliser(records: list[dict]) -> list[dict]:
    out = []
    for r in records:
        product = r.get("product") or ""
        price = parse_number(r.get("price"))
        obs_date = parse_period_date(r.get("year"), month=r.get("month"))
        if not obs_date or price is None:
            continue
        gname = FERT_NAMES.get(product)
        if gname:
            name_de, product_slug = gname
        else:
            name_de, product_slug = product, slugify(product)
        unit = normalize_unit(r.get("unit"), "EUR")
        series = make_series(
            slug=f"eu:fertiliser:EU:{slugify(product)}",
            source_id="eu_agridata",
            product_slug=product_slug,
            product_name=name_de,
            product_category="duenger",
            name=name_de,
            market_slug="eu-agridata-eu",
            market_name="EU-Agridata (EU-Durchschnitt)",
            country="EU",
            unit=unit,
            currency="EUR",
            native_unit=r.get("unit"),
            quote_key=f"fertiliser|{product}",
            source_url="https://agridata.ec.europa.eu/extensions/DashboardFertiliser/FertiliserPrices.html",
            group="fertilisers",
            meta={"product": product, "quarter": r.get("quarter"), "month": r.get("month")},
        )
        out.append({
            "series": series,
            "point": (obs_date, price, price, price, eur_per_kg_from(price, "EUR", unit)),
        })
    return out


def _date_range(days: int) -> tuple[str, str]:
    today = date.today()
    start = today - timedelta(days=days)
    return start.strftime("%d/%m/%Y"), today.strftime("%d/%m/%Y")


def refresh(settings: Settings, store: Store, client: PoliteClient, *, full: bool = False) -> dict:
    store.touch_source("eu_agridata")
    errors: list[str] = []
    count = 0
    full_at = int(store.get_meta("eu_full_at", "0") or 0)
    do_full = full or (time.time() - full_at > 30 * 86400)
    if do_full:
        weekly_days, monthly_days = 3 * 366, 6 * 366
    else:
        weekly_days, monthly_days = 120, 400
    w_start, w_end = _date_range(weekly_days)
    m_start, m_end = _date_range(monthly_days)
    fb_start, fb_end = _date_range(365)
    c = "memberStateCodes=DE"
    fert_years = "&".join(f"years={y}" for y in range(date.today().year - 3, date.today().year + 1))

    # (Name, URL, Fallback-URL bei Fehlern mit großem Zeitraum, Parser)
    jobs = [
        ("cereal", f"{API_BASE}/cereal/prices?{c}&beginDate={w_start}&endDate={w_end}",
         f"{API_BASE}/cereal/prices?{c}&beginDate={fb_start}&endDate={fb_end}", parse_cereal),
        ("pigmeat", f"{API_BASE}/pigmeat/prices?{c}&beginDate={w_start}&endDate={w_end}",
         f"{API_BASE}/pigmeat/prices?{c}&beginDate={fb_start}&endDate={fb_end}", parse_pigmeat),
        ("eggs", f"{API_BASE}/poultry/egg/prices?{c}&beginDate={w_start}&endDate={w_end}",
         f"{API_BASE}/poultry/egg/prices?{c}&beginDate={fb_start}&endDate={fb_end}", parse_eggs),
        ("dairy", f"{API_BASE}/dairy/prices?{c}&beginDate={w_start}&endDate={w_end}",
         f"{API_BASE}/dairy/prices?{c}&beginDate={fb_start}&endDate={fb_end}", parse_dairy),
        ("rawMilk", f"{API_BASE}/rawMilk/prices?{c}&beginDate={m_start}&endDate={m_end}",
         f"{API_BASE}/rawMilk/prices?{c}&beginDate={fb_start}&endDate={fb_end}", parse_raw_milk),
        ("fertiliser", f"{API_BASE}/fertiliser/prices?{fert_years}",
         None, parse_fertiliser),
    ]
    ok_jobs = 0
    for name, url, fallback_url, parser in jobs:
        try:
            try:
                data, not_modified = client.get_json(url, use_cache=True, timeout=20)
            except SourceError as first_exc:
                if not fallback_url:
                    raise
                # Die EU-API liefert bei großen Zeiträumen sporadisch HTTP 500 oder hängt;
                # dann mit dem letzten Jahr weiterversuchen, statt das Produkt zu verlieren.
                logger.warning("EU-Agridata %s: großer Zeitraum fehlgeschlagen (%s) – versuche 365 Tage",
                               name, first_exc)
                data, not_modified = client.get_json(fallback_url, use_cache=True, timeout=20)
            if not_modified or data is None:
                ok_jobs += 1
                continue
            if not isinstance(data, list):
                raise SourceError(f"unerwartetes Format ({type(data).__name__})")
            items = parser(data)
            for item in items:
                sid = store.upsert_series(item["series"])
                count += store.upsert_observations(sid, [item["point"]])
            ok_jobs += 1
        except SourceError as exc:
            errors.append(f"{name}: {exc}")
            logger.warning("EU-Agridata %s fehlgeschlagen: %s", name, exc)
    store.refresh_latest()
    if ok_jobs == 0:
        raise SourceError("EU-Agridata: kein Endpunkt erfolgreich")
    if do_full and not errors:
        store.set_meta("eu_full_at", str(int(time.time())))
    return {"count": count, "errors": errors}
