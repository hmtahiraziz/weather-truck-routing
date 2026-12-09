"""Provider interfaces. Services depend on these, never on a concrete API."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from routing.domain.models import LatLon, RouteGeometry
from routing.domain.weather import HourlySeries


class ProviderError(Exception):
    """An upstream API failed or returned something unusable (HTTP 503)."""


class NoRouteError(Exception):
    """The routing provider could not find a route between the points (HTTP 422)."""


@dataclass(frozen=True)
class Place:
    label: str
    lat: float
    lon: float


class RoutingProvider(Protocol):
    name: str

    def routes(
        self, origin: LatLon, destination: LatLon, departure: datetime, weight_lb: float
    ) -> list[RouteGeometry]:
        """The provider's main route plus any alternatives it offers (best first)."""
        ...

    def route_via(
        self, origin: LatLon, via: LatLon, destination: LatLon, departure: datetime, weight_lb: float
    ) -> RouteGeometry | None:
        """A single route forced through ``via`` (used to build extra alternatives)."""
        ...


class GeocodingProvider(Protocol):
    def suggest(self, query: str, limit: int = 6) -> list[Place]: ...


class WeatherProvider(Protocol):
    def hourly(self, points: Sequence[LatLon], start: datetime, end: datetime) -> list[HourlySeries | None]:
        """Hourly series covering ``[start, end]`` for each point (None if unavailable)."""
        ...
