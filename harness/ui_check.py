#!/usr/bin/env python3
"""UI-, PWA- und Offline-Prüfung für PreisWacht (Playwright/Chromium).

Aufruf:
    python3 harness/ui_check.py --base http://10.120.x.y:8850 \
        [--localhost-base http://localhost:8850] [--shots /tmp/preiswacht-shots] \
        [--save-previews docs]

Prüft:
  * alle Routen (Übersicht, Alle Preise, Produktdetail, Prognosen, Ausblick, Quellen)
  * Desktop/Tablet 768–1920 px: kein horizontales Scrollen, keine Überläufer, :focus-visible
  * Mobile 320–430 px: kein horizontales Scrollen, keine Überläufer, Inputs >= 16 px,
    Touch-Ziele >= 40 px
  * PWA: Manifest (Name, start_url, standalone, Icons 192/512/maskable), Icons 200,
    apple-touch/theme-color/viewport-fit, Service Worker (über --localhost-base)
  * Offline (über --localhost-base): Reload ohne Netz zeigt die App-Shell mit Datenstand
  * Browser-Konsole: keine JS-Fehler, keine 404-Assets
  * Screenshots inkl. docs/preview.png (1440x900) und docs/preview-mobile.png (390x844)
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

MOBILE_WIDTHS = [320, 360, 375, 390, 414, 430]
DESKTOP_WIDTHS = [768, 1024, 1280, 1440, 1920]
ROUTES = ["/", "/preise", "/produkt/wheat", "/produkt/pork", "/prognosen", "/ausblick", "/quellen"]

passed = 0
failed = 0
warned = 0


def warn(name: str, detail: str = "") -> None:
    global warned
    warned += 1
    print(f"WARN (Hinweis): {name}" + (f" – {detail}" if detail else ""))


def check(name: str, cond: bool, detail: str = "") -> bool:
    global passed, failed
    if cond:
        passed += 1
        print(f"PASS: {name}")
    else:
        failed += 1
        print(f"FAIL: {name}" + (f" – {detail}" if detail else ""))
    return cond


def http_status(url: str) -> tuple[int, str]:
    req = urllib.request.Request(url, headers={"User-Agent": "preiswacht-ui-check"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, r.headers.get("content-type", "")
    except Exception as e:  # noqa: BLE001
        return 0, str(e)


def http_json(url: str):
    with urllib.request.urlopen(url, timeout=15) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def wait_ready(page, timeout_ms: int = 15000) -> None:
    page.wait_for_load_state("domcontentloaded")
    try:
        page.wait_for_load_state("networkidle", timeout=timeout_ms)
    except Exception:  # noqa: BLE001
        pass
    page.wait_for_timeout(450)


OVERFLOW_JS = """() => {
    const vw = window.innerWidth;
    const bad = [];
    const scroller = (el) => {
      let n = el;
      while (n && n !== document.documentElement) {
        const s = getComputedStyle(n);
        if ((s.overflowX === 'auto' || s.overflowX === 'scroll') && n.scrollWidth > n.clientWidth + 2) return true;
        n = n.parentElement;
      }
      return false;
    };
    for (const el of document.querySelectorAll('body *')) {
      const r = el.getBoundingClientRect();
      if (r.width === 0 && r.height === 0) continue;
      if (r.right > vw + 0.5 || r.left < -0.5) {
        const s = getComputedStyle(el);
        if (s.visibility === 'hidden' || s.display === 'none') continue;
        if (scroller(el)) continue;
        bad.push((el.tagName || '?') + '.' + (el.className || '').toString().slice(0, 40) + ' [' + Math.round(r.left) + '..' + Math.round(r.right) + ']');
        if (bad.length >= 6) break;
      }
    }
    return bad;
}"""

SMALL_INPUTS_JS = """() => {
    const out = [];
    for (const el of document.querySelectorAll('input, select, textarea')) {
      const r = el.getBoundingClientRect();
      const s = getComputedStyle(el);
      if (r.width === 0 || r.height === 0 || s.visibility === 'hidden') continue;
      const fs = parseFloat(s.fontSize || '0');
      if (fs < 16) out.push((el.tagName || '?') + ' font=' + fs);
    }
    return out;
}"""

SMALL_TARGETS_JS = """() => {
    const out = [];
    for (const el of document.querySelectorAll('button, a, [role="button"]')) {
      const r = el.getBoundingClientRect();
      const s = getComputedStyle(el);
      if (r.width === 0 || r.height === 0 || s.visibility === 'hidden') continue;
      if (r.height < 40) out.push((el.tagName || '?') + ' "' + (el.textContent || '').trim().slice(0, 24) + '" h=' + Math.round(r.height));
    }
    return out.slice(0, 10);
}"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True, help="LAN-URL der PreisWacht-UI, z. B. http://10.120.x.y:8850")
    ap.add_argument("--localhost-base", default="", help="optional: gleiche UI über localhost-Tunnel (für Service Worker/Offline)")
    ap.add_argument("--shots", default="/tmp/preiswacht-ui-shots")
    ap.add_argument("--save-previews", default="")
    args = ap.parse_args()

    base = args.base.rstrip("/")
    shots = Path(args.shots)
    shots.mkdir(parents=True, exist_ok=True)
    previews = Path(args.save_previews) if args.save_previews else None

    # ── PWA per HTTP ─────────────────────────────────────────────────────────
    print("== PWA-Bausteine (HTTP) ==")
    man = None
    try:
        man = http_json(base + "/manifest.webmanifest")
    except Exception as e:  # noqa: BLE001
        check("Manifest /manifest.webmanifest ladbar", False, str(e))
    if man:
        check("Manifest: name/short_name vorhanden", bool(man.get("name") and man.get("short_name")), str(man)[:120])
        check("Manifest: display=standalone", man.get("display") == "standalone", str(man.get("display")))
        check("Manifest: start_url + scope", bool(man.get("start_url")) and bool(man.get("scope")))
        check("Manifest: theme_color/background_color", bool(man.get("theme_color") and man.get("background_color")))
        icons = man.get("icons") or []
        sizes = {(i.get("sizes"), i.get("purpose", "any")) for i in icons}
        check("Manifest: Icon 192x192", any(s[0] == "192x192" for s in sizes), str(sizes))
        check("Manifest: Icon 512x512", any(s[0] == "512x512" for s in sizes), str(sizes))
        check("Manifest: maskable Icon 512x512", any(s[0] == "512x512" and s[1] == "maskable" for s in sizes), str(sizes))
        for icon in icons:
            src = icon.get("src", "")
            if not src:
                continue
            code, _ = http_status(base + src)
            check(f"Icon {src} erreichbar (HTTP 200)", code == 200, f"HTTP {code}")
    for path in ("/sw.js", "/icons/icon-192.png", "/icons/icon-512.png", "/favicon.svg"):
        code, ctype = http_status(base + path)
        check(f"{path} → 200", code == 200, f"HTTP {code} ({ctype})")
    code, _ = http_status(base + "/api/health")
    check("/api/health → 200", code == 200, f"HTTP {code}")

    with sync_playwright() as p:
        browser = p.chromium.launch()

        # ── Desktop 1440: alle Routen, Konsole, Theme, Fokus, Preview ───────
        print("== Desktop 1440 px ==")
        ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        page = ctx.new_page()
        console_errors: list[str] = []
        failed_requests: list[str] = []
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: console_errors.append("PAGEERROR " + str(e)))
        page.on("response", lambda r: failed_requests.append(f"{r.status} {r.url}") if r.status >= 400 else None)
        for route in ROUTES:
            page.goto(base + route, wait_until="domcontentloaded", timeout=30000)
            wait_ready(page)
            title = page.title()
            h1 = page.evaluate("() => { const h = document.querySelector('h1'); return h ? h.innerText.trim() : ''; }")
            check(f"1440 {route}: UI lädt (Titel + H1)", bool(title) and bool(h1), f"{title} / {h1}")
            sw = page.evaluate("() => ({doc: document.documentElement.scrollWidth, win: window.innerWidth})")
            check(f"1440 {route}: kein horizontales Scrollen", sw["doc"] <= sw["win"] + 1, str(sw))
            bad = page.evaluate(OVERFLOW_JS)
            check(f"1440 {route}: keine Überläufer", len(bad) == 0, "; ".join(bad[:3]))
            if route == "/":
                has_manifest_link = page.evaluate("() => !!document.querySelector('link[rel=\"manifest\"]')")
                check("HTML verlinkt Manifest", has_manifest_link)
                vf = page.evaluate("() => { const m=document.querySelector('meta[name=viewport]'); return m ? m.content : ''; }")
                check("viewport-fit=cover gesetzt", "viewport-fit=cover" in vf, vf)
                theme = page.evaluate("() => { const m=document.querySelector('meta[name=theme-color]'); return m ? m.content : ''; }")
                check("theme-color Meta vorhanden", bool(theme), theme)
                if previews:
                    previews.mkdir(parents=True, exist_ok=True)
                    page.screenshot(path=str(previews / "preview.png"), full_page=False)
                    print(f"(Vorschaubild gespeichert: {previews / 'preview.png'})")
                # Theme-Umschalter
                before = page.evaluate("() => document.documentElement.dataset.theme")
                page.click("button.theme-btn")
                after = page.evaluate("() => document.documentElement.dataset.theme")
                check("Theme-Umschalter wechselt Hell/Dunkel", before != after and after in {"light", "dark"}, f"{before}→{after}")
                page.click("button.theme-btn")
                back = page.evaluate("() => document.documentElement.dataset.theme")
                check("Theme-Umschalter kehrt zurück", back == before, f"{after}→{back}")
                page.keyboard.press("Tab")
                page.keyboard.press("Tab")
                fv = page.evaluate("() => { const el=document.activeElement; if(!el) return ''; const s=getComputedStyle(el); return (s.outlineStyle !== 'none' && parseFloat(s.outlineWidth||'0') > 0) ? 'ok' : (s.boxShadow !== 'none' ? 'ok' : ''); }")
                check(":focus-visible sichtbar (Tab)", fv == "ok", fv)
            page.screenshot(path=str(shots / f"desktop-{route.strip('/').replace('/', '-') or 'home'}.png"))
        check("keine JS-Konsolenfehler (Desktop)", len(console_errors) == 0, "; ".join(console_errors[:3]))
        check("keine 404/5xx-Antworten (Desktop)", len(failed_requests) == 0, "; ".join(failed_requests[:4]))
        ctx.close()

        # ── Interaktion: Suche, Filter, Favorit, Detail-Zeitraum ────────────
        print("== Interaktion (Desktop) ==")
        ctx = browser.new_context(viewport={"width": 1280, "height": 900})
        page = ctx.new_page()
        page.goto(base + "/preise", wait_until="domcontentloaded", timeout=30000)
        wait_ready(page)
        page.fill("input[type=search]", "raps")
        page.wait_for_timeout(500)
        txt = page.evaluate("() => document.body.innerText")
        check("Suche 'raps' filtert Liste", "Raps" in txt and "Schweinefleisch" not in txt.split("Raps")[0][-500:], txt[:80])
        page.fill("input[type=search]", "")
        page.wait_for_timeout(400)
        page.click("button.chip:has-text('Milch & Eier')")
        page.wait_for_timeout(500)
        url = page.url
        check("Kategorie-Chip setzt ?category= und filtert", "category=milch" in url and "Milch" in page.evaluate("() => document.body.innerText"), url)
        page.goto(base + "/", wait_until="domcontentloaded", timeout=30000)
        wait_ready(page)
        page.goto(base + "/produkt/wheat", wait_until="domcontentloaded", timeout=30000)
        wait_ready(page)
        page.click(".range-switch button:has-text('5J')")
        page.wait_for_timeout(700)
        pressed = page.evaluate("() => { const b=[...document.querySelectorAll('.range-switch button')].find(x=>x.textContent.trim()==='5J'); return !!b && b.getAttribute('aria-pressed')==='true'; }")
        check("Zeitraumwechsel 5J lädt Chart", pressed and page.locator("svg.price-chart").count() >= 1)
        ctx.close()

        # ── Desktop/Tablet-Breiten: alle Routen ──────────────────────────────
        print("== Breiten-Check Desktop/Tablet ==")
        for w in DESKTOP_WIDTHS:
            ctx = browser.new_context(viewport={"width": w, "height": 900})
            pg = ctx.new_page()
            for route in ROUTES:
                pg.goto(base + route, wait_until="domcontentloaded", timeout=30000)
                wait_ready(pg)
                sw = pg.evaluate("() => ({doc: document.documentElement.scrollWidth, win: window.innerWidth})")
                check(f"{w}px {route}: kein horizontales Scrollen", sw["doc"] <= sw["win"] + 1, str(sw))
                bad = pg.evaluate(OVERFLOW_JS)
                check(f"{w}px {route}: keine Überläufer", len(bad) == 0, "; ".join(bad[:3]))
                if route == "/" and w in (768, 1920):
                    pg.screenshot(path=str(shots / f"desktop-{w}.png"))
            ctx.close()

        # ── Mobile ───────────────────────────────────────────────────────────
        print("== Mobile 320–430 px ==")
        for w in MOBILE_WIDTHS:
            ctx = browser.new_context(
                viewport={"width": w, "height": 844},
                is_mobile=True,
                has_touch=True,
                device_scale_factor=2,
            )
            pg = ctx.new_page()
            for route in ROUTES:
                pg.goto(base + route, wait_until="domcontentloaded", timeout=30000)
                wait_ready(pg)
                dims = pg.evaluate("() => ({doc: document.documentElement.scrollWidth, body: document.body.scrollWidth, win: window.innerWidth})")
                check(f"{w}px {route}: kein horizontales Scrollen", dims["doc"] <= dims["win"] + 1 and dims["body"] <= dims["win"] + 1, str(dims))
                bad = pg.evaluate(OVERFLOW_JS)
                check(f"{w}px {route}: keine Überläufer", len(bad) == 0, "; ".join(bad[:3]))
                si = pg.evaluate(SMALL_INPUTS_JS)
                if si:
                    check(f"{w}px {route}: Inputs >= 16px", False, "; ".join(si[:4]))
                elif route == "/preise":
                    check(f"{w}px {route}: Inputs >= 16px", True)
                if route == "/":
                    st = pg.evaluate(SMALL_TARGETS_JS)
                    # Inline-Textlinks (Quellen, CSV) und Breadcrumb sind Ausnahmen; Bedienelemente >= 40px
                    unknown = [x for x in st if not (x.startswith("A ") and "h=" in x and int(x.rsplit("h=", 1)[1]) >= 24)]
                    check(f"{w}px Touch-Ziele >= 40px (Bedienelemente)", len(unknown) == 0, "; ".join(unknown[:5]))
                    if st:
                        warn(f"{w}px: {len(st)} kleine Inline-Links (<40px) – Textlinks, keine Buttons", "; ".join(st[:3]))
                if route == "/":
                    pg.screenshot(path=str(shots / f"mobile-{w}-home.png"))
                if route == "/preise" and w in (320, 390, 430):
                    pg.screenshot(path=str(shots / f"mobile-{w}-preise.png"))
                if route == "/produkt/wheat" and w == 390:
                    pg.screenshot(path=str(shots / f"mobile-390-produkt.png"))
                if route == "/" and w == 390 and previews:
                    pg.screenshot(path=str(previews / "preview-mobile.png"))
                    print(f"(Mobiles Vorschaubild gespeichert: {previews / 'preview-mobile.png'})")
            ctx.close()

        # ── Service Worker + Offline über localhost ─────────────────────────
        if args.localhost_base:
            lb = args.localhost_base.rstrip("/")
            print("== Service Worker + Offline (localhost) ==")
            ctx = browser.new_context(viewport={"width": 390, "height": 844})
            pg = ctx.new_page()
            pg.goto(lb + "/", wait_until="domcontentloaded", timeout=30000)
            wait_ready(pg, timeout_ms=20000)
            try:
                pg.evaluate("() => navigator.serviceWorker.ready.then(() => true)")
                controlled = pg.evaluate("() => !!navigator.serviceWorker.controller")
                if not controlled:
                    pg.reload(wait_until="domcontentloaded", timeout=20000)
                    wait_ready(pg, timeout_ms=20000)
                    controlled = pg.evaluate("() => !!navigator.serviceWorker.controller")
                check("Service Worker registriert & aktiv", bool(controlled))
            except Exception as e:  # noqa: BLE001
                check("Service Worker registriert & aktiv", False, str(e))
            pg.wait_for_timeout(1500)
            # Auch /prognosen einmal online laden, damit API-Snapshot im Cache liegt
            pg.goto(lb + "/prognosen", wait_until="domcontentloaded", timeout=30000)
            wait_ready(pg)
            pg.goto(lb + "/", wait_until="domcontentloaded", timeout=30000)
            wait_ready(pg)
            pg.wait_for_timeout(800)
            ctx.set_offline(True)
            try:
                pg.reload(wait_until="domcontentloaded", timeout=20000)
                pg.wait_for_timeout(1800)
                offline_text = pg.evaluate("() => (document.body && document.body.innerText || '').trim()")
                check("Offline-Reload zeigt App-Shell", "PreisWacht" in offline_text and len(offline_text) > 200, offline_text[:80])
                check("Offline: Banner 'Offline' sichtbar", "Offline" in offline_text)
                cached = pg.evaluate("""() => {
                    const card = [...document.querySelectorAll('.kpi-card')].find((c) => (c.textContent || '').includes('Weizen'));
                    if (!card) return null;
                    const v = card.querySelector('.value-num');
                    const s = card.querySelector('.kpi-sub');
                    return { value: v ? v.textContent.trim() : '', sub: s ? s.textContent.trim() : '' };
                }""")
                check("Offline: zwischengespeicherter Weizen-Preis sichtbar", bool(cached and cached["value"] and "," in cached["value"] and "EU-Preismeldungen" in cached["sub"]), str(cached))
                pg.wait_for_timeout(300)
                pg.screenshot(path=str(shots / "offline-390.png"))
            except Exception as e:  # noqa: BLE001
                check("Offline-Reload zeigt App-Shell", False, str(e))
            ctx.set_offline(False)
            ctx.close()

        browser.close()

    print(f"\nErgebnis: {passed} bestanden, {failed} fehlgeschlagen, {warned} Hinweise")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
