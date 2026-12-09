"""Orchestration: routes → checkpoints → weather → risk → ranking."""

from __future__ import annotations

import hashlib
import logging
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from django.conf import settings
from django.core.cache import cache

from routing.domain.checkpoints import plan_checkpoints
from routing.domain.models import Checkpoint, LatLon, RankedRoute, RouteGeometry
from routing.domain.recommend import no_safe_route, rank_routes, recommendation_reason, summarize
from routing.domain.risk import WindMetric, assess
from routing.providers.base import Place, RoutingProvider, WeatherProvider

from .alternatives import three_routes

log = logging.getLogger(__name__)

FORECAST_HORIZON = timedelta(days=15)
ROUTE_CACHE_TTL_S = 60 * 60
ROUTE_IDS = "ABC"


class PlanValidationError(Exception):
    """The request is valid in form but cannot be planned (HTTP 400)."""


@dataclass(frozen=True)
class PlanRequest:
    origin: Place
    destination: Place
    departure: datetime
    load_weight_lb: float
    interval_miles: int


@dataclass
class PlannedRoute:
    id: str
    geometry: RouteGeometry
    checkpoints: list[Checkpoint]
    ranked: RankedRoute


@dataclass
class TripPlan:
    trip_id: str
    request: PlanRequest
    routes: list[PlannedRoute]
    recommended_id: str
    recommendation_reason: str
    no_safe_route: bool
    provider: str
    warnings: list[str] = field(default_factory=list)


def _route_cache_key(provider: str, req: PlanRequest) -> str:
    raw = (
        f"{provider}|{req.origin.lat:.5f},{req.origin.lon:.5f}|{req.destination.lat:.5f},"
        f"{req.destination.lon:.5f}|{req.departure:%Y%m%d%H}|{round(req.load_weight_lb, -3)}"
    )
    return "routes:" + hashlib.sha1(raw.encode()).hexdigest()


def get_routes(routing: RoutingProvider, req: PlanRequest) -> list[RouteGeometry]:
    """Routes are cached so switching the checkpoint interval does not re-route."""
    key = _route_cache_key(routing.name, req)
    routes: list[RouteGeometry] | None = cache.get(key)
    if routes is None:
        o: LatLon = (req.origin.lat, req.origin.lon)
        d: LatLon = (req.destination.lat, req.destination.lon)
        routes = three_routes(routing, o, d, req.departure, req.load_weight_lb)
        cache.set(key, routes, ROUTE_CACHE_TTL_S)
    return routes


def plan_trip(
    req: PlanRequest,
    routing: RoutingProvider,
    weather: WeatherProvider,
    wind_metric: WindMetric = "sustained",
    now: datetime | None = None,
) -> TripPlan:
    now = now or datetime.now(UTC)
    if req.departure < now - timedelta(hours=1):
        raise PlanValidationError("Departure time is in the past.")
    if req.departure > now + FORECAST_HORIZON:
        raise PlanValidationError("Departure must be within the 15-day weather forecast window.")

    routes = get_routes(routing, req)

    planned = [plan_checkpoints(r, req.departure, req.interval_miles) for r in routes]
    last_eta = max(cp.eta for cps in planned for cp in cps)
    if last_eta > now + FORECAST_HORIZON:
        raise PlanValidationError(
            "This trip would arrive after the end of the 15-day weather forecast. "
            "Choose an earlier departure."
        )

    # One weather pass for every checkpoint on every route.
    all_points = [cp.point for cps in planned for cp in cps]
    series = weather.hourly(all_points, req.departure, last_eta)

    checkpoints_by_route: list[list[Checkpoint]] = []
    i = 0
    for cps in planned:
        out = []
        for cp in cps:
            s = series[i]
            i += 1
            sample = s.at(cp.eta) if s else None
            assessment = assess(sample, req.load_weight_lb, wind_metric) if sample else None
            out.append(Checkpoint(cp.mile, cp.point, cp.eta, sample, assessment))
        checkpoints_by_route.append(out)

    summaries = {
        ROUTE_IDS[k]: summarize(cps, routes[k].distance_miles, routes[k].duration_s)
        for k, cps in enumerate(checkpoints_by_route)
    }
    ranked = {r.route_id: r for r in rank_routes(summaries)}
    ordered = sorted(ranked.values(), key=lambda r: r.rank)

    warnings = []
    if len(routes) < 3:
        warnings.append(f"Only {len(routes)} distinct route(s) exist between these places.")
    if any(s.no_data_miles > 0 for s in summaries.values()):
        warnings.append("Weather data was unavailable for part of the trip; those miles are marked No data.")

    plan = TripPlan(
        trip_id=uuid.uuid4().hex,
        request=req,
        routes=[
            PlannedRoute(ROUTE_IDS[k], routes[k], checkpoints_by_route[k], ranked[ROUTE_IDS[k]])
            for k in range(len(routes))
        ],
        recommended_id=ordered[0].route_id,
        recommendation_reason=recommendation_reason(ordered),
        no_safe_route=no_safe_route(ordered),
        provider=routing.name,
        warnings=warnings,
    )
    cache.set(
        f"trip:{plan.trip_id}",
        {"routes": routes, "load_weight_lb": req.load_weight_lb},
        settings.TRIP_CACHE_TTL_S,
    )
    return plan
