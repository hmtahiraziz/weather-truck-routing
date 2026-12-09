"""In-memory providers so service and API tests are deterministic and offline."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import datetime, timedelta

from routing.domain.geometry import cumulative_miles
from routing.domain.models import LatLon, RouteGeometry
from routing.domain.weather import HourlySeries


def line_route(origin: LatLon, destination: LatLon, bend: float = 0.0, mph: float = 60, n: int = 50):
    """A route from origin to destination, bowed sideways by ``bend`` degrees."""
    coords = []
    for i in range(n + 1):
        t = i / n
        lat = origin[0] + t * (destination[0] - origin[0]) + bend * 4 * t * (1 - t)
        lon = origin[1] + t * (destination[1] - origin[1])
        coords.append((lat, lon))
    cum = cumulative_miles(coords)
    return RouteGeometry(coords=coords, cum_miles=cum, cum_seconds=[c / mph * 3600 for c in cum])


class FakeRouting:
    name = "fake"

    def __init__(self, bends: Sequence[float] = (0.0, 0.6, -0.6), mph: Sequence[float] = (65, 60, 55)):
        self.bends, self.mph = bends, mph

    def routes(self, origin, destination, departure, weight_lb):
        return [line_route(origin, destination, b, m) for b, m in zip(self.bends, self.mph, strict=True)]

    def route_via(self, origin, via, destination, departure, weight_lb):
        return None


WeatherFn = Callable[[LatLon, float], tuple[float, float, float]]  # -> wind, rain, snow


class FakeWeather:
    """Weather defined by a function of (point, unix time)."""

    def __init__(self, fn: WeatherFn):
        self.fn = fn

    def hourly(self, points: Sequence[LatLon], start: datetime, end: datetime) -> list[HourlySeries | None]:
        t0 = start.replace(minute=0, second=0, microsecond=0)
        hours = [t0 + timedelta(hours=h) for h in range(int((end - t0).total_seconds() // 3600) + 2)]
        out = []
        for p in points:
            vals = [self.fn(p, t.timestamp()) for t in hours]
            out.append(
                HourlySeries(
                    times=[t.timestamp() for t in hours],
                    wind_mph=[v[0] for v in vals],
                    gust_mph=[v[0] * 1.3 for v in vals],
                    rain_in_hr=[v[1] for v in vals],
                    snow_in_hr=[v[2] for v in vals],
                )
            )
        return out
