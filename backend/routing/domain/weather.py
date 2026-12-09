"""Hourly weather series → a sample at an exact time."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from .models import WeatherSample

CM_PER_INCH = 2.54
KMH_PER_MPH = 1.609344
MS_PER_MPH = 0.44704


def to_mph(value: float, unit: str) -> float:
    u = unit.lower().replace(" ", "")
    if u in ("mph", "mp/h"):
        return value
    if u in ("km/h", "kmh"):
        return value / KMH_PER_MPH
    if u in ("m/s", "ms"):
        return value / MS_PER_MPH
    raise ValueError(f"Unsupported wind unit: {unit}")


def to_inches(value: float, unit: str) -> float:
    u = unit.lower().strip()
    if u in ("inch", "in", "inches"):
        return value
    if u == "cm":
        return value / CM_PER_INCH
    if u == "mm":
        return value / (CM_PER_INCH * 10)
    raise ValueError(f"Unsupported precipitation unit: {unit}")


@dataclass(frozen=True)
class HourlySeries:
    """Hourly values for one location, already in mph / inches per hour.

    ``times`` are UTC epoch seconds at the top of each hour. Precipitation values
    are the total for the preceding hour, i.e. an hourly rate.
    """

    times: list[float]
    wind_mph: list[float | None]
    gust_mph: list[float | None]
    rain_in_hr: list[float | None]
    snow_in_hr: list[float | None]

    def at(self, when: datetime) -> WeatherSample | None:
        """Linear interpolation between the two hours around ``when``.

        Returns None if ``when`` is outside the series or a value is missing:
        missing data is reported as such, never treated as calm.
        """
        t = when.timestamp()
        if not self.times or t < self.times[0] or t > self.times[-1]:
            return None
        i = 0
        while i + 1 < len(self.times) and self.times[i + 1] <= t:
            i += 1
        j = min(i + 1, len(self.times) - 1)
        span = self.times[j] - self.times[i]
        f = 0.0 if span == 0 else (t - self.times[i]) / span

        def lerp(series: list[float | None]) -> float | None:
            a, b = series[i], series[j]
            if a is None or b is None:
                return None
            return a + f * (b - a)

        vals = [lerp(s) for s in (self.wind_mph, self.gust_mph, self.rain_in_hr, self.snow_in_hr)]
        wind, gust, rain, snow = vals
        if wind is None or rain is None or snow is None:
            return None
        return WeatherSample(
            wind_mph=wind,
            gust_mph=gust if gust is not None else wind,
            rain_in_hr=rain,
            snow_in_hr=snow,
        )
