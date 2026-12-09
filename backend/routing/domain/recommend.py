"""Route summaries and the recommendation ranking.

Ranking is lexicographic, in this order (lower is better):

1. No-Travel miles   (extension: the brief does not rank No Travel, but it is
                      strictly worse than Severe, so it must come first)
2. Severe miles
3. High miles
4. Average risk      (distance-weighted mean of the 0–4 score)
5. Travel time

Small tolerances stop floating-point noise from deciding a tie.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import cmp_to_key

from .checkpoints import ownership_ranges
from .models import Checkpoint, RankedRoute, RiskLevel, RouteSummary

MILES_TOLERANCE = 0.5
AVG_RISK_TOLERANCE = 0.01
DURATION_TOLERANCE_S = 60.0


def summarize(checkpoints: Sequence[Checkpoint], distance_miles: float, duration_s: float) -> RouteSummary:
    miles_by_level = {lvl: 0.0 for lvl in RiskLevel}
    no_data = 0.0
    weighted = 0.0
    max_level: RiskLevel | None = None
    ranges = ownership_ranges([c.mile for c in checkpoints], distance_miles)
    for cp, (start, end) in zip(checkpoints, ranges, strict=True):
        miles = end - start
        if cp.assessment is None:
            no_data += miles
            continue
        lvl = cp.assessment.level
        miles_by_level[lvl] += miles
        weighted += int(lvl) * miles
        max_level = lvl if max_level is None else max(max_level, lvl)
    known = distance_miles - no_data
    return RouteSummary(
        miles_by_level=miles_by_level,
        no_data_miles=no_data,
        avg_risk=weighted / known if known > 0 else 0.0,
        max_level=max_level,
        distance_miles=distance_miles,
        duration_s=duration_s,
    )


@dataclass(frozen=True)
class Criterion:
    key: str
    value: Callable[[RouteSummary], float]
    tolerance: float
    describe: Callable[[float, float], str]


def _miles(label: str) -> Callable[[float, float], str]:
    return lambda a, b: f"fewer {label} miles ({a:.0f} vs {b:.0f})"


def _minutes(a: float, b: float) -> str:
    return f"shorter travel time ({_fmt_duration(a)} vs {_fmt_duration(b)})"


def _fmt_duration(seconds: float) -> str:
    h, m = divmod(round(seconds / 60), 60)
    return f"{h}h {m:02d}m"


CRITERIA: tuple[Criterion, ...] = (
    Criterion("no_travel_miles", lambda s: s.no_travel_miles, MILES_TOLERANCE, _miles("No-Travel")),
    Criterion("severe_miles", lambda s: s.severe_miles, MILES_TOLERANCE, _miles("Severe")),
    Criterion("high_miles", lambda s: s.high_miles, MILES_TOLERANCE, _miles("High")),
    Criterion(
        "avg_risk",
        lambda s: s.avg_risk,
        AVG_RISK_TOLERANCE,
        lambda a, b: f"lower average risk ({a:.2f} vs {b:.2f})",
    ),
    Criterion("duration_s", lambda s: s.duration_s, DURATION_TOLERANCE_S, _minutes),
)


def deciding_criterion(a: RouteSummary, b: RouteSummary) -> tuple[Criterion, int] | None:
    """First criterion where ``a`` and ``b`` differ beyond tolerance, and its sign (-1: a better)."""
    for c in CRITERIA:
        va, vb = c.value(a), c.value(b)
        if abs(va - vb) > c.tolerance:
            return c, (-1 if va < vb else 1)
    return None


def compare(a: RouteSummary, b: RouteSummary) -> int:
    found = deciding_criterion(a, b)
    return 0 if found is None else found[1]


def rank_routes(summaries: dict[str, RouteSummary]) -> list[RankedRoute]:
    """Rank routes best-first and explain why the winner beats each other route."""

    def cmp(x: tuple[str, RouteSummary], y: tuple[str, RouteSummary]) -> int:
        # Full ties fall back to route id so the order is deterministic.
        return compare(x[1], y[1]) or (x[0] > y[0]) - (x[0] < y[0])

    ordered = sorted(summaries.items(), key=cmp_to_key(cmp))
    ranked = [RankedRoute(route_id=rid, summary=s, rank=i + 1) for i, (rid, s) in enumerate(ordered)]
    if not ranked:
        return ranked
    best = ranked[0]
    for other in ranked[1:]:
        found = deciding_criterion(best.summary, other.summary)
        if found is None:
            best.reasons.append(f"Equivalent to Route {other.route_id} on every criterion")
        else:
            crit, _ = found
            best.reasons.append(
                f"vs Route {other.route_id}: "
                + crit.describe(crit.value(best.summary), crit.value(other.summary))
            )
    return ranked


def recommendation_reason(ranked: Sequence[RankedRoute]) -> str:
    if not ranked:
        return ""
    best = ranked[0]
    if len(ranked) == 1:
        return f"Route {best.route_id} is the only route available."
    return f"Route {best.route_id} recommended — " + "; ".join(best.reasons) + "."


def no_safe_route(ranked: Sequence[RankedRoute]) -> bool:
    """True when every route crosses No-Travel conditions."""
    return bool(ranked) and all(r.summary.no_travel_miles > MILES_TOLERANCE for r in ranked)
