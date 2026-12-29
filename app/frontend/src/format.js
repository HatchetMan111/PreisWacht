export function fmtCount(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "–";
  return new Intl.NumberFormat("de-DE", { maximumFractionDigits: 0 }).format(Number(value));
}

export function fmtNumber(value, maxDigits) {  if (value === null || value === undefined || Number.isNaN(Number(value))) return "–";
  const v = Number(value);
  const a = Math.abs(v);
  let d = maxDigits;
  if (d === undefined) {
    if (a === 0) d = 2;
    else if (a < 1) d = 4;
    else if (a < 10) d = 3;
    else if (a < 1000) d = 2;
    else d = 1;
  }
  return new Intl.NumberFormat("de-DE", { maximumFractionDigits: d }).format(v);
}

export function fmtPct(value, digits = 1) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "–";
  const v = Number(value);
  const s = v > 0.000001 ? "+" : v < -0.000001 ? "−" : "";
  return (
    s +
    new Intl.NumberFormat("de-DE", { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(Math.abs(v)) +
    " %"
  );
}

export function fmtAbs(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "–";
  const v = Number(value);
  const a = Math.abs(v);
  const digits = a < 0.01 ? 4 : a < 1 ? 3 : a < 100 ? 2 : 1;
  const s = v > 0 ? "+" : v < 0 ? "−" : "";
  return s + fmtNumber(Math.abs(v), digits);
}

export function displayUnit(unit) {
  return (unit || "").replace(/EUR/g, "€");
}

export function fmtDate(iso) {
  if (!iso) return "–";
  const s = String(iso).slice(0, 10);
  const parts = s.split("-");
  if (parts.length !== 3) return s;
  return `${parts[2]}.${parts[1]}.${parts[0]}`;
}

export function fmtDateShort(iso) {
  if (!iso) return "";
  const s = String(iso).slice(0, 10);
  const parts = s.split("-");
  if (parts.length !== 3) return s;
  return `${parts[2]}.${parts[1]}.`;
}

export function fmtDateTime(unix) {
  if (!unix) return "–";
  const d = new Date(unix * 1000);
  return d.toLocaleString("de-DE", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

export function trendClass(value) {
  if (value === null || value === undefined) return "flat";
  if (Number(value) > 0.000001) return "up";
  if (Number(value) < -0.000001) return "down";
  return "flat";
}

export function relTime(unix) {
  if (!unix) return "";
  const diff = Math.max(0, Date.now() / 1000 - unix);
  if (diff < 90) return "gerade eben";
  if (diff < 3600) return `vor ${Math.round(diff / 60)} Min.`;
  if (diff < 86400) return `vor ${Math.round(diff / 3600)} Std.`;
  if (diff < 86400 * 7) return `vor ${Math.round(diff / 86400)} Tg.`;
  return fmtDateTime(unix).split(",")[0].trim();
}

export function countryName(code) {
  const map = {
    DE: "Deutschland", AT: "Österreich", CH: "Schweiz", DK: "Dänemark", NL: "Niederlande",
    FR: "Frankreich", PL: "Polen", GB: "Großbritannien", US: "USA", EU: "EU", WLT: "Weltmarkt",
  };
  return map[code] || code || "";
}

export function sourceName(id) {
  return {
    husfarm: "Husfarm",
    eu_agridata: "EU-Agridata",
    vezg: "VEZG",
    worldbank: "Weltbank",
  }[id] || id || "";
}

export function freqLabel(freq) {
  return freq === "weekly" ? "Wochenprognose" : freq === "monthly" ? "Monatsprognose" : freq;
}

export function classNames(...parts) {
  return parts.filter(Boolean).join(" ");
}
