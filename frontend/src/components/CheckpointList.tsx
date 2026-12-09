import { useState } from "react";
import type { Route } from "../api/schema";
import { formatTime } from "../lib/format";
import { levelColor, levelLabel } from "../lib/risk";
import { useUi } from "../store";

/** Checkpoints of the selected route as a table; a row click opens it on the map. */
export function CheckpointList({ route }: { route: Route }) {
  const [open, setOpen] = useState(false);
  const focused = useUi((s) => (s.focusedCheckpoint?.routeId === route.id ? s.focusedCheckpoint.index : -1));
  const focus = useUi.getState().focusCheckpoint;

  return (
    <div className="mt-2 border-t border-slate-200 pt-2">
      <button
        type="button"
        className="text-xs font-medium text-teal-800 hover:underline"
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
      >
        {open ? "Hide" : "Show"} {route.checkpoints.length} checkpoints
      </button>
      {open && (
        <div className="mt-2 max-h-64 overflow-auto rounded border border-slate-200">
          <table className="cp-table">
            <thead>
              <tr>
                <th>Mile</th>
                <th>ETA</th>
                <th>Risk</th>
                <th className="text-right">Wind</th>
              </tr>
            </thead>
            <tbody>
              {route.checkpoints.map((c, i) => (
                <tr
                  key={c.mile}
                  className={i === focused ? "focused" : ""}
                  tabIndex={0}
                  onClick={() => focus(route.id, i)}
                  onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && focus(route.id, i)}
                  title={c.explanation}
                >
                  <td className="tabular-nums">{Math.round(c.mile)}</td>
                  <td>{formatTime(c.eta)}</td>
                  <td>
                    <span className="level-dot" style={{ background: levelColor(c.level) }} aria-hidden />{" "}
                    {levelLabel(c.level)}
                    {c.load_rule_applied && <span title="Raised by the load rule"> ⚖</span>}
                  </td>
                  <td className="text-right tabular-nums">{c.weather ? `${Math.round(c.weather.wind_mph)} mph` : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
