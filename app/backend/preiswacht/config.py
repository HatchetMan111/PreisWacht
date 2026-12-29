"""Konfiguration, Quellen, Marktauswahl und Produktkatalog für PreisWacht."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from . import APP_NAME, REPO_URL, VERSION  # noqa: F401  (zentrale Metadaten)

BASE_DIR = Path(__file__).resolve().parents[3]  # Repo-Wurzel


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() not in {"0", "false", "no", "off", ""}


@dataclass
class Settings:
    data_dir: Path = field(default_factory=lambda: Path(os.environ.get("PW_DATA_DIR", "/var/lib/preiswacht")))
    frontend_dist: Path = field(
        default_factory=lambda: Path(os.environ.get("PW_FRONTEND_DIST", str(BASE_DIR / "app" / "frontend" / "dist")))
    )
    outlook_path: Path = field(
        default_factory=lambda: Path(os.environ.get("PW_OUTLOOK_PATH", str(BASE_DIR / "data" / "outlook.json")))
    )
    port: int = field(default_factory=lambda: int(os.environ.get("PW_PORT", "8850")))
    scheduler_enabled: bool = field(default_factory=lambda: _env_bool("PW_SCHEDULER", True))
    fetch_delay: float = field(default_factory=lambda: float(os.environ.get("PW_FETCH_DELAY", "0.7")))
    http_timeout: float = field(default_factory=lambda: float(os.environ.get("PW_HTTP_TIMEOUT", "35")))
    user_agent: str = field(
        default_factory=lambda: os.environ.get(
            "PW_USER_AGENT",
            f"PreisWacht/{VERSION} (self-hosted agri dashboard; +https://github.com/HatchetMan111/PreisWacht)",
        )
    )

    @property
    def db_path(self) -> Path:
        return self.data_dir / "preiswacht.sqlite3"

    @classmethod
    def from_env(cls) -> "Settings":
        return cls()


# ── Quellen ──────────────────────────────────────────────────────────────────
SOURCES: dict[str, dict] = {
    "ecb_fx": {
        "name": "EZB – Euro-Referenzkurse",
        "url": "https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html",
        "api_url": "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml",
        "license": "EZB – Euro-Referenzkurse (frei nutzbar mit Quellenangabe)",
        "attribution": "European Central Bank, Euro foreign exchange reference rates",
        "description": "Tägliche Euro-Referenzkurse der EZB zur Umrechnung von USD-, CHF- und DKK-Preisen in EUR/kg-Äquivalente.",
        "stale_after": 5 * 24 * 3600,
        "interval": 12 * 3600,
    },
    "husfarm": {
        "name": "Husfarm (Agrarmarktpreise)",
        "url": "https://husfarm.com/",
        "api_url": "https://husfarm.com/api/",
        "license": "CC BY 4.0",
        "attribution": "Source: Husfarm (husfarm.com)",
        "description": "Großhandels- und Agrarpreise aus DE/AT/CH sowie ausgewählte EU-/Welt-Benchmarks; wöchentliche und monatliche Prognosen.",
        "stale_after": 3 * 3600,
        "interval": 3600,
    },
    "eu_agridata": {
        "name": "EU Agri-food Data Portal (DG AGRI)",
        "url": "https://agridata.ec.europa.eu/",
        "api_url": "https://api.tech.ec.europa.eu/agrifood/api/",
        "license": "Europäische Kommission – CC BY 4.0",
        "attribution": "European Commission, Agri-food Data Portal",
        "description": "Amtliche Preismeldungen der EU-Mitgliedstaaten (Getreide, Schweine/Ferkel, Milch, Eier, Molkereiprodukte, Dünger).",
        "stale_after": 18 * 3600,
        "interval": 6 * 3600,
    },
    "vezg": {
        "name": "VEZG – Vereinigungspreis",
        "url": "https://www.vezg.de/",
        "api_url": "https://www.vezg.de/preisinfo-schweine.html",
        "license": "VEZG (öffentliche Preisinformation)",
        "attribution": "VEZG – Vereinigung der Erzeugergemeinschaften für Vieh und Fleisch e.V.",
        "description": "Wöchentliche Leitpreise für Schlachtschweine, Ferkel, Sauen sowie Rinder.",
        "stale_after": 18 * 3600,
        "interval": 6 * 3600,
    },
    "worldbank": {
        "name": "World Bank Commodity Markets (Pink Sheet)",
        "url": "https://www.worldbank.org/en/research/commodity-markets",
        "api_url": "https://thedocs.worldbank.org/en/doc/74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/related/CMO-Historical-Data-Monthly.xlsx",
        "license": "CC BY 4.0",
        "attribution": "World Bank Commodity Price Data (The Pink Sheet)",
        "description": "Monatliche Weltmarkt-Referenzpreise für Getreide, Ölsaaten, Düngemittel, Energie und Zucker (USD).",
        "stale_after": 30 * 3600,
        "interval": 24 * 3600,
    },
}

# ── Terminmärkte (Börsen-Futures) ───────────────────────────────────────────
FUTURES_MARKETS: dict[str, str] = {
    "european-energy-exchange": "EEX",
    "euronext-paris-matif": "MATIF",
    "ice-futures-europe": "ICE",
    "cme-group": "CME",
}

# ── Husfarm-Marktauswahl ─────────────────────────────────────────────────────
HUSFARM_COUNTRIES = {"germany", "austria", "switzerland"}
HUSFARM_EXTRA_MARKETS = [
    # Terminmärkte / Börsen
    "euronext-paris-matif",
    "cme-group",
    "ice-futures-europe",
    # EU-/Welt-Benchmarks mit Prognosen
    "denmark-producer-prices-dst",
    "world-bank-benchmarks-netherlands",
    "eu-price-reporting-france",
    "eu-price-reporting-netherlands",
    "eu-price-reporting-poland",
]

COUNTRY_CODES = {
    "germany": "DE",
    "austria": "AT",
    "switzerland": "CH",
    "denmark": "DK",
    "netherlands": "NL",
    "france": "FR",
    "poland": "PL",
    "united-kingdom": "GB",
    "united-states": "US",
    "european-union": "EU",
}

COUNTRY_NAMES = {
    "DE": "Deutschland",
    "AT": "Österreich",
    "CH": "Schweiz",
    "DK": "Dänemark",
    "NL": "Niederlande",
    "FR": "Frankreich",
    "PL": "Polen",
    "GB": "Großbritannien",
    "US": "USA",
    "EU": "EU",
    "WLT": "Weltmarkt",
}

# ── Kategorien ───────────────────────────────────────────────────────────────
CATEGORIES: list[tuple[str, str]] = [
    ("getreide", "Getreide & Ölsaaten"),
    ("vieh", "Fleisch, Vieh & Fisch"),
    ("milch", "Milch & Eier"),
    ("futtermittel", "Futtermittel"),
    ("duenger", "Dünger & Energie"),
    ("gemuese", "Gemüse & Kartoffeln"),
    ("obst", "Obst"),
    ("lebensmittel", "Lebensmittel & Verarbeitung"),
    ("forst", "Forst"),
    ("sonstiges", "Sonstiges"),
]
CATEGORY_NAMES = dict(CATEGORIES)

GROUP_TO_CATEGORY = {
    "grains-and-cereals": "getreide",
    "meat-and-poultry": "vieh",
    "dairy-and-eggs": "milch",
    "animal-feed": "futtermittel",
    "fertilisers": "duenger",
    "fruits": "obst",
    "vegetables": "gemuese",
    "processed-food": "lebensmittel",
    "timber": "forst",
    "nuts-and-seeds": "lebensmittel",
}

# ── Deutsche Produktnamen ────────────────────────────────────────────────────
PRODUCT_NAMES: dict[str, str] = {
    # Getreide & Ölsaaten
    "wheat": "Weizen", "barley": "Gerste", "corn": "Mais", "rye": "Roggen",
    "oats": "Hafer", "triticale": "Triticale", "rapeseed": "Raps", "soy": "Soja",
    "sunflower": "Sonnenblume", "rice": "Reis", "sorghum": "Sorghum", "millet": "Hirse",
    "linseed": "Leinsaat", "hempseed": "Hanfsaat", "lupin": "Lupine", "dry-pea": "Erbsen",
    "dry-bean": "Bohnen", "chickpea": "Kichererbsen", "lentil": "Linsen", "buckwheat": "Buchweizen",
    "quinoa": "Quinoa", "sesame": "Sesam", "cotton-seed": "Baumwollsaat", "copra": "Kopra",
    "palm-kernels": "Palmkerne", "cereal-mixture": "Getreidemischung",
    # Fleisch & Vieh
    "beef": "Rindfleisch", "calf": "Kälber", "pork": "Schweinefleisch", "piglet": "Ferkel",
    "chicken": "Hähnchen", "chicken-carcass": "Hähnchen (Schlachtkörper)", "lamb": "Lammfleisch",
    "mutton": "Hammelfleisch", "veal": "Kalbfleisch", "turkey": "Pute", "duck": "Ente",
    "goose": "Gans", "rabbit": "Kaninchen", "horse": "Pferd", "goat": "Ziege", "ham": "Schinken",
    "sausage": "Wurst", "salami": "Salami", "boiling-fowl": "Suppenhuhn", "beef-filet": "Rinderfilet",
    "pate": "Pastete", "chicken-feet": "Hähnchenfüße", "chicken-giblets": "Hähncheninnereien",
    "sows": "Altsauen",
    # Milch & Eier
    "milk": "Milch", "butter": "Butter", "cheese": "Käse", "milk-powder": "Milchpulver",
    "whey": "Molke", "cream": "Sahne", "yoghurt": "Joghurt", "chicken-egg": "Eier",
    "honey": "Honig", "buttermilk": "Buttermilch", "curd": "Quark", "kefir": "Kefir",
    "duck-egg": "Enteneier",
    # Dünger & Energie
    "urea": "Harnstoff", "calcium-ammonium-nitrate": "KAS (Kalziumammonitrat)",
    "ammonium-nitrate": "Ammoniumnitrat (AN)", "ammonium-sulphate": "Ammoniumsulfat",
    "anhydrous-ammonia": "Ammoniak (wasserfrei)", "uan-solution": "UAN-Lösung",
    "diammonium-phosphate": "DAP (Diammoniumphosphat)", "monoammonium-phosphate": "MAP (Monoammoniumphosphat)",
    "superphosphate": "Superphosphat", "potash": "Kali", "npk-fertiliser": "NPK-Dünger",
    "agricultural-lime": "Düngekalk", "phosphate-rock": "Phosphatgestein", "crude-oil": "Rohöl (Brent)",
    "natural-gas": "Erdgas (Europa)", "nitrogen": "Stickstoff (N)", "phosphorus": "Phosphor (P)",
    # Futtermittel
    "soybean-meal": "Sojaschrot", "rapeseed-meal": "Rapsschrot", "sunflower-meal": "Sonnenblumenschrot",
    "hay": "Heu", "wheatstraw": "Weizenstroh", "compound-feed": "Mischfutter",
    "dairy-cattle-feed": "Milchviehfutter", "corn-gluten": "Maiskleber", "distillers-grains": "DDGS / Schlempe",
    "beet-pulp": "Rübenschnitzel", "rye-bran": "Roggenkleie", "fish-meal": "Fischmehl",
    "cotton-seed-cake": "Baumwollsaatkuchen", "dehydrated-alfalfa": "Luzerneheu",
    "animal-fat": "Tierfett", "yellow-grease": "Gelbfett", "soybean-hulls": "Sojaschalen",
    "linseed-meal": "Leinschrot", "green-fodder": "Grünfutter", "vetch": "Wicke",
    "wheat-bran": "Weizenkleie",
    "safflower-meal": "Saflorschrot", "blood-meal": "Blutmehl", "feather-meal": "Federmehl",
    "meat-and-bone-meal": "Tiermehl", "hominy-feed": "Maisfutter", "almond-hulls": "Mandelschalen",
    "rice-bran": "Reiskleie", "cottonseed-hulls": "Baumwollsaatschalen",
    # Gemüse & Kartoffeln
    "potato": "Kartoffeln", "tomato": "Tomaten", "cucumber": "Gurken", "lettuce": "Salat",
    "cauliflower": "Blumenkohl", "cabbage": "Kohl", "carrot": "Karotten", "onion": "Zwiebeln",
    "pepper": "Paprika", "zucchini": "Zucchini", "asparagus": "Spargel", "mushroom": "Pilze",
    "spinach": "Spinat", "broccoli": "Brokkoli", "radish": "Radieschen", "kohlrabi": "Kohlrabi",
    "leek": "Porree", "celery": "Sellerie", "pumpkin": "Kürbis", "eggplant": "Aubergine",
    "garlic": "Knoblauch", "parsley": "Petersilie", "parsnip": "Pastinake", "beetroot": "Rote Bete",
    "brussels-sprouts": "Rosenkohl", "kale": "Grünkohl", "artichoke": "Artischocke",
    "pea": "Erbsen", "bean": "Bohnen", "sweetpotato": "Süßkartoffel", "fennel": "Fenchel",
    "chicory": "Chicorée", "turnip": "Rübe", "squash": "Kürbis", "rhubarb": "Rhabarber",
    "watercress": "Brunnenkresse", "arugula": "Rucola", "cress-leaf": "Kresse",
    "bunching-onion": "Frühlingszwiebeln", "sauerkraut": "Sauerkraut", "sweetcorn": "Mais (Gemüse)",
    "chives": "Schnittlauch", "corn-salad": "Feldsalat", "carp": "Karpfen", "trout": "Forelle",
    "coffee": "Kaffee", "durum-wheat": "Durumweizen",
    # Obst
    "apple": "Äpfel", "banana": "Bananen", "orange": "Orangen", "nectarine": "Nektarinen",
    "peach": "Pfirsiche", "strawberry": "Erdbeeren", "pear": "Birnen", "cherry": "Kirschen",
    "plum": "Pflaumen", "grape": "Weintrauben", "watermelon": "Wassermelonen", "melon": "Melonen",
    "kiwi": "Kiwi", "lemon": "Zitronen", "lime": "Limetten", "mandarin": "Mandarinen",
    "clementine": "Clementinen", "blueberry": "Heidelbeeren", "raspberry": "Himbeeren",
    "blackberry": "Brombeeren", "currant": "Johannisbeeren", "gooseberry": "Stachelbeeren",
    "apricot": "Aprikosen", "quince": "Quitten", "fig": "Feigen", "pomegranate": "Granatäpfel",
    "avocado": "Avocados", "pineapple": "Ananas", "mango": "Mango", "grapefruit": "Grapefruit",
    "coconut": "Kokosnuss", "date": "Datteln", "olive": "Oliven", "sour-cherry": "Sauerkirschen",
    "nashi": "Nashi-Birnen", "physalis": "Physalis", "tangerine": "Mandarinen",
    # Lebensmittel & Verarbeitung
    "rapeseed-oil": "Rapsöl", "soybean-oil": "Sojaöl", "sunflower-oil": "Sonnenblumenöl",
    "palm-oil": "Palmöl", "palm-kernel-oil": "Palmkernöl", "coconut-oil": "Kokosöl",
    "olive-oil": "Olivenöl", "corn-oil": "Maisöl", "sugar": "Zucker", "wheat-flour": "Weizenmehl",
    "flour": "Mehl", "bread": "Brot", "pasta": "Nudeln", "margarine": "Margarine",
    "oat-flakes": "Haferflocken", "molasses": "Melasse", "ethanol": "Ethanol",
    "biodiesel": "Biodiesel", "wine": "Wein", "ground-oats": "Hafergrütze",
    "rice-noodle": "Reisnudeln", "vegetable-oil": "Pflanzenöl", "bottled-water": "Wasser",
    "juice": "Saft", "jam": "Marmelade", "vinegar": "Essig", "starch": "Stärke",
    # Nüsse & Samen
    "walnut": "Walnüsse", "hazelnut": "Haselnüsse", "almond": "Mandeln", "chestnut": "Kastanien",
    "peanut": "Erdnüsse", "pumpkin-seed": "Kürbiskerne", "poppy-seeds": "Mohn",
    "pistachio": "Pistazien", "chia": "Chia", "pine-nut": "Pinienkerne", "pecan": "Pekannüsse",
    # Forst
    "pine-sawlogs": "Kiefer-Sägeholz", "spruce-sawlogs": "Fichten-Sägeholz",    "fir-sawlogs": "Tannen-Sägeholz", "beech-sawlogs": "Buchen-Sägeholz",
    "oak-logs": "Eichen-Stammholz", "birch-sawlogs": "Birken-Sägeholz",
    "hardwood-sawlogs": "Laub-Sägeholz", "soft-hardwood-sawlogs": "Weichlaub-Sägeholz",
    "pine-pulpwood": "Kiefer-Industrieholz", "spruce-pulpwood": "Fichten-Industrieholz",
    "fir-pulpwood": "Tannen-Industrieholz", "birch-pulpwood": "Birken-Industrieholz",
    "hardwood-pulpwood": "Laub-Industrieholz", "softwood-pulpwood": "Nadel-Industrieholz",
    "soft-hardwood-pulpwood": "Weichlaub-Industrieholz", "small-sized-logs": "Kleinholz",
    "firewood": "Brennholz", "wood-chips": "Hackschnitzel", "energy-wood": "Energieholz",
    "sawn-timber": "Schnittholz", "sawn-softwood": "Nadelschnittholz",
    "sawn-hardwood": "Laubschnittholz", "larch-logs": "Lärchen-Stammholz",
    "douglas-fir-logs": "Douglasien-Stammholz", "logging-residues": "Ernterückstände",
    "whole-tree-energy-wood": "Ganzbaum-Energieholz", "delimbed-stems": "Entastete Stämme",
    "softwood-plywood": "Nadelholz-Sperrholz", "tropical-logs": "Tropenholz (Rundholz)",
    "tropical-sawnwood": "Tropenholz (Schnittholz)", "tropical-plywood": "Tropenholz-Sperrholz",
}

# Produkte, die in einer anderen Kategorie als ihre Quellgruppe stehen sollen
PRODUCT_CATEGORY_OVERRIDES = {
    "tomato": "gemuese",
    "potato": "gemuese",
    "crude-oil": "duenger",
    "natural-gas": "duenger",
    "phosphate-rock": "duenger",
    "sugar": "lebensmittel",
    "rapeseed-oil": "lebensmittel",
    "soybean-oil": "lebensmittel",
    "sunflower-oil": "lebensmittel",
    "palm-oil": "lebensmittel",
    "palm-kernel-oil": "lebensmittel",
    "coconut-oil": "lebensmittel",
    "olive-oil": "lebensmittel",
    "corn-oil": "lebensmittel",
    "coffee": "lebensmittel",
}

# Vollständige Standard-Kategorien je Produkt-Slug (auch für Quellen ohne Gruppenfeld)
_CATEGORY_DEFAULT_SLUGS = {
    "vieh": (
        "beef pork piglet sows calf chicken chicken-carcass lamb mutton veal turkey duck goose "
        "rabbit horse goat ham sausage salami boiling-fowl beef-filet pate chicken-feet "
        "chicken-giblets donkey cock domestic-fowl guineafowl pigeon quail foie-gras polony tripe "
        "carp trout"
    ),
    "milch": (
        "milk butter cheese milk-powder whey cream yoghurt chicken-egg honey buttermilk curd kefir "
        "duck-egg goose-egg quail-egg turkey-egg emu-bird-egg"
    ),
    "getreide": (
        "wheat barley corn rye oats triticale rapeseed soy sunflower rice sorghum millet linseed "
        "hempseed lupin dry-pea dry-bean chickpea lentil buckwheat quinoa sesame cotton-seed copra "
        "palm-kernels cereal-mixture durum-wheat breadmaking-common-wheat rye-of-breadmaking-quality "
        "safflower-seed castor-seed canary-seed fonio mung-bean black-gram pigeon-pea cowpea guar "
        "bambara-bean bambara-groundnut teff"
    ),
    "futtermittel": (
        "soybean-meal rapeseed-meal sunflower-meal hay wheatstraw compound-feed dairy-cattle-feed "
        "corn-gluten distillers-grains beet-pulp rye-bran fish-meal cotton-seed-cake dehydrated-alfalfa "
        "animal-fat yellow-grease soybean-hulls linseed-meal green-fodder vetch safflower-meal "
        "blood-meal feather-meal meat-and-bone-meal hominy-feed almond-hulls rice-bran cottonseed-hulls "
        "wheat-bran okara-soy-pulp"
    ),
    "duenger": (
        "urea calcium-ammonium-nitrate ammonium-nitrate ammonium-sulphate anhydrous-ammonia "
        "uan-solution diammonium-phosphate monoammonium-phosphate superphosphate potash npk-fertiliser "
        "agricultural-lime nitrogen phosphorus phosphate-rock crude-oil natural-gas"
    ),
    "gemuese": (
        "potato tomato cucumber lettuce cauliflower cabbage carrot onion pepper zucchini asparagus "
        "mushroom spinach broccoli radish kohlrabi leek celery pumpkin eggplant garlic parsley parsnip "
        "beetroot brussels-sprouts kale artichoke pea bean sweetpotato fennel chicory turnip squash "
        "rhubarb watercress arugula cress-leaf bunching-onion sauerkraut sweetcorn chives corn-salad "
        "artichoke marrow rutabaga swiss-chard sorrel horseradish garlic-mustard-greens"
    ),
    "obst": (
        "apple banana orange nectarine peach strawberry pear cherry plum grape watermelon melon kiwi "
        "lemon lime mandarin clementine blueberry raspberry blackberry currant gooseberry apricot quince "
        "fig pomegranate avocado pineapple mango grapefruit coconut date olive sour-cherry nashi physalis "
        "tangerine blackberry cherry"
    ),
    "lebensmittel": (
        "rapeseed-oil soybean-oil sunflower-oil palm-oil palm-kernel-oil coconut-oil olive-oil corn-oil "
        "sugar wheat-flour flour bread pasta margarine oat-flakes molasses ethanol biodiesel wine "
        "ground-oats rice-noodle vegetable-oil bottled-water juice jam vinegar starch coffee honey "
        "walnut hazelnut almond chestnut peanut pumpkin-seed poppy-seeds pistachio chia pine-nut pecan"
    ),
    "forst": (
        "pine-sawlogs spruce-sawlogs fir-sawlogs beech-sawlogs oak-logs birch-sawlogs hardwood-sawlogs "
        "soft-hardwood-sawlogs pine-pulpwood spruce-pulpwood fir-pulpwood birch-pulpwood hardwood-pulpwood "
        "softwood-pulpwood soft-hardwood-pulpwood small-sized-logs firewood wood-chips energy-wood "
        "sawn-timber sawn-softwood sawn-hardwood larch-logs douglas-fir-logs logging-residues "
        "whole-tree-energy-wood delimbed-stems softwood-plywood tropical-logs tropical-sawnwood "
        "tropical-plywood eucalyptus-pulpwood sugi-logs hinoki-logs whitewood-logs western-red-cedar-logs "
        "chip-logs black-locust-logs oak-logs"
    ),
}
for _cat, _slugs in _CATEGORY_DEFAULT_SLUGS.items():
    for _slug in _slugs.split():
        PRODUCT_CATEGORY_OVERRIDES.setdefault(_slug, _cat)

# ── Leitsorten für die Übersicht (KPI-Karten) ───────────────────────────────
LEAD_PRODUCTS: list[dict] = [
    {"product": "wheat", "label": "Weizen", "hints": ["feed wheat", "futterweizen", "milling wheat"]},
    {"product": "rapeseed", "label": "Raps", "hints": ["rapeseed"]},
    {"product": "corn", "label": "Mais", "hints": ["feed maize", "maize"]},
    {"product": "pork", "label": "Schlachtschwein", "hints": ["schweinepreis", "vereinigungspreis", "pig carcasses, class s", "pig carcasses, class e"]},
    {"product": "piglet", "label": "Ferkel", "hints": ["ferkelpreis", "ferkel", "piglets"]},
    {"product": "milk", "label": "Milch", "hints": ["raw milk", "rohmilch"]},
    {"product": "calcium-ammonium-nitrate", "label": "KAS", "hints": ["kas", "kalziumammonitrat", "calcium ammonium nitrate"]},
    {"product": "urea", "label": "Harnstoff", "hints": ["urea", "harnstoff"]},
]

# Bevorzugte Preisreihen für die Leitsorten (Markt-Slug → Bonus)
PREFERRED_MARKETS = {
    "vezg-producer-reference": 120,
    "eu-agridata-de": 105,
    "eu-agridata-eu": 60,
    "eu-price-reporting-germany": 100,
    "statistik-austria-producer-survey": 80,
    "eu-price-reporting-austria": 75,
    "ama-austria-grain-prices-lower-austria": 70,
    "ama-austria-fertiliser-prices": 70,
    "ama-austria-milk-prices": 70,
    "eu-price-reporting-france": 55,
    "eu-price-reporting-netherlands": 55,
    "eu-price-reporting-poland": 55,
    "denmark-producer-prices-dst": 50,
}

# Quelle für die Range-Abfrage der Produktdetails
RANGE_DAYS = {
    "1m": 31,
    "3m": 92,
    "1y": 366,
    "5y": 366 * 5,
    "max": None,
}
