"""Ingest-Orchestrierung: führt Quellen-Adapter aus und protokolliert Ergebnisse."""

from __future__ import annotations

import argparse
import logging
import sys
import time
from typing import Callable

from .config import SOURCES, Settings
from .sources import ecb_fx, eu_agridata, husfarm, vezg, worldbank
from .sources.common import PoliteClient, SourceError
from .store import Store

logger = logging.getLogger("preiswacht.ingest")

REFRESHERS: dict[str, Callable[..., dict]] = {
    "ecb_fx": ecb_fx.refresh,
    "husfarm": husfarm.refresh,
    "eu_agridata": eu_agridata.refresh,
    "vezg": vezg.refresh,
    "worldbank": worldbank.refresh,
}

SOURCE_ORDER = ["ecb_fx", "husfarm", "eu_agridata", "vezg", "worldbank"]


def run_source(
    source_id: str,
    settings: Settings,
    store: Store,
    *,
    full: bool = False,
    client: PoliteClient | None = None,
) -> dict:
    """Führt einen einzelnen Adapter aus; Fehler werden isoliert protokolliert."""
    fn = REFRESHERS.get(source_id)
    if fn is None:
        raise ValueError(f"Unbekannte Quelle: {source_id}")
    own_client = client is None
    client = client or PoliteClient(settings, store)
    started = int(time.time())
    store.touch_source(source_id)
    try:
        result = fn(settings, store, client, full=full) or {}
        if source_id != "ecb_fx":
            # Fremdwährungs-Beobachtungen (USD/CHF/DKK) mit vorhandenen EZB-Kursen umrechnen
            try:
                store.recompute_eur_per_kg()
            except Exception:  # noqa: BLE001 - Umrechnung darf Ingest nicht kippen
                logger.exception("EUR/kg-Umrechnung nach Quelle %s fehlgeschlagen", source_id)
        count = int(result.get("count") or 0)
        errors = list(result.get("errors") or [])
        store.set_source_result(source_id, True, count)
        store.add_fetch_run(source_id, started, int(time.time()), True, count, "; ".join(errors) if errors else None)
        logger.info("Quelle %s ok (%s Beobachtungen, %s Warnungen)", source_id, count, len(errors))
        return {"ok": True, "count": count, "errors": errors}
    except Exception as exc:  # noqa: BLE001 - Fehlerisolation ist gewollt
        msg = str(exc) or exc.__class__.__name__
        store.set_source_result(source_id, False, 0, msg)
        store.add_fetch_run(source_id, started, int(time.time()), False, 0, msg)
        logger.warning("Quelle %s fehlgeschlagen: %s", source_id, msg)
        return {"ok": False, "count": 0, "error": msg}
    finally:
        if own_client:
            client.close()


def run_all(
    settings: Settings,
    store: Store,
    *,
    sources: list[str] | None = None,
    full: bool = False,
    log: Callable[[str], None] | None = None,
) -> dict:
    store.init_schema()
    empty = store.is_empty()
    do_full = full or empty or not store.get_meta("bootstrap_at")
    chosen = sources or SOURCE_ORDER
    summary: dict[str, dict] = {}
    client = PoliteClient(settings, store)
    try:
        for sid in chosen:
            if sid not in REFRESHERS:
                continue
            if log:
                log(f"Quelle {sid} …")
            summary[sid] = run_source(sid, settings, store, full=do_full, client=client)
            if log:
                r = summary[sid]
                log(f"  → {'ok' if r['ok'] else 'FEHLER'} ({r.get('count', 0)} Beobachtungen)")
    finally:
        client.close()
    if any(r.get("ok") for r in summary.values()) and not store.get_meta("bootstrap_at"):
        store.set_meta("bootstrap_at", str(int(time.time())))
    store.refresh_latest()
    return {
        "ok": any(r.get("ok") for r in summary.values()),
        "full": do_full,
        "sources": summary,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PreisWacht – Datenabruf")
    parser.add_argument("--once", action="store_true", help="Einmaligen Abruf ausführen (Standard)")
    parser.add_argument("--source", action="append", help="Nur diese Quelle(n) abrufen (mehrfach möglich)")
    parser.add_argument("--full", action="store_true", help="Vollständige Historien neu laden")
    parser.add_argument("--data-dir", help="Datenverzeichnis (überschreibt PW_DATA_DIR)")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = Settings.from_env()
    if args.data_dir:
        settings.data_dir = __import__("pathlib").Path(args.data_dir)
    store = Store(settings.db_path)
    store.init_schema()
    result = run_all(settings, store, sources=args.source, full=args.full, log=lambda m: print(m, flush=True))
    counts = store.counts()
    print(f"Fertig: {counts['products']} Produkte, {counts['series']} Serien, "
          f"{counts['observations']} Beobachtungen, {counts['forecasts']} Prognosen.")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
