"""World-Bank-Pink-Sheet-Adapter: monatliche Weltmarkt-Referenzpreise (USD)."""

from __future__ import annotations

import io
import logging
import re

from openpyxl import load_workbook

from ..config import Settings
from ..store import Store
from ..util import normalize_unit, parse_number, slugify
from .common import PoliteClient, SourceError, make_series

logger = logging.getLogger("preiswacht.worldbank")

PINK_SHEET_URL = (
    "https://thedocs.worldbank.org/en/doc/"
    "74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/related/CMO-Historical-Data-Monthly.xlsx"
)

WB_COLUMNS: dict[str, dict] = {
    "Wheat, US SRW": {"product": "wheat", "name": "Weizen (US SRW, Weltmarkt)", "category": "getreide"},
    "Wheat, US HRW": {"product": "wheat", "name": "Weizen (US HRW, Weltmarkt)", "category": "getreide"},
    "Maize": {"product": "corn", "name": "Mais (Weltmarkt)", "category": "getreide"},
    "Barley": {"product": "barley", "name": "Gerste (Weltmarkt)", "category": "getreide"},
    "Rice, Thai 5%": {"product": "rice", "name": "Reis (Thai 5 %, Weltmarkt)", "category": "getreide"},
    "Soybeans": {"product": "soy", "name": "Sojabohnen (Weltmarkt)", "category": "getreide"},
    "Soybean meal": {"product": "soybean-meal", "name": "Sojaschrot (Weltmarkt)", "category": "futtermittel"},
    "Rapeseed oil": {"product": "rapeseed-oil", "name": "Rapsöl (Weltmarkt)", "category": "lebensmittel"},
    "Sunflower oil": {"product": "sunflower-oil", "name": "Sonnenblumenöl (Weltmarkt)", "category": "lebensmittel"},
    "Palm oil": {"product": "palm-oil", "name": "Palmöl (Weltmarkt)", "category": "lebensmittel"},
    "DAP": {"product": "diammonium-phosphate", "name": "DAP (Weltmarkt)", "category": "duenger"},
    "Urea": {"product": "urea", "name": "Harnstoff (Weltmarkt)", "category": "duenger"},
    "Potassium chloride": {"product": "potash", "name": "Kali (Weltmarkt)", "category": "duenger"},
    "Phosphate rock": {"product": "phosphate-rock", "name": "Phosphatgestein (Weltmarkt)", "category": "duenger"},
    "Crude oil, average": {"product": "crude-oil", "name": "Rohöl (Weltmarkt)", "category": "duenger"},
    "Natural gas, Europe": {"product": "natural-gas", "name": "Erdgas (Europa, Weltmarkt)", "category": "duenger"},
    "Sugar, world": {"product": "sugar", "name": "Zucker (Weltmarkt)", "category": "lebensmittel"},
}


def _norm_header(h: str) -> str:
    return re.sub(r"\s*\*+\s*$", "", str(h or "")).strip()


def _wb_unit(unit_raw: str) -> str:
    raw = str(unit_raw or "").strip()
    raw = raw.strip("()")
    raw = raw.replace("$", "USD")
    raw = raw.replace("**", "").strip()
    return normalize_unit(raw, "USD")


def parse_workbook(content: bytes) -> list[dict]:
    """Parst das Pink-Sheet-XLSX und liefert Serien + Beobachtungen."""
    try:
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:
        raise SourceError(f"Pink-Sheet-XLSX nicht lesbar: {exc}") from exc
    if "Monthly Prices" not in wb.sheetnames:
        raise SourceError("Pink-Sheet-XLSX: Blatt 'Monthly Prices' fehlt")
    ws = wb["Monthly Prices"]
    rows = ws.iter_rows(values_only=True)
    header = None
    units = None
    data_rows = []
    for row in rows:
        if header is None:
            if row and row[0] in (None, "") and sum(1 for c in row[1:] if c not in (None, "")) >= 10:
                header = list(row)
                try:
                    units = list(next(rows))
                except StopIteration:
                    units = []
            continue
        data_rows.append(row)

    if not header or not units:
        raise SourceError("Pink-Sheet-XLSX: Kopfzeile nicht gefunden")

    colmap: dict[int, dict] = {}
    for idx, h in enumerate(header):
        if idx == 0 or h is None:
            continue
        norm = _norm_header(h)
        if norm not in WB_COLUMNS:
            continue
        spec = WB_COLUMNS[norm]
        unit = _wb_unit(units[idx] if idx < len(units) else "")
        colmap[idx] = {
            "column": norm,
            "product_slug": spec["product"],
            "product_name": spec["name"],
            "category": spec["category"],
            "unit": unit,
        }
    if not colmap:
        raise SourceError("Pink-Sheet-XLSX: keine passenden Produktspalten gefunden")

    items: dict[int, dict] = {}
    for idx, spec in colmap.items():
        slug = f"wb:{slugify(spec['column'])}"
        series = make_series(
            slug=slug,
            source_id="worldbank",
            product_slug=spec["product_slug"],
            product_name=spec["product_name"],
            product_category=spec["category"],
            name=spec["product_name"],
            market_slug="worldbank-pink-sheet",
            market_name="Weltmarkt (Weltbank Pink Sheet)",
            country="WLT",
            unit=spec["unit"],
            currency="USD",
            native_unit=str(spec["unit"]),
            quote_key=spec["column"],
            source_url=PINK_SHEET_URL,
            meta={"column": spec["column"]},
        )
        items[idx] = {"series": series, "points": []}

    for row in data_rows:
        if not row or not row[0]:
            continue
        m = re.match(r"^(\d{4})M(\d{2})$", str(row[0]).strip())
        if not m:
            continue
        date = f"{m.group(1)}-{m.group(2)}-01"
        for idx, item in items.items():
            if idx >= len(row):
                continue
            val = parse_number(row[idx])
            if val is None:
                continue
            item["points"].append((date, None, None, val, None))

    return list(items.values())


def refresh(settings: Settings, store: Store, client: PoliteClient, *, full: bool = False) -> dict:
    store.touch_source("worldbank")
    content, not_modified = client.get_bytes(PINK_SHEET_URL, use_cache=True)
    if not_modified or content is None:
        return {"count": 0, "errors": []}
    items = parse_workbook(content)
    count = 0
    for item in items:
        sid = store.upsert_series(item["series"])
        count += store.upsert_observations(sid, item["points"])
    store.refresh_latest()
    if not items:
        raise SourceError("World Bank: keine Daten geparst")
    return {"count": count, "errors": []}
