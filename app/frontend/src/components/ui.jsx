import { ArrowDownRight, ArrowUpRight, Minus, RefreshCw, AlertTriangle, WifiOff, Inbox } from "lucide-react";
import { classNames, displayUnit, fmtAbs, fmtNumber, fmtPct, trendClass, sourceName, fmtDate } from "../format.js";

export function ChangeBadge({ changeAbs, changePct, unit, prevDate, compact = false }) {
  const cls = trendClass(changePct ?? changeAbs);
  const Icon = cls === "up" ? ArrowUpRight : cls === "down" ? ArrowDownRight : Minus;
  const hasValue = changePct !== null && changePct !== undefined;
  if (!hasValue) {
    return <span className={classNames("change-badge", "flat")}>–</span>;
  }
  return (
    <span
      className={classNames("change-badge", cls)}
      title={prevDate ? `Veränderung seit ${fmtDate(prevDate)}` : "Veränderung zum Vorwert"}
    >
      <Icon size={14} strokeWidth={2.4} aria-hidden="true" />
      <span>{fmtPct(changePct)}</span>
      {!compact && changeAbs !== null && changeAbs !== undefined && (
        <span className="change-abs">
          ({fmtAbs(changeAbs)} {displayUnit(unit)})
        </span>
      )}
    </span>
  );
}

export function SourceBadge({ sourceId }) {
  return <span className={`source-badge src-${sourceId || "other"}`}>{sourceName(sourceId)}</span>;
}

export function StatusPill({ status, label }) {
  const map = {
    ok: "Aktuell",
    stale: "Veraltet",
    error: "Fehler",
    pending: "Wartet",
  };
  return (
    <span className={`status-pill st-${status || "pending"}`}>
      <span className="dot" aria-hidden="true" />
      {label || map[status] || status || "Unbekannt"}
    </span>
  );
}

export function StaleTag() {
  return (
    <span className="stale-tag" title="Quelle aktualisiert derzeit nicht – letzter bekannter Stand">
      <AlertTriangle size={12} aria-hidden="true" /> veraltet
    </span>
  );
}

export function LoadingBlock({ text = "Lade Daten …" }) {
  return (
    <div className="state-block" role="status" aria-live="polite">
      <RefreshCw size={22} className="spin" aria-hidden="true" />
      <span>{text}</span>
    </div>
  );
}

export function ErrorBox({ message, onRetry }) {
  return (
    <div className="state-block error" role="alert">
      <AlertTriangle size={22} aria-hidden="true" />
      <div>
        <strong>Daten konnten nicht geladen werden.</strong>
        <div className="muted">{message}</div>
      </div>
      {onRetry && (
        <button type="button" className="btn" onClick={onRetry}>
          Erneut versuchen
        </button>
      )}
    </div>
  );
}

export function EmptyState({ title = "Keine Daten gefunden", text = "" }) {
  return (
    <div className="state-block">
      <Inbox size={22} aria-hidden="true" />
      <div>
        <strong>{title}</strong>
        {text && <div className="muted">{text}</div>}
      </div>
    </div>
  );
}

export function OfflineBanner() {
  return (
    <div className="offline-banner" role="status">
      <WifiOff size={16} aria-hidden="true" />
      Offline – letzter zwischengespeicherter Stand wird angezeigt.
    </div>
  );
}

export function PageHeader({ title, subtitle, actions, eyebrow }) {
  return (
    <header className="page-head">
      <div className="page-head-text">
        {eyebrow && <div className="eyebrow">{eyebrow}</div>}
        <h1>{title}</h1>
        {subtitle && <p className="page-sub">{subtitle}</p>}
      </div>
      {actions && <div className="page-head-actions">{actions}</div>}
    </header>
  );
}

export function SectionHead({ title, subtitle, action }) {
  return (
    <div className="section-head">
      <div>
        <h2>{title}</h2>
        {subtitle && <p className="section-sub">{subtitle}</p>}
      </div>
      {action}
    </div>
  );
}

export function Value({ value, unit, size = "md" }) {
  return (
    <span className={`value value-${size}`}>
      <span className="value-num">{fmtNumber(value)}</span>
      <span className="value-unit">{displayUnit(unit)}</span>
    </span>
  );
}

export function Pill({ children, tone = "default" }) {
  return <span className={`pill tone-${tone}`}>{children}</span>;
}
