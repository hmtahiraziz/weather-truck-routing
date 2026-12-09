"""Make sure there are 3 distinct route options.

Routing APIs often return fewer alternatives than asked for. Extra candidates
are built by forcing the route through a waypoint offset sideways from the
straight line between origin and destination. Near-duplicates and absurd
detours are rejected.
"""

from __future__ import annotations

import logging
import math
from datetime import datetime

from routing.domain.geometry import MILES_PER_DEG_LAT, densify, haversine_miles
from routing.domain.models import LatLon, RouteGeometry
from routing.providers.base import RoutingProvider

log = logging.getLogger(__name__)

DUPLICATE_OVERLAP = 0.85  # share of a candidate's length lying on an existing route
OVERLAP_RADIUS_MI = 0.6
MAX_DETOUR_RATIO = 1.5  # reject candidates longer than 1.5x the shortest route
MAX_BACKTRACK = 0.02  # reject candidates that re-drive >2% of their length (spurs)
# (position along the straight line, sideways offset as a share of its length)
VIA_OFFSETS: tuple[tuple[float, float], ...] = (
    (0.5, 0.2),
    (0.5, -0.2),
    (0.5, 0.4),
    (0.5, -0.4),
    (0.35, 0.25),
    (0.35, -0.25),
    (0.65, 0.25),
    (0.65, -0.25),
)


def via_points(origin: LatLon, destination: LatLon) -> list[LatLon]:
    lat0 = math.radians((origin[0] + destination[0]) / 2)
    kx = MILES_PER_DEG_LAT * math.cos(lat0)
    ky = MILES_PER_DEG_LAT
    ox, oy = origin[1] * kx, origin[0] * ky
    dx, dy = destination[1] * kx - ox, destination[0] * ky - oy
    out = []
    for along, side in VIA_OFFSETS:
        # (-dy, dx) is perpendicular to the origin→destination vector.
        x = ox + along * dx - side * dy
        y = oy + along * dy + side * dx
        out.append((y / ky, x / kx))
    return out


def overlap_share(candidate: RouteGeometry, existing: RouteGeometry) -> float:
    """Share of ``candidate`` (by sampled length) within ~0.6 mi of ``existing``."""
    cell = OVERLAP_RADIUS_MI / MILES_PER_DEG_LAT
    buckets: set[tuple[int, int]] = set()
    for lat, lon in densify(existing.coords, existing.cum_miles, 0.5):
        buckets.add((int(lat // cell), int(lon // cell)))
    pts = densify(candidate.coords, candidate.cum_miles, 1.0)
    hits = 0
    for lat, lon in pts:
        i, j = int(lat // cell), int(lon // cell)
        if any((i + a, j + b) in buckets for a in (-1, 0, 1) for b in (-2, -1, 0, 1, 2)):
            hits += 1
    return hits / len(pts) if pts else 1.0


def backtrack_share(route: RouteGeometry, min_gap_miles: float = 3.0) -> float:
    """Share of the route that re-drives road it already used (a dead-end spur to a waypoint)."""
    cell = OVERLAP_RADIUS_MI / 2 / MILES_PER_DEG_LAT
    seen: dict[tuple[int, int], float] = {}
    pts = densify(route.coords, route.cum_miles, 0.5)
    hits = 0
    for k, (lat, lon) in enumerate(pts):
        mile = k * 0.5
        key = (int(lat // cell), int(lon // cell))
        earlier = [seen.get((key[0] + a, key[1] + b)) for a in (-1, 0, 1) for b in (-1, 0, 1)]
        if any(m is not None and mile - m > min_gap_miles for m in earlier):
            hits += 1
        seen.setdefault(key, mile)
    return hits / len(pts) if pts else 0.0


def is_duplicate(candidate: RouteGeometry, kept: list[RouteGeometry]) -> bool:
    return any(overlap_share(candidate, r) > DUPLICATE_OVERLAP for r in kept)


def three_routes(
    provider: RoutingProvider,
    origin: LatLon,
    destination: LatLon,
    departure: datetime,
    weight_lb: float,
    want: int = 3,
) -> list[RouteGeometry]:
    kept: list[RouteGeometry] = []
    for r in provider.routes(origin, destination, departure, weight_lb):
        if not is_duplicate(r, kept):
            kept.append(r)
    if not kept:
        return kept

    shortest = min(r.distance_miles for r in kept)
    straight = haversine_miles(origin, destination)
    # Via points only make sense for trips long enough to have parallel roads.
    if straight > 15:
        for via in via_points(origin, destination):
            if len(kept) >= want:
                break
            cand = provider.route_via(origin, via, destination, departure, weight_lb)
            if cand is None:
                continue
            if cand.distance_miles > MAX_DETOUR_RATIO * shortest:
                log.info("via candidate rejected: detour %.0f mi", cand.distance_miles)
                continue
            if backtrack_share(cand) > MAX_BACKTRACK:
                log.info("via candidate rejected: doubles back on itself")
                continue
            if is_duplicate(cand, kept):
                log.info("via candidate rejected: duplicate")
                continue
            kept.append(cand)
    return kept[:want]
