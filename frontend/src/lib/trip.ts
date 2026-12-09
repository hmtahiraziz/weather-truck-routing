import type { Route } from "../api/schema";

/** Linear interpolation of y(x) over non-decreasing xs, clamped to the ends. */
export function interp(xs: readonly number[], ys: readonly number[], x: number): number {
  const n = xs.length;
  if (n === 0) return NaN;
  if (x <= xs[0]!) return ys[0]!;
  if (x >= xs[n - 1]!) return ys[n - 1]!;
  let lo = 0;
  let hi = n - 1;
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1;
    if (xs[mid]! <= x) lo = mid;
    else hi = mid;
  }
  const x0 = xs[lo]!;
  const x1 = xs[hi]!;
  const t = x1 === x0 ? 0 : (x - x0) / (x1 - x0);
  return ys[lo]! + t * (ys[hi]! - ys[lo]!);
}

export type TruckState =
  | { status: "before"; lonlat: [number, number] }
  | { status: "driving"; lonlat: [number, number]; mile: number }
  | { status: "arrived"; lonlat: [number, number] };

/**
 * Where the truck is at a given moment: time → mile from checkpoint ETAs,
 * then mile → position along the route polyline.
 */
export function truckAt(route: Route, timeMs: number): TruckState {
  const cps = route.checkpoints;
  const times = cps.map((c) => Date.parse(c.eta));
  const miles = cps.map((c) => c.mile);
  const first = route.polyline[0]!;
  const last = route.polyline[route.polyline.length - 1]!;
  if (timeMs < times[0]!) return { status: "before", lonlat: first };
  if (timeMs >= times[times.length - 1]!) return { status: "arrived", lonlat: last };
  const mile = interp(times, miles, timeMs);
  const lon = interp(
    route.polyline_miles,
    route.polyline.map((p) => p[0]),
    mile,
  );
  const lat = interp(
    route.polyline_miles,
    route.polyline.map((p) => p[1]),
    mile,
  );
  return { status: "driving", lonlat: [lon, lat], mile };
}
