"""Builds providers from settings. The one place that knows which APIs are used."""

from __future__ import annotations

from functools import lru_cache

import httpx
from django.conf import settings

from routing.providers.base import GeocodingProvider, RoutingProvider, WeatherProvider
from routing.providers.here import HereRoutingProvider
from routing.providers.open_meteo import OpenMeteoProvider
from routing.providers.open_meteo_geocoder import OpenMeteoGeocoder
from routing.providers.osrm import OsrmRoutingProvider


@lru_cache(maxsize=1)
def http_client() -> httpx.Client:
    return httpx.Client(
        timeout=settings.HTTP_TIMEOUT_S,
        headers={"User-Agent": "weather-aware-truck-routing/1.0"},
        transport=httpx.HTTPTransport(retries=1),
        limits=httpx.Limits(max_connections=20),
    )


def routing_provider() -> RoutingProvider:
    if settings.ROUTING_PROVIDER == "here":
        return HereRoutingProvider(http_client(), settings.HERE_API_KEY)
    return OsrmRoutingProvider(http_client(), settings.OSRM_BASE_URL, settings.TRUCK_MAX_SPEED_MPH)


def weather_provider() -> WeatherProvider:
    return OpenMeteoProvider(http_client(), settings.OPEN_METEO_BASE_URL)


def geocoder() -> GeocodingProvider:
    return OpenMeteoGeocoder(http_client(), settings.GEOCODING_BASE_URL)
