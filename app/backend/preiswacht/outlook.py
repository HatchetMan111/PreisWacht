"""Lädt den kuratierten Langfrist-Ausblick (data/outlook.json)."""

from __future__ import annotations

import json
from pathlib import Path


def load_outlook(path: Path | str) -> dict:
    p = Path(path)
    if not p.is_file():
        return {"as_of": None, "note": "", "entries": []}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {"as_of": None, "note": "Ausblick-Datei nicht lesbar.", "entries": []}
    if not isinstance(data, dict):
        return {"as_of": None, "note": "", "entries": []}
    data.setdefault("entries", [])
    return data
