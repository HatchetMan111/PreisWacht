"""Tests für Zahlen-, Datums- und Einheiten-Helfer."""

from __future__ import annotations

import pytest

from preiswacht.util import (
    eur_per_kg_from,
    month_number,
    normalize_unit,
    parse_eu_date,
    parse_number,
    parse_period_date,
    parse_retry_after,
    slugify,
    unit_mass_factor,
)


@pytest.mark.parametrize("raw,expected", [
    ("€264,50", 264.5),
    ("€143.80", 143.8),
    (" 1,32 ", 1.32),
    ("1,234.56", 1234.56),
    ("1.234,56", 1234.56),
    ("32", 32.0),
    (215.5, 215.5),
    ("€ 46,00 / dt", 46.0),
    ("…", None),
    ("k.A.", None),
    ("", None),
    (None, None),
])
def test_parse_number(raw, expected):
    assert parse_number(raw) == expected


@pytest.mark.parametrize("raw,expected", [
    ("14/12/2026", "2026-12-14"),
    ("2026-12-14", "2026-12-14"),
    ("14.12.2026", "2026-12-14"),
    ("quatsch", None),
    (None, None),
])
def test_parse_eu_date(raw, expected):
    assert parse_eu_date(raw) == expected


@pytest.mark.parametrize("unit,currency,expected", [
    ("TONNES", "EUR", "EUR/t"),
    ("€/tonne", "EUR", "EUR/t"),
    ("100 KG", "EUR", "EUR/100 kg"),
    ("100KG", "EUR", "EUR/100 kg"),
    ("1 kg carcass weight", "EUR", "EUR/kg SG"),
    ("kg carcass weight", "EUR", "EUR/kg SG"),
    ("1 kg", "EUR", "EUR/kg"),
    ("head", "EUR", "EUR/Stück"),
    ("1 head", "EUR", "EUR/Stück"),
    ("1 Stück", "EUR", "EUR/Stück"),
    ("piece", "EUR", "EUR/Stück"),
    ("bunch", "EUR", "EUR/Bund"),
    ("1 m³", "EUR", "EUR/m³"),
    ("m3", "EUR", "EUR/m³"),
    ("1 stacked m3", "EUR", "EUR/Ster"),
    ("Ster", "EUR", "EUR/Ster"),
    ("US gallon", "USD", "USD/gal"),
    ("bbl", "USD", "USD/bbl"),
    ("MMBtu", "USD", "USD/mmbtu"),
    ("dozen", "EUR", "EUR/Dutzend"),
    ("€/100Kg", "EUR", "EUR/100 kg"),
    ("USD/t", "USD", "USD/t"),
    ("(USD/t)", "USD", "USD/t"),
    ("€/tonne", "EUR", "EUR/t"),
    ("Kilo", "EUR", "EUR/Kilo"),
    ("", "EUR", "EUR"),
])
def test_normalize_unit(unit, currency, expected):
    assert normalize_unit(unit, currency) == expected


def test_eur_per_kg_from():
    assert eur_per_kg_from(250.0, "EUR", "EUR/t") == 0.25
    assert eur_per_kg_from(46.0, "EUR", "EUR/100 kg") == 0.46
    assert eur_per_kg_from(1.32, "EUR", "EUR/kg SG") == 1.32
    assert eur_per_kg_from(32.0, "EUR", "EUR/Stück", kg_per_unit=25) == pytest.approx(1.28)
    assert eur_per_kg_from(32.0, "EUR", "EUR/Stück") is None
    assert eur_per_kg_from(250.0, "USD", "USD/t") is None
    assert eur_per_kg_from(None, "EUR", "EUR/t") is None
    assert unit_mass_factor("EUR/t") == 0.001
    assert unit_mass_factor("EUR/kg SG") == 1.0
    assert unit_mass_factor("EUR/Stück") is None
    # EZB-Umrechnung (Fremdwährung je 1 EUR)
    assert eur_per_kg_from(610.0, "USD", "USD/t", fx_rates={"USD": 1.22}) == pytest.approx(0.5)
    assert eur_per_kg_from(1.86, "CHF", "CHF/kg SG", fx_rates={"CHF": 0.93}) == pytest.approx(2.0)
    assert eur_per_kg_from(32.0, "DKK", "DKK/Stück", kg_per_unit=25, fx_rates={"DKK": 7.46}) == pytest.approx(32 / 7.46 / 25, abs=1e-6)
    assert eur_per_kg_from(610.0, "USD", "USD/t", fx_rates={"rates": {"USD": 1.22}}) == pytest.approx(0.5)
    assert eur_per_kg_from(610.0, "USD", "USD/t") is None  # ohne Kurs keine Umrechnung
    assert eur_per_kg_from(1.0, "XYZ", "XYZ/t", fx_rates={"USD": 1.22}) is None


def test_month_number_and_period_date():
    assert month_number("Oct") == 10
    assert month_number("Mär") == 3
    assert month_number("12") == 12
    assert month_number("foo") is None
    assert parse_period_date("2026", month="Oct") == "2026-10-01"
    assert parse_period_date("2026", week="51") == "2026-12-14"
    assert parse_period_date(None) is None


def test_slugify():
    assert slugify("Feed wheat (EU)") == "feed-wheat-eu"
    assert slugify("  Müller & Söhne  ") == "muller-sohne"


def test_parse_retry_after():
    assert parse_retry_after("5") == 5.0
    assert parse_retry_after("0") == 1.0
    assert parse_retry_after("9999") == 180.0
    assert parse_retry_after("keine Zahl", default=7.0) == 7.0
    assert parse_retry_after(None, default=60.0) == 60.0
