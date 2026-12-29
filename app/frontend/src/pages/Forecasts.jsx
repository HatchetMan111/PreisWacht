import { useMemo, useState } from "react";
import { ExternalLink, Info, Search, TrendingUp, X } from "lucide-react";
import { useApi } from "../api.js";
import { Link } from "../router.jsx";
import {
  ChangeBadge, EmptyState, ErrorBox, LoadingBlock, PageHeader, SectionHead, Value,
} from "../components/ui.jsx";
import ForecastChart from "../components/ForecastChart.jsx";
import { displayUnit, fmtDate, fmtNumber, fmtPct, freqLabel } from "../format.js";

function BacktestStats({ meta }) {
  if (!meta) return null;
  const weekly = meta.backtest?.published || {};
  const monthly = meta.backtest_monthly?.published || {};
  const w4 = weekly["4"] || weekly["12"];
  const m3 = monthly["3"] || monthly["1"];
  return (
    <div className="method-stats">
      {w4 && (
        <div className="stat-card">
          <span className="stat-label">Wochenprognose (Backtest)</span>
          <strong>{fmtPct(w4.model)} Mittlerer Fehler</strong>
          <span className="muted small">naiv: {fmtPct(w4.naive)} · {w4.better} % besser · n={w4.n}</span>
        </div>
      )}
      {m3 && (
        <div className="stat-card">
          <span className="stat-label">Monatsprognose (Backtest)</span>
          <strong>{fmtPct(m3.model)} Mittlerer Fehler</strong>
          <span className="muted small">naiv: {fmtPct(m3.naive)} · {m3.better} % besser · n={m3.n}</span>
        </div>
      )}
      {meta.record?.["4"]?.in80 && (
        <div className="stat-card">
          <span className="stat-label">80-%-Band (4 Wochen)</span>
          <strong>{Math.round(meta.record["4"].in80)} % im Band</strong>
          <span className="muted small">n={meta.record["4"].n} historische Prognosen</span>
        </div>
      )}
    </div>
  );
}

function ForecastCard({ f }) {
  const pts = f.points || [];
  const last = pts[pts.length - 1];
  return (
    <article className="panel forecast-card">
      <div className="fc-head">
        <div>
          <div className="fc-product">{f.product_name}</div>
          <h3>{f.name}</h3>
          <div className="muted small">{f.market_name} · {f.country || ""}</div>
        </div>
        <span className={`freq-badge ${f.frequency}`}>{freqLabel(f.frequency)}</span>
      </div>
      <div className="fc-price-row">
        <div>
          <span className="muted small">Letzter Preis</span>
          <Value value={f.last_price} unit={f.unit} size="md" />
        </div>
        <div className="fc-change">
          <span className="muted small">Prognose bis Ende</span>
          <ChangeBadge changePct={f.change_end_pct} unit={f.unit} compact />
        </div>
      </div>
      <ForecastChart forecast={f} height={120} />
      {last && (
        <div className="fc-band">
          <div>
            <span className="muted small">Ziel {fmtDate(last.period)}</span>
            <strong>{fmtNumber(last.mid)} {displayUnit(f.unit)}</strong>
          </div>
          <div className="fc-range">
            80-%-Band: {fmtNumber(last.low)} – {fmtNumber(last.high)} {displayUnit(f.unit)}
          </div>
        </div>
      )}
      <div className="fc-meta muted small">
        {pts.length} Perioden
        {f.error_1m_pct !== null && f.error_1m_pct !== undefined && (
          <span> · Fehler {f.frequency === "weekly" ? "4 Wo." : "1 Mon."}: {fmtPct(f.error_1m_pct)}</span>
        )}
        {f.error_3m_pct !== null && f.error_3m_pct !== undefined && (
          <span> · {f.frequency === "weekly" ? "12 Wo." : "3 Mon."}: {fmtPct(f.error_3m_pct)}</span>
        )}
        {f.tests !== null && f.tests !== undefined && <span> · {f.tests} Tests</span>}
      </div>
    </article>
  );
}

export default function Forecasts() {
  const { data, loading, error, reload } = useApi("/api/forecasts");
  const [q, setQ] = useState("");
  const [freq, setFreq] = useState("");
  const [category, setCategory] = useState("");

  const categories = useMemo(() => {
    const map = new Map();
    for (const f of data?.forecasts || []) {
      if (!f.category) continue;
      const prev = map.get(f.category);
      map.set(f.category, {
        key: f.category,
        name: f.category_name || prev?.name || f.category,
        count: (prev?.count || 0) + 1,
      });
    }
    return [...map.values()].sort((a, b) => b.count - a.count || a.name.localeCompare(b.name, "de"));
  }, [data]);

  const items = useMemo(() => {
    let list = data?.forecasts || [];
    if (freq) list = list.filter((f) => f.frequency === freq);
    if (category) list = list.filter((f) => f.category === category);
    if (q.trim()) {
      const ql = q.trim().toLowerCase();
      list = list.filter((f) =>
        `${f.name} ${f.product_name} ${f.market_name}`.toLowerCase().includes(ql)
      );
    }
    return list;
  }, [data, q, freq, category]);

  if (loading && !data) return <LoadingBlock />;
  if (error && !data) return <ErrorBox message={error} onRetry={reload} />;

  const meta = data?.forecast_meta || {};

  return (
    <div className="page">
      <PageHeader
        eyebrow="Prognosen"
        title="Preisprognosen"
        subtitle="Statistische Preisschätzungen für ausgewählte Märkte – von Husfarm (CC BY 4.0) auf Basis saisonaler Muster mit 80-%-Band."
      />

      <div className="panel method-panel">
        <div className="method-head">
          <TrendingUp size={20} aria-hidden="true" />
          <div>
            <h2>Wie die Prognosen funktionieren</h2>
            <p className="muted small">
              Die Prognosewerte werden nicht von uns erstellt, sondern von Husfarm aus historischen Preisreihen abgeleitet
              (Median der Vorjahresveränderungen, gebremst und nur freigegeben, wenn das Modell im Backtest besser ist als
              „Preis bleibt gleich“). Sie berücksichtigen keine Wetter-, Ernte-, Politik- oder Tierseuchenereignisse.
              Jede Prognose zeigt ein 80-%-Band aus der historischen Fehlerverteilung.
            </p>
          </div>
        </div>
        <BacktestStats meta={meta} />
        {meta.method && (
          <div className="method-links">
            <a href={meta.method} target="_blank" rel="noopener noreferrer" className="text-link">
              Methodik bei Husfarm <ExternalLink size={13} aria-hidden="true" />
            </a>
            {meta.accuracy && (
              <a href={meta.accuracy} target="_blank" rel="noopener noreferrer" className="text-link">
                Trefferquoten <ExternalLink size={13} aria-hidden="true" />
              </a>
            )}
            <span className="muted small">Stand: {meta.as_of || "–"} · {meta.count || 0} Wochen- und {meta.count_monthly || 0} Monatsprognosen verfügbar</span>
          </div>
        )}
      </div>

      <div className="filter-bar panel">
        <div className="search-field">
          <Search size={17} aria-hidden="true" />
          <input
            type="search"
            placeholder="Prognose, Produkt oder Markt suchen …"
            aria-label="Prognosen durchsuchen"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
          {q && (
            <button type="button" className="icon-btn" aria-label="Suche löschen" onClick={() => setQ("")}>
              <X size={16} aria-hidden="true" />
            </button>
          )}
        </div>
        <div className="filter-row">
          <div className="chip-scroller">
            <button type="button" className={`chip ${freq === "" ? "active" : ""}`} onClick={() => setFreq("")}>Alle</button>
            <button type="button" className={`chip ${freq === "weekly" ? "active" : ""}`} onClick={() => setFreq("weekly")}>Wöchentlich</button>
            <button type="button" className={`chip ${freq === "monthly" ? "active" : ""}`} onClick={() => setFreq("monthly")}>Monatlich</button>
          </div>
          <label className="sort-label">
            <span className="sr-only">Kategorie</span>
            <select value={category} onChange={(e) => setCategory(e.target.value)} aria-label="Kategorie">
              <option value="">Alle Kategorien</option>
              {categories.map((c) => (
                <option key={c.key} value={c.key}>{c.name} ({c.count})</option>
              ))}
            </select>
          </label>
        </div>
      </div>

      <div className="result-count muted">{items.length} Prognosen</div>

      {items.length === 0 ? (
        <div className="empty-stack">
          <EmptyState title="Keine Prognosen gefunden" text="Filter oder Suche anpassen." />
          {(q || freq || category) && (
            <button type="button" className="btn btn-outline" onClick={() => { setQ(""); setFreq(""); setCategory(""); }}>
              Filter zurücksetzen
            </button>
          )}
        </div>
      ) : (
        <div className="forecast-grid">
          {items.map((f, i) => (
            <ForecastCard key={`${f.series_key}-${f.frequency}-${i}`} f={f} />
          ))}
        </div>
      )}

      <div className="info-box">
        <Info size={17} aria-hidden="true" />
        <div>
          <strong>Wichtig:</strong> Prognosen sind statistische Schätzungen mit Unsicherheitsband – keine Garantie und keine
          Anlage- oder Handelsberatung. Langfristige Projektionen findest du unter{" "}
          <Link to="/ausblick" className="text-link">Ausblick</Link>.
        </div>
      </div>
    </div>
  );
}
