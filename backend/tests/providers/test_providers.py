from datetime import UTC, datetime

import httpx
import pytest
import respx

from routing.providers.base import NoRouteError, ProviderError
from routing.providers.flexpolyline import decode, encode
from routing.providers.here import HereRoutingProvider
from routing.providers.open_meteo import OpenMeteoProvider, parse_series
from routing.providers.open_meteo_geocoder import OpenMeteoGeocoder
from routing.providers.osrm import OsrmRoutingProvider
from routing.services.alternatives import is_duplicate, three_routes, via_points
from tests.fakes import FakeRouting, line_route

DEPART = datetime(2026, 12, 10, 14, tzinfo=UTC)


def flat(points):
    return [v for p in points for v in p]


# --- HERE flexible polyline ------------------------------------------------
def test_flexpolyline_reference_vector():
    # Example from the HERE flexible-polyline specification.
    expected = [(50.10228, 8.69821), (50.10201, 8.69567), (50.10063, 8.6915), (50.09878, 8.68752)]
    assert flat(decode("BFoz5xJ67i1B1B7PzIhaxL7Y")) == pytest.approx(flat(expected))


def test_flexpolyline_round_trip():
    pts = [(39.7392, -104.9903), (40.0, -105.5), (40.7608, -111.891)]
    assert flat(decode(encode(pts))) == pytest.approx(flat(pts))


def test_here_spans_become_per_vertex_times():
    pts = [(40.0, -100.0), (40.0, -99.9), (40.0, -99.8), (40.0, -99.7)]
    route = {
        "sections": [
            {
                "polyline": encode(pts),
                # first span (vertices 0-2) takes 600 s, second (2-3) takes 60 s
                "spans": [{"offset": 0, "duration": 600}, {"offset": 2, "duration": 60}],
                "summary": {"duration": 660},
            }
        ]
    }
    g = HereRoutingProvider._to_geometry(route)
    assert g.cum_seconds == pytest.approx([0, 300, 600, 660])


def test_here_joins_sections_without_duplicate_vertex():
    a = [(40.0, -100.0), (40.0, -99.9)]
    b = [(40.0, -99.9), (40.0, -99.8)]
    route = {
        "sections": [
            {"polyline": encode(a), "summary": {"duration": 100}},
            {"polyline": encode(b), "summary": {"duration": 50}},
        ]
    }
    g = HereRoutingProvider._to_geometry(route)
    assert len(g.coords) == 3
    assert g.cum_seconds == pytest.approx([0, 100, 150])


@respx.mock
def test_here_sends_truck_weight_in_kg():
    route = respx.get("https://router.hereapi.com/v8/routes").mock(
        return_value=httpx.Response(
            200,
            json={
                "routes": [
                    {"sections": [{"polyline": encode([(40, -100), (40, -99)]), "summary": {"duration": 10}}]}
                ]
            },
        )
    )
    HereRoutingProvider(httpx.Client(), "k").routes((40, -100), (40, -99), DEPART, 44_092)
    params = route.calls.last.request.url.params
    assert params["transportMode"] == "truck"
    assert params["vehicle[grossWeight]"] == "20000"


# --- OSRM ----------------------------------------------------------------
def osrm_route(coords, durations, distances):
    return {
        "geometry": {"coordinates": [[lon, lat] for lat, lon in coords]},
        "legs": [{"annotation": {"duration": durations, "distance": distances}}],
        "duration": sum(durations),
        "distance": sum(distances),
    }


@respx.mock
def test_osrm_caps_segment_speed_to_truck_limit():
    coords = [(40.0, -100.0), (40.0, -99.0)]
    dist = 85_000.0  # metres
    respx.get(url__regex=r".*/route/v1/driving/.*").mock(
        return_value=httpx.Response(
            200, json={"code": "Ok", "routes": [osrm_route(coords, [2400.0], [dist])]}
        )
    )
    p = OsrmRoutingProvider(httpx.Client(), "http://osrm", truck_max_speed_mph=65)
    g = p.routes(coords[0], coords[1], DEPART, 40_000)[0]
    # 85 km in 2400 s is ~80 mph; at 65 mph it takes ~2926 s.
    assert g.duration_s == pytest.approx(dist / (65 * 1609.344 / 3600), rel=1e-6)


@respx.mock
def test_osrm_no_route():
    respx.get(url__regex=r".*/route/v1/driving/.*").mock(
        return_value=httpx.Response(400, json={"code": "NoRoute"})
    )
    with pytest.raises(NoRouteError):
        OsrmRoutingProvider(httpx.Client(), "http://osrm", 65).routes((0, 0), (1, 1), DEPART, 1)


# --- Open-Meteo ----------------------------------------------------------
def test_parse_series_converts_units_and_sums_showers():
    item = {
        "hourly_units": {
            "wind_speed_10m": "km/h",
            "wind_gusts_10m": "km/h",
            "rain": "mm",
            "showers": "mm",
            "snowfall": "cm",
        },
        "hourly": {
            "time": [0, 3600],
            "wind_speed_10m": [16.09344, None],
            "wind_gusts_10m": [32.18688, 0],
            "rain": [2.54, 0],
            "showers": [2.54, 0],
            "snowfall": [2.54, 5.08],
        },
    }
    s = parse_series(item)
    assert s.wind_mph == pytest.approx([10, None])
    assert s.rain_in_hr == pytest.approx([0.2, 0])
    assert s.snow_in_hr == pytest.approx([1.0, 2.0])


@respx.mock
def test_open_meteo_dedupes_points_into_one_request():
    names = ("wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall")

    def handler(request):
        n = len(request.url.params["latitude"].split(","))
        series = {
            "hourly_units": {k: "mp/h" if "wind" in k else "inch" for k in names},
            "hourly": {
                "time": [DEPART.timestamp(), DEPART.timestamp() + 3600],
                **{k: [1.0, 1.0] for k in names},
            },
        }
        return httpx.Response(200, json=[series] * n if n > 1 else series)

    route = respx.get("http://om/v1/forecast").mock(side_effect=handler)
    p = OpenMeteoProvider(httpx.Client(), "http://om")
    pts = [(40.0, -100.0), (40.001, -100.001), (41.0, -101.0)]
    out = p.hourly(pts, DEPART, DEPART)
    assert route.call_count == 1
    assert route.calls.last.request.url.params["latitude"].count(",") == 1  # 2 unique cells
    assert out[0] is out[1]
    # Second call is served from cache.
    p.hourly(pts, DEPART, DEPART)
    assert route.call_count == 1


@respx.mock
def test_open_meteo_error_is_provider_error():
    respx.get("http://om/v1/forecast").mock(return_value=httpx.Response(429, json={"reason": "limit"}))
    with pytest.raises(ProviderError, match="429"):
        OpenMeteoProvider(httpx.Client(), "http://om").hourly([(40, -100)], DEPART, DEPART)


@respx.mock
def test_geocoder_uses_state_qualifier():
    respx.get("http://geo/v1/search").mock(
        return_value=httpx.Response(
            200,
            json={
                "results": [
                    {"name": "Portland", "admin1": "Oregon", "country": "United States",
                     "country_code": "US", "latitude": 45.5, "longitude": -122.7},
                    {"name": "Portland", "admin1": "Maine", "country": "United States",
                     "country_code": "US", "latitude": 43.7, "longitude": -70.3},
                ]
            },
        )
    )  # fmt: skip
    places = OpenMeteoGeocoder(httpx.Client(), "http://geo").suggest("Portland, ME")
    assert places[0].label == "Portland, ME, USA"


# --- Alternatives --------------------------------------------------------
def test_identical_routes_are_duplicates():
    r = line_route((40, -105), (40, -100))
    assert is_duplicate(r, [r])
    assert not is_duplicate(line_route((40, -105), (40, -100), bend=1.0), [r])


def test_via_points_are_off_the_straight_line():
    vias = via_points((40, -105), (40, -100))
    assert len(vias) == 8
    assert all(abs(v[0] - 40) > 0.5 for v in vias)


def test_fallback_builds_third_route_and_rejects_duplicates_and_detours():
    class TwoRoutes(FakeRouting):
        def __init__(self):
            super().__init__(bends=(0.0, 0.0), mph=(60, 60))  # provider returns a duplicate
            self.via_calls = 0

        def route_via(self, origin, via, destination, departure, weight_lb):
            self.via_calls += 1
            bend = {1: 0.0, 2: 9.0}.get(self.via_calls, 0.8 * (-1) ** self.via_calls)
            return line_route(origin, destination, bend=bend)  # dup, detour, then good ones

    p = TwoRoutes()
    routes = three_routes(p, (40, -105), (40, -100), DEPART, 30_000)
    assert len(routes) == 3
    assert p.via_calls == 4


def test_spur_to_waypoint_is_detected():
    from routing.domain.geometry import cumulative_miles
    from routing.domain.models import RouteGeometry
    from routing.services.alternatives import backtrack_share

    straight = line_route((40, -105), (40, -100))
    assert backtrack_share(straight) == 0
    # Drive east, detour 20 mi south down a side road and back, then continue.
    coords = [(40.0, -105.0), (40.0, -102.5), (39.71, -102.5), (40.0, -102.5), (40.0, -100.0)]
    cum = cumulative_miles(coords)
    spur = RouteGeometry(coords=coords, cum_miles=cum, cum_seconds=cum)
    assert backtrack_share(spur) > 0.05
