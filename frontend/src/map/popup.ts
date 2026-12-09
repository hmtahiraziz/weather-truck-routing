import type { Checkpoint } from "../api/schema";
import { formatTime } from "../lib/format";
import { levelColor, levelLabel } from "../lib/risk";

const esc = (s: string) =>
  s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);

/** Checkpoint popup as a DOM node (built from escaped strings only). */
export function checkpointPopup(routeId: string, cp: Checkpoint, isLast: boolean): HTMLElement {
  const el = document.createElement("div");
  el.className = "cp-popup";
  const w = cp.weather;
  const where = cp.mile === 0 ? "Origin" : isLast ? "Destination" : `Mile ${Math.round(cp.mile)}`;
  const row = (k: string, v: string, factor?: string) =>
    `<div class="cp-row"><span>${k}</span><span>${v}${
      factor && cp.factors?.[factor] && cp.factors[factor] !== "LOW"
        ? ` <i style="color:${levelColor(cp.factors[factor]!)}">● ${esc(levelLabel(cp.factors[factor]!))}</i>`
        : ""
    }</span></div>`;
  el.innerHTML = `
    <div class="cp-head">
      <span class="cp-chip" style="background:${levelColor(cp.level)}">${esc(levelLabel(cp.level))}</span>
      <span class="cp-title">Route ${esc(routeId)} · ${esc(where)}</span>
    </div>
    <div class="cp-eta">ETA ${esc(formatTime(cp.eta))}</div>
    ${
      w
        ? row("Wind", `${w.wind_mph.toFixed(0)} mph <small>(gust ${w.gust_mph.toFixed(0)})</small>`, "wind") +
          row("Rain", `${w.rain_in_hr.toFixed(2)} in/hr`, "rain") +
          row("Snow", `${w.snow_in_hr.toFixed(2)} in/hr`, "snow")
        : ""
    }
    <div class="cp-why">${esc(cp.explanation)}</div>`;
  return el;
}
