"""template/daylight_level.yaml on inputs the spec implies but the D-tests do not cover (plan: Review Focus)."""

from __future__ import annotations

import datetime as dt

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from . import solar_oracle as oracle
from .template_helpers import LEVEL, recalc, set_location, setup_templates, unload_templates

UTQIAGVIK = (71.29, -156.79)   # Alaska: west of Greenwich, polar night mid-November to late January


@pytest.fixture(autouse=True)
async def _unload(hass: HomeAssistant):
    yield
    await unload_templates(hass)


async def at_noon(hass: HomeAssistant, freezer, date: dt.date) -> dict:
    freezer.move_to(dt.datetime(date.year, date.month, date.day, 12, 0, tzinfo=dt_util.get_default_time_zone()))
    await recalc(hass)
    s = hass.states.get(LEVEL)
    return {"state": s.state, **s.attributes}


def differs(got: dict, want: oracle.Day) -> bool:
    return (abs(got["peak_elevation"] - want.peak) > 0.0101 or abs(got["low_elevation"] - want.low) > 0.0101
            or got["state"] != want.state or got["dusk_dawn"] != want.dusk_dawn)


async def test_west_of_greenwich_every_day_of_2026(hass: HomeAssistant, freezer) -> None:
    await set_location(hass, *UTQIAGVIK, tz="America/Anchorage")
    await setup_templates(hass, "daylight_level")
    wrong = []
    date = dt.date(2026, 1, 1)
    while date.year == 2026:
        got = await at_noon(hass, freezer, date)
        if differs(got, oracle.day(*UTQIAGVIK, date)):
            wrong.append((date.isoformat(), got))
        date += dt.timedelta(days=1)
    assert wrong == [], wrong[:2]


@pytest.mark.parametrize("year", [2027, 2028])   # 2028 is a leap year
async def test_other_years_at_the_probe_places(hass: HomeAssistant, freezer, year: int) -> None:
    await setup_templates(hass, "daylight_level")
    wrong = []
    for name, lat, lon in oracle.PLACES:
        await set_location(hass, lat, lon)
        date = dt.date(year, 1, 1)
        while date.year == year:
            got = await at_noon(hass, freezer, date)
            if differs(got, oracle.day(lat, lon, date)):
                wrong.append((name, date.isoformat(), got))
            date += dt.timedelta(days=1)
    assert wrong == [], wrong[:2]


async def test_integer_coordinates(hass: HomeAssistant, freezer) -> None:
    await set_location(hass, 70, 20)
    await setup_templates(hass, "daylight_level")
    got = await at_noon(hass, freezer, dt.date(2026, 12, 21))
    assert not differs(got, oracle.day(70, 20, dt.date(2026, 12, 21)))
    assert got["state"] == "polar_night"
