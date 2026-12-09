"""Domain objects → JSON-ready dicts. Coordinates are [lon, lat] (GeoJSON order)."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from routing.domain.checkpoints import ownership_ranges
from routing.domain.geometry import simplify, slice_polyline
from routing.domain.models import Checkpoint, LatLon, RiskLevel
from routing.services.heatmap import Heatmap
from routing.services.trip_planner import PlannedRoute, TripPlan

DISPLAY_TOLERANCE_MI = 0.03  # ~50 m: invisible at any zoom a trip is viewed at


def _iso(t: datetime) -> str:
    return t.isoformat(timespec="seconds").replace("+00:00", "Z")


def _lonlat(coords: list[LatLon], ndigits: int = 5) -> list[list[float]]:
    return [[round(lon, ndigits), round(lat, ndigits)] for lat, lon in coords]


def _level(level: RiskLevel | None) -> str | None:
    return None if level is None else level.name


def present_checkpoint(cp: Checkpoint) -> dict[str, Any]:
    w, a = cp.weather, cp.assessment
    return {
        "mile": round(cp.mile, 1),
        "lat": round(cp.point[0], 5),
        "lon": round(cp.point[1], 5),
        "eta": _iso(cp.eta),
        "weather": None
        if w is None
        else {
            "wind_mph": round(w.wind_mph, 1),
            "gust_mph": round(w.gust_mph, 1),
            "rain_in_hr": round(w.rain_in_hr, 3),
            "snow_in_hr": round(w.snow_in_hr, 3),
        },
        "level": _level(a.level) if a else None,
        "driver": a.driver if a else None,
        "explanation": a.explanation if a else "Weather data unavailable",
        "factors": {k: v.name for k, v in a.factor_levels.items()} if a else None,
        "load_rule_applied": a.load_rule_applied if a else False,
    }


def present_route(r: PlannedRoute, departure: datetime) -> dict[str, Any]:
    g = r.geometry
    keep = simplify(g.coords, DISPLAY_TOLERANCE_MI)
    ranges = ownership_ranges([c.mile for c in r.checkpoints], g.distance_miles)
    segments = []
    for cp, (start, end) in zip(r.checkpoints, ranges, strict=True):
        if end - start <= 0:
            continue
        piece = slice_polyline(g.coords, g.cum_miles, start, end)
        piece = [piece[i] for i in simplify(piece, DISPLAY_TOLERANCE_MI)]
        segments.append(
            {
                "level": _level(cp.assessment.level) if cp.assessment else None,
                "mile_start": round(start, 1),
                "mile_end": round(end, 1),
                "coordinates": _lonlat(piece),
            }
        )
    s = r.ranked.summary
    return {
        "id": r.id,
        "source": g.source,
        "distance_miles": round(g.distance_miles, 1),
        "duration_s": round(g.duration_s),
        "arrival_at": _iso(departure + timedelta(seconds=g.duration_s)),
        "polyline": _lonlat([g.coords[i] for i in keep]),
        "polyline_miles": [round(g.cum_miles[i], 2) for i in keep],
        "segments": segments,
        "checkpoints": [present_checkpoint(c) for c in r.checkpoints],
        "summary": {
            "rank": r.ranked.rank,
            "miles_by_level": {lvl.name: round(m, 1) for lvl, m in s.miles_by_level.items()},
            "no_data_miles": round(s.no_data_miles, 1),
            "avg_risk": round(s.avg_risk, 3),
            "max_level": _level(s.max_level),
        },
    }


def present_plan(plan: TripPlan) -> dict[str, Any]:
    req = plan.request
    return {
        "trip_id": plan.trip_id,
        "provider": plan.provider,
        "origin": {"label": req.origin.label, "lat": req.origin.lat, "lon": req.origin.lon},
        "destination": {
            "label": req.destination.label,
            "lat": req.destination.lat,
            "lon": req.destination.lon,
        },
        "departure_at": _iso(req.departure),
        "load_weight_lb": req.load_weight_lb,
        "interval_miles": req.interval_miles,
        "recommended_route_id": plan.recommended_id,
        "recommendation_reason": plan.recommendation_reason,
        "no_safe_route": plan.no_safe_route,
        "warnings": plan.warnings,
        "routes": [present_route(r, req.departure) for r in plan.routes],
    }


def present_heatmap(h: Heatmap) -> dict[str, Any]:
    return {
        "hours": h.hours,
        "points": [[round(lon, 4), round(lat, 4)] for lon, lat in h.points],
        "metrics": {"risk": h.risk, "wind": h.wind, "rain": h.rain, "snow": h.snow},
    }
