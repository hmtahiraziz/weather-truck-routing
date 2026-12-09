"""The assessment's risk table and load rules, declared as data.

Interpretation of the table (it has shared endpoints such as rain 0.10–0.25 and
0.25–0.50): every band is half-open with the lower bound inclusive, i.e.
``moderate <= v < high``. The "No Travel" column is taken literally: ``>= 55``
for wind, ``> 1.00`` for rain and ``> 3.0`` for snow. So rain of exactly 1.00
in/hr is Severe, and wind of exactly 55 mph is No Travel.

The same table is served at ``/api/rules`` so the UI legend cannot drift.
"""

from __future__ import annotations

from dataclasses import dataclass

from .models import RiskLevel


@dataclass(frozen=True)
class ConditionThresholds:
    name: str
    unit: str
    moderate: float  # lower bound (inclusive) of Moderate
    high: float  # lower bound (inclusive) of High
    severe: float  # lower bound (inclusive) of Severe
    no_travel: float  # No Travel boundary
    no_travel_inclusive: bool  # True: v >= no_travel; False: v > no_travel

    def classify(self, value: float) -> RiskLevel:
        if value >= self.no_travel if self.no_travel_inclusive else value > self.no_travel:
            return RiskLevel.NO_TRAVEL
        if value >= self.severe:
            return RiskLevel.SEVERE
        if value >= self.high:
            return RiskLevel.HIGH
        if value >= self.moderate:
            return RiskLevel.MODERATE
        return RiskLevel.LOW


WIND = ConditionThresholds("wind", "mph", 25, 35, 45, 55, no_travel_inclusive=True)
RAIN = ConditionThresholds("rain", "in/hr", 0.10, 0.25, 0.50, 1.00, no_travel_inclusive=False)
SNOW = ConditionThresholds("snow", "in/hr", 0.5, 1.0, 2.0, 3.0, no_travel_inclusive=False)

CONDITIONS: tuple[ConditionThresholds, ...] = (WIND, RAIN, SNOW)


@dataclass(frozen=True)
class LoadRule:
    """Wind in ``[wind_min, wind_max)`` with load ``> weight_over_lb`` raises risk to ``level``."""

    wind_min: float
    wind_max: float
    weight_over_lb: float
    level: RiskLevel

    def applies(self, wind_mph: float, weight_lb: float) -> bool:
        return self.wind_min <= wind_mph < self.wind_max and weight_lb > self.weight_over_lb


# ">= 55 mph -> No Travel for any load" is already the wind table's No Travel band.
LOAD_RULES: tuple[LoadRule, ...] = (
    LoadRule(45, 55, 30_000, RiskLevel.NO_TRAVEL),
    LoadRule(35, 45, 40_000, RiskLevel.SEVERE),
)


def rules_as_dict() -> dict[str, object]:
    """Serialisable view of the rules for the API / UI legend."""

    def band(c: ConditionThresholds) -> dict[str, object]:
        nt = f"≥{c.no_travel:g}" if c.no_travel_inclusive else f">{c.no_travel:g}"
        sev_hi = f"<{c.no_travel:g}" if c.no_travel_inclusive else f"≤{c.no_travel:g}"
        return {
            "name": c.name,
            "unit": c.unit,
            "bands": {
                "LOW": f"<{c.moderate:g}",
                "MODERATE": f"{c.moderate:g} – <{c.high:g}",
                "HIGH": f"{c.high:g} – <{c.severe:g}",
                "SEVERE": f"{c.severe:g} – {sev_hi}",
                "NO_TRAVEL": nt,
            },
        }

    return {
        "levels": [{"key": lvl.name, "label": lvl.label, "score": int(lvl)} for lvl in RiskLevel],
        "conditions": [band(c) for c in CONDITIONS],
        "load_rules": [
            {
                "wind_mph": f"{r.wind_min:g} – <{r.wind_max:g}",
                "weight_over_lb": r.weight_over_lb,
                "level": r.level.name,
            }
            for r in LOAD_RULES
        ],
    }
