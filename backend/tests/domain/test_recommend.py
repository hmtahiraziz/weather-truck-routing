from datetime import UTC, datetime

import pytest

from routing.domain.models import Checkpoint, RiskAssessment, RiskLevel, RouteSummary
from routing.domain.recommend import no_safe_route, rank_routes, recommendation_reason, summarize

L = RiskLevel
T0 = datetime(2026, 12, 10, tzinfo=UTC)


def summary(nt=0.0, severe=0.0, high=0.0, avg=0.0, hours=5.0) -> RouteSummary:
    miles = {lvl: 0.0 for lvl in RiskLevel}
    miles[L.NO_TRAVEL], miles[L.SEVERE], miles[L.HIGH] = nt, severe, high
    return RouteSummary(miles, 0.0, avg, None, 300.0, hours * 3600)


def order(summaries: dict[str, RouteSummary]) -> list[str]:
    return [r.route_id for r in rank_routes(summaries)]


def test_fewest_severe_miles_wins_over_everything_below_it():
    assert order(
        {
            "A": summary(severe=10, high=0, avg=0.1, hours=4),
            "B": summary(severe=0, high=200, avg=2.0, hours=9),
        }
    ) == ["B", "A"]


def test_high_miles_break_severe_tie():
    assert order({"A": summary(severe=5, high=40), "B": summary(severe=5, high=10)}) == ["B", "A"]


def test_average_risk_breaks_high_tie():
    assert order({"A": summary(high=10, avg=0.8), "B": summary(high=10, avg=0.4)}) == ["B", "A"]


def test_travel_time_breaks_avg_tie():
    assert order({"A": summary(avg=0.5, hours=6), "B": summary(avg=0.5, hours=5)}) == ["B", "A"]


def test_no_travel_ranks_before_severe():
    assert order({"A": summary(nt=5, severe=0), "B": summary(nt=0, severe=100)}) == ["B", "A"]


def test_tolerance_lets_tie_fall_through():
    # 0.2 mi severe difference is noise; travel time decides.
    assert order({"A": summary(severe=10.2, hours=5), "B": summary(severe=10.0, hours=6)}) == ["A", "B"]


def test_full_ordering_of_three_routes():
    assert order(
        {
            "A": summary(severe=0, high=30, hours=5),
            "B": summary(severe=0, high=10, hours=7),
            "C": summary(severe=20, high=0, hours=4),
        }
    ) == ["B", "A", "C"]


def test_reason_names_the_deciding_criterion():
    ranked = rank_routes({"A": summary(severe=50), "B": summary(severe=0, hours=5.3)})
    text = recommendation_reason(ranked)
    assert text.startswith("Route B recommended")
    assert "fewer Severe miles (0 vs 50)" in text


def test_no_safe_route_flag():
    assert no_safe_route(rank_routes({"A": summary(nt=10), "B": summary(nt=3)}))
    assert not no_safe_route(rank_routes({"A": summary(nt=10), "B": summary(nt=0)}))


def cp(mile, level):
    a = None if level is None else RiskAssessment(level, "wind", "", {})
    return Checkpoint(mile=mile, point=(0, 0), eta=T0, weather=None, assessment=a)


def test_summarize_attributes_miles_and_averages_by_distance():
    s = summarize([cp(0, L.LOW), cp(25, L.HIGH), cp(50, L.LOW), cp(60, L.SEVERE)], 60, 3600)
    assert s.miles_by_level[L.LOW] == pytest.approx(12.5 + 17.5)
    assert s.miles_by_level[L.HIGH] == pytest.approx(25)
    assert s.miles_by_level[L.SEVERE] == pytest.approx(5)
    assert sum(s.miles_by_level.values()) == pytest.approx(60)
    assert s.avg_risk == pytest.approx((25 * 2 + 5 * 3) / 60)
    assert s.max_level == L.SEVERE


def test_missing_weather_is_not_counted_as_low():
    s = summarize([cp(0, L.HIGH), cp(50, None), cp(100, L.HIGH)], 100, 3600)
    assert s.no_data_miles == pytest.approx(50)
    assert s.miles_by_level[L.LOW] == 0
    assert s.avg_risk == pytest.approx(2.0)
