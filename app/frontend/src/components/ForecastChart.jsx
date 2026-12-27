import { useId, useMemo } from "react";

export default function ForecastChart({ forecast, height = 118 }) {
  const gid = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const geom = useMemo(() => {
    const hist = (forecast.history || [])
      .map((p) => ({ date: p[0], value: Number(p[1]) }))
      .filter((p) => Number.isFinite(p.value));
    const pts = (forecast.points || [])
      .map((p) => ({
        period: p.period,
        mid: p.mid !== null && p.mid !== undefined ? Number(p.mid) : null,
        low: p.low !== null && p.low !== undefined ? Number(p.low) : null,
        high: p.high !== null && p.high !== undefined ? Number(p.high) : null,
      }))
      .filter((p) => p.mid !== null);
    if (!pts.length) return null;

    const anchorVal =
      hist.length > 0 ? hist[hist.length - 1].value : Number.isFinite(Number(forecast.last_price)) ? Number(forecast.last_price) : pts[0].mid;
    const hCount = hist.length;
    const total = Math.max(2, hCount + pts.length);
    const w = 320;
    const h = height;
    const padX = 4;
    const padY = 8;
    const xAt = (i) => padX + (i / (total - 1)) * (w - padX * 2);

    const allVals = [
      ...hist.map((p) => p.value),
      anchorVal,
      ...pts.flatMap((p) => [p.mid, p.low, p.high].filter((v) => v !== null && Number.isFinite(v))),
    ];
    let vMin = Math.min(...allVals);
    let vMax = Math.max(...allVals);
    if (vMin === vMax) {
      const d = Math.abs(vMin) * 0.03 || 1;
      vMin -= d;
      vMax += d;
    }
    const yAt = (v) => padY + (1 - (v - vMin) / (vMax - vMin || 1)) * (h - padY * 2);

    const histCoords = hist.map((p, i) => [xAt(i), yAt(p.value)]);
    const anchorIdx = Math.max(0, hCount - 1);
    const anchor = [xAt(anchorIdx), yAt(anchorVal)];
    const anchorIdxFinal = hCount > 0 ? anchorIdx : 0;
    const shift = hCount > 0 ? hCount : 1;
    const fcCoords = pts.map((p, i) => ({
      ...p,
      x: xAt(shift + i),
      yMid: yAt(p.mid),
      yLow: p.low !== null ? yAt(p.low) : null,
      yHigh: p.high !== null ? yAt(p.high) : null,
    }));

    const histLine = histCoords.map(([x, y], i) => `${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
    const anchorPoint = histCoords.length ? histCoords[histCoords.length - 1] : anchor;

    const bandPoints = [];
    bandPoints.push([anchorPoint[0], anchorPoint[1]]);
    for (const p of fcCoords) {
      if (p.yHigh !== null) bandPoints.push([p.x, p.yHigh]);
    }
    for (const p of [...fcCoords].reverse()) {
      if (p.yLow !== null) bandPoints.push([p.x, p.yLow]);
    }
    bandPoints.push([anchorPoint[0], anchorPoint[1]]);
    const bandPath = bandPoints.map(([x, y], i) => `${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`).join(" ");

    const fcLine = `M${anchorPoint[0].toFixed(1)},${anchorPoint[1].toFixed(1)} ` +
      fcCoords.map((p) => `L${p.x.toFixed(1)},${p.yMid.toFixed(1)}`).join(" ");

    return {
      histLine,
      bandPath,
      fcLine,
      lastHist: histCoords.length ? histCoords[histCoords.length - 1] : null,
      lastFc: fcCoords.length ? fcCoords[fcCoords.length - 1] : null,
      w,
      h,
    };
  }, [forecast, height]);

  if (!geom) return <div className="fc-chart empty">Keine Prognosepunkte</div>;

  return (
    <svg className="fc-chart" viewBox={`0 0 ${geom.w} ${geom.h}`} preserveAspectRatio="none" aria-hidden="true">
      <defs>
        <linearGradient id={`fc-${gid}`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="var(--accent)" stopOpacity="0.28" />
          <stop offset="100%" stopColor="var(--accent)" stopOpacity="0.10" />
        </linearGradient>
      </defs>
      <path d={geom.bandPath} fill={`url(#fc-${gid})`} stroke="none" />
      {geom.histLine && (
        <path
          d={geom.histLine}
          fill="none"
          stroke="var(--accent)"
          strokeWidth="2"
          strokeLinejoin="round"
          strokeLinecap="round"
          vectorEffect="non-scaling-stroke"
        />
      )}
      <path
        d={geom.fcLine}
        fill="none"
        stroke="var(--gold)"
        strokeWidth="2"
        strokeDasharray="4 4"
        strokeLinejoin="round"
        strokeLinecap="round"
        vectorEffect="non-scaling-stroke"
      />
      {geom.lastHist && (
        <circle cx={geom.lastHist[0]} cy={geom.lastHist[1]} r="2.6" fill="var(--accent)" />
      )}
    </svg>
  );
}
