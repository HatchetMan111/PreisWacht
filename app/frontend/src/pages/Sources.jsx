import { ExternalLink, Info, RefreshCw } from "lucide-react";
import { useApi } from "../api.js";
import { ErrorBox, LoadingBlock, PageHeader, SourceBadge, StatusPill } from "../components/ui.jsx";
import { fmtCount, fmtDate, fmtDateTime, relTime } from "../format.js";

export default function Sources() {
  const { data, loading, error, reload } = useApi("/api/sources");
  const meta = useApi("/api/meta");

  if (loading && !data) return <LoadingBlock />;
  if (error && !data) return <ErrorBox message={error} onRetry={reload} />;
  if (!data) return null;

  const version = meta.data?.version;

  return (
    <div className="page">
      <PageHeader
        eyebrow="Quellen"
        title="Quellen, Methodik & Datenstand"
        subtitle={`Alle Preise stammen aus offenen oder amtlichen Quellen. Version ${version || "–"} – automatische Aktualisierung im Hintergrund.`}
        actions={
          <button type="button" className="btn btn-outline" onClick={() => { reload(); meta.reload(); }}>
            <RefreshCw size={16} aria-hidden="true" /> Status aktualisieren
          </button>
        }
      />

      <div className="source-grid">
        {(data.sources || []).map((s) => (
          <article key={s.id} className="panel source-card">
            <div className="sc-head">
              <div>
                <h2>{s.name}</h2>
                <div className="muted small">{s.license || "–"}</div>
              </div>
              <StatusPill status={s.status} />
            </div>
            {s.description && <p className="sc-desc">{s.description}</p>}
            <div className="sc-meta">
              <div>
                <span className="muted small">Letzter erfolgreicher Abruf</span>
                <strong>{s.last_success_unix ? `${fmtDateTime(s.last_success_unix)} (${relTime(s.last_success_unix)})` : "–"}</strong>
              </div>
              <div>
                <span className="muted small">{s.id === "ecb_fx" ? "Referenzkurse" : "Datenbestand"}</span>
                <strong>
                  {s.id === "ecb_fx"
                    ? (s.fx_date ? `Kurse vom ${fmtDate(s.fx_date)} · ${fmtCount(s.fx_count)} Währungen` : "Noch keine Kurse")
                    : `${fmtCount(s.total_observations)} Werte · ${fmtCount(s.total_series)} Reihen`}
                </strong>
              </div>
            </div>
            <div className="muted small">
              Letzter Abruf: {fmtCount(s.last_count ?? 0)} neue bzw. aktualisierte Werte
            </div>
            {s.last_error && (
              <div className="sc-error">
                <strong>Letzter Fehler:</strong> {s.last_error}
              </div>
            )}
            <div className="sc-foot">
              {s.url && (
                <a href={s.url} target="_blank" rel="noopener noreferrer" className="text-link">
                  Quelle öffnen <ExternalLink size={13} aria-hidden="true" />
                </a>
              )}
              {s.attribution && <span className="muted small">Attribution: {s.attribution}</span>}
            </div>
          </article>
        ))}
      </div>

      <section aria-label="Abrufprotokoll">
        <div className="section-head">
          <div>
            <h2>Letzte Abrufe</h2>
            <p className="section-sub">Automatische Aktualisierung im Hintergrund; Fehler werden isoliert und angezeigt.</p>
          </div>
        </div>
        <div className="panel table-wrap">
          <table className="price-table">
            <thead>
              <tr>
                <th>Zeit</th>
                <th>Quelle</th>
                <th>Status</th>
                <th className="num">Werte</th>
                <th>Hinweise</th>
              </tr>
            </thead>
            <tbody>
              {(data.fetch_runs || []).map((r) => (
                <tr key={r.id}>
                  <td className="nowrap">{fmtDateTime(r.finished_unix || r.started_unix)}</td>
                  <td><SourceBadge sourceId={r.source_id} /></td>
                  <td>{r.ok ? <StatusPill status="ok" label="OK" /> : <StatusPill status="error" label="Fehler" />}</td>
                  <td className="num">{fmtCount(r.count ?? 0)}</td>
                  <td className="muted small cell-error">{r.error || "–"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section aria-label="Methodik">
        <div className="section-head">
          <div>
            <h2>Methodik & Hinweise</h2>
          </div>
        </div>
        <div className="panel prose-panel">
          <h3>Was PreisWacht zeigt</h3>
          <p>
            PreisWacht bündelt Agrarpreise aus Deutschland, Österreich, der Schweiz sowie internationalen Benchmarks und
            stellt sie mit Verlauf, Veränderung und – wo verfügbar – statistischen Prognosen dar. Jede Zahl nennt Quelle,
            Markt, Einheit und Meldetag. Die Auswahl der „Leitsorte“ je Produkt ist eine redaktionelle Heuristik
            (deutsche amtliche Meldung bzw. VEZG vor anderen Märkten) und keine Empfehlung.
          </p>
          <h3>Einheiten und Preisbasis</h3>
          <p>
            Preise werden in der Einheit der jeweiligen Quelle angezeigt (z. B. €/t, €/kg SG, €/Stück, €/100 kg, USD/t).
            Handelsstufe und Qualität können je Markt abweichen (Erzeugerpreis, Großhandel, amtliche Meldung).
            Weltmarktpreise der Weltbank sind in USD und monatlich.
          </p>
          <h3>Prognosen</h3>
          <p>
            Die Prognosen stammen von Husfarm (CC BY 4.0) und sind rein statistisch (saisonale Muster, Backtest-Filter).
            Sie sagen keine Ernten, Wetterlagen, Politik oder Tierseuchen voraus. Der Langfrist-Ausblick fasst Projektionen
            von EU-Kommission, OECD/FAO, Thünen-Institut und Weltbank zusammen. Nichts davon ist Anlage- oder Handelsberatung.
          </p>
          <h3>Offline & Aktualisierung</h3>
          <p>
            Der Server aktualisiert die Quellen automatisch (Husfarm stündlich, EU-Amtlich/VEZG alle 6 Stunden, Weltbank
            täglich) und behält bei Ausfällen den letzten guten Stand mit „veraltet“-Kennzeichnung. Als installierte PWA
            bleibt die zuletzt geladene Ansicht offline lesbar (Mounten über HTTPS oder localhost vorausgesetzt).
          </p>
          <h3>API</h3>
          <p className="small">
            JSON-Endpunkte: <code>/api/meta</code>, <code>/api/overview</code>, <code>/api/products</code>,
            <code>/api/products/&#123;slug&#125;</code>, <code>/api/forecasts</code>, <code>/api/outlook</code>,
            <code>/api/sources</code>, CSV: <code>/api/export.csv</code>, Health: <code>/health</code>.
          </p>
        </div>
      </section>

      <div className="info-box">
        <Info size={17} aria-hidden="true" />
        <div>
          <strong>Attribution:</strong> Husfarm (husfarm.com), European Commission Agri-food Data Portal, VEZG,
          World Bank Commodity Price Data (The Pink Sheet). Lizenzen und Details je Quelle oben.
        </div>
      </div>
    </div>
  );
}
