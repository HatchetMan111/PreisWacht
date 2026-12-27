"""Gemeinsame HTTP- und Mapping-Helfer für alle Quellen-Adapter."""

from __future__ import annotations

import json
import logging
import time
from typing import Any, Callable

import httpx

from ..config import (
    CATEGORY_NAMES,
    COUNTRY_CODES,
    GROUP_TO_CATEGORY,
    PRODUCT_CATEGORY_OVERRIDES,
    PRODUCT_NAMES,
    Settings,
)
from ..store import Store
from ..util import normalize_unit, parse_retry_after

logger = logging.getLogger("preiswacht.sources")

NOT_MODIFIED = object()


class SourceError(RuntimeError):
    """Fehler beim Abruf einer Quelle."""


class PoliteClient:
    """Höflicher HTTP-Client: sequenziell, mit Retry/Backoff und ETag-Cache."""

    def __init__(
        self,
        settings: Settings,
        store: Store,
        http: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.settings = settings
        self.store = store
        self.sleep = sleep
        self.http = http or httpx.Client(
            timeout=httpx.Timeout(settings.http_timeout),
            follow_redirects=True,
            headers={"User-Agent": settings.user_agent, "Accept": "*/*"},
        )
        self.requests = 0
        self.not_modified = 0

    def close(self) -> None:
        try:
            self.http.close()
        except Exception:
            pass

    def _sleep_between(self) -> None:
        if self.settings.fetch_delay > 0:
            self.sleep(self.settings.fetch_delay)

    def get(self, url: str, *, use_cache: bool = True, headers: dict | None = None,
            timeout: float | None = None) -> httpx.Response | object:
        hdrs = dict(headers or {})
        if use_cache:
            cached = self.store.http_cache_get(url)
            if cached:
                if cached.get("etag"):
                    hdrs.setdefault("If-None-Match", cached["etag"])
                if cached.get("last_modified"):
                    hdrs.setdefault("If-Modified-Since", cached["last_modified"])
        last_exc: Exception | None = None
        for attempt in range(4):
            try:
                if timeout is not None:
                    resp = self.http.get(url, headers=hdrs, timeout=timeout)
                else:
                    resp = self.http.get(url, headers=hdrs)
                self.requests += 1
            except httpx.HTTPError as exc:
                last_exc = exc
                delay = min(20.0, 2.0 * (attempt + 1))
                logger.warning("HTTP-Fehler bei %s (%s), Retry in %.0fs", url, exc, delay)
                self.sleep(delay)
                continue
            if resp.status_code == 304:
                self.not_modified += 1
                self._sleep_between()
                return NOT_MODIFIED
            if resp.status_code == 200:
                if use_cache:
                    self.store.http_cache_set(
                        url, resp.headers.get("ETag"), resp.headers.get("Last-Modified")
                    )
                self._sleep_between()
                return resp
            if resp.status_code in (429, 500, 502, 503, 504):
                delay = parse_retry_after(resp.headers.get("Retry-After"), default=5.0 * (attempt + 1))
                logger.warning("HTTP %s bei %s, Retry in %.0fs", resp.status_code, url, delay)
                self.sleep(delay)
                continue
            raise SourceError(f"HTTP {resp.status_code} bei {url}")
        raise SourceError(f"Abruf fehlgeschlagen: {url} ({last_exc or 'HTTP-Fehler'})")

    def get_json(self, url: str, *, use_cache: bool = True, timeout: float | None = None) -> tuple[Any, bool]:
        """Liefert (data, not_modified). Bei 304 ist data None und not_modified True."""
        result = self.get(url, use_cache=use_cache, headers={"Accept": "application/json"}, timeout=timeout)
        if result is NOT_MODIFIED:
            return None, True
        try:
            return result.json(), False
        except (json.JSONDecodeError, ValueError) as exc:
            raise SourceError(f"Ungültiges JSON von {url}: {exc}") from exc

    def get_bytes(self, url: str, *, use_cache: bool = True, timeout: float | None = None) -> tuple[bytes | None, bool]:
        result = self.get(url, use_cache=use_cache, timeout=timeout)
        if result is NOT_MODIFIED:
            return None, True
        return result.content, False


def resolve_product(product_slug: str, group: str | None = None, fallback_name: str | None = None) -> tuple[str, str]:
    """Liefert (deutscher Produktname, Kategorie-Key) für einen Produkt-Slug."""
    slug = (product_slug or "sonstiges").strip().lower()
    name = PRODUCT_NAMES.get(slug) or (fallback_name or slug.replace("-", " ").title())
    category = PRODUCT_CATEGORY_OVERRIDES.get(slug) or GROUP_TO_CATEGORY.get(group or "", "sonstiges")
    if category not in CATEGORY_NAMES:
        category = "sonstiges"
    return name, category


def country_code(country: str | None) -> str | None:
    if not country:
        return None
    c = country.strip().lower()
    if len(c) == 2 and c.isalpha():
        return c.upper()
    return COUNTRY_CODES.get(c, c.upper() if len(c) <= 3 else None)


def make_series(
    *,
    slug: str,
    source_id: str,
    product_slug: str,
    name: str,
    market_slug: str | None = None,
    market_name: str | None = None,
    country: str | None = None,
    region: str | None = None,
    unit: str,
    currency: str = "EUR",
    native_unit: str | None = None,
    quote_key: str | None = None,
    source_url: str | None = None,
    group: str | None = None,
    product_name: str | None = None,
    product_category: str | None = None,
    meta: dict | None = None,
) -> dict:
    pname, pcategory = resolve_product(product_slug, group, fallback_name=product_name)
    return {
        "slug": slug,
        "source_id": source_id,
        "product_slug": product_slug,
        "product_name": product_name or pname,
        "category": product_category or pcategory,
        "market_slug": market_slug,
        "market_name": market_name,
        "country": country,
        "region": region,
        "name": name,
        "unit": unit,
        "currency": currency,
        "native_unit": native_unit,
        "quote_key": quote_key,
        "source_url": source_url,
        "meta": meta or {},
    }


def normalize_quote_unit(unit: str | None, currency: str | None) -> str:
    return normalize_unit(unit, currency or "EUR")
