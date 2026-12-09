"""Classify the weather at a checkpoint into a single risk level."""

from __future__ import annotations

from typing import Literal

from .models import RiskAssessment, RiskLevel, WeatherSample
from .risk_rules import LOAD_RULES, RAIN, SNOW, WIND

WindMetric = Literal["sustained", "gust"]


def assess(
    weather: WeatherSample,
    load_weight_lb: float,
    wind_metric: WindMetric = "sustained",
) -> RiskAssessment:
    """Return the checkpoint risk: the worst of wind (after load rules), rain and snow.

    Load rules can only raise the wind level, never lower it.
    """
    wind = weather.wind_mph if wind_metric == "sustained" else weather.gust_mph

    wind_level = WIND.classify(wind)
    load_rule_applied = False
    for rule in LOAD_RULES:
        if rule.applies(wind, load_weight_lb) and rule.level > wind_level:
            wind_level = rule.level
            load_rule_applied = True

    factors = {
        "wind": wind_level,
        "rain": RAIN.classify(weather.rain_in_hr),
        "snow": SNOW.classify(weather.snow_in_hr),
    }
    # Ties resolve in dict order (wind, rain, snow): deterministic explanation.
    driver, level = max(factors.items(), key=lambda kv: kv[1])
    if level == RiskLevel.LOW:
        driver = "none"

    return RiskAssessment(
        level=level,
        driver=driver,
        explanation=_explain(driver, level, wind, weather, load_weight_lb, load_rule_applied),
        factor_levels=factors,
        load_rule_applied=load_rule_applied and driver == "wind",
    )


def _explain(
    driver: str,
    level: RiskLevel,
    wind: float,
    w: WeatherSample,
    weight: float,
    load_rule: bool,
) -> str:
    if driver == "none":
        return "Calm conditions → Low"
    if driver == "wind":
        if load_rule:
            return f"Wind {wind:.0f} mph + {weight:,.0f} lb load → {level.label} (load rule)"
        return f"Wind {wind:.0f} mph → {level.label}"
    if driver == "rain":
        return f"Rain {w.rain_in_hr:.2f} in/hr → {level.label}"
    return f"Snow {w.snow_in_hr:.2f} in/hr → {level.label}"
