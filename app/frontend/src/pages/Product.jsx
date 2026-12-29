import { useEffect, useState } from "react";
import { ArrowLeft, ExternalLink, Info, TrendingUp } from "lucide-react";
import { Link, useRouter } from "../router.jsx";
import { useApi } from "../api.js";
import {
  ChangeBadge, EmptyState, ErrorBox, LoadingBlock, SectionHead, SourceBadge, StaleTag, Value,
} from "../components/ui.jsx";
import PriceChart from "../components/PriceChart.jsx";
import ForecastChart from "../components/ForecastChart.jsx";
import { displayUnit, fmtDate, fmtNumber, fmtPct, freqLabel, sourceName, trendClass } from "../format.js";

const RANGES = [
  ["1m", "1M"],
  ["3m", "3M"],
  ["1y", "1J"],
  ["5y", "5J"],
  ["max", "Max"],
];

function ProductForecastCard({ f }) {
  const pts = f.points || [];
  const last = pts[pts.length - 1];
  return (
    <article className="panel forecast-card">
      <div className="fc-head">
        <div>
          <div className="fc-product">{f.product_name}</div>
          <h4>{f.name}</h4>
          <div className="muted small">{f.market_name}</div>
        </div>
        <span className={`freq-badge ${f.frequency}`}>{freqLabel(f.frequency)}</span>
      </div>
      <div className="fc-price-row">
        <Value value={f.last_price} unit={f.unit} size="md" />
        <ChangeBadge changeAbs={null} changePct={f.change_end_pct} unit={f.unit} compact />
      </div>
      <ForecastChart forecast={f} height={112} />
      {last && (
        <div className="fc-band">
          <div>
            <span className="muted small">Prognose {fmtDate(last.period)}</span>
            <strong>{fmtNumber(last.mid)} {displayUnit(f.unit)}</strong>
          </div>
          <div className="fc-range">
            80-%-Band: {fmtNumber(last.low)} – {fmtNumber(last.high)} {displayUnit(f.unit)}
          </div>
        </div>
      )}
      <div className="fc-meta muted small">
        {f.error_1m_pct !== null && f.error_1m_pct !== undefined && (
          <span>Fehler {f.frequency === "weekly" ? "4 Wo." : "1 Mon."}: {fmtPct(f.error_1m_pct)}</span>
        )}
        {f.error_3m_pct !== null && f.error_3m_pct !== undefined && (
          <span> · {f.frequency === "weekly" ? "12 Wo." : "3 Mon."}: {fmtPct(f.error_3m_pct)}</span>
        )}
        {f.tests !== null && f.tests !== undefined && <span> · {f.tests} Tests</span>}
      </div>
    </article>
  );
}

export default function Product({ slug }) {
  const [range, setRange] = useState("1y");
  const [showAllSeries, setShowAllSeries] = useState(false);
  const [onlyFutures, setOnlyFutures] = useState(false);
  const [shownData, setShownData] = useState(null);
  const { path } = useRouter();
  const { data, loading, error, reload } = useApi(`/api/products/${encodeURIComponent(slug)}?range=${range}`);

  // Beim Zeitraumwechsel die bisherige Ansicht stehen lassen (kein Vollflächen-Spinner).
  useEffect(() => {
    if (data) setShownData(data);
  }, [data]);
  const view = data || shownData;

  if (loading && !view) return <LoadingBlock />;
  if (error && !view) {
    const notFound = /nicht gefunden|404/i.test(error);
    return (
      <div className="page">
        <Link to="/preise" className="back-link"><ArrowLeft size={16} aria-hidden="true" /> Alle Preise</Link>
        {notFound ? <EmptyState title="Produkt nicht gefunden" text="Bitte aus der Preisübersicht wählen." /> : <ErrorBox message={error} onRetry={reload} />}
      </div>
    );
  }
  if (!view) return null;

  const { product, primary, chart, series, forecasts } = view;
  const chartSource = chart.source_id || primary.source_id;
  const futuresCount = series.filter((s) => s.is_futures).length;
  const baseSeries = onlyFutures ? series.filter((s) => s.is_futures) : series;
  const visibleSeries = showAllSeries ? baseSeries : baseSeries.slice(0, 12);

  return (
    <div className="page">
      <Link to="/preise" className="back-link"><ArrowLeft size={16} aria-hidden="true" /> Alle Preise</Link>

      <header className="product-head">
        <div className="product-head-main">
          <div className="eyebrow">{product.category_name}</div>
          <h1>{product.name}</h1>
          <div className="product-primary">
            <Value value={primary.value} unit={primary.unit} size="xl" />
            <ChangeBadge
              changeAbs={primary.change_abs}
              changePct={primary.change_pct}
              unit={primary.unit}
              prevDate={primary.prev_date}
            />
            {primary.stale && <StaleTag />}
          </div>
          <div className="product-meta">
            <SourceBadge sourceId={primary.source_id} />
            <span>{primary.market_name}</span>
            <span>·</span>
            <span>Stand {fmtDate(primary.date)}</span>
            {primary.prev_date && <span className="muted">(Vorwert {fmtDate(primary.prev_date)})</span>}
            {primary.yoy_pct !== null && primary.yoy_pct !== undefined && (
              <>
                <span>·</span>
                <span
                  className={`delta ${trendClass(primary.yoy_pct)}`}
                  title={primary.yoy_date ? `Vorjahr: ${fmtNumber(primary.yoy_value)} ${displayUnit(primary.unit)} (${fmtDate(primary.yoy_date)})` : "Veränderung zum Vorjahr"}
                >
                  Vorjahr {fmtPct(primary.yoy_pct)}
                </span>
              </>
            )}
            {primary.source_url && (
              <a href={primary.source_url} target="_blank" rel="noopener noreferrer" className="text-link">
                Quelle <ExternalLink size={13} aria-hidden="true" />
              </a>
            )}
          </div>
          <p className="product-series-name muted">{primary.name}</p>
        </div>
      </header>

      <section className={`panel chart-panel ${loading ? "is-loading" : ""}`} aria-busy={loading ? "true" : undefined}>
        <div className="chart-head">
          <div>
            <h2>Preisverlauf</h2>
            {chart.is_fallback ? (
              <p className="muted small">
                Verlauf aus {chart.series_name} ({sourceName(chartSource)}, {displayUnit(chart.unit)}), da die Leitsorte noch keine eigene Historie hat.
              </p>
            ) : (
              <p className="muted small">{chart.series_name} · {displayUnit(chart.unit)}</p>
            )}
          </div>
          <div className="range-switch" role="group" aria-label="Zeitraum">
            {RANGES.map(([key, label]) => (
              <button
                key={key}
                type="button"
                className={range === key ? "active" : ""}
                aria-pressed={range === key}
                onClick={() => setRange(key)}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
        <PriceChart points={chart.points} unit={chart.unit} />
        <div className="chart-foot muted small">
          {chart.points.length} Datenpunkte · Quelle: {sourceName(chartSource)} · {displayUnit(chart.unit)}
        </div>
      </section>

      {forecasts && forecasts.length > 0 && (
        <section aria-label="Prognosen">
          <SectionHead
            title={`Prognosen für ${product.name}`}
            subtitle="Statistische Preisschätzung mit 80-%-Band – keine Beratung"
          />
          <div className="forecast-grid">
            {forecasts.map((f, i) => (
              <ProductForecastCard key={`${f.series_key}-${f.frequency}-${i}`} f={f} />
            ))}
          </div>
        </section>
      )}

      <section aria-label="Weitere Märkte">
        <SectionHead
          title="Weitere Märkte & Quellen"
          subtitle={onlyFutures
            ? `${baseSeries.length} Terminmarkt-Reihen für ${product.name}`
            : `${series.length} Preisreihen für ${product.name}`}
          action={futuresCount > 0 ? (
            <button
              type="button"
              className={`chip ${onlyFutures ? "active" : ""}`}
              aria-pressed={onlyFutures}
              onClick={() => setOnlyFutures((v) => !v)}
            >
              Terminmärkte ({futuresCount})
            </button>
          ) : null}
        />
        <div className="panel table-wrap">
          <table className="price-table series-table">
            <thead>
              <tr>
                <th>Bezeichnung</th>
                <th>Markt</th>
                <th>Land</th>
                <th className="num">Wert</th>
                <th>Einheit</th>
                <th className="num">Änderung</th>
                <th className="num">Vorjahr</th>
                <th>Stand</th>
                <th>Quelle</th>
              </tr>
            </thead>
            <tbody>
              {visibleSeries.map((s) => (
                <tr key={s.slug} className={s.is_primary ? "primary-row" : ""}>
                  <td>
                    <strong>{s.name}</strong>
                    {s.is_primary && <span className="primary-tag">Leitsorte</span>}
                    {s.is_futures && <span className="futures-tag" title="Börsen-Terminkontrakt">{s.exchange || "Terminmarkt"}</span>}
                  </td>
                  <td>{s.market_name}</td>
                  <td>{s.country || "–"}</td>
                  <td className="num">{fmtNumber(s.value)}</td>
                  <td>{displayUnit(s.unit)}</td>
                  <td className="num">
                    {s.change_pct === null || s.change_pct === undefined ? (
                      <span className="muted">–</span>
                    ) : (
                      <span className={`delta ${s.change_pct > 0 ? "up" : s.change_pct < 0 ? "down" : "flat"}`}>
                        {fmtPct(s.change_pct)}
                      </span>
                    )}
                  </td>
                  <td className="num">
                    {s.yoy_pct === null || s.yoy_pct === undefined ? (
                      <span className="muted">–</span>
                    ) : (
                      <span className={`delta ${trendClass(s.yoy_pct)}`} title={`Vorjahr: ${fmtNumber(s.yoy_value)} ${displayUnit(s.unit)} (${fmtDate(s.yoy_date)})`}>
                        {fmtPct(s.yoy_pct)}
                      </span>
                    )}
                  </td>
                  <td className="nowrap">{fmtDate(s.date)}</td>
                  <td>
                    <div className="cell-source">
                      <SourceBadge sourceId={s.source_id} />
                      {s.stale && <StaleTag />}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {baseSeries.length > 12 && (
          <button type="button" className="btn btn-ghost more-btn" onClick={() => setShowAllSeries((v) => !v)}>
            {showAllSeries ? "Weniger anzeigen" : `Alle ${baseSeries.length} Preisreihen anzeigen`}
          </button>
        )}
      </section>

      <div className="info-box">
        <Info size={17} aria-hidden="true" />
        <div>
          <strong>Hinweis:</strong> Preise werden automatisch aus offenen bzw. amtlichen Quellen übernommen und können sich durch
          Rundung, Handelsstufe (Erzeuger/Großhandel) und Meldetag unterscheiden. Prognosen sind statistische Schätzungen.
          Keine Anlage- oder Handelsberatung. Details unter{" "}
          <Link to="/quellen" className="text-link">Quellen & Methodik</Link>.
        </div>
      </div>
    </div>
  );
}
