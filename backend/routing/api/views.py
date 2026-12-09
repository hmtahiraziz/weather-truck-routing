from __future__ import annotations

import hashlib
import json
import logging
import time

from django.conf import settings
from django.core.cache import cache
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from routing.domain.geometry import cumulative_miles
from routing.domain.models import RouteGeometry
from routing.domain.risk_rules import rules_as_dict
from routing.services import container
from routing.services.heatmap import build_heatmap
from routing.services.trip_planner import plan_trip

from .presenters import present_heatmap, present_plan
from .serializers import GeocodeQuerySerializer, HeatmapRequestSerializer, PlanRequestSerializer

log = logging.getLogger(__name__)


class HealthView(APIView):
    def get(self, request: Request) -> Response:
        return Response({"status": "ok", "routing_provider": settings.ROUTING_PROVIDER})


class RulesView(APIView):
    def get(self, request: Request) -> Response:
        return Response(rules_as_dict())


class GeocodeView(APIView):
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "geocode"

    def get(self, request: Request) -> Response:
        q = GeocodeQuerySerializer(data=request.query_params)
        q.is_valid(raise_exception=True)
        query = q.validated_data["q"]
        key = "geo:" + hashlib.sha1(query.lower().encode()).hexdigest()
        results = cache.get(key)
        if results is None:
            places = container.geocoder().suggest(query)
            results = [{"label": p.label, "lat": p.lat, "lon": p.lon} for p in places]
            cache.set(key, results, 24 * 3600)
        return Response({"results": results})


class PlanView(APIView):
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "plan"

    def post(self, request: Request) -> Response:
        ser = PlanRequestSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        started = time.perf_counter()
        plan = plan_trip(
            ser.to_request(),
            container.routing_provider(),
            container.weather_provider(),
            wind_metric=settings.WIND_METRIC,
        )
        log.info("plan %s: %d routes in %.2fs", plan.trip_id, len(plan.routes), time.perf_counter() - started)
        return Response(present_plan(plan))


class HeatmapView(APIView):
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "plan"

    def post(self, request: Request) -> Response:
        ser = HeatmapRequestSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        routes_in = ser.validated_data["routes"]
        weight = ser.validated_data["load_weight_lb"]

        # Same corridor + load + hour → same heatmap, whichever trip asked for it.
        digest = hashlib.sha1(
            json.dumps([routes_in, round(weight, -2)], separators=(",", ":")).encode()
        ).hexdigest()
        key = f"heatmap:{digest}:{int(time.time() // 3600)}"
        payload = cache.get(key)
        if payload is None:
            routes = []
            for line in routes_in:
                coords = [(lat, lon) for lon, lat in line]
                cum = cumulative_miles(coords)
                routes.append(RouteGeometry(coords=coords, cum_miles=cum, cum_seconds=[0.0] * len(cum)))
            heatmap = build_heatmap(
                routes,
                weight,
                container.weather_provider(),
                buffer_miles=settings.HEATMAP_BUFFER_MILES,
                max_points=settings.HEATMAP_MAX_POINTS,
                wind_metric=settings.WIND_METRIC,
            )
            payload = present_heatmap(heatmap)
            cache.set(key, payload, settings.TRIP_CACHE_TTL_S)
        return Response(payload)
