import { useEffect, useId, useMemo, useRef, useState } from "react";
import { displayUnit, fmtDate, fmtNumber } from "../format.js";

function useWidth(minWidth = 280) {
  const ref = useRef(null);
  const [width, setWidth] = useState(700);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const measure = () => {
      const w = Math.round(el.getBoundingClientRect().width);
      if (w > 0) setWidth(Math.max(minWidth, w));
    };
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, [minWidth]);
  return [ref, width];
}

function tickLabel(ts, spanDays) {
  const d = new Date(ts);
  const dd = String(d.getUTCDate()).padStart(2, "0");
  const mm = String(d.getUTCMonth() + 1).padStart(2, "0");
  const yy = String(d.getUTCFullYear()).slice(2);
  if (spanDays > 420) {
    const months = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"];
    return `${months[d.getUTCMonth()]} ${yy}`;
  }
  return `${dd}.${mm}.`;
}

export default function PriceChart({ points, unit, compact = false }) {
  const [wrapRef, width] = useWidth(280);
  const svgRef = useRef(null);
  const [active, setActive] = useState(null);
  const gradId = useId().replace(/[^a-zA-Z0-9_-]/g, "");

  const data = useMemo(() => {
    const clean = (points || [])
      .filter((p) => p && p.value !== null && p.value !== undefined && Number.isFinite(Number(p.value)))
      .map((p) => ({
        ...p,
        t: new Date(`${String(p.date).slice(0, 10)}T00:00:00Z`).getTime(),
        v: Number(p.value),
      }))
      .filter((p) => Number.isFinite(p.t));
    clean.sort((a, b) => a.t - b.t);
    return clean;
  }, [points]);

  const height = compact ? 240 : width < 520 ? 250 : 320;
  const margin = { top: 14, right: 12, bottom: 26, left: width < 460 ? 44 : 58 };
  const innerW = Math.max(20, width - margin.left - margin.right);
  const innerH = Math.max(20, height - margin.top - margin.bottom);

  const geom = useMemo(() => {
    if (!data.length) return null;
    const tMin = data[0].t;
    const tMax = data[data.length - 1].t;
    const tSpan = tMax - tMin || 1;
    const vals = data.map((p) => p.v);
    let vMin = Math.min(...vals);
    let vMax = Math.max(...vals);
    if (vMin === vMax) {
      const delta = Math.abs(vMin) * 0.03 || 1;
      vMin -= delta;
      vMax += delta;
    }
    const pad = (vMax - vMin) * 0.06;
    vMin -= pad;
    vMax += pad;
    const span = vMax - vMin || 1;
    const x = (t) => (data.length === 1 ? margin.left + innerW / 2 : margin.left + ((t - tMin) / tSpan) * innerW);
    const y = (v) => margin.top + (1 - (v - vMin) / span) * innerH;
    const coords = data.map((p) => ({ ...p, x: x(p.t), y: y(p.v) }));
    const line = coords.map((p, i) => `${i === 0 ? "M" : "L"}${p.x.toFixed(2)},${p.y.toFixed(2)}`).join(" ");
    const area = `${line} L${coords[coords.length - 1].x.toFixed(2)},${(margin.top + innerH).toFixed(2)} L${coords[0].x.toFixed(2)},${(margin.top + innerH).toFixed(2)} Z`;
    const yTicks = [];
    const nTicks = 4;
    for (let i = 0; i <= nTicks; i++) {
      const v = vMin + ((vMax - vMin) * i) / nTicks;
      yTicks.push({ v, y: y(v) });
    }
    const spanDays = tSpan / 86400000;
    const xTicks = [];
    const count = width < 420 ? 3 : 5;
    for (let i = 0; i < count; i++) {
      const frac = count === 1 ? 0 : i / (count - 1);
      const t = tMin + tSpan * frac;
      xTicks.push({ t, x: margin.left + frac * innerW, label: tickLabel(t, spanDays) });
    }
    return { coords, line, area, yTicks, xTicks, vMin, vMax, innerH };
  }, [data, width, height, margin.left, margin.top, margin.right, margin.bottom, innerW, innerH]);

  useEffect(() => {
    setActive(null);
  }, [points]);

  const onKeyDown = (evt) => {
    if (!geom || !geom.coords.length) return;
    const last = geom.coords.length - 1;
    if (evt.key === "ArrowRight" || evt.key === "ArrowLeft") {
      evt.preventDefault();
      setActive((cur) => {
        if (cur === null) return evt.key === "ArrowRight" ? 0 : last;
        return Math.min(last, Math.max(0, cur + (evt.key === "ArrowRight" ? 1 : -1)));
      });
    } else if (evt.key === "Home") {
      evt.preventDefault();
      setActive(0);
    } else if (evt.key === "End") {
      evt.preventDefault();
      setActive(last);
    } else if (evt.key === "Escape") {
      setActive(null);
    }
  };

  const onMove = (evt) => {
    if (!geom || !svgRef.current) return;
    const rect = svgRef.current.getBoundingClientRect();
    if (!rect.width) return;
    const px = ((evt.clientX - rect.left) / rect.width) * width;
    let best = 0;
    let bestDist = Infinity;
    for (let i = 0; i < geom.coords.length; i++) {
      const d = Math.abs(geom.coords[i].x - px);
      if (d < bestDist) {
        bestDist = d;
        best = i;
      }
    }
    setActive(best);
  };

  if (!data.length) {
    return (
      <div className="chart-wrap" ref={wrapRef}>
        <div className="chart-empty">Keine Verlaufsdaten für diesen Zeitraum vorhanden.</div>
      </div>
    );
  }

  const act = active !== null && geom ? geom.coords[active] : null;
  const tooltipLeft = act ? Math.min(Math.max(act.x + 12, 8), Math.max(8, width - 190)) : 0;

  return (
    <div className="chart-wrap" ref={wrapRef}>
      <svg
        ref={svgRef}
        className="price-chart"
        viewBox={`0 0 ${width} ${height}`}
        width="100%"
        height={height}
        role="img"
        tabIndex={0}
        aria-label={`Preisverlauf in ${displayUnit(unit)} – mit Pfeiltasten Werte ablesen`}
        onPointerMove={onMove}
        onPointerDown={onMove}
        onPointerLeave={() => setActive(null)}
        onPointerCancel={() => setActive(null)}
        onKeyDown={onKeyDown}
        onBlur={() => setActive(null)}
      >
        <defs>
          <linearGradient id={`area-${gradId}`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="var(--accent)" stopOpacity="0.24" />
            <stop offset="100%" stopColor="var(--accent)" stopOpacity="0.01" />
          </linearGradient>
        </defs>

        {geom.yTicks.map((t, i) => (
          <g key={i}>
            <line
              x1={margin.left}
              x2={margin.left + innerW}
              y1={t.y}
              y2={t.y}
              stroke="var(--border)"
              strokeWidth="1"
              strokeDasharray={i === 0 ? undefined : "3 4"}
            />
            <text x={margin.left - 8} y={t.y + 4} textAnchor="end" className="chart-axis-text">
              {fmtNumber(t.v, 2)}
            </text>
          </g>
        ))}

        {geom.xTicks.map((t, i) => (
          <text
            key={i}
            x={t.x}
            y={height - 7}
            textAnchor={i === 0 ? "start" : i === geom.xTicks.length - 1 ? "end" : "middle"}
            className="chart-axis-text"
          >
            {t.label}
          </text>
        ))}

        <path d={geom.area} fill={`url(#area-${gradId})`} />
        <path
          d={geom.line}
          fill="none"
          stroke="var(--accent)"
          strokeWidth="2.2"
          strokeLinejoin="round"
          strokeLinecap="round"
          vectorEffect="non-scaling-stroke"
        />

        {geom.coords.length === 1 && (
          <circle cx={geom.coords[0].x} cy={geom.coords[0].y} r="5" fill="var(--accent)" />
        )}

        {act && (
          <g>
            <line
              x1={act.x}
              x2={act.x}
              y1={margin.top}
              y2={margin.top + innerH}
              stroke="var(--border-strong)"
              strokeWidth="1"
              strokeDasharray="3 3"
            />
            <circle cx={act.x} cy={act.y} r="5.5" fill="var(--surface)" stroke="var(--accent)" strokeWidth="2.5" />
          </g>
        )}
      </svg>

      {geom.coords.length === 1 && (
        <div className="chart-note">Erster Datenpunkt – der Verlauf wird ab jetzt automatisch aufgebaut.</div>
      )}

      {act && (
        <div className="chart-tooltip" style={{ left: tooltipLeft, top: 10 }}>
          <div className="tt-date">{fmtDate(act.date)}</div>
          <div className="tt-value">
            {fmtNumber(act.v)} <span>{displayUnit(unit)}</span>
          </div>
          {act.min !== null && act.max !== null && act.min !== undefined && act.max !== undefined && act.min !== act.max && (
            <div className="tt-range">
              Spanne {fmtNumber(act.min)} – {fmtNumber(act.max)} {displayUnit(unit)}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
