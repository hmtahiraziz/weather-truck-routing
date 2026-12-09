import type { Plan } from "../api/schema";
import { formatTime } from "../lib/format";
import { RouteCard } from "./RouteCard";

export function Results({ plan, stale }: { plan: Plan; stale: boolean }) {
  const ranked = [...plan.routes].sort((a, b) => a.summary.rank - b.summary.rank);
  return (
    <section aria-label="Route options" className={`space-y-3 transition-opacity ${stale ? "opacity-50" : ""}`}>
      {plan.no_safe_route && (
        <div className="banner banner-bad" role="alert">
          <b>No safe route at this departure time.</b> Every option crosses No-Travel conditions. Consider a
          later departure.
        </div>
      )}
      <div className="banner banner-info">
        <div className="text-[11px] font-semibold uppercase tracking-wide text-teal-900">Why this route</div>
        <p className="mt-0.5">{plan.recommendation_reason}</p>
        <p className="mt-1 text-[11px] text-slate-500">
          Ranked by No-Travel miles, then Severe miles, High miles, average risk and drive time. Departing{" "}
          {formatTime(plan.departure_at)} with {plan.load_weight_lb.toLocaleString()} lb.
        </p>
      </div>
      {plan.warnings.map((w) => (
        <div key={w} className="banner banner-warn">
          {w}
        </div>
      ))}
      {ranked.map((r) => (
        <RouteCard key={r.id} route={r} recommended={r.id === plan.recommended_route_id} />
      ))}
      <p className="text-[11px] text-slate-500">
        Routing: {plan.provider === "here" ? "HERE (truck profile)" : "OSRM (truck speed-capped)"} · Weather:
        Open-Meteo. Drive times assume no rest breaks.
      </p>
    </section>
  );
}
