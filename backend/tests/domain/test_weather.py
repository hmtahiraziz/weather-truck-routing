from datetime import UTC, datetime

import pytest

from routing.domain.weather import HourlySeries, to_inches, to_mph

H = 3600.0
T0 = datetime(2026, 12, 10, 12, tzinfo=UTC).timestamp()


def series(**over):
    base = dict(
        times=[T0, T0 + H, T0 + 2 * H],
        wind_mph=[10.0, 30.0, 50.0],
        gust_mph=[15.0, 35.0, 55.0],
        rain_in_hr=[0.0, 0.2, 0.4],
        snow_in_hr=[0.0, 0.0, 1.0],
    )
    base.update(over)
    return HourlySeries(**base)


def test_linear_interpolation_between_hours():
    s = series().at(datetime.fromtimestamp(T0 + 1.5 * H, UTC))
    assert s.wind_mph == pytest.approx(40)
    assert s.rain_in_hr == pytest.approx(0.3)
    assert s.snow_in_hr == pytest.approx(0.5)


def test_exact_hour_and_last_hour():
    assert series().at(datetime.fromtimestamp(T0, UTC)).wind_mph == 10
    assert series().at(datetime.fromtimestamp(T0 + 2 * H, UTC)).wind_mph == 50


def test_outside_series_is_missing():
    assert series().at(datetime.fromtimestamp(T0 - 1, UTC)) is None
    assert series().at(datetime.fromtimestamp(T0 + 3 * H, UTC)) is None


def test_null_values_are_missing_not_calm():
    assert series(wind_mph=[10.0, None, 50.0]).at(datetime.fromtimestamp(T0 + 0.5 * H, UTC)) is None


@pytest.mark.parametrize(("v", "unit", "out"), [(2.54, "cm", 1.0), (25.4, "mm", 1.0), (1.0, "inch", 1.0)])
def test_precip_units(v, unit, out):
    assert to_inches(v, unit) == pytest.approx(out)


@pytest.mark.parametrize(
    ("v", "unit", "out"), [(10, "mp/h", 10), (16.09344, "km/h", 10), (4.4704, "m/s", 10)]
)
def test_wind_units(v, unit, out):
    assert to_mph(v, unit) == pytest.approx(out)


def test_unknown_unit_raises():
    with pytest.raises(ValueError):
        to_inches(1, "furlongs")
