"""Hintergrund-Scheduler: hält Quellen frisch, isoliert Fehler, respektiert Intervalle."""

from __future__ import annotations

import asyncio
import logging
import time

from .config import SOURCES, Settings
from .ingest import REFRESHERS, run_source
from .store import Store

logger = logging.getLogger("preiswacht.scheduler")


class Scheduler:
    def __init__(self, settings: Settings, store: Store):
        self.settings = settings
        self.store = store
        self._task: asyncio.Task | None = None
        self._stop: asyncio.Event | None = None

    async def start(self) -> None:
        if not self.settings.scheduler_enabled or self._task is not None:
            return
        self._stop = asyncio.Event()
        self._task = asyncio.create_task(self._loop(), name="preiswacht-scheduler")
        logger.info("Scheduler gestartet")

    async def stop(self) -> None:
        if self._stop is not None:
            self._stop.set()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass
            self._task = None
        logger.info("Scheduler gestoppt")

    def _due_sources(self) -> list[str]:
        states = self.store.get_sources()
        now = time.time()
        due = []
        empty = self.store.is_empty()
        for sid in REFRESHERS:
            spec = SOURCES.get(sid, {})
            interval = int(spec.get("interval", 3600))
            state = states.get(sid) or {}
            last = state.get("last_attempt_unix") or 0
            # Nach einem Fehlschlag zeitnah erneut versuchen statt volle Intervall-Pause.
            if last and state.get("ok") == 0:
                interval = min(interval, 600)
            if empty or not last or now - last >= interval:
                due.append(sid)
        return due

    async def _loop(self) -> None:
        # kleiner Start-Delay, damit die App sofort antwortet
        try:
            await asyncio.sleep(2)
        except asyncio.CancelledError:
            return
        while not (self._stop and self._stop.is_set()):
            due = self._due_sources()
            for sid in due:
                if self._stop and self._stop.is_set():
                    break
                full = self.store.is_empty()
                try:
                    await asyncio.to_thread(self._run_one, sid, full)
                except Exception as exc:  # noqa: BLE001
                    logger.warning("Scheduler-Fehler bei %s: %s", sid, exc)
            try:
                await asyncio.wait_for(self._stop.wait() if self._stop else asyncio.sleep(30), timeout=30)
            except asyncio.TimeoutError:
                pass
            except asyncio.CancelledError:
                break

    def _run_one(self, sid: str, full: bool) -> None:
        result = run_source(sid, self.settings, self.store, full=full)
        if not result.get("ok"):
            logger.warning("Quelle %s: %s", sid, result.get("error"))
