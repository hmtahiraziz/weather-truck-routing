"""Weather heatmap over the trip corridor for the next 0–48 hours.

The whole 49-hour series is computed once and sent in a compact column form,
so the frontend slider never needs another request.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from routing.domain.geometry import corridor_grid
from routing.domain.models import RouteGeometry
from routing.domain.risk import WindMetric, assess
from routing.providers.base import WeatherProvider

HOURS = 48


@dataclass
class Heatmap:
    hours: list[int]  # epoch seconds, hour 0 = the current hour
    points: list[tuple[float, float]]  # (lon, lat)
    risk: list[list[int | None]]  # [hour][point], 0–4
    wind: list[list[float | None]]  # mph
    rain: list[list[float | None]]  # in/hr
    snow: list[list[float | None]]  # in/hr


def build_heatmap(
    routes: list[RouteGeometry],
    load_weight_lb: float,
    weather: WeatherProvider,
    buffer_miles: float,
    max_points: int,
    wind_metric: WindMetric = "sustained",
    now: datetime | None = None,
) -> Heatmap:
    start = (now or datetime.now(UTC)).replace(minute=0, second=0, microsecond=0)
    hours = [start + timedelta(hours=h) for h in range(HOURS + 1)]
    grid = corridor_grid([(r.coords, r.cum_miles) for r in routes], buffer_miles, max_points)
    series = weather.hourly(grid, hours[0], hours[-1])

    risk: list[list[int | None]] = []
    wind: list[list[float | None]] = []
    rain: list[list[float | None]] = []
    snow: list[list[float | None]] = []
    for t in hours:
        r_row: list[int | None] = []
        w_row: list[float | None] = []
        p_row: list[float | None] = []
        s_row: list[float | None] = []
        for s in series:
            sample = s.at(t) if s else None
            if sample is None:
                r_row.append(None)
                w_row.append(None)
                p_row.append(None)
                s_row.append(None)
                continue
            r_row.append(int(assess(sample, load_weight_lb, wind_metric).level))
            w_row.append(round(sample.gust_mph if wind_metric == "gust" else sample.wind_mph, 1))
            p_row.append(round(sample.rain_in_hr, 3))
            s_row.append(round(sample.snow_in_hr, 3))
        risk.append(r_row)
        wind.append(w_row)
        rain.append(p_row)
        snow.append(s_row)

    return Heatmap(
        hours=[int(t.timestamp()) for t in hours],
        points=[(lon, lat) for lat, lon in grid],
        risk=risk,
        wind=wind,
        rain=rain,
        snow=snow,
    )
