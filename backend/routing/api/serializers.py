from __future__ import annotations

from rest_framework import serializers

from routing.providers.base import Place
from routing.services.trip_planner import PlanRequest

MAX_LOAD_LB = 80_000  # US federal gross vehicle weight limit


class PlaceSerializer(serializers.Serializer):
    label = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lon = serializers.FloatField(min_value=-180, max_value=180)


class PlanRequestSerializer(serializers.Serializer):
    origin = PlaceSerializer()
    destination = PlaceSerializer()
    departure_at = serializers.DateTimeField()
    load_weight_lb = serializers.FloatField(min_value=1, max_value=MAX_LOAD_LB)
    interval_miles = serializers.ChoiceField(choices=[10, 25, 50], default=25)

    def validate(self, attrs: dict) -> dict:
        o, d = attrs["origin"], attrs["destination"]
        if abs(o["lat"] - d["lat"]) < 1e-4 and abs(o["lon"] - d["lon"]) < 1e-4:
            raise serializers.ValidationError({"destination": "Destination must differ from origin."})
        return attrs

    def to_request(self) -> PlanRequest:
        v = self.validated_data
        return PlanRequest(
            origin=Place(**v["origin"]),
            destination=Place(**v["destination"]),
            departure=v["departure_at"],
            load_weight_lb=v["load_weight_lb"],
            interval_miles=int(v["interval_miles"]),
        )


class GeocodeQuerySerializer(serializers.Serializer):
    q = serializers.CharField(min_length=2, max_length=200, trim_whitespace=True)


MAX_ROUTE_POINTS = 5000


class HeatmapRequestSerializer(serializers.Serializer):
    """The heatmap request carries the (display) route lines itself, so the
    server keeps no per-trip state and any instance can answer it."""

    routes = serializers.ListField(
        child=serializers.ListField(
            child=serializers.ListField(child=serializers.FloatField(), min_length=2, max_length=2),
            min_length=2,
            max_length=MAX_ROUTE_POINTS,
        ),
        min_length=1,
        max_length=3,
    )
    load_weight_lb = serializers.FloatField(min_value=1, max_value=MAX_LOAD_LB)

    def validate_routes(self, routes: list[list[list[float]]]) -> list[list[list[float]]]:
        for line in routes:
            for lon, lat in line:
                if not (-180 <= lon <= 180 and -90 <= lat <= 90):
                    raise serializers.ValidationError("Coordinates must be [lon, lat] in degrees.")
        return routes
