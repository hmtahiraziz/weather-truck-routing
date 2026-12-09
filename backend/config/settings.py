"""Django settings, driven by environment variables (see .env.example)."""

from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BASE_DIR.parent


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def env_bool(name: str, default: bool = False) -> bool:
    return env(name, str(default)).lower() in ("1", "true", "yes", "on")


DEBUG = env_bool("DJANGO_DEBUG", False)
# No sessions, auth or signed data are used, but Django still requires a key.
SECRET_KEY = env("DJANGO_SECRET_KEY", "dev-insecure-key-change-me")
ALLOWED_HOSTS = [h.strip() for h in env("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h.strip()]
CSRF_TRUSTED_ORIGINS = [o.strip() for o in env("CSRF_TRUSTED_ORIGINS").split(",") if o.strip()]

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.staticfiles",
    "rest_framework",
    "routing",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.middleware.gzip.GZipMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": False,
        "OPTIONS": {},
    }
]

# No persistent data: the database only exists for Django internals.
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}

# Cache: Redis when configured; otherwise a file cache, which (unlike locmem)
# is shared between gunicorn workers so a trip planned on one worker can be
# read by another when the heatmap is requested.
REDIS_URL = env("REDIS_URL")
if REDIS_URL:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": REDIS_URL}}
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.filebased.FileBasedCache",
            "LOCATION": env("CACHE_DIR", "/tmp/truck-routing-cache"),
            "OPTIONS": {"MAX_ENTRIES": 5000},
        }
    }

USE_TZ = True
TIME_ZONE = "UTC"
LANGUAGE_CODE = "en-us"

# Built React app (frontend/dist) served by WhiteNoise at the site root.
FRONTEND_DIST = Path(env("FRONTEND_DIST", str(REPO_DIR / "frontend" / "dist")))
STATIC_URL = "/static/"
WHITENOISE_ROOT = FRONTEND_DIST if FRONTEND_DIST.exists() else None
WHITENOISE_MAX_AGE = 3600

REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": [],
    "UNAUTHENTICATED_USER": None,
    "DEFAULT_THROTTLE_RATES": {
        "plan": env("PLAN_THROTTLE", "30/min"),
        "geocode": env("GEOCODE_THROTTLE", "120/min"),
    },
    "EXCEPTION_HANDLER": "routing.api.errors.exception_handler",
}

# --- Providers -----------------------------------------------------------
HERE_API_KEY = env("HERE_API_KEY")
# "here" needs HERE_API_KEY; "osrm" uses the public OSRM server (no key).
ROUTING_PROVIDER = env("ROUTING_PROVIDER", "here" if HERE_API_KEY else "osrm")
OSRM_BASE_URL = env("OSRM_BASE_URL", "https://router.project-osrm.org")
GEOCODING_BASE_URL = env("GEOCODING_BASE_URL", "https://geocoding-api.open-meteo.com")
OPEN_METEO_BASE_URL = env("OPEN_METEO_BASE_URL", "https://api.open-meteo.com")
HTTP_TIMEOUT_S = float(env("HTTP_TIMEOUT_S", "15"))

# Domain settings
WIND_METRIC = env("WIND_METRIC", "sustained")  # "sustained" | "gust"
# OSRM has car timings only; a truck is limited to this speed on every segment.
TRUCK_MAX_SPEED_MPH = float(env("TRUCK_MAX_SPEED_MPH", "65"))
HEATMAP_MAX_POINTS = int(env("HEATMAP_MAX_POINTS", "320"))
HEATMAP_BUFFER_MILES = float(env("HEATMAP_BUFFER_MILES", "30"))
TRIP_CACHE_TTL_S = 60 * 60

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", "INFO")},
    # httpx logs full request URLs at INFO, which would include API keys.
    "loggers": {"httpx": {"level": "WARNING"}, "httpcore": {"level": "WARNING"}},
}

if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_CONTENT_TYPE_NOSNIFF = True
