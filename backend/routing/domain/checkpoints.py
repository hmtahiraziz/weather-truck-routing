"""Checkpoint placement and ETAs along a route."""

from __future__ import annotations

import itertools
from dataclasses import dataclass
from datetime import datetime, timedelta

from .geometry import interpolate, point_at_distance, sample_distances
from .models import LatLon, RouteGeometry


@dataclass(frozen=True)
class PlannedCheckpoint:
    mile: float
    point: LatLon
    eta: datetime


def elapsed_seconds_at(route: RouteGeometry, miles: float) -> float:
    """Driving time to reach ``miles`` along the route.

    Interpolates the provider's own per-segment timings, so slow urban stretches
    and fast interstate stretches are both reflected (no average speed).
    """
    return interpolate(route.cum_miles, route.cum_seconds, miles)


def plan_checkpoints(
    route: RouteGeometry, departure: datetime, interval_miles: float
) -> list[PlannedCheckpoint]:
    """Checkpoints every ``interval_miles`` (plus origin and destination) with ETAs.

    ETAs assume continuous driving from ``departure`` (no rest breaks).
    """
    return [
        PlannedCheckpoint(
            mile=d,
            point=point_at_distance(route.coords, route.cum_miles, d),
            eta=departure + timedelta(seconds=elapsed_seconds_at(route, d)),
        )
        for d in sample_distances(route.distance_miles, interval_miles)
    ]


def ownership_ranges(miles: list[float], total: float) -> list[tuple[float, float]]:
    """The stretch of road each checkpoint represents.

    Each checkpoint owns the miles nearer to it than to its neighbours, so the
    ranges tile ``[0, total]`` exactly and miles-per-level add up to route length.
    """
    if not miles:
        return []
    bounds = [0.0] + [(a + b) / 2 for a, b in itertools.pairwise(miles)] + [total]
    return list(itertools.pairwise(bounds))
