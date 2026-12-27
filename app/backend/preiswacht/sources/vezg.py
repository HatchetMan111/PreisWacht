"""VEZG-Adapter: wöchentliche Leitpreise aus der öffentlichen Top-News-Leiste."""

from __future__ import annotations

import html as html_mod
import logging
import re
from datetime import date, timedelta

from ..config import Settings
from ..store import Store
from ..util import eur_per_kg_from
from .common import NOT_MODIFIED, PoliteClient, SourceError, make_series

logger = logging.getLogger("preiswacht.vezg")

VEZG_URL = "https://www.vezg.de/preisinfo-schweine.html"

KIND_SPECS = {
    "schweine": {
        "series_slug": "vezg:schlachtschwein",
        "product_slug": "pork",
        "product_name": "Schweinefleisch",
        "name": "Schweinepreis (VEZG Vereinigungspreis)",
        "unit": "EUR/Indexpunkt",
        "kg_per_unit": 1.0,
        "keywords": ["schweinepreis"],
    },
    "ferkel": {
        "series_slug": "vezg:ferkel",
        "product_slug": "piglet",
        "product_name": "Ferkel",
        "name": "Ferkelpreis 25 kg (VEZG)",
        "unit": "EUR/Stück",
        "kg_per_unit": 25.0,
        "keywords": ["ferkelpreis"],
    },
    "sauen": {
        "series_slug": "vezg:sauen",
        "product_slug": "sows",
        "product_name": "Altsauen",
        "name": "Sauenbasispreis ab Hof (VEZG)",
        "unit": "EUR/kg SG",
        "kg_per_unit": 1.0,
        "keywords": ["sauenbasispreis", "sauenpreis"],
    },
    "kuehe": {
        "series_slug": "vezg:kuehe-o3",
        "product_slug": "beef",
        "product_name": "Rindfleisch",
        "name": "Kühe O3 (310 kg, VEZG)",
        "unit": "EUR/kg SG",
        "kg_per_unit": 1.0,
        "keywords": ["kühe", "kuehe"],
    },
    "jungbullen": {
        "series_slug": "vezg:jungbullen-r3",
        "product_slug": "beef",
        "product_name": "Rindfleisch",
        "name": "Jungbullen R3 (VEZG)",
        "unit": "EUR/kg SG",
        "kg_per_unit": 1.0,
        "keywords": ["jungbullen"],
    },
}


def strip_html(raw: str) -> str:
    text = re.sub(r"<script.*?</script>", " ", raw, flags=re.S | re.I)
    text = re.sub(r"<style.*?</style>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html_mod.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def parse_period_start(period: str, ref: date | None = None) -> str | None:
    ref = ref or date.today()
    left = re.split(r"\s*[-–]\s*", period.strip().rstrip("."))[0]
    m = re.match(r"(\d{1,2})\.(\d{1,2})\.?(\d{2,4})?", left.strip())
    if not m:
        return None
    day, month = int(m.group(1)), int(m.group(2))
    year_raw = m.group(3)
    if year_raw:
        year = int(year_raw)
        if year < 100:
            year += 2000
    else:
        year = ref.year
        try:
            candidate = date(year, month, day)
        except ValueError:
            return None
        if candidate > ref + timedelta(days=60):
            year -= 1
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


def _split_outside_parens(text: str, sep: str = " - ") -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        if depth == 0 and text.startswith(sep, i):
            parts.append("".join(buf))
            buf = []
            i += len(sep)
            continue
        buf.append(ch)
        i += 1
    parts.append("".join(buf))
    return [p.strip() for p in parts if p.strip()]


def parse_change(raw: str | None) -> float | None:
    if not raw:
        return None
    s = raw.strip().replace(",", ".")
    s = s.replace("±", "").replace("+", "")
    m = re.search(r"-?\d+(?:\.\d+)?", s)
    return float(m.group(0)) if m else None


def parse_top_news(html: str, ref: date | None = None) -> list[dict]:
    """Parst die Top-News-Zeile der VEZG in strukturierte Preis-Einträge."""
    text = strip_html(html)
    idx = text.find("Top-News:")
    if idx < 0:
        raise SourceError("VEZG: Top-News-Zeile nicht gefunden")
    tail = text[idx + len("Top-News:"):]
    # Ende der News-Leiste: erster Doppelpunkt-Freitext wie "Preisinfo ..." begrenzen
    end = re.search(r"\sPreisinfo\s", tail)
    if end:
        tail = tail[: end.start()]
    chunks = _split_outside_parens(tail)
    parsed: list[dict] = []
    for chunk in chunks:
        m = re.match(
            r"^(?P<label>.+?):\s*(?P<value>\d+[.,]?\d*)\s*€\s*/\s*(?P<unit>[^(]+?)\s*"
            r"\((?P<change>[^)]*)\)\s*\((?P<period>[^)]*)\)\s*\.?$",
            chunk,
        )
        if not m:
            continue
        label = m.group("label").strip()
        value = float(m.group("value").replace(",", "."))
        unit_raw = m.group("unit").strip()
        period = m.group("period").strip()
        change = parse_change(m.group("change"))
        obs_date = parse_period_start(period, ref)
        if not obs_date:
            continue
        low = label.lower()
        kind = None
        for k, spec in KIND_SPECS.items():
            if any(kw in low for kw in spec["keywords"]):
                kind = k
                break
        if not kind:
            continue
        spec = KIND_SPECS[kind]
        parsed.append({
            "kind": kind,
            "label": label,
            "value": value,
            "unit_raw": unit_raw,
            "change": change,
            "period": period,
            "date": obs_date,
            "series": make_series(
                slug=spec["series_slug"],
                source_id="vezg",
                product_slug=spec["product_slug"],
                product_name=spec["product_name"],
                name=spec["name"],
                market_slug="vezg-producer-reference",
                market_name="VEZG (Vereinigungspreis)",
                country="DE",
                unit=spec["unit"],
                currency="EUR",
                native_unit=f"EUR/{unit_raw}",
                quote_key=spec["series_slug"],
                source_url=VEZG_URL,
                meta={
                    "label": label,
                    "period": period,
                    "change": change,
                    "kg_per_unit": spec["kg_per_unit"],
                    "raw_unit": unit_raw,
                },
            ),
        })
    return parsed


def refresh(settings: Settings, store: Store, client: PoliteClient, *, full: bool = False) -> dict:
    store.touch_source("vezg")
    result = client.get(VEZG_URL, use_cache=True, headers={"Accept": "text/html"})
    if result is NOT_MODIFIED:
        return {"count": 0, "errors": []}
    html = result.text
    items = parse_top_news(html)
    if len(items) < 3:
        raise SourceError(f"VEZG: nur {len(items)} Preise erkannt")
    count = 0
    for it in items:
        spec = KIND_SPECS[it["kind"]]
        eur_kg = eur_per_kg_from(it["value"], "EUR", spec["unit"], spec["kg_per_unit"])
        sid = store.upsert_series(it["series"])
        count += store.upsert_observations(sid, [(it["date"], it["value"], it["value"], it["value"], eur_kg)])
    store.refresh_latest()
    return {"count": count, "errors": []}
