"""Domain value objects. Pure data: no I/O, no Django."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import IntEnum

# (lat, lon) in decimal degrees.
LatLon = tuple[float, float]


class RiskLevel(IntEnum):
    """Ordinal risk scale. The integer value is the score used for averages."""

    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self) -> str:
        return self.name.replace("_", " ").title()


@dataclass(frozen=True)
class WeatherSample:
    """Weather at one place and time, normalised to US units."""

    wind_mph: float
    gust_mph: float
    rain_in_hr: float
    snow_in_hr: float


@dataclass(frozen=True)
class RouteGeometry:
    """A drivable route as returned by a routing provider.

    ``cum_miles`` and ``cum_seconds`` have one entry per vertex of ``coords``
    (both start at 0) and are monotonically non-decreasing.
    """

    coords: list[LatLon]
    cum_miles: list[float]
    cum_seconds: list[float]
    source: str = "provider"

    @property
    def distance_miles(self) -> float:
        return self.cum_miles[-1]

    @property
    def duration_s(self) -> float:
        return self.cum_seconds[-1]


@dataclass(frozen=True)
class RiskAssessment:
    level: RiskLevel
    driver: str  # "wind" | "rain" | "snow" | "none"
    explanation: str
    factor_levels: dict[str, RiskLevel]
    load_rule_applied: bool = False


@dataclass(frozen=True)
class Checkpoint:
    mile: float
    point: LatLon
    eta: datetime
    weather: WeatherSample | None
    assessment: RiskAssessment | None  # None when weather data is unavailable


@dataclass
class RouteSummary:
    miles_by_level: dict[RiskLevel, float]
    no_data_miles: float
    avg_risk: float
    max_level: RiskLevel | None
    distance_miles: float
    duration_s: float

    @property
    def no_travel_miles(self) -> float:
        return self.miles_by_level[RiskLevel.NO_TRAVEL]

    @property
    def severe_miles(self) -> float:
        return self.miles_by_level[RiskLevel.SEVERE]

    @property
    def high_miles(self) -> float:
        return self.miles_by_level[RiskLevel.HIGH]


@dataclass
class RankedRoute:
    route_id: str
    summary: RouteSummary
    rank: int = 0
    reasons: list[str] = field(default_factory=list)
