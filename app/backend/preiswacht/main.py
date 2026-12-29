"""FastAPI-Anwendung von PreisWacht."""

from __future__ import annotations

import csv
import io
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import VERSION
from .aggregation import (
    build_forecasts,
    build_meta,
    build_outlook,
    build_overview,
    build_product_detail,
    build_products,
    build_sources,
    series_summary,
)
from .config import APP_NAME, Settings
from .scheduler import Scheduler
from .store import Store

logger = logging.getLogger("preiswacht")

# Scheduler-/Quellen-Logs im Journal sichtbar machen (uvicorn konfiguriert nur eigene Logger).
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)

CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; "
    "connect-src 'self'; "
    "font-src 'self' data:; "
    "manifest-src 'self'; "
    "worker-src 'self'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "frame-ancestors 'self'"
)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    store = Store(settings.db_path)
    scheduler = Scheduler(settings, store)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        store.init_schema()
        try:
            fixed = store.normalize_stored_units()
            if fixed:
                logger.info("Einheiten normalisiert: %d Serien", fixed)
            converted = store.recompute_eur_per_kg()
            if converted:
                logger.info("EUR/kg-Äquivalent aktualisiert: %d Werte", converted)
        except Exception:  # Migration darf den Start nie verhindern
            logger.exception("Normalisierung/EUR-Umrechnung fehlgeschlagen")
        await scheduler.start()
        try:
            yield
        finally:
            await scheduler.stop()

    app = FastAPI(
        title=APP_NAME,
        version=VERSION,
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.settings = settings
    app.state.store = store

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            origin = request.headers.get("origin")
            if origin:
                host = request.headers.get("host", "")
                allowed = {f"http://{host}", f"https://{host}"}
                if origin not in allowed:
                    return JSONResponse(
                        status_code=403,
                        content={"detail": "Cross-Origin-Anfrage blockiert."},
                        headers={
                            "X-Content-Type-Options": "nosniff",
                            "Content-Security-Policy": CSP,
                        },
                    )
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault(
            "Permissions-Policy", "geolocation=(), microphone=(), camera=(), payment=()"
        )
        response.headers.setdefault("Content-Security-Policy", CSP)
        return response

    # ── Health & Meta ───────────────────────────────────────────────────────
    @app.get("/health")
    @app.get("/api/health")
    def health() -> dict:
        try:
            counts = store.counts()
            sources = build_meta(store)["sources"]
            db_ok = True
        except Exception as exc:  # noqa: BLE001
            logger.warning("Health-Check: DB-Fehler: %s", exc)
            counts = {}
            sources = []
            db_ok = False
        ready = db_ok and counts.get("products", 0) > 0
        return {
            "status": "ok" if db_ok else "error",
            "app": APP_NAME,
            "version": VERSION,
            "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "db_ok": db_ok,
            "ready": ready,
            "counts": counts,
            "sources": {s["id"]: s["status"] for s in sources},
        }

    @app.get("/api/meta")
    def api_meta(response: Response) -> dict:
        response.headers["Cache-Control"] = "no-store"
        data = build_meta(store)
        data["version"] = VERSION
        data["app"] = APP_NAME
        return data

    # ── Preise ──────────────────────────────────────────────────────────────
    @app.get("/api/overview")
    def api_overview(response: Response) -> dict:
        response.headers["Cache-Control"] = "no-store"
        return build_overview(store, settings)

    @app.get("/api/products")
    def api_products(
        response: Response,
        category: str | None = None,
        q: str | None = None,
        country: str | None = None,
        futures: bool = False,
    ) -> dict:
        response.headers["Cache-Control"] = "no-store"
        return build_products(store, category=category, q=q, country=country, futures=futures)

    @app.get("/api/products/{slug}")
    def api_product_detail(slug: str, response: Response, range: str = Query("1y")) -> dict:
        response.headers["Cache-Control"] = "no-store"
        data = build_product_detail(store, slug, range)
        if data is None:
            raise HTTPException(status_code=404, detail="Produkt nicht gefunden")
        return data

    @app.get("/api/forecasts")
    def api_forecasts(
        response: Response,
        q: str | None = None,
        frequency: str | None = None,
        category: str | None = None,
    ) -> dict:
        response.headers["Cache-Control"] = "no-store"
        return build_forecasts(store, q=q, frequency=frequency, category=category)

    @app.get("/api/outlook")
    def api_outlook(response: Response) -> dict:
        response.headers["Cache-Control"] = "no-store"
        return build_outlook(settings)

    @app.get("/api/sources")
    def api_sources(response: Response) -> dict:
        response.headers["Cache-Control"] = "no-store"
        return build_sources(store)

    @app.get("/api/export.csv")
    def api_export_csv() -> Response:
        rows = store.list_series_latest()
        status_by_source = build_meta(store)
        statuses = {s["id"]: s["status"] for s in status_by_source.get("sources", [])}
        buf = io.StringIO()
        writer = csv.writer(buf, delimiter=";")
        writer.writerow([
            "Produkt", "Kategorie", "Markt", "Land", "Bezeichnung", "Einheit",
            "Wert", "Datum", "Vorwert", "Vorwert-Datum", "Änderung %", "Quelle", "Quell-URL", "Status",
        ])
        for r in sorted(rows, key=lambda x: ((x.get("product_name") or ""), (x.get("name") or ""))):
            if r.get("last_value") is None:
                continue
            s = series_summary(r, statuses)
            writer.writerow([
                s["product_name"], s["category"], s["market_name"] or "", s["country"] or "",
                s["name"] or "", s["unit"] or "", str(s["value"]).replace(".", ","),
                s["date"] or "",
                "" if s["prev_value"] is None else str(s["prev_value"]).replace(".", ","),
                s["prev_date"] or "",
                "" if s["change_pct"] is None else f"{s['change_pct']:.2f}".replace(".", ","),
                s["source_id"] or "", s["source_url"] or "", "stale" if s["stale"] else "ok",
            ])
        return Response(
            content="\ufeff" + buf.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="preiswacht-preise.csv"'},
        )

    # ── Statische Dateien / PWA ─────────────────────────────────────────────
    dist = settings.frontend_dist
    assets_dir = dist / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/manifest.webmanifest", include_in_schema=False)
    def manifest() -> FileResponse:
        return FileResponse(
            dist / "manifest.webmanifest",
            media_type="application/manifest+json",
            headers={"Cache-Control": "no-cache"},
        )

    @app.get("/sw.js", include_in_schema=False)
    def service_worker() -> FileResponse:
        return FileResponse(
            dist / "sw.js",
            media_type="application/javascript",
            headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"},
        )

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa_fallback(full_path: str):
        if full_path.startswith("api/") or full_path == "api":
            return JSONResponse(status_code=404, content={"detail": "Not Found"})
        if full_path in {"health"}:
            return JSONResponse(status_code=404, content={"detail": "Not Found"})
        if full_path:
            candidate = (dist / full_path).resolve()
            try:
                candidate.relative_to(dist.resolve())
            except ValueError:
                candidate = None
            if candidate is not None and candidate.is_file():
                headers = {"Cache-Control": "no-cache"} if candidate.name in {
                    "manifest.webmanifest", "sw.js", "index.html"
                } else None
                return FileResponse(candidate, headers=headers)
        index = dist / "index.html"
        if index.is_file():
            return FileResponse(index, headers={"Cache-Control": "no-cache"})
        return JSONResponse(
            status_code=200,
            content={
                "name": APP_NAME,
                "version": VERSION,
                "message": "Frontend ist noch nicht gebaut. Siehe README (npm ci && npm run build).",
                "api": ["/api/overview", "/api/products", "/api/forecasts", "/api/outlook", "/health"],
            },
        )

    return app


app = create_app()
