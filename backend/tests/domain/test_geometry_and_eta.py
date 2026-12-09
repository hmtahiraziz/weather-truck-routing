from datetime import UTC, datetime, timedelta

import pytest

from routing.domain.checkpoints import ownership_ranges, plan_checkpoints
from routing.domain.geometry import (
    corridor_grid,
    cumulative_miles,
    haversine_miles,
    point_at_distance,
    sample_distances,
    simplify,
    slice_polyline,
)
from routing.domain.models import RouteGeometry

DEPART = datetime(2026, 12, 10, 14, 0, tzinfo=UTC)


def straight_route(miles_per_leg: list[float], mph_per_leg: list[float]) -> RouteGeometry:
    """A due-north route with legs of given length and speed."""
    coords = [(40.0, -100.0)]
    for m in miles_per_leg:
        coords.append((coords[-1][0] + m / 69.0, -100.0))
    cum = cumulative_miles(coords)
    secs = [0.0]
    for i, mph in enumerate(mph_per_leg):
        secs.append(secs[-1] + (cum[i + 1] - cum[i]) / mph * 3600)
    return RouteGeometry(coords=coords, cum_miles=cum, cum_seconds=secs)


def test_haversine_known_distance():
    # Denver -> Salt Lake City is ~371 miles great-circle.
    assert haversine_miles((39.7392, -104.9903), (40.7608, -111.8910)) == pytest.approx(371, abs=3)


@pytest.mark.parametrize(
    ("total", "interval", "expected"),
    [
        (100, 25, [0, 25, 50, 75, 100]),
        (110, 25, [0, 25, 50, 75, 100, 110]),
        (100.3, 25, [0, 25, 50, 75, 100.3]),  # 100 merged into the destination
        (8, 10, [0, 8]),  # shorter than the interval: origin + destination
        (120, 50, [0, 50, 100, 120]),
    ],
)
def test_sample_distances(total, interval, expected):
    assert sample_distances(total, interval) == pytest.approx(expected)


@pytest.mark.parametrize("interval", [10, 25, 50])
def test_checkpoints_land_at_exact_distances(interval):
    route = straight_route([60, 60, 60], [60, 60, 60])
    cps = plan_checkpoints(route, DEPART, interval)
    assert cps[0].mile == 0 and cps[-1].mile == pytest.approx(route.distance_miles)
    for cp in cps:
        along = haversine_miles(route.coords[0], cp.point)
        assert along == pytest.approx(cp.mile, abs=0.05)


def test_eta_uses_per_segment_speed_not_average():
    # 60 mi at 30 mph (2 h) then 60 mi at 60 mph (1 h).
    route = straight_route([60, 60], [30, 60])
    cps = {round(c.mile): c.eta for c in plan_checkpoints(route, DEPART, 30)}
    assert cps[30] - DEPART == pytest.approx(timedelta(hours=1), abs=timedelta(seconds=30))
    assert cps[60] - DEPART == pytest.approx(timedelta(hours=2), abs=timedelta(seconds=30))
    assert cps[90] - DEPART == pytest.approx(timedelta(hours=2.5), abs=timedelta(seconds=30))
    assert cps[120] - DEPART == pytest.approx(timedelta(hours=3), abs=timedelta(seconds=30))


def test_etas_are_monotonic():
    route = straight_route([10, 50, 5, 80], [25, 65, 15, 55])
    etas = [c.eta for c in plan_checkpoints(route, DEPART, 10)]
    assert etas == sorted(etas)


def test_ownership_ranges_tile_the_route():
    ranges = ownership_ranges([0, 25, 50, 60], 60)
    assert ranges == [(0, 12.5), (12.5, 37.5), (37.5, 55), (55, 60)]
    assert sum(b - a for a, b in ranges) == 60


def test_point_at_distance_and_slice():
    coords = [(0.0, 0.0), (0.0, 1.0), (0.0, 2.0)]
    cum = cumulative_miles(coords)
    mid = point_at_distance(coords, cum, cum[-1] / 2)
    assert mid == pytest.approx((0.0, 1.0))
    sl = slice_polyline(coords, cum, cum[1] / 2, cum[1] * 1.5)
    assert sl[0] == pytest.approx((0.0, 0.5))
    assert sl[1] == (0.0, 1.0)
    assert sl[-1] == pytest.approx((0.0, 1.5))


def test_simplify_keeps_endpoints_and_corners():
    line = [(0.0, i / 100) for i in range(101)] + [(i / 100, 1.0) for i in range(1, 101)]
    keep = simplify(line, tolerance_miles=0.1)
    assert keep == [0, 100, 200]


def test_corridor_grid_respects_budget_and_buffer():
    coords = [(40.0, -105.0), (40.0, -100.0)]
    cum = cumulative_miles(coords)
    grid = corridor_grid([(coords, cum)], buffer_miles=30, max_points=200)
    assert 50 < len(grid) <= 200
    for lat, _ in grid:
        assert abs(lat - 40.0) * 69 <= 30.5
