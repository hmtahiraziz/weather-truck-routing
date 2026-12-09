import { useMutation, useQuery } from "@tanstack/react-query";
import { lazy, Suspense } from "react";
import { api, ApiError } from "./api/client";
import type { PlanRequest } from "./api/schema";
import { ForecastPanel } from "./components/ForecastPanel";
import { Results } from "./components/Results";
import { TripForm } from "./components/TripForm";
import { useUi } from "./store";

// The map library is the heaviest chunk; the form renders while it loads.
const MapView = lazy(() => import("./map/MapView").then((m) => ({ default: m.MapView })));

export default function App() {
  const plan = useMutation({
    mutationFn: (req: PlanRequest) => api.planTrip(req),
    onSuccess: (p) => {
      const ui = useUi.getState();
      ui.selectRoute(p.recommended_route_id);
      ui.setPlaying(false);
    },
  });
  const current = plan.data;

  const heatmap = useQuery({
    queryKey: ["heatmap", current?.trip_id],
    queryFn: ({ signal }) => api.heatmap(current!, signal),
    enabled: !!current,
    staleTime: 30 * 60_000,
    retry: 1,
  });

  const error = plan.error instanceof ApiError ? plan.error : plan.error ? new ApiError(plan.error.message, 0) : null;

  return (
    <div className="flex min-h-dvh flex-col md:h-dvh md:flex-row">
      <aside className="sidebar order-2 md:order-1" aria-label="Trip planner">
        <header className="mb-4 flex items-center gap-2.5">
          <div className="logo" aria-hidden>
            <svg viewBox="0 0 24 24" width="18" height="18"><path d="M2 6h12v9H2zM14 9h4l3 3v3h-7z" fill="currentColor"/><circle cx="6" cy="17" r="2" fill="currentColor"/><circle cx="17" cy="17" r="2" fill="currentColor"/></svg>
          </div>
          <div>
            <h1 className="text-[15px] font-semibold leading-tight text-slate-900">Weather-Aware Truck Routing</h1>
            <p className="text-xs text-slate-500">Safest route by forecast weather, load and time</p>
          </div>
        </header>

        <TripForm
          onSubmit={(req) => plan.mutate(req)}
          pending={plan.isPending}
          hasPlan={!!current}
          fieldErrors={error?.fields ?? {}}
        />

        <div className="mt-5" aria-live="polite">
          {error && (
            <div className="banner banner-bad mb-3" role="alert">
              {error.message}
            </div>
          )}
          {plan.isPending && !current && <ResultsSkeleton />}
          {current && <Results plan={current} stale={plan.isPending} />}
          {!current && !plan.isPending && !error && (
            <p className="rounded-lg border border-dashed border-slate-300 p-4 text-sm text-slate-500">
              Enter a trip or pick an example. You'll get three route options with weather checked along each
              one at the times the truck will actually be there.
            </p>
          )}
        </div>
      </aside>

      <main className="relative order-1 flex-1 md:order-2">
        <div className="h-[55vh] md:h-full">
          <Suspense fallback={<div className="h-full w-full animate-pulse bg-slate-200" />}>
            <MapView plan={current} heatmap={heatmap.data} />
          </Suspense>
        </div>
        {plan.isPending && (
          <div className="map-status" role="status">
            <span className="spinner" aria-hidden /> Checking routes and weather…
          </div>
        )}
        {/* Below the map on phones, floating over it on wider screens. */}
        <div className="p-2 md:absolute md:right-4 md:bottom-9 md:left-4 md:max-w-[34rem] md:p-0">
          <ForecastPanel
            heatmap={heatmap.data}
            loading={heatmap.isFetching}
            error={heatmap.error ? "Heatmap unavailable" : null}
          />
        </div>
      </main>
    </div>
  );
}

function ResultsSkeleton() {
  return (
    <div className="space-y-3" aria-hidden>
      {[0, 1, 2].map((i) => (
        <div key={i} className="h-36 animate-pulse rounded-xl bg-slate-200/70" />
      ))}
    </div>
  );
}
