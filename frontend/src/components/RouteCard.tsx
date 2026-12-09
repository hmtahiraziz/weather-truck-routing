import type { Route } from "../api/schema";
import { formatDuration, formatMiles, formatTime } from "../lib/format";
import { LEVELS, levelColor, levelLabel, NO_DATA_COLOR, RISK_COLOR, RISK_LABEL } from "../lib/risk";
import { useUi } from "../store";
import { CheckpointList } from "./CheckpointList";

export function RiskBar({ route }: { route: Route }) {
  const total = route.distance_miles || 1;
  const parts = [
    ...LEVELS.map((l) => ({ key: l, label: RISK_LABEL[l], color: RISK_COLOR[l], miles: route.summary.miles_by_level[l] ?? 0 })),
    { key: "NO_DATA", label: "No data", color: NO_DATA_COLOR, miles: route.summary.no_data_miles },
  ].filter((p) => p.miles > 0.05);
  const text = parts.map((p) => `${p.label} ${Math.round(p.miles)} mi`).join(", ");
  return (
    <div>
      <div className="risk-bar" role="img" aria-label={`Miles by risk level: ${text}`}>
        {parts.map((p) => (
          <span key={p.key} style={{ width: `${(p.miles / total) * 100}%`, background: p.color }} title={`${p.label}: ${Math.round(p.miles)} mi`} />
        ))}
      </div>
      <dl className="mt-1.5 flex flex-wrap gap-x-3 gap-y-0.5 text-[11px] text-slate-600">
        {parts.map((p) => (
          <div key={p.key} className="flex items-center gap-1">
            <span className="h-2 w-2 rounded-sm" style={{ background: p.color }} aria-hidden />
            <dt>{p.label}</dt>
            <dd className="tabular-nums font-medium text-slate-800">{Math.round(p.miles)} mi</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

interface Props {
  route: Route;
  recommended: boolean;
}

export function RouteCard({ route, recommended }: Props) {
  const selected = useUi((s) => s.selectedRouteId === route.id);
  const { selectRoute, hoverRoute } = useUi.getState();
  const s = route.summary;
  const hasNoTravel = (s.miles_by_level.NO_TRAVEL ?? 0) > 0.5;

  return (
    <article
      className={`route-card ${selected ? "selected" : ""}`}
      onMouseEnter={() => hoverRoute(route.id)}
      onMouseLeave={() => hoverRoute(null)}
    >
      <button
        type="button"
        className="w-full text-left"
        aria-pressed={selected}
        aria-label={`Route ${route.id}${recommended ? ", recommended" : ""}. Show on map`}
        onClick={() => selectRoute(route.id)}
      >
        <header className="flex items-center gap-2">
          <span className="route-badge">{route.id}</span>
          {recommended ? (
            <span className="tag tag-good">★ Recommended</span>
          ) : (
            <span className="text-xs text-slate-500">Rank #{s.rank}</span>
          )}
          {hasNoTravel && <span className="tag tag-bad">No-Travel conditions</span>}
          <span className="ml-auto flex items-center gap-1 text-xs text-slate-600">
            Worst
            <span className="level-dot" style={{ background: levelColor(s.max_level) }} aria-hidden />
            <b className="font-semibold text-slate-800">{levelLabel(s.max_level)}</b>
          </span>
        </header>

        <div className="mt-2.5 grid grid-cols-3 gap-2 text-sm">
          <Stat label="Distance" value={formatMiles(route.distance_miles)} />
          <Stat label="Drive time" value={formatDuration(route.duration_s)} />
          <Stat label="Arrives" value={formatTime(route.arrival_at)} />
        </div>

        <div className="mt-3">
          <RiskBar route={route} />
        </div>
        <p className="mt-1.5 text-[11px] text-slate-500">
          Average risk <b className="tabular-nums text-slate-700">{s.avg_risk.toFixed(2)}</b> / 4 ·{" "}
          {route.checkpoints.length} checkpoints
          {route.source === "via" && " · alternative via waypoint"}
        </p>
      </button>
      {selected && <CheckpointList route={route} />}
    </article>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <div className="text-[11px] uppercase tracking-wide text-slate-500">{label}</div>
      <div className="font-semibold tabular-nums text-slate-900">{value}</div>
    </div>
  );
}
