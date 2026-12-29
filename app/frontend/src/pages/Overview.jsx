import { useState } from "react";
import { ArrowRight, ChevronDown, ChevronUp, Star, TrendingUp } from "lucide-react";
import { Link } from "../router.jsx";
import { useApi, useFavorites } from "../api.js";
import {
  ChangeBadge, ErrorBox, LoadingBlock, SectionHead, SourceBadge, StaleTag, Value, PageHeader,
} from "../components/ui.jsx";
import Sparkline from "../components/Sparkline.jsx";
import { displayUnit, fmtDate, fmtNumber, fmtPct, freqLabel, trendClass } from "../format.js";

function KpiCard({ k }) {
  return (
    <Link to={`/produkt/${k.slug}`} className="kpi-card">
      <div className="kpi-top">
        <span className="kpi-label">{k.label || k.name}</span>
        <SourceBadge sourceId={k.source_id} />
      </div>
      <Value value={k.value} unit={k.unit} size="lg" />
      <div className="kpi-bottom">
        <div className="kpi-change">
          <ChangeBadge changeAbs={k.change_abs} changePct={k.change_pct} unit={k.unit} prevDate={k.prev_date} compact />
          <span className="kpi-sub">{k.market_name} · {fmtDate(k.date)}</span>
          {k.yoy_pct !== null && k.yoy_pct !== undefined && (
            <span
              className={`kpi-yoy delta ${trendClass(k.yoy_pct)}`}
              title={k.yoy_date ? `Vorjahr: ${fmtNumber(k.yoy_value)} ${displayUnit(k.unit)} (${fmtDate(k.yoy_date)})` : "Veränderung zum Vorjahr"}
            >
              Vorjahr {fmtPct(k.yoy_pct)}
            </span>
          )}
        </div>
        <div className="kpi-spark">
          <Sparkline points={k.spark || []} height={38} />
        </div>
      </div>
      {k.stale && <StaleTag />}
    </Link>
  );
}

function ProductMini({ p }) {
  return (
    <Link to={`/produkt/${p.slug}`} className="prod-mini">
      <div className="prod-mini-head">
        <span className="prod-mini-name">{p.name}</span>
        {p.stale && <StaleTag />}
      </div>
      <Value value={p.value} unit={p.unit} size="sm" />
      <div className="prod-mini-meta">
        <ChangeBadge changePct={p.change_pct} compact />
        <span className="truncate" title={`${p.market_name || ""} · ${fmtDate(p.date)}`}>
          {p.market_name} · {fmtDate(p.date)}
        </span>
      </div>
    </Link>
  );
}

function CategoryBoard({ cat }) {
  const [expanded, setExpanded] = useState(false);
  const limit = 8;
  const visible = expanded ? cat.products : cat.products.slice(0, limit);
  const hidden = cat.products.length - visible.length;
  return (
    <section className="panel category-board" aria-labelledby={`cat-${cat.key}`}>
      <div className="category-head">
        <div>
          <h3 id={`cat-${cat.key}`}>{cat.name}</h3>
          <span className="muted">{cat.count} Produkte</span>
        </div>
        <Link to={`/preise?category=${cat.key}`} className="text-link">
          Alle anzeigen <ArrowRight size={14} aria-hidden="true" />
        </Link>
      </div>
      <div className="product-grid">
        {visible.map((p) => (
          <ProductMini key={p.slug} p={p} />
        ))}
      </div>
      {cat.products.length > limit && (
        <button type="button" className="btn btn-ghost more-btn" onClick={() => setExpanded((v) => !v)}>
          {expanded ? (
            <>Weniger anzeigen <ChevronUp size={15} aria-hidden="true" /></>
          ) : (
            <>{hidden} weitere anzeigen <ChevronDown size={15} aria-hidden="true" /></>
          )}
        </button>
      )}
    </section>
  );
}

function ForecastTeaserCard({ f }) {
  const first = f.points && f.points[0];
  const last = f.points && f.points[f.points.length - 1];
  return (
    <Link to="/prognosen" className="forecast-teaser">
      <div className="ft-top">
        <span className="ft-product">{f.product_name || f.product_slug}</span>
        <span className={`freq-badge ${f.frequency}`}>{freqLabel(f.frequency)}</span>
      </div>
      <div className="ft-name">{f.name}</div>
      <div className="ft-market">{f.market_name}</div>
      <div className="ft-values">
        <span className="ft-price">{fmtNumber(f.last_price)} {displayUnit(f.unit)}</span>
        <ChangeBadge changePct={f.change_end_pct} compact />
      </div>
      {first && last && (
        <div className="ft-band">
          bis {fmtDate(last.period)}: {fmtNumber(last.mid)} {displayUnit(f.unit)}
          <span className="muted"> (80 %: {fmtNumber(last.low)} – {fmtNumber(last.high)})</span>
        </div>
      )}
    </Link>
  );
}

function FavoritesSection({ data }) {
  const [favs, toggleFav] = useFavorites();
  const bySlug = new Map();
  for (const cat of data.categories || []) {
    for (const p of cat.products || []) bySlug.set(p.slug, p);
  }
  const items = [...favs].map((slug) => bySlug.get(slug)).filter(Boolean);

  return (
    <section aria-label="Meine Preise">
      <SectionHead
        title="Meine Preise"
        subtitle="Favoriten – mit ★ in „Alle Preise“ merken"
        action={<Link to="/preise" className="text-link">Favoriten verwalten <ArrowRight size={14} aria-hidden="true" /></Link>}
      />
      {items.length === 0 ? (
        <div className="panel empty-note favorites-empty">
          <span>Noch keine Favoriten. In „Alle Preise“ auf den Stern tippen – die Auswahl erscheint hier.</span>
          <Link to="/preise" className="btn btn-outline">Zu „Alle Preise“</Link>
        </div>
      ) : (
        <div className="favorites-grid">
          {items.map((p) => (
            <article key={p.slug} className="fav-card panel">
              <div className="fav-card-head">
                <Link to={`/produkt/${p.slug}`} className="fav-card-title">{p.name}</Link>
                <button
                  type="button"
                  className="fav-btn active"
                  aria-label={`${p.name} aus Favoriten entfernen`}
                  aria-pressed="true"
                  onClick={() => toggleFav(p.slug)}
                >
                  <Star size={16} aria-hidden="true" />
                </button>
              </div>
              <Value value={p.value} unit={p.unit} size="md" />
              <div className="fav-card-meta">
                <ChangeBadge changeAbs={p.change_abs} changePct={p.change_pct} unit={p.unit} prevDate={p.prev_date} compact />
                {p.yoy_pct !== null && p.yoy_pct !== undefined && (
                  <span className={`delta ${trendClass(p.yoy_pct)} small`} title={p.yoy_date ? `Vorjahr (${fmtDate(p.yoy_date)})` : "Vorjahr"}>
                    Vorjahr {fmtPct(p.yoy_pct)}
                  </span>
                )}
              </div>
              <div className="muted small fav-card-sub">{p.market_name} · {fmtDate(p.date)}</div>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}

export default function Overview() {
  const { data, loading, error, reload } = useApi("/api/overview");

  if (loading && !data) return <LoadingBlock />;
  if (error && !data) return <ErrorBox message={error} onRetry={reload} />;
  if (!data) return null;

  return (
    <div className="page">
      <PageHeader
        eyebrow="Übersicht"
        title="Agrarpreise auf einen Blick"
        subtitle="Aktuelle Erzeuger- und Marktpreise für Getreide, Ölfrüchte, Vieh, Milch, Dünger und Betriebsmittel – gebündelt aus offiziellen und offenen Quellen."
      />

      <section aria-label="Leitsorten">
        <SectionHead
          title="Leitsorten"
          subtitle="Wichtigste Preise mit Veränderung zum Vorwert"
          action={<Link to="/preise" className="text-link">Alle Preise <ArrowRight size={14} aria-hidden="true" /></Link>}
        />
        <div className="kpi-grid">
          {data.kpis.map((k) => (
            <KpiCard key={k.slug} k={k} />
          ))}
        </div>
      </section>

      <FavoritesSection data={data} />

      <section className="forecast-strip" aria-label="Prognosen">
        <SectionHead
          title="Aktuelle Prognosen"
          subtitle="Statistische Preisschätzungen mit 80-%-Band (Husfarm)"
          action={<Link to="/prognosen" className="text-link">Alle Prognosen <ArrowRight size={14} aria-hidden="true" /></Link>}
        />
        {data.forecast_teaser && data.forecast_teaser.length > 0 ? (
          <div className="forecast-teaser-grid">
            {data.forecast_teaser.slice(0, 4).map((f, i) => (
              <ForecastTeaserCard key={`${f.name}-${i}`} f={f} />
            ))}
          </div>
        ) : (
          <div className="panel empty-note">Noch keine Prognosedaten geladen.</div>
        )}
      </section>

      <section aria-label="Preise nach Kategorie">
        <SectionHead title="Alle Märkte nach Kategorie" subtitle="Preise aus Deutschland, Österreich, der Schweiz und internationalen Benchmarks" />
        <div className="boards">
          {data.categories.map((cat) => (
            <CategoryBoard key={cat.key} cat={cat} />
          ))}
        </div>
      </section>

      {data.outlook_teaser && data.outlook_teaser.length > 0 && (
        <section aria-label="Ausblick">
          <SectionHead
            title="Langfrist-Ausblick"
            subtitle="Projektionen offizieller Institutionen – keine kurzfristige Prognose"
            action={<Link to="/ausblick" className="text-link">Zum Ausblick <ArrowRight size={14} aria-hidden="true" /></Link>}
          />
          <div className="outlook-teaser-grid">
            {data.outlook_teaser.map((o) => (
              <div key={o.id} className="panel outlook-teaser">
                <div className="ot-head">
                  <TrendingUp size={18} aria-hidden="true" />
                  <div>
                    <h3>{o.title}</h3>
                    <span className="muted">{o.publisher} · {o.date} · {o.horizon}</span>
                  </div>
                </div>
                <div className="ot-facts">
                  {(o.facts || []).map((f, i) => (
                    <div key={i} className="ot-fact">
                      <span>{f.label}</span>
                      <strong>{f.value}</strong>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
