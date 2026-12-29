"""Tests für Ingest-Orchestrierung, Fehlerisolation und Scheduler-Fälligkeit."""

from __future__ import annotations

import time

import pytest

from preiswacht import ingest
from preiswacht.config import Settings
from preiswacht.outlook import load_outlook
from preiswacht.scheduler import Scheduler
from preiswacht.sources.common import SourceError, make_series


def _seed(store):
    if store.is_empty():
        store.upsert_series(make_series(
            slug="test:seed", source_id="husfarm", product_slug="wheat", name="Weizen", unit="EUR/t",
        ))


def test_run_source_unknown_raises(settings, store):
    with pytest.raises(ValueError):
        ingest.run_source("gibtsnicht", settings, store)


def test_run_source_success_and_failure_isolated(settings, store, monkeypatch):
    class DummyClient:
        def close(self):
            pass

    def ok_fn(settings, store, client, *, full=False):
        return {"count": 7, "errors": ["kleine Warnung"]}

    monkeypatch.setitem(ingest.REFRESHERS, "vezg", ok_fn)
    res = ingest.run_source("vezg", settings, store, client=DummyClient())
    assert res == {"ok": True, "count": 7, "errors": ["kleine Warnung"]}
    state = store.get_sources()["vezg"]
    assert state["ok"] == 1 and state["last_success_unix"] and state["last_count"] == 7
    runs = store.recent_fetch_runs(5)
    assert runs[0]["source_id"] == "vezg" and runs[0]["ok"] == 1 and runs[0]["count"] == 7
    assert runs[0]["error"] == "kleine Warnung"

    def boom(settings, store, client, *, full=False):
        raise SourceError("Quelle im Eimer")

    monkeypatch.setitem(ingest.REFRESHERS, "vezg", boom)
    res2 = ingest.run_source("vezg", settings, store, client=DummyClient())
    assert res2["ok"] is False and res2["error"] == "Quelle im Eimer"
    state2 = store.get_sources()["vezg"]
    assert state2["ok"] == 0 and state2["last_error"] == "Quelle im Eimer"
    assert state2["last_success_unix"] == state["last_success_unix"]  # letzter guter Stand bleibt
    assert store.recent_fetch_runs(1)[0]["ok"] == 0


def test_run_all_continues_after_source_failure(settings, store, monkeypatch):
    calls = []

    def good(settings, store, client, *, full=False):
        calls.append("good")
        _seed(store)
        return {"count": 3, "errors": []}

    def bad(settings, store, client, *, full=False):
        calls.append("bad")
        raise RuntimeError("kaputt")

    monkeypatch.setitem(ingest.REFRESHERS, "vezg", bad)
    monkeypatch.setitem(ingest.REFRESHERS, "worldbank", good)
    result = ingest.run_all(settings, store, sources=["vezg", "worldbank"])
    assert calls == ["bad", "good"]
    assert result["sources"]["vezg"]["ok"] is False
    assert result["sources"]["worldbank"]["ok"] is True
    assert result["ok"] is True
    assert result["full"] is True  # leerer Store → vollständiger Erstlauf
    assert store.get_meta("bootstrap_at")
    # zweiter Lauf: inkrementell
    result2 = ingest.run_all(settings, store, sources=["worldbank"])
    assert result2["full"] is False


def test_scheduler_due_sources(settings, store):
    _seed(store)
    sched = Scheduler(settings, store)
    assert set(sched._due_sources()) == {"ecb_fx", "husfarm", "eu_agridata", "vezg", "worldbank"}
    for sid in ("ecb_fx", "husfarm", "eu_agridata", "vezg", "worldbank"):
        store.set_source_result(sid, True, 1)
    assert sched._due_sources() == []
    # husfarm-Intervall 1h: alten Versuch simulieren
    old = int(time.time()) - 2 * 3600
    with store.conn() as con:
        con.execute("UPDATE sources SET last_attempt_unix = ? WHERE id = 'husfarm'", (old,))
    assert sched._due_sources() == ["husfarm"]
    # Fehlgeschlagene Quelle wird schon nach 10 Minuten erneut versucht
    with store.conn() as con:
        con.execute("UPDATE sources SET last_attempt_unix = ? WHERE id = 'husfarm'", (int(time.time()),))
    store.set_source_result("vezg", False, 0, "kaputt")
    assert sched._due_sources() == []
    with store.conn() as con:
        con.execute("UPDATE sources SET last_attempt_unix = ? WHERE id = 'vezg'", (int(time.time()) - 601,))
    assert sched._due_sources() == ["vezg"]


def test_scheduler_disabled_start_is_noop(tmp_path, store):
    import asyncio

    s = Settings(data_dir=tmp_path, scheduler_enabled=False)
    sched = Scheduler(s, store)

    async def run():
        await sched.start()
        assert sched._task is None
        await sched.stop()

    asyncio.run(run())


def test_outlook_loader_missing_and_invalid(tmp_path):
    assert load_outlook(tmp_path / "fehlt.json")["entries"] == []
    bad = tmp_path / "bad.json"
    bad.write_text("kein json", encoding="utf-8")
    data = load_outlook(bad)
    assert data["entries"] == [] and "nicht lesbar" in data["note"]
    arr = tmp_path / "arr.json"
    arr.write_text("[1, 2, 3]", encoding="utf-8")
    assert load_outlook(arr)["entries"] == []


def test_outlook_file_has_required_fields(fixtures_dir):
    # echte Ausblick-Datei im Repo
    path = fixtures_dir.parents[3] / "data" / "outlook.json"
    data = load_outlook(path)
    assert data["as_of"] and data["note"]
    assert len(data["entries"]) >= 4
    for e in data["entries"]:
        for field in ("id", "title", "publisher", "date", "horizon", "url", "summary", "facts"):
            assert e.get(field), f"{e.get('id')}: {field} fehlt"
        assert isinstance(e["facts"], list) and e["facts"]
