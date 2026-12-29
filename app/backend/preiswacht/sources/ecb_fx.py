"""EZB-Referenzkurse: tägliche Euro-Fremdwährungskurse (XML, kein Key)."""

from __future__ import annotations

import logging
import time
import xml.etree.ElementTree as ET

from ..config import Settings
from ..store import Store
from .common import NOT_MODIFIED, PoliteClient, SourceError

logger = logging.getLogger("preiswacht.ecb_fx")

ECB_URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"


def parse_rates(xml_text: str) -> dict:
    """Parst eurofxref-daily.xml → {date, base, rates: {USD: 1.17, ...}} (je 1 EUR)."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise SourceError(f"EZB: ungültiges XML ({exc})") from exc
    date_str = None
    rates: dict[str, float] = {}
    for elem in root.iter():
        if elem.tag.split("}")[-1] != "Cube":
            continue
        t = elem.attrib.get("time")
        if t:
            date_str = t
        curr = elem.attrib.get("currency")
        raw = elem.attrib.get("rate")
        if curr and raw:
            try:
                value = float(raw)
            except ValueError:
                continue
            if value > 0:
                rates[curr.upper()] = value
    if not date_str or not rates:
        raise SourceError("EZB: keine Referenzkurse gefunden")
    for needed in ("USD", "CHF"):
        if needed not in rates:
            raise SourceError(f"EZB: Kurs für {needed} fehlt")
    return {"date": date_str, "base": "EUR", "rates": rates}


def refresh(settings: Settings, store: Store, client: PoliteClient, *, full: bool = False) -> dict:
    result = client.get(ECB_URL, use_cache=True, headers={"Accept": "application/xml, text/xml, */*"})
    if result is NOT_MODIFIED:
        return {"count": 0, "errors": []}
    payload = parse_rates(result.text)
    payload.update({
        "source_id": "ecb_fx",
        "url": ECB_URL,
        "fetched_unix": int(time.time()),
    })
    store.set_meta("fx_rates", payload)
    count = store.recompute_eur_per_kg(payload["rates"])
    logger.info("EZB-Kurse vom %s gespeichert (%d Währungen, %d Werte umgerechnet)",
                payload["date"], len(payload["rates"]), count)
    return {"count": len(payload["rates"]), "errors": []}
