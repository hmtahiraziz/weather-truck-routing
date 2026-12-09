"""Geometry along a polyline, in miles. Pure functions, no dependencies."""

from __future__ import annotations

import itertools
import math
from bisect import bisect_right
from collections.abc import Sequence

from .models import LatLon

EARTH_RADIUS_MI = 3958.7613
MILES_PER_DEG_LAT = 69.0


def haversine_miles(a: LatLon, b: LatLon) -> float:
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    dlat, dlon = lat2 - lat1, lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_MI * math.asin(min(1.0, math.sqrt(h)))


def cumulative_miles(coords: Sequence[LatLon]) -> list[float]:
    out = [0.0]
    for a, b in itertools.pairwise(coords):
        out.append(out[-1] + haversine_miles(a, b))
    return out


def interpolate(xs: Sequence[float], ys: Sequence[float], x: float) -> float:
    """Piecewise-linear y(x) for non-decreasing ``xs``; clamps outside the range."""
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    i = bisect_right(xs, x) - 1
    x0, x1 = xs[i], xs[i + 1]
    if x1 == x0:
        return ys[i]
    t = (x - x0) / (x1 - x0)
    return ys[i] + t * (ys[i + 1] - ys[i])


def point_at_distance(coords: Sequence[LatLon], cum: Sequence[float], miles: float) -> LatLon:
    """The point ``miles`` along the polyline (linear between vertices)."""
    if miles <= 0:
        return coords[0]
    if miles >= cum[-1]:
        return coords[-1]
    i = bisect_right(cum, miles) - 1
    seg = cum[i + 1] - cum[i]
    t = 0.0 if seg == 0 else (miles - cum[i]) / seg
    (la, lo), (lb, lob) = coords[i], coords[i + 1]
    return (la + t * (lb - la), lo + t * (lob - lo))


def sample_distances(total_miles: float, interval_miles: float) -> list[float]:
    """Checkpoint distances: 0, N, 2N, … and always the destination.

    A multiple of N that lands within 0.5 mi of the destination is merged into it
    so there is never a near-duplicate final checkpoint.
    """
    if interval_miles <= 0:
        raise ValueError("interval_miles must be positive")
    out = [0.0]
    d = interval_miles
    while d < total_miles - 0.5:
        out.append(d)
        d += interval_miles
    if total_miles > 0:
        out.append(total_miles)
    return out


def slice_polyline(coords: Sequence[LatLon], cum: Sequence[float], start: float, end: float) -> list[LatLon]:
    """Sub-polyline between two distances, with exact interpolated endpoints."""
    pts = [point_at_distance(coords, cum, start)]
    i = bisect_right(cum, start)
    while i < len(cum) and cum[i] < end:
        pts.append(coords[i])
        i += 1
    pts.append(point_at_distance(coords, cum, end))
    return pts


def _local_xy(p: LatLon, lat0: float) -> tuple[float, float]:
    """Equirectangular projection to miles; accurate enough at corridor scale."""
    return (p[1] * MILES_PER_DEG_LAT * math.cos(math.radians(lat0)), p[0] * MILES_PER_DEG_LAT)


def simplify(coords: Sequence[LatLon], tolerance_miles: float) -> list[int]:
    """Douglas–Peucker. Returns the indices of the vertices to keep (iterative)."""
    n = len(coords)
    if n <= 2:
        return list(range(n))
    lat0 = sum(c[0] for c in coords) / n
    xy = [_local_xy(c, lat0) for c in coords]
    keep = [False] * n
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    tol2 = tolerance_miles**2
    while stack:
        a, b = stack.pop()
        ax, ay = xy[a]
        bx, by = xy[b]
        dx, dy = bx - ax, by - ay
        seg2 = dx * dx + dy * dy
        best, best_i = -1.0, -1
        for i in range(a + 1, b):
            px, py = xy[i]
            if seg2 == 0:
                d2 = (px - ax) ** 2 + (py - ay) ** 2
            else:
                t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / seg2))
                d2 = (px - ax - t * dx) ** 2 + (py - ay - t * dy) ** 2
            if d2 > best:
                best, best_i = d2, i
        if best > tol2:
            keep[best_i] = True
            stack.append((a, best_i))
            stack.append((best_i, b))
    return [i for i in range(n) if keep[i]]


def densify(coords: Sequence[LatLon], cum: Sequence[float], step_miles: float) -> list[LatLon]:
    """Points every ``step_miles`` along the polyline (including both ends)."""
    return [point_at_distance(coords, cum, d) for d in sample_distances(cum[-1], step_miles)]


def corridor_grid(
    polylines: Sequence[tuple[Sequence[LatLon], Sequence[float]]],
    buffer_miles: float,
    max_points: int,
) -> list[LatLon]:
    """A regular lat/lon grid covering the corridor within ``buffer_miles`` of any route.

    Grid spacing adapts so the result has at most ``max_points`` points.
    """
    step = max(1.0, buffer_miles / 4)
    samples: list[LatLon] = []
    for coords, cum in polylines:
        samples.extend(densify(coords, cum, step_miles=step))
    if not samples:
        return []

    lat0 = sum(p[0] for p in samples) / len(samples)
    cos0 = math.cos(math.radians(lat0))
    min_lat = min(p[0] for p in samples) - buffer_miles / MILES_PER_DEG_LAT
    max_lat = max(p[0] for p in samples) + buffer_miles / MILES_PER_DEG_LAT
    min_lon = min(p[1] for p in samples) - buffer_miles / (MILES_PER_DEG_LAT * cos0)
    max_lon = max(p[1] for p in samples) + buffer_miles / (MILES_PER_DEG_LAT * cos0)

    # Bucket route samples into cells of buffer size for fast proximity tests.
    cell = buffer_miles
    buckets: dict[tuple[int, int], list[tuple[float, float]]] = {}
    for p in samples:
        x, y = _local_xy(p, lat0)
        buckets.setdefault((int(x // cell), int(y // cell)), []).append((x, y))

    def near(p: LatLon) -> bool:
        x, y = _local_xy(p, lat0)
        cx, cy = int(x // cell), int(y // cell)
        for i in (cx - 1, cx, cx + 1):
            for j in (cy - 1, cy, cy + 1):
                for sx, sy in buckets.get((i, j), ()):
                    if (sx - x) ** 2 + (sy - y) ** 2 <= buffer_miles**2:
                        return True
        return False

    # Initial spacing estimate from corridor area, then widen until within budget.
    approx_len = len(samples) * step  # total route length; overlaps make this an upper bound
    spacing = max(3.0, math.sqrt(approx_len * 2 * buffer_miles / max_points))
    while True:
        dlat = spacing / MILES_PER_DEG_LAT
        dlon = spacing / (MILES_PER_DEG_LAT * cos0)
        grid: list[LatLon] = []
        lat = min_lat
        while lat <= max_lat:
            lon = min_lon
            while lon <= max_lon:
                if near((lat, lon)):
                    grid.append((round(lat, 4), round(lon, 4)))
                lon += dlon
            lat += dlat
        if len(grid) <= max_points:
            return grid
        spacing *= 1.15
