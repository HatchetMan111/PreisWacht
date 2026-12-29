import { useEffect, useMemo, useRef, useState } from "react";
import {
  Compass, Database, LayoutDashboard, ListFilter, Moon, Sun, TrendingUp, WifiOff,
} from "lucide-react";
import { Link, RouterProvider, useRouter } from "./router.jsx";
import { useApi, useOnline } from "./api.js";
import { StatusPill } from "./components/ui.jsx";
import { fmtCount, fmtDateTime } from "./format.js";
import Overview from "./pages/Overview.jsx";
import Prices from "./pages/Prices.jsx";
import Product from "./pages/Product.jsx";
import Forecasts from "./pages/Forecasts.jsx";
import Outlook from "./pages/Outlook.jsx";
import Sources from "./pages/Sources.jsx";

const NAV = [
  { to: "/", label: "Übersicht", icon: LayoutDashboard, match: (p) => p === "/" },
  { to: "/preise", label: "Alle Preise", icon: ListFilter, match: (p) => p === "/preise" || p.startsWith("/produkt/") },
  { to: "/prognosen", label: "Prognosen", icon: TrendingUp, match: (p) => p === "/prognosen" },
  { to: "/ausblick", label: "Ausblick", icon: Compass, match: (p) => p === "/ausblick" },
  { to: "/quellen", label: "Quellen", icon: Database, match: (p) => p === "/quellen" },
];

function useTheme() {
  const [theme, setTheme] = useState(() => {
    try {
      const stored = localStorage.getItem("pw-theme");
      if (stored === "light" || stored === "dark") return stored;
    } catch (e) {
      /* ignore */
    }
    if (typeof window !== "undefined" && window.matchMedia) {
      return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
    }
    return "light";
  });
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try {
      localStorage.setItem("pw-theme", theme);
    } catch (e) {
      /* ignore */
    }
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", theme === "dark" ? "#0f1613" : "#1f7a4d");
  }, [theme]);
  return [theme, setTheme];
}

function Brand({ compact = false }) {
  return (
    <Link to="/" className="brand" aria-label="PreisWacht – zur Übersicht">
      <img src="/favicon.svg" alt="" width="34" height="34" className="brand-mark" />
      <span className="brand-text">
        <strong>PreisWacht</strong>
        {!compact && <span>Agrarpreise & Prognosen</span>}
      </span>
    </Link>
  );
}

function safeDecode(value) {
  try {
    return decodeURIComponent(value);
  } catch (e) {
    return value;
  }
}

function NotFound() {
  return (
    <div className="page">
      <div className="state-block">
        <strong>Seite nicht gefunden</strong>
        <Link to="/" className="btn btn-outline">Zur Übersicht</Link>
      </div>
    </div>
  );
}

function Shell() {
  const { path } = useRouter();
  const pathname = path.split("?")[0];
  const [theme, setTheme] = useTheme();
  const online = useOnline();
  const meta = useApi("/api/meta");
  const reloadMetaRef = useRef(meta.reload);
  reloadMetaRef.current = meta.reload;

  // Meta regelmäßig und beim Zurückkehren in den Tab aktualisieren (Datenstand/Status).
  useEffect(() => {
    const tick = () => reloadMetaRef.current();
    const timer = window.setInterval(tick, 5 * 60 * 1000);
    const onVisible = () => {
      if (document.visibilityState === "visible") tick();
    };
    document.addEventListener("visibilitychange", onVisible);
    window.addEventListener("online", tick);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisible);
      window.removeEventListener("online", tick);
    };
  }, []);

  const status = useMemo(() => {
    if (!online) return { key: "stale", label: "Offline" };
    const sources = meta.data?.sources || [];
    if (!sources.length) return { key: "pending", label: "Lade Status …" };
    if (sources.some((s) => s.status === "error")) return { key: "error", label: "Quellenfehler" };
    if (sources.some((s) => s.status === "stale")) return { key: "stale", label: "Teilweise veraltet" };
    if (sources.some((s) => s.status === "pending")) return { key: "pending", label: "Daten werden geladen" };
    return { key: "ok", label: "Daten aktuell" };
  }, [meta.data, online]);

  const lastSuccess = useMemo(() => {
    const times = (meta.data?.sources || []).map((s) => s.last_success_unix || 0);
    return times.length ? Math.max(...times) : 0;
  }, [meta.data]);

  let page;
  if (pathname === "/") page = <Overview />;
  else if (pathname === "/preise") page = <Prices />;
  else if (pathname.startsWith("/produkt/")) {
    const slug = safeDecode(pathname.slice("/produkt/".length).replace(/\/+$/, ""));
    page = <Product slug={slug} key={slug} />;
  } else if (pathname === "/prognosen") page = <Forecasts />;
  else if (pathname === "/ausblick") page = <Outlook />;
  else if (pathname === "/quellen") page = <Sources />;
  else page = <NotFound />;

  const ThemeIcon = theme === "dark" ? Sun : Moon;
  const themeBtn = (
    <button
      type="button"
      className="icon-btn theme-btn"
      aria-label={theme === "dark" ? "Helles Design aktivieren" : "Dunkles Design aktivieren"}
      title={theme === "dark" ? "Helles Design" : "Dunkles Design"}
      onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
    >
      <ThemeIcon size={18} aria-hidden="true" />
    </button>
  );

  return (
    <div className="app">
      <a href="#main" className="skip-link">Zum Inhalt springen</a>
      <aside className="sidebar">
        <Brand />
        <nav className="side-nav" aria-label="Hauptnavigation">
          {NAV.map((item) => {
            const Icon = item.icon;
            const active = item.match(pathname);
            return (
              <Link key={item.to} to={item.to} className={`nav-item ${active ? "active" : ""}`} aria-current={active ? "page" : undefined}>
                <Icon size={18} aria-hidden="true" />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>
        <div className="sidebar-spacer" />
        <div className="side-status panel">
          <div className="ss-top">
            <StatusPill status={status.key} label={status.label} />
            {themeBtn}
          </div>
          <div className="ss-meta">
            <span>Stand: {lastSuccess ? fmtDateTime(lastSuccess) : "–"}</span>
            <span>{meta.data?.counts ? `${fmtCount(meta.data.counts.products)} Produkte · ${fmtCount(meta.data.counts.series)} Reihen` : ""}</span>
            {meta.data?.version && <span className="muted">Version {meta.data.version}</span>}
          </div>
        </div>
      </aside>

      <div className="content-col">
        <div className="mobile-top">
          <Brand compact />
          <div className="mt-actions">
            <StatusPill status={status.key} label={status.label} />
            {themeBtn}
          </div>
        </div>

        {!online && (
          <div className="offline-banner" role="status">
            <WifiOff size={16} aria-hidden="true" />
            Offline – letzter zwischengespeicherter Stand wird angezeigt.
          </div>
        )}

        <main className="main" id="main">
          <div className="top-strip">
            <div className="top-strip-status">
              <StatusPill status={status.key} label={status.label} />
              <span className="muted small">Letzte Aktualisierung: {lastSuccess ? fmtDateTime(lastSuccess) : "–"}</span>
            </div>
            <div className="top-strip-links">
              <a href="/api/export.csv" className="text-link small" download>CSV</a>
              <Link to="/quellen" className="text-link small">Quellen</Link>
            </div>
          </div>

          {page}

          <footer className="app-footer">
            <div>
              <strong>PreisWacht</strong> · Agrarpreise & Prognosen · Version {meta.data?.version || "1.1.0"}
            </div>
            <div className="muted small">
              Daten: Husfarm (CC BY 4.0), EU Agri-food Data Portal, VEZG, World Bank Pink Sheet. Keine Anlage- oder Handelsberatung.
            </div>
          </footer>
        </main>

        <nav className="bottom-nav" aria-label="Navigation">
          {NAV.map((item) => {
            const Icon = item.icon;
            const active = item.match(pathname);
            return (
              <Link key={item.to} to={item.to} className={`bn-item ${active ? "active" : ""}`} aria-current={active ? "page" : undefined}>
                <Icon size={21} aria-hidden="true" />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>
      </div>
    </div>
  );
}

export default function App() {
  return (
    <RouterProvider>
      <Shell />
    </RouterProvider>
  );
}
