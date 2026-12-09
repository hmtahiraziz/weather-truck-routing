"""OSRM routing (no API key). Used when HERE_API_KEY is not configured.

OSRM's public server only has a car profile, so segment timings are adjusted
to a truck: no segment may be driven faster than ``truck_max_speed_mph``.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

import httpx

from routing.domain.geometry import cumulative_miles
from routing.domain.models import LatLon, RouteGeometry

from .base import NoRouteError, ProviderError

log = logging.getLogger(__name__)
METERS_PER_MILE = 1609.344


class OsrmRoutingProvider:
    name = "osrm"

    def __init__(self, client: httpx.Client, base_url: str, truck_max_speed_mph: float) -> None:
        self.client = client
        self.base_url = base_url.rstrip("/")
        self.max_mps = truck_max_speed_mph * METERS_PER_MILE / 3600

    def routes(
        self, origin: LatLon, destination: LatLon, departure: datetime, weight_lb: float
    ) -> list[RouteGeometry]:
        data = self._request([origin, destination], alternatives=3)
        return [self._to_geometry(r) for r in data["routes"]]

    def route_via(
        self, origin: LatLon, via: LatLon, destination: LatLon, departure: datetime, weight_lb: float
    ) -> RouteGeometry | None:
        try:
            data = self._request([origin, via, destination], alternatives=0)
        except NoRouteError:
            return None
        return self._to_geometry(data["routes"][0], source="via")

    def _request(self, points: list[LatLon], alternatives: int) -> dict[str, Any]:
        coords = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in points)
        params: dict[str, str | int] = {
            "overview": "full",
            "geometries": "geojson",
            "annotations": "distance,duration",
            "steps": "false",
        }
        if alternatives:
            params["alternatives"] = alternatives
        try:
            resp = self.client.get(f"{self.base_url}/route/v1/driving/{coords}", params=params)
        except httpx.HTTPError as exc:
            raise ProviderError(f"Routing service unreachable: {exc}") from exc
        if resp.status_code == 400 or (resp.is_success and resp.json().get("code") == "NoRoute"):
            raise NoRouteError("No drivable route between these places.")
        if not resp.is_success:
            raise ProviderError(f"Routing service error ({resp.status_code}).")
        data: dict[str, Any] = resp.json()
        if data.get("code") != "Ok" or not data.get("routes"):
            raise NoRouteError("No drivable route between these places.")
        return data

    def _to_geometry(self, route: dict[str, Any], source: str = "osrm") -> RouteGeometry:
        coords: list[LatLon] = [(lat, lon) for lon, lat in route["geometry"]["coordinates"]]
        cum = cumulative_miles(coords)
        seg_durations: list[float] = []
        seg_distances: list[float] = []
        for leg in route["legs"]:
            ann = leg.get("annotation") or {}
            seg_durations += ann.get("duration", [])
            seg_distances += ann.get("distance", [])

        if len(seg_durations) == len(coords) - 1:
            secs = [0.0]
            for dur, dist in zip(seg_durations, seg_distances, strict=True):
                secs.append(secs[-1] + max(dur, dist / self.max_mps))
        else:
            # Annotation shape mismatch: spread the total duration by distance.
            log.warning("OSRM annotation length mismatch; using proportional timing")
            total = max(route["duration"], route["distance"] / self.max_mps)
            secs = [total * c / cum[-1] if cum[-1] else 0.0 for c in cum]
        return RouteGeometry(coords=coords, cum_miles=cum, cum_seconds=secs, source=source)
