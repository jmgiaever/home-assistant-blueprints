"""template/daylight_level.yaml (spec §4.1, §4.2, §6; tests D1, D2, D4 first half)."""

from __future__ import annotations

import datetime as dt
import logging

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from . import solar_oracle as oracle
from .template_helpers import LEVEL, recalc, set_location, setup_templates, unload_templates


@pytest.fixture(autouse=True)
async def _unload(hass: HomeAssistant):
    yield
    await unload_templates(hass)


# ---- the oracle itself (spec §4.5 worked examples, astral 2.2) ----


@pytest.mark.parametrize(("lat", "lon", "date", "peak", "low", "state", "level", "dusk_dawn"), [
    (59.91, 10.75, dt.date(2026, 6, 21), 53.54, -6.60, "civil_dusk", -2, "civil"),
    (59.91, 10.75, dt.date(2026, 12, 21), 6.78, -53.52, "astronomical_dusk", 0, "astronomical"),
    (63.43, 10.39, dt.date(2026, 6, 21), 50.02, -3.03, "no_dusk", -3, "none"),
    (69.65, 18.96, dt.date(2026, 6, 21), 43.80, 3.31, "midnight_sun", -4, "none"),
    (69.65, 18.96, dt.date(2026, 9, 25), 19.45, -21.48, "astronomical_dusk", 0, "astronomical"),
    (69.65, 18.96, dt.date(2026, 12, 21), -2.98, -43.78, "polar_night", 1, "astronomical"),
    (78.22, 15.65, dt.date(2026, 3, 20), 11.80, -12.01, "nautical_dusk", -1, "nautical"),
    (78.22, 15.65, dt.date(2026, 12, 21), -11.63, -35.21, "civil_polar_night", 2, "astronomical"),
])
async def test_oracle_matches_spec_examples(lat, lon, date, peak, low, state, level, dusk_dawn) -> None:
    got = oracle.day(lat, lon, date)
    assert (got.peak, got.low, got.state, got.level, got.dusk_dawn) == (peak, low, state, level, dusk_dawn)


# ---- the blueprint ----


async def level_on(hass: HomeAssistant, freezer, date: dt.date) -> dict:
    """Recalculate at 12:00 local on `date` and return state + attributes."""
    freezer.move_to(dt.datetime(date.year, date.month, date.day, 12, 0, tzinfo=dt_util.get_default_time_zone()))
    await recalc(hass)
    s = hass.states.get(LEVEL)
    return {"state": s.state, **s.attributes}


def as_expected(e: oracle.Day) -> dict:
    return {"state": e.state, "level": e.level, "peak_elevation": e.peak, "low_elevation": e.low,
            "polar_night": e.polar_night, "dusk_dawn": e.dusk_dawn}


@pytest.mark.parametrize(("name", "lat", "lon"), oracle.PLACES, ids=[p[0] for p in oracle.PLACES])
async def test_d1_sweep_2026(hass: HomeAssistant, freezer, name: str, lat: float, lon: float) -> None:
    """Every day of 2026: elevations within 0.01° of astral, class and attributes exactly astral's."""
    await set_location(hass, lat, lon)
    await setup_templates(hass, "daylight_level")
    wrong = []
    date = dt.date(2026, 1, 1)
    while date.year == 2026:
        got = await level_on(hass, freezer, date)
        want = oracle.day(lat, lon, date)
        if (abs(got["peak_elevation"] - want.peak) > 0.0101 or abs(got["low_elevation"] - want.low) > 0.0101
                or got["state"] != want.state or got["level"] != want.level
                or got["polar_night"] != want.polar_night or got["dusk_dawn"] != want.dusk_dawn):
            wrong.append((date.isoformat(), got, as_expected(want)))
        date += dt.timedelta(days=1)
    assert wrong == [], f"{name}: {len(wrong)} days differ, first: {wrong[:2]}"


async def test_d1_icon_and_types(hass: HomeAssistant, freezer) -> None:
    await set_location(hass, *oracle.TROMSO)
    await setup_templates(hass, "daylight_level")
    for date, icon in [(dt.date(2026, 6, 21), "mdi:weather-sunny"), (dt.date(2026, 5, 1), "mdi:weather-sunset"),
                       (dt.date(2026, 9, 25), "mdi:theme-light-dark"), (dt.date(2026, 12, 21), "mdi:weather-night")]:
        got = await level_on(hass, freezer, date)
        assert got["icon"] == icon, date
        assert isinstance(got["level"], int)
        assert isinstance(got["peak_elevation"], float) and isinstance(got["low_elevation"], float)


# ---- D2: exact boundaries (spec §4.1: "≥ lower bound" depth bands, the almanac horizon) ----


async def value_at(hass: HomeAssistant, lon: float, lat: float, attribute: str) -> tuple[float, str]:
    await set_location(hass, lat, lon)
    await recalc(hass)
    s = hass.states.get(LEVEL)
    return s.attributes[attribute], s.state


async def edge(hass: HomeAssistant, lon: float, attribute: str, target: float, lo: float, hi: float) -> tuple[float, str]:
    """Bisect the latitude in [lo, hi] (the attribute increasing with latitude when lo < hi and decreasing when
    lo > hi) to the last latitude where the sensor still shows `target`, next to `target - 0.01`. There the raw
    value lies just below `target`, so both "classify unrounded" and "> instead of >=" change the class."""
    ok, bad = lo, hi   # value(ok) >= target, value(bad) < target
    assert (await value_at(hass, lon, ok, attribute))[0] >= target
    assert (await value_at(hass, lon, bad, attribute))[0] < target
    for _ in range(40):
        mid = (ok + bad) / 2
        if (await value_at(hass, lon, mid, attribute))[0] >= target:
            ok = mid
        else:
            bad = mid
    value, state = await value_at(hass, lon, ok, attribute)
    assert value == target, (attribute, target, value)
    return value, state


WINTER = dt.date(2026, 12, 21)   # peaks: decreasing with latitude above the tropic
SUMMER = dt.date(2026, 6, 21)    # lows: increasing with latitude


@pytest.mark.parametrize(("target", "state"), [
    (-6.0, "polar_night"),          # -6.00 is civil (>= -6), not nautical
    (-12.0, "civil_polar_night"),   # -12.00 is nautical
    (-18.0, "nautical_polar_night"),  # -18.00 is astronomical
])
async def test_d2_peak_edges(hass: HomeAssistant, freezer, target: float, state: str) -> None:
    await setup_templates(hass, "daylight_level")
    freezer.move_to(dt.datetime(2026, 12, 21, 12, 0, tzinfo=dt_util.get_default_time_zone()))
    _, got = await edge(hass, 0.0, "peak_elevation", target, lo=60.0, hi=89.0)
    assert got == state


@pytest.mark.parametrize(("target", "state"), [
    (-6.0, "no_dusk"),        # low -6.00 is still civil: no civil dusk
    (-12.0, "civil_dusk"),
    (-18.0, "nautical_dusk"),
])
async def test_d2_low_edges(hass: HomeAssistant, freezer, target: float, state: str) -> None:
    await setup_templates(hass, "daylight_level")
    freezer.move_to(dt.datetime(2026, 6, 21, 12, 0, tzinfo=dt_util.get_default_time_zone()))
    _, got = await edge(hass, 0.0, "low_elevation", target, lo=89.0, hi=40.0)
    assert got == state


async def flip_latitude(hass: HomeAssistant, lon: float, inside: float, outside: float, state: str) -> float:
    """Bisect the latitude between `inside` (the sensor shows `state`) and `outside` (it does not) down to the
    edge, and return the latitude on the `state` side."""
    assert (await value_at(hass, lon, inside, "level"))[1] == state
    assert (await value_at(hass, lon, outside, "level"))[1] != state
    for _ in range(40):
        mid = (inside + outside) / 2
        if (await value_at(hass, lon, mid, "level"))[1] == state:
            inside = mid
        else:
            outside = mid
    return inside


async def test_d2_polar_night_starts_at_the_almanac_horizon(hass: HomeAssistant, freezer) -> None:
    """D7: no sunrise exactly when astral's geometric peak is at or below -0.833° (top edge at the horizon)."""
    await setup_templates(hass, "daylight_level")
    freezer.move_to(dt.datetime(2026, 12, 21, 12, 0, tzinfo=dt_util.get_default_time_zone()))
    edge_lat = await flip_latitude(hass, 0.0, inside=70.0, outside=60.0, state="polar_night")
    assert abs(oracle.geometric_peak(edge_lat, 0.0, WINTER) - oracle.HORIZON) < 0.01


async def test_d2_midnight_sun_starts_at_the_almanac_horizon(hass: HomeAssistant, freezer) -> None:
    await setup_templates(hass, "daylight_level")
    freezer.move_to(dt.datetime(2026, 6, 21, 12, 0, tzinfo=dt_util.get_default_time_zone()))
    edge_lat = await flip_latitude(hass, 0.0, inside=75.0, outside=60.0, state="midnight_sun")
    assert abs(oracle.geometric_low(edge_lat, 0.0, SUMMER) - oracle.HORIZON) < 0.01


# ---- D4 (first half): no location ----


async def test_d4_unavailable_without_zone_home(hass: HomeAssistant, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.WARNING)
    await setup_templates(hass, "daylight_level", zone=False)
    await recalc(hass)
    assert hass.states.get(LEVEL).state == "unavailable"
    assert [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING] == []
