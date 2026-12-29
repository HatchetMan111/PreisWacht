import { ExternalLink, Info, TrendingUp } from "lucide-react";
import { useApi } from "../api.js";
import { ErrorBox, LoadingBlock, PageHeader } from "../components/ui.jsx";
import { fmtDate } from "../format.js";

export default function Outlook() {
  const { data, loading, error, reload } = useApi("/api/outlook");

  if (loading && !data) return <LoadingBlock />;
  if (error && !data) return <ErrorBox message={error} onRetry={reload} />;
  if (!data) return null;

  return (
    <div className="page">
      <PageHeader
        eyebrow="Ausblick"
        title="Langfrist-Ausblick"
        subtitle="Projektionen offizieller Institutionen für die kommenden Jahre – bei Annahmen zu Politik, Wetter und Märkten."
      />

      {data.note && (
        <div className="info-box">
          <Info size={17} aria-hidden="true" />
          <div>{data.note}</div>
        </div>
      )}

      <div className="outlook-grid">
        {(data.entries || []).map((e) => (
          <article key={e.id} className="panel outlook-card">
            <div className="oc-head">
              <div className="oc-icon"><TrendingUp size={20} aria-hidden="true" /></div>
              <div>
                <h2>{e.title}</h2>
                <div className="muted small">{e.publisher} · {e.date} · Horizont: {e.horizon}</div>
              </div>
            </div>
            {e.summary && <p className="oc-summary">{e.summary}</p>}
            <div className="oc-facts">
              {(e.facts || []).map((f, i) => (
                <div key={i} className="oc-fact">
                  <span className="oc-label">{f.label}</span>
                  <strong className="oc-value">{f.value}</strong>
                  {f.detail && <span className="muted small">{f.detail}</span>}
                </div>
              ))}
            </div>
            {e.url && (
              <a href={e.url} target="_blank" rel="noopener noreferrer" className="btn btn-outline oc-link">
                Originalquelle öffnen <ExternalLink size={14} aria-hidden="true" />
              </a>
            )}
          </article>
        ))}
      </div>

      <div className="info-box">
        <Info size={17} aria-hidden="true" />
        <div>
          <strong>Hinweis:</strong> Diese Projektionen sind langfristige Trendszenarien, keine kurzfristigen Preisprognosen.
          Die Zahlen sind gerundet aus den Veröffentlichungen übernommen; maßgeblich sind die verlinkten Originalberichte.
          Stand der Kuratierung: {fmtDate(data.as_of)}.
        </div>
      </div>
    </div>
  );
}
