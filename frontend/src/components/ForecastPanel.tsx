import { useEffect, useState } from "react";
import type { Heatmap, HeatMetric } from "../api/schema";
import { formatTime, timeZoneName } from "../lib/format";
import { LEVELS, LOAD_RULES, RISK_COLOR, RISK_LABEL, RULE_ROWS } from "../lib/risk";
import { useUi } from "../store";

const METRICS: { key: HeatMetric; label: string }[] = [
  { key: "risk", label: "Risk" },
  { key: "wind", label: "Wind" },
  { key: "rain", label: "Rain" },
  { key: "snow", label: "Snow" },
];

const SCALE: Record<HeatMetric, string[]> = {
  risk: ["Low", "Mod", "High", "Severe", "No go"],
  wind: ["<25", "25", "35", "45", "55+ mph"],
  rain: ["<0.1", "0.1", "0.25", "0.5", "1+ in/hr"],
  snow: ["<0.5", "0.5", "1", "2", "3+ in/hr"],
};

const PLAY_FPS = 6;

interface Props {
  heatmap: Heatmap | undefined;
  loading: boolean;
  error: string | null;
}

/** Forecast slider (0–48 h), play button, metric switch and legend. */
export function ForecastPanel({ heatmap, loading, error }: Props) {
  const hour = useUi((s) => s.hour);
  const metric = useUi((s) => s.metric);
  const visible = useUi((s) => s.heatmapVisible);
  const playing = useUi((s) => s.playing);
  const { setHour, setMetric, setHeatmapVisible, setPlaying } = useUi.getState();
  const [showRules, setShowRules] = useState(false);

  // Playback: advance one hour per frame tick; stop at the end.
  useEffect(() => {
    if (!playing) return;
    const id = window.setInterval(() => {
      const h = useUi.getState().hour;
      if (h >= 48) setPlaying(false);
      else setHour(h + 1);
    }, 1000 / PLAY_FPS);
    return () => window.clearInterval(id);
  }, [playing, setHour, setPlaying]);

  const [currentHour] = useState(() => Math.floor(Date.now() / 3_600_000) * 3600);
  const base = heatmap?.hours[0] ?? currentHour;
  const when = (base + hour * 3600) * 1000;
  const disabled = !heatmap;

  return (
    <div className="forecast-panel">
      <div className="flex items-center gap-3">
        <button
          type="button"
          className="play-btn"
          disabled={disabled}
          aria-label={playing ? "Pause forecast animation" : "Play forecast animation"}
          onClick={() => {
            if (!playing && hour >= 48) setHour(0);
            setPlaying(!playing);
          }}
        >
          {playing ? (
            <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden><path d="M4 3h3v10H4zM9 3h3v10H9z" fill="currentColor" /></svg>
          ) : (
            <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden><path d="M4 2.5v11l9-5.5z" fill="currentColor" /></svg>
          )}
        </button>
        <div className="min-w-0 flex-1">
          <div className="flex items-baseline justify-between gap-2">
            <label htmlFor="forecast-hour" className="text-xs font-semibold text-slate-800">
              Forecast <span className="tabular-nums">+{hour}h</span>
              <span className="ml-2 font-normal text-slate-600">
                {formatTime(when)} {timeZoneName()}
              </span>
            </label>
            <span className="text-[11px] text-slate-500" aria-live="polite">
              {loading ? "Loading heatmap…" : error ? error : heatmap ? `${heatmap.points.length} grid points` : "Plan a trip to load the heatmap"}
            </span>
          </div>
          <input
            id="forecast-hour"
            type="range"
            min={0}
            max={48}
            step={1}
            value={hour}
            disabled={disabled}
            onChange={(e) => {
              setPlaying(false);
              setHour(Number(e.target.value));
            }}
            className="slider"
            aria-valuetext={`${hour} hours from now, ${formatTime(when)}`}
          />
          <div className="flex justify-between text-[10px] text-slate-400" aria-hidden>
            <span>Now</span>
            <span>+12h</span>
            <span>+24h</span>
            <span>+36h</span>
            <span>+48h</span>
          </div>
        </div>
      </div>

      <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-2">
        <div className="segmented segmented-sm" role="radiogroup" aria-label="Heatmap metric">
          {METRICS.map((m) => (
            <button key={m.key} type="button" role="radio" aria-checked={metric === m.key} onClick={() => setMetric(m.key)}>
              {m.label}
            </button>
          ))}
        </div>
        <label className="flex items-center gap-1.5 text-xs text-slate-700">
          <input type="checkbox" checked={visible} onChange={(e) => setHeatmapVisible(e.target.checked)} />
          Heatmap
        </label>
        <div className="ml-auto flex items-center gap-1" aria-label="Colour scale">
          {LEVELS.map((l, i) => (
            <div key={l} className="text-center">
              <div className="h-2 w-10 rounded-sm" style={{ background: RISK_COLOR[l] }} />
              <div className="mt-0.5 text-[10px] leading-none whitespace-nowrap text-slate-600">{SCALE[metric][i]}</div>
            </div>
          ))}
          <button type="button" className="ml-1 text-[11px] text-teal-800 underline" onClick={() => setShowRules((s) => !s)} aria-expanded={showRules}>
            Rules
          </button>
        </div>
      </div>

      {showRules && (
        <div className="mt-2 overflow-x-auto">
          <table className="rules-table">
            <thead>
              <tr>
                <th />
                {LEVELS.map((l) => (
                  <th key={l} style={{ color: RISK_COLOR[l] }}>
                    {RISK_LABEL[l]}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {RULE_ROWS.map((r) => (
                <tr key={r.name}>
                  <th>{r.name}</th>
                  {r.bands.map((b) => (
                    <td key={b}>{b}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
          <ul className="mt-1 text-[11px] text-slate-600">
            {LOAD_RULES.map((r) => (
              <li key={r}>• {r}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
