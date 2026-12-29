"""Hilfsfunktionen: Zahlen, Datum, Einheiten und Slugs."""

from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime, timezone


def now_unix() -> int:
    return int(time.time())


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text.lower()).strip("-")
    return re.sub(r"-{2,}", "-", text) or "item"


def parse_number(value) -> float | None:
    """Parst Zahlen aus JSON/HTML: '€264,50', '€143.80', ' 1,32 ', '…', None."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    raw = str(value).strip()
    if not raw or raw in {"…", "...", "-", "–", "—", "k.A.", "n/a", "N/A"}:
        return None
    raw = raw.replace("\u00a0", " ").replace("\u202f", " ")
    raw = re.sub(r"[€$£]", "", raw)
    raw = re.sub(r"[A-Za-z%]", "", raw).strip()
    raw = raw.replace(" ", "")
    raw = raw.strip("/")
    if not raw:
        return None
    # Tausender-/Dezimaltrennzeichen bestimmen
    if "," in raw and "." in raw:
        if raw.rfind(",") > raw.rfind("."):
            raw = raw.replace(".", "").replace(",", ".")
        else:
            raw = raw.replace(",", "")
    elif "," in raw:
        if raw.count(",") == 1:
            raw = raw.replace(",", ".")
        else:
            raw = raw.replace(",", "")
    try:
        return float(raw)
    except ValueError:
        return None


def parse_eu_date(value: str | None) -> str | None:
    """Parst dd/mm/yyyy (EU-Agridata) → ISO yyyy-mm-dd."""
    if not value:
        return None
    s = str(value).strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d.%m.%Y"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def parse_period_date(year, month=None, week=None) -> str | None:
    """Baut aus Jahr/Monat/Woche ein ISO-Datum (Montag der Woche bzw. Monatserster)."""
    if year is None:
        return None
    try:
        y = int(year)
    except (TypeError, ValueError):
        return None
    if month:
        try:
            m = int(str(month)) if str(month).isdigit() else month_number(str(month))
            if not m:
                return None
            return date(y, max(1, min(12, m)), 1).isoformat()
        except Exception:
            return None
    if week:
        try:
            w = int(week)
            return date.fromisocalendar(y, w, 1).isoformat()
        except Exception:
            return None
    return date(y, 1, 1).isoformat()


def month_number(name: str) -> int | None:
    months = {
        "jan": 1, "january": 1, "januar": 1, "feb": 2, "february": 2, "februar": 2,
        "mar": 3, "march": 3, "mär": 3, "märz": 3, "apr": 4, "april": 4, "may": 5, "mai": 5,
        "jun": 6, "june": 6, "juni": 6, "jul": 7, "july": 7, "juli": 7, "aug": 8, "august": 8,
        "sep": 9, "sept": 9, "september": 9, "oct": 10, "october": 10, "okt": 10, "oktober": 10,
        "nov": 11, "november": 11, "dec": 12, "december": 12, "dez": 12, "dezember": 12,
    }
    s = name.strip().lower()
    if s.isdigit():
        return int(s)
    return months.get(s)


def _strip_currency(text: str) -> tuple[str, str | None]:
    t = text.strip()
    curr = None
    if "€" in t or "eur" in t.lower():
        curr = "EUR"
    elif "$" in t or "usd" in t.lower():
        curr = "USD"
    return t, curr


def normalize_unit(unit: str | None, currency: str = "EUR") -> str:
    """Vereinheitlicht Quell-Einheiten auf Anzeige-Einheiten wie EUR/t, EUR/kg SG."""
    raw = (unit or "").strip()
    if raw.startswith("(") and raw.endswith(")"):
        raw = raw[1:-1].strip()
    curr = (currency or "EUR").strip().upper() or "EUR"
    low = raw.lower()
    if any(s in low for s in ("€", "eur")) or curr == "EUR":
        pass
    if "$" in raw or "usd" in low:
        curr = "USD"
    t = low.replace("€", " ").replace("$", " ").replace("eur", " ").replace("usd", " ").strip(" /")
    t = re.sub(r"\s+", " ", t)

    def suffix_for(s: str) -> str | None:
        s = s.strip().strip("/").strip()
        s = re.sub(r"^1\s+", "", s)
        if s in {"ton", "tonne", "tonnes", "t", "mt"}:
            return "t"
        if s in {"100kg", "100 kg", "dt", "100 kg carcass weight", "100 kg live weight"}:
            return "100 kg"
        if s in {"kg", "kilogram", "kilogramm"}:
            return "kg"
        if s in {"kg carcass weight", "carcass weight", "kg sg", "kg schlachtgewicht"}:
            return "kg SG"
        if s in {"kg live weight", "live weight", "kg lg"}:
            return "kg LG"
        if s in {"head", "piece", "pieces", "stück", "stueck", "unit", "units"}:
            return "Stück"
        if s in {"bunch", "bunches", "bund"}:
            return "Bund"
        if s in {"l", "liter", "litre"}:
            return "l"
        if s in {"m3", "m³", "cbm", "cubic meter", "cubic metre"}:
            return "m³"
        if s in {"stacked m3", "stacked m³", "ster", "raummeter", "rm"}:
            return "Ster"
        if s in {"bbl", "barrel"}:
            return "bbl"
        if s in {"mmbtu"}:
            return "mmbtu"
        if s in {"dozen"}:
            return "Dutzend"
        if s in {"us gallon", "gallon", "gal"}:
            return "gal"
        return None

    if "/" in t:
        suffix = suffix_for(t.split("/", 1)[1])
        if suffix:
            return f"{curr}/{suffix}"
    suffix = suffix_for(t)
    if suffix:
        return f"{curr}/{suffix}"
    # Unbekannte Einheit: Original mit Währung kombinieren
    clean = re.sub(r"\s+", " ", raw).strip()
    if not clean:
        return curr
    if any(c in clean for c in ("€", "$", "/")):
        return clean
    return f"{curr}/{clean}"


def unit_mass_factor(unit: str | None) -> float | None:
    """Faktor von Anzeige-Einheit auf kg (für eur_per_kg), None wenn keine Masse."""
    u = (unit or "").lower()
    if "/t" in u or "/ton" in u:
        return 0.001
    if "/100 kg" in u or "/dt" in u:
        return 0.01
    if "/kg" in u and "head" not in u:
        return 1.0
    return None


def fx_rate_for(fx_rates: dict | None, currency: str | None) -> float | None:
    """Liefert den EZB-Kurs (Fremdwährung je 1 EUR) aus einer flachen oder Meta-Struktur."""
    if not fx_rates or not currency:
        return None
    rates = fx_rates.get("rates") if isinstance(fx_rates.get("rates"), dict) else fx_rates
    try:
        rate = float(rates.get(str(currency).upper()))
    except (TypeError, ValueError, AttributeError):
        return None
    return rate if rate > 0 else None


def eur_per_kg_from(mid: float | None, currency: str | None, unit: str, kg_per_unit: float | None = None,
                    fx_rates: dict | None = None) -> float | None:
    """Rechnet einen Preis in EUR/kg um – bei Fremdwährung über EZB-Kurse, sofern verfügbar."""
    if mid is None:
        return None
    curr = (currency or "").upper()
    if curr != "EUR":
        rate = fx_rate_for(fx_rates, curr)
        if rate is None:
            return None
        mid = mid / rate
    u = (unit or "").lower()
    if "stück" in u or "head" in u or "piece" in u:
        if kg_per_unit and kg_per_unit > 0:
            return round(mid / float(kg_per_unit), 6)
        return None
    factor = unit_mass_factor(unit)
    if factor is None:
        if "kg" in u:
            return round(mid, 6)
        return None
    return round(mid * factor, 6)


def clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def parse_retry_after(value: str | None, default: float = 60.0, cap: float = 180.0) -> float:
    if not value:
        return default
    try:
        return max(1.0, min(cap, float(value)))
    except ValueError:
        return default
