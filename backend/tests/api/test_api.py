from datetime import UTC, datetime, timedelta

import pytest
from rest_framework.test import APIClient

from routing.providers.base import NoRouteError, ProviderError
from routing.services import container
from tests.fakes import FakeRouting, FakeWeather

DENVER = {"label": "Denver, CO", "lat": 39.74, "lon": -104.99}
SLC = {"label": "Salt Lake City, UT", "lat": 40.76, "lon": -111.89}


def body(**over):
    b = {
        "origin": DENVER,
        "destination": SLC,
        "departure_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
        "load_weight_lb": 42_000,
        "interval_miles": 25,
    }
    b.update(over)
    return b


def windy_north(point, _t):
    """40 mph wind well north of the straight Denver–SLC line (route B bows there), calm elsewhere."""
    t = (point[1] - DENVER["lon"]) / (SLC["lon"] - DENVER["lon"])
    line_lat = DENVER["lat"] + t * (SLC["lat"] - DENVER["lat"])
    return (40.0 if point[0] - line_lat > 0.2 else 5.0, 0.0, 0.0)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(container, "routing_provider", lambda: FakeRouting())
    monkeypatch.setattr(container, "weather_provider", lambda: FakeWeather(windy_north))
    return APIClient()


def test_plan_returns_three_ranked_routes(client):
    r = client.post("/api/trips/plan", body(), format="json")
    assert r.status_code == 200, r.json()
    d = r.json()
    assert [x["id"] for x in d["routes"]] == ["A", "B", "C"]
    assert sorted(x["summary"]["rank"] for x in d["routes"]) == [1, 2, 3]
    for route in d["routes"]:
        miles = route["summary"]["miles_by_level"]
        assert sum(miles.values()) == pytest.approx(route["distance_miles"], abs=0.5)
        assert route["checkpoints"][0]["mile"] == 0
        assert route["checkpoints"][-1]["mile"] == pytest.approx(route["distance_miles"], abs=0.1)
        etas = [c["eta"] for c in route["checkpoints"]]
        assert etas == sorted(etas)


def test_load_rule_changes_the_recommendation(client):
    """40 mph wind on the northern route B: High at 30,000 lb, Severe above 40,000 lb."""
    heavy = client.post("/api/trips/plan", body(load_weight_lb=42_000), format="json").json()
    light = client.post("/api/trips/plan", body(load_weight_lb=30_000), format="json").json()

    def route(d, rid):
        return next(r for r in d["routes"] if r["id"] == rid)

    assert route(heavy, "B")["summary"]["miles_by_level"]["SEVERE"] > 0
    assert route(light, "B")["summary"]["miles_by_level"]["SEVERE"] == 0
    assert route(light, "B")["summary"]["miles_by_level"]["HIGH"] > 0
    assert heavy["recommended_route_id"] != "B"
    assert any(c["load_rule_applied"] for c in route(heavy, "B")["checkpoints"])


def test_interval_controls_checkpoint_spacing(client):
    for interval in (10, 25, 50):
        d = client.post("/api/trips/plan", body(interval_miles=interval), format="json").json()
        miles = [c["mile"] for c in d["routes"][0]["checkpoints"]]
        assert miles[1] == interval


def heatmap_body(plan, weight=42_000):
    return {"routes": [r["polyline"] for r in plan["routes"]], "load_weight_lb": weight}


def test_heatmap_for_planned_trip(client):
    d = client.post("/api/trips/plan", body(), format="json").json()
    h = client.post("/api/heatmap", heatmap_body(d), format="json").json()
    assert len(h["hours"]) == 49
    n = len(h["points"])
    assert 0 < n <= 320
    for metric in ("risk", "wind", "rain", "snow"):
        assert len(h["metrics"][metric]) == 49
        assert all(len(row) == n for row in h["metrics"][metric])


def test_heatmap_needs_no_server_state(client):
    """Works with an empty cache, e.g. on a different serverless instance than the plan."""
    from django.core.cache import cache

    d = client.post("/api/trips/plan", body(), format="json").json()
    cache.clear()
    assert client.post("/api/heatmap", heatmap_body(d), format="json").status_code == 200


def test_heatmap_risk_uses_the_load(client):
    d = client.post("/api/trips/plan", body(), format="json").json()
    heavy = client.post("/api/heatmap", heatmap_body(d, 42_000), format="json").json()
    light = client.post("/api/heatmap", heatmap_body(d, 20_000), format="json").json()
    assert max(max(v or 0 for v in row) for row in heavy["metrics"]["risk"]) == 3  # 40 mph + >40k lb
    assert max(max(v or 0 for v in row) for row in light["metrics"]["risk"]) == 2


@pytest.mark.parametrize(
    "bad",
    [
        {"routes": [], "load_weight_lb": 1000},
        {"routes": [[[0, 0]]], "load_weight_lb": 1000},
        {"routes": [[[0, 0], [200, 0]]], "load_weight_lb": 1000},
        {"routes": [[[0, 0], [1, 1]]] * 4, "load_weight_lb": 1000},
    ],
)
def test_heatmap_validation(client, bad):
    assert client.post("/api/heatmap", bad, format="json").status_code == 400


@pytest.mark.parametrize(
    ("over", "field"),
    [
        ({"load_weight_lb": 0}, "load_weight_lb"),
        ({"load_weight_lb": 90_000}, "load_weight_lb"),
        ({"interval_miles": 30}, "interval_miles"),
        ({"destination": DENVER}, "destination"),
        ({"departure_at": "not a date"}, "departure_at"),
    ],
)
def test_validation_errors(client, over, field):
    r = client.post("/api/trips/plan", body(**over), format="json")
    assert r.status_code == 400
    assert field in r.json()


def test_departure_in_past_is_rejected(client):
    past = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    r = client.post("/api/trips/plan", body(departure_at=past), format="json")
    assert r.status_code == 400
    assert "past" in r.json()["detail"]


def test_departure_beyond_forecast_is_rejected(client):
    later = (datetime.now(UTC) + timedelta(days=20)).isoformat()
    r = client.post("/api/trips/plan", body(departure_at=later), format="json")
    assert r.status_code == 400


def test_no_route_is_422(client, monkeypatch):
    class NoRoute(FakeRouting):
        def routes(self, *a):
            raise NoRouteError("No drivable route between these places.")

    monkeypatch.setattr(container, "routing_provider", lambda: NoRoute())
    assert client.post("/api/trips/plan", body(), format="json").status_code == 422


def test_provider_outage_is_503(client, monkeypatch):
    class Down:
        def hourly(self, *a):
            raise ProviderError("Weather service unreachable.")

    monkeypatch.setattr(container, "weather_provider", lambda: Down())
    r = client.post("/api/trips/plan", body(), format="json")
    assert r.status_code == 503
    assert r.json()["detail"] == "Weather service unreachable."


def test_rules_endpoint_matches_table(client):
    rules = client.get("/api/rules").json()
    wind = next(c for c in rules["conditions"] if c["name"] == "wind")
    assert wind["bands"]["NO_TRAVEL"] == "≥55"
    assert len(rules["load_rules"]) == 2
