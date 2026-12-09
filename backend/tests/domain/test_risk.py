"""Every boundary of the risk table and load rules from the brief."""

import pytest

from routing.domain.models import RiskLevel as L
from routing.domain.models import WeatherSample
from routing.domain.risk import assess
from routing.domain.risk_rules import RAIN, SNOW, WIND


@pytest.mark.parametrize(
    ("mph", "level"),
    [
        (0, L.LOW),
        (24.99, L.LOW),
        (25, L.MODERATE),
        (34.99, L.MODERATE),
        (35, L.HIGH),
        (44.99, L.HIGH),
        (45, L.SEVERE),
        (54.99, L.SEVERE),
        (55, L.NO_TRAVEL),
        (80, L.NO_TRAVEL),
    ],
)
def test_wind_bands(mph, level):
    assert WIND.classify(mph) == level


@pytest.mark.parametrize(
    ("rate", "level"),
    [
        (0, L.LOW),
        (0.0999, L.LOW),
        (0.10, L.MODERATE),
        (0.2499, L.MODERATE),
        (0.25, L.HIGH),
        (0.4999, L.HIGH),
        (0.50, L.SEVERE),
        (1.00, L.SEVERE),  # "> 1.00" is No Travel, so exactly 1.00 is Severe
        (1.0001, L.NO_TRAVEL),
    ],
)
def test_rain_bands(rate, level):
    assert RAIN.classify(rate) == level


@pytest.mark.parametrize(
    ("rate", "level"),
    [
        (0, L.LOW),
        (0.499, L.LOW),
        (0.5, L.MODERATE),
        (0.999, L.MODERATE),
        (1.0, L.HIGH),
        (1.999, L.HIGH),
        (2.0, L.SEVERE),
        (3.0, L.SEVERE),
        (3.001, L.NO_TRAVEL),
    ],
)
def test_snow_bands(rate, level):
    assert SNOW.classify(rate) == level


def w(wind=0.0, rain=0.0, snow=0.0, gust=None):
    return WeatherSample(
        wind_mph=wind, gust_mph=gust if gust is not None else wind, rain_in_hr=rain, snow_in_hr=snow
    )


@pytest.mark.parametrize(
    ("wind", "weight", "level", "load_rule"),
    [
        # >= 55 mph: No Travel for any load
        (55, 0, L.NO_TRAVEL, False),
        (60, 1_000, L.NO_TRAVEL, False),
        # 45–54 mph + > 30,000 lb -> No Travel
        (45, 30_000, L.SEVERE, False),
        (45, 30_001, L.NO_TRAVEL, True),
        (54.9, 30_001, L.NO_TRAVEL, True),
        # 35–44 mph + > 40,000 lb -> Severe
        (35, 40_000, L.HIGH, False),
        (35, 40_001, L.SEVERE, True),
        (44.9, 40_001, L.SEVERE, True),
        # Heavy load outside the rule's wind band is unaffected
        (34.9, 80_000, L.MODERATE, False),
        # 45–54 mph with a 35,000 lb load: 30k rule applies, 40k rule does not
        (50, 35_000, L.NO_TRAVEL, True),
    ],
)
def test_load_rules(wind, weight, level, load_rule):
    a = assess(w(wind=wind), weight)
    assert a.level == level
    assert a.load_rule_applied is load_rule


def test_load_rules_never_lower_a_level():
    # Wind is High at 40 mph; a light load must not reduce it.
    assert assess(w(wind=40), 1_000).level == L.HIGH


def test_checkpoint_risk_is_worst_factor():
    a = assess(w(wind=26, rain=0.3, snow=2.5), 10_000)
    assert a.level == L.SEVERE
    assert a.driver == "snow"
    assert a.factor_levels == {"wind": L.MODERATE, "rain": L.HIGH, "snow": L.SEVERE}


def test_load_rule_can_be_the_driver():
    a = assess(w(wind=40, rain=0.3), 42_000)
    assert a.level == L.SEVERE
    assert a.driver == "wind"
    assert "load rule" in a.explanation
    assert "42,000 lb" in a.explanation


def test_calm_conditions():
    a = assess(w(wind=5), 20_000)
    assert a.level == L.LOW
    assert a.driver == "none"


def test_gust_metric_is_configurable():
    weather = w(wind=20, gust=50)
    assert assess(weather, 0, wind_metric="sustained").level == L.LOW
    assert assess(weather, 0, wind_metric="gust").level == L.SEVERE
