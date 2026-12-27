import { useId } from "react";

export default function Sparkline({ points, height = 36 }) {
  const gid = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  if (!points || points.length < 2) {
    return (
      <svg className="sparkline" viewBox="0 0 120 36" preserveAspectRatio="none" aria-hidden="true">
        <line x1="2" y1="18" x2="118" y2="18" stroke="var(--border-strong)" strokeWidth="1.5" strokeDasharray="3 4" vectorEffect="non-scaling-stroke" />
      </svg>
    );
  }
  const vals = points.map((p) => Number(p[1])).filter((v) => Number.isFinite(v));
  if (!vals.length) return null;
  const min = Math.min(...vals);
  const max = Math.max(...vals);
  const span = max - min || 1;
  const w = 120;
  const h = height;
  const pad = 3;
  const coords = points.map((p, i) => {
    const x = pad + (i / (points.length - 1)) * (w - pad * 2);
    const y = pad + (1 - (Number(p[1]) - min) / span) * (h - pad * 2);
    return [x, y];
  });
  const d = coords.map(([x, y], i) => `${i === 0 ? "M" : "L"}${x.toFixed(2)},${y.toFixed(2)}`).join(" ");
  const area = `${d} L${coords[coords.length - 1][0].toFixed(2)},${h} L${coords[0][0].toFixed(2)},${h} Z`;
  const trend = vals[vals.length - 1] - vals[0];
  const color = trend > 0 ? "var(--up)" : trend < 0 ? "var(--down)" : "var(--muted)";
  return (
    <svg className="sparkline" viewBox={`0 0 ${w} ${h}`} preserveAspectRatio="none" aria-hidden="true">
      <defs>
        <linearGradient id={`sp-${gid}`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={color} stopOpacity="0.26" />
          <stop offset="100%" stopColor={color} stopOpacity="0" />
        </linearGradient>
      </defs>
      <path d={area} fill={`url(#sp-${gid})`} />
      <path d={d} fill="none" stroke={color} strokeWidth="1.8" strokeLinejoin="round" strokeLinecap="round" vectorEffect="non-scaling-stroke" />
    </svg>
  );
}
