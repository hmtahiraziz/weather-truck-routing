"""HERE Routing API v8 in truck mode (used when HERE_API_KEY is set).

Truck-aware: passes gross weight and departure time, and uses HERE's own
per-span durations so ETAs reflect truck speeds and traffic patterns.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import httpx

from routing.domain.geometry import cumulative_miles
from routing.domain.models import LatLon, RouteGeometry

from .base import NoRouteError, ProviderError
from .flexpolyline import decode

KG_PER_LB = 0.45359237
ROUTER_URL = "https://router.hereapi.com/v8/routes"


class HereRoutingProvider:
    name = "here"

    def __init__(self, client: httpx.Client, api_key: str) -> None:
        self.client = client
        self.api_key = api_key

    def routes(
        self, origin: LatLon, destination: LatLon, departure: datetime, weight_lb: float
    ) -> list[RouteGeometry]:
        data = self._request(origin, destination, departure, weight_lb, alternatives=2)
        return [self._to_geometry(r) for r in data["routes"]]

    def route_via(
        self, origin: LatLon, via: LatLon, destination: LatLon, departure: datetime, weight_lb: float
    ) -> RouteGeometry | None:
        try:
            data = self._request(origin, destination, departure, weight_lb, alternatives=0, via=via)
        except NoRouteError:
            return None
        return self._to_geometry(data["routes"][0], source="via")

    def _request(
        self,
        origin: LatLon,
        destination: LatLon,
        departure: datetime,
        weight_lb: float,
        alternatives: int,
        via: LatLon | None = None,
    ) -> dict[str, Any]:
        params: dict[str, str | int] = {
            "transportMode": "truck",
            "origin": f"{origin[0]},{origin[1]}",
            "destination": f"{destination[0]},{destination[1]}",
            "departureTime": departure.isoformat(timespec="seconds"),
            "return": "polyline,summary",
            "spans": "length,duration",
            "vehicle[grossWeight]": round(weight_lb * KG_PER_LB),
            "apiKey": self.api_key,
        }
        if alternatives:
            params["alternatives"] = alternatives
        if via:
            params["via"] = f"{via[0]},{via[1]}!passThrough=true"
        try:
            resp = self.client.get(ROUTER_URL, params=params)
        except httpx.HTTPError as exc:
            raise ProviderError(f"Routing service unreachable: {type(exc).__name__}") from exc
        if resp.status_code in (401, 403):
            raise ProviderError("Routing service rejected the API key.")
        if not resp.is_success:
            raise ProviderError(f"Routing service error ({resp.status_code}).")
        data: dict[str, Any] = resp.json()
        if not data.get("routes"):
            raise NoRouteError("No truck route between these places.")
        return data

    @staticmethod
    def _to_geometry(route: dict[str, Any], source: str = "here") -> RouteGeometry:
        """Join sections and turn span (offset, duration) pairs into per-vertex times."""
        coords: list[LatLon] = []
        vertex_secs: list[float] = []
        elapsed = 0.0
        for section in route["sections"]:
            pts = [(p[0], p[1]) for p in decode(section["polyline"])]
            cum = cumulative_miles(pts)
            secs = [0.0] * len(pts)
            spans = section.get("spans") or []
            if spans:
                # Span k covers vertices [offset_k, offset_{k+1}]; spread its duration
                # over those vertices in proportion to distance.
                bounds = [s["offset"] for s in spans] + [len(pts) - 1]
                for span, start, end in zip(spans, bounds, bounds[1:], strict=False):
                    length = cum[end] - cum[start]
                    for i in range(start + 1, end + 1):
                        frac = (cum[i] - cum[i - 1]) / length if length else 1 / max(1, end - start)
                        secs[i] = secs[i - 1] + span.get("duration", 0) * frac
            else:
                total = section["summary"]["duration"]
                secs = [total * c / cum[-1] if cum[-1] else 0.0 for c in cum]
            # Skip the first vertex of later sections: it repeats the previous end.
            skip = 1 if coords else 0
            coords.extend(pts[skip:])
            vertex_secs.extend(elapsed + s for s in secs[skip:])
            elapsed = vertex_secs[-1]
        return RouteGeometry(
            coords=coords, cum_miles=cumulative_miles(coords), cum_seconds=vertex_secs, source=source
        )
