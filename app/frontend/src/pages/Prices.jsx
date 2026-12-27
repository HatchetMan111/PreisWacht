import { useMemo, useState, useEffect } from "react";
import { Download, Search, Star, X } from "lucide-react";
import { Link, useRouter, parseQuery } from "../router.jsx";
import { useApi, useFavorites } from "../api.js";
import {
  ChangeBadge, EmptyState, ErrorBox, LoadingBlock, PageHeader, SourceBadge, StaleTag, Value,
} from "../components/ui.jsx";
import { fmtDate } from "../format.js";

const SORTS = {
  name: { label: "Name (A–Z)", fn: (a, b) => (a.name || "").localeCompare(b.name || "", "de") },
  value_desc: { label: "Wert (hoch → niedrig)", fn: (a, b) => (b.value ?? -Infinity) - (a.value ?? -Infinity) },
  value_asc: { label: "Wert (niedrig → hoch)", fn: (a, b) => (a.value ?? Infinity) - (b.value ?? Infinity) },
  change_desc: { label: "Änderung (hoch → niedrig)", fn: (a, b) => (b.change_pct ?? -Infinity) - (a.change_pct ?? -Infinity) },
  change_asc: { label: "Änderung (niedrig → hoch)", fn: (a, b) => (a.change_pct ?? Infinity) - (b.change_pct ?? Infinity) },
  date_desc: { label: "Stand (neueste zuerst)", fn: (a, b) => String(b.date || "").localeCompare(String(a.date || "")) },
};

export default function Prices() {
  const { path, navigate } = useRouter();
  const query = parseQuery(path.split("?")[1] || "");
  const [category, setCategory] = useState(query.category || "");
  const [q, setQ] = useState(query.q || "");
  const [sort, setSort] = useState("name");
  const [onlyFav, setOnlyFav] = useState(false);
  const [favs, toggleFav] = useFavorites();
  const { data, loading, error, reload } = useApi("/api/products");

  useEffect(() => {
    setCategory(query.category || "");
  }, [query.category]);

  const chooseCategory = (key) => {
    setCategory(key);
    const params = new URLSearchParams();
    if (key) params.set("category", key);
    if (q) params.set("q", q);
    const qs = params.toString();
    navigate(qs ? `/preise?${qs}` : "/preise", { replace: true });
  };

  const counts = useMemo(() => {
    const c = {};
    for (const p of data?.products || []) c[p.category] = (c[p.category] || 0) + 1;
    return c;
  }, [data]);

  const products = useMemo(() => {
    let list = data?.products || [];
    if (category) list = list.filter((p) => p.category === category);
    if (q.trim()) {
      const ql = q.trim().toLowerCase();
      list = list.filter((p) =>
        (p.name || "").toLowerCase().includes(ql) ||
        (p.slug || "").toLowerCase().includes(ql) ||
        (p.market_name || "").toLowerCase().includes(ql)
      );
    }
    if (onlyFav) list = list.filter((p) => favs.has(p.slug));
    return [...list].sort(SORTS[sort]?.fn || SORTS.name.fn);
  }, [data, category, q, sort, onlyFav, favs]);

  if (loading && !data) return <LoadingBlock />;
  if (error && !data) return <ErrorBox message={error} onRetry={reload} />;

  const categories = data?.categories || [];

  return (
    <div className="page">
      <PageHeader
        eyebrow="Alle Preise"
        title="Preisübersicht"
        subtitle={`${data?.count ?? 0} Produkte mit aktuellem Marktpreis – durchsuchbar, filterbar und sortierbar.`}
        actions={
          <a className="btn btn-outline" href="/api/export.csv" download>
            <Download size={16} aria-hidden="true" /> CSV-Export
          </a>
        }
      />

      <div className="filter-bar panel">
        <div className="search-field">
          <Search size={17} aria-hidden="true" />
          <input
            type="search"
            inputMode="search"
            placeholder="Produkt, Markt oder Kürzel suchen …"
            aria-label="Preise durchsuchen"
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
          <div className="chip-scroller" role="tablist" aria-label="Kategorien">
            <button
              type="button"
              className={`chip ${category === "" ? "active" : ""}`}
              onClick={() => chooseCategory("")}
              role="tab"
              aria-selected={category === ""}
            >
              Alle <span className="chip-count">{data?.count ?? 0}</span>
            </button>
            {categories.filter((c) => counts[c.key]).map((c) => (
              <button
                key={c.key}
                type="button"
                className={`chip ${category === c.key ? "active" : ""}`}
                onClick={() => chooseCategory(c.key)}
                role="tab"
                aria-selected={category === c.key}
              >
                {c.name} <span className="chip-count">{counts[c.key]}</span>
              </button>
            ))}
          </div>
          <div className="filter-controls">
            <button
              type="button"
              className={`chip ${onlyFav ? "active" : ""}`}
              onClick={() => setOnlyFav((v) => !v)}
              aria-pressed={onlyFav}
            >
              <Star size={14} aria-hidden="true" /> Favoriten ({favs.size})
            </button>
            <label className="sort-label">
              <span className="sr-only">Sortierung</span>
              <select value={sort} onChange={(e) => setSort(e.target.value)} aria-label="Sortierung">
                {Object.entries(SORTS).map(([key, s]) => (
                  <option key={key} value={key}>{s.label}</option>
                ))}
              </select>
            </label>
          </div>
        </div>
      </div>

      <div className="result-count muted">{products.length} Produkte</div>

      {products.length === 0 ? (
        <EmptyState title="Keine Preise gefunden" text="Suche oder Filter anpassen." />
      ) : (
        <>
          <div className="panel table-wrap price-table-desktop">
            <table className="price-table">
              <thead>
                <tr>
                  <th aria-label="Favorit" />
                  <th>Produkt</th>
                  <th>Kategorie</th>
                  <th className="num">Wert</th>
                  <th className="num">Änderung</th>
                  <th>Markt</th>
                  <th>Stand</th>
                  <th>Quelle</th>
                </tr>
              </thead>
              <tbody>
                {products.map((p) => (
                  <tr
                    key={p.slug}
                    onClick={() => navigate(`/produkt/${p.slug}`)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        navigate(`/produkt/${p.slug}`);
                      }
                    }}
                    tabIndex={0}
                    role="link"
                    aria-label={`${p.name} Details öffnen`}
                  >
                    <td>
                      <button
                        type="button"
                        className={`fav-btn ${favs.has(p.slug) ? "active" : ""}`}
                        aria-label={favs.has(p.slug) ? "Aus Favoriten entfernen" : "Zu Favoriten hinzufügen"}
                        aria-pressed={favs.has(p.slug)}
                        onClick={(e) => {
                          e.stopPropagation();
                          toggleFav(p.slug);
                        }}
                      >
                        <Star size={16} aria-hidden="true" />
                      </button>
                    </td>
                    <td>
                      <div className="cell-product">
                        <strong>{p.name}</strong>
                        <span className="muted cell-sub">{p.name !== p.market_name ? `${p.series_count} Preisreihen` : ""}</span>
                      </div>
                    </td>
                    <td><span className="muted">{categories.find((c) => c.key === p.category)?.name || p.category}</span></td>
                    <td className="num"><Value value={p.value} unit={p.unit} size="sm" /></td>
                    <td className="num">
                      <ChangeBadge changeAbs={p.change_abs} changePct={p.change_pct} unit={p.unit} prevDate={p.prev_date} compact />
                    </td>
                    <td>
                      <div className="cell-market">
                        <span>{p.market_name}</span>
                        {p.stale && <StaleTag />}
                      </div>
                    </td>
                    <td className="nowrap">{fmtDate(p.date)}</td>
                    <td><SourceBadge sourceId={p.source_id} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="price-cards-mobile">
            {products.map((p) => (
              <Link key={p.slug} to={`/produkt/${p.slug}`} className="price-card panel">
                <div className="pc-head">
                  <div>
                    <strong>{p.name}</strong>
                    <div className="muted small">{categories.find((c) => c.key === p.category)?.name || p.category}</div>
                  </div>
                  <button
                    type="button"
                    className={`fav-btn ${favs.has(p.slug) ? "active" : ""}`}
                    aria-label={favs.has(p.slug) ? "Aus Favoriten entfernen" : "Zu Favoriten hinzufügen"}
                    aria-pressed={favs.has(p.slug)}
                    onClick={(e) => {
                      e.preventDefault();
                      e.stopPropagation();
                      toggleFav(p.slug);
                    }}
                  >
                    <Star size={18} aria-hidden="true" />
                  </button>
                </div>
                <div className="pc-value">
                  <Value value={p.value} unit={p.unit} size="md" />
                  <ChangeBadge changeAbs={p.change_abs} changePct={p.change_pct} unit={p.unit} prevDate={p.prev_date} compact />
                </div>
                <div className="pc-meta">
                  <span className="truncate">{p.market_name}</span>
                  <span className="nowrap">{fmtDate(p.date)}</span>
                </div>
                <div className="pc-foot">
                  <SourceBadge sourceId={p.source_id} />
                  {p.stale && <StaleTag />}
                </div>
              </Link>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
