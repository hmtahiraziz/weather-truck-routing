"""Open-Meteo hourly forecast, batched over many coordinates per request.

Points are snapped to a grid (``cell_deg``) so nearby checkpoints, and the same
place on different routes, share one forecast and one cache entry. The model
grid is a few km, so 0.05° (~3.5 mi) loses nothing.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from django.core.cache import cache

from routing.domain.models import LatLon
from routing.domain.weather import HourlySeries, to_inches, to_mph

from .base import ProviderError

log = logging.getLogger(__name__)

HOURLY_VARS = "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall"
BATCH_SIZE = 100
CACHE_TTL_S = 30 * 60
MAX_PARALLEL = 4


def _hour_floor(t: datetime) -> datetime:
    return t.astimezone(UTC).replace(minute=0, second=0, microsecond=0)


class OpenMeteoProvider:
    def __init__(self, client: httpx.Client, base_url: str, cell_deg: float = 0.05) -> None:
        self.client = client
        self.base_url = base_url.rstrip("/")
        self.cell_deg = cell_deg

    def snap(self, p: LatLon) -> LatLon:
        c = self.cell_deg
        return (round(round(p[0] / c) * c, 4), round(round(p[1] / c) * c, 4))

    def hourly(self, points: Sequence[LatLon], start: datetime, end: datetime) -> list[HourlySeries | None]:
        start_h = _hour_floor(start)
        end_h = _hour_floor(end) + timedelta(hours=1)
        window = f"{start_h:%Y-%m-%dT%H}/{end_h:%Y-%m-%dT%H}"

        cells = [self.snap(p) for p in points]
        unique = list(dict.fromkeys(cells))
        keys = {c: f"om:{c[0]}:{c[1]}:{window}" for c in unique}
        found: dict[LatLon, HourlySeries | None] = {}
        cached = cache.get_many(list(keys.values()))
        for c in unique:
            if keys[c] in cached:
                found[c] = cached[keys[c]]
        missing = [c for c in unique if c not in found]

        if missing:
            batches = [missing[i : i + BATCH_SIZE] for i in range(0, len(missing), BATCH_SIZE)]
            with ThreadPoolExecutor(max_workers=MAX_PARALLEL) as pool:
                results = pool.map(lambda b: self._fetch(b, start_h, end_h), batches)
            fresh: dict[str, HourlySeries | None] = {}
            for batch, series_list in zip(batches, results, strict=True):
                for c, s in zip(batch, series_list, strict=True):
                    found[c] = s
                    if s is not None:
                        fresh[keys[c]] = s
            cache.set_many(fresh, CACHE_TTL_S)
        log.info("weather: %d points, %d cells, %d fetched", len(points), len(unique), len(missing))
        return [found[c] for c in cells]

    def _fetch(self, cells: list[LatLon], start: datetime, end: datetime) -> list[HourlySeries | None]:
        params = {
            "latitude": ",".join(f"{c[0]}" for c in cells),
            "longitude": ",".join(f"{c[1]}" for c in cells),
            "hourly": HOURLY_VARS,
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "timezone": "GMT",
            "timeformat": "unixtime",
            "start_hour": f"{start:%Y-%m-%dT%H:00}",
            "end_hour": f"{end:%Y-%m-%dT%H:00}",
        }
        try:
            resp = self.client.get(f"{self.base_url}/v1/forecast", params=params)
        except httpx.HTTPError as exc:
            raise ProviderError("Weather service unreachable.") from exc
        if not resp.is_success:
            reason = _error_reason(resp)
            raise ProviderError(f"Weather service error ({resp.status_code}){reason}.")
        payload = resp.json()
        items = payload if isinstance(payload, list) else [payload]
        if len(items) != len(cells):
            raise ProviderError("Weather service returned an unexpected number of locations.")
        return [parse_series(item) for item in items]


def _error_reason(resp: httpx.Response) -> str:
    try:
        return f": {resp.json().get('reason')}"
    except ValueError:
        return ""


def parse_series(item: dict[str, Any]) -> HourlySeries | None:
    """Normalise one Open-Meteo location to mph and inches, using the reported units."""
    hourly = item.get("hourly")
    units = item.get("hourly_units", {})
    if not hourly or not hourly.get("time"):
        return None

    def conv(name: str, fn: Any) -> list[float | None]:
        unit = units.get(name, "")
        return [None if v is None else fn(v, unit) for v in hourly.get(name, [])]

    rain = conv("rain", to_inches)
    showers = conv("showers", to_inches)
    # Liquid rain rate = rain + showers. Snow water content is deliberately excluded.
    liquid = [None if r is None else r + (s or 0.0) for r, s in zip(rain, showers, strict=False)]
    return HourlySeries(
        times=[float(t) for t in hourly["time"]],
        wind_mph=conv("wind_speed_10m", to_mph),
        gust_mph=conv("wind_gusts_10m", to_mph),
        rain_in_hr=liquid,
        snow_in_hr=conv("snowfall", to_inches),
    )
