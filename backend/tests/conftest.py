import pytest
from django.core.cache import cache


@pytest.fixture(autouse=True)
def _isolated_cache(settings, tmp_path):
    settings.CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
    settings.REST_FRAMEWORK = {
        **settings.REST_FRAMEWORK,
        "DEFAULT_THROTTLE_RATES": {"plan": None, "geocode": None},
    }
    settings.ALLOWED_HOSTS = ["testserver", "localhost"]
    cache.clear()
    yield
    cache.clear()
