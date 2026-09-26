"""template/daylight_level.yaml on inputs the spec implies but the D-tests do not cover (plan: Review Focus)."""

from __future__ import annotations

import datetime as dt
import zoneinfo

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from . import solar_oracle as oracle
from .template_helpers import LEVEL, recalc, set_location, setup_templates, unload_templates

UTQIAGVIK = (71.29, -156.79)   # Alaska: west of Greenwich, polar night mid-November to late January
SANTIAGO = (-33.45, -70.67)    # America/Santiago: DST starts 2026-09-06 at 00:00, the clock jumps to 01:00
MCMURDO = (-77.85, 166.67)     # Pacific/Auckland time: the local date runs ahead of UTC
EGVEKINOT = (66.32, -179.12)   # Chukotka, Asia/Anadyr (UTC+12) but west of 180°: the zone is ~24 h from the
                               # longitude's mean solar time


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
        if differs(got, oracle.day(*UTQIAGVIK, date, tz="America/Anchorage")):
            wrong.append((date.isoformat(), got))
        date += dt.timedelta(days=1)
    assert wrong == [], wrong[:2]


async def test_east_of_the_date_line_every_day_of_2026(hass: HomeAssistant, freezer) -> None:
    """Chukotka is west of 180° but ~24 h ahead of Greenwich (D26): the solar noon computed from the UTC date lands
    on local D+1 unless it is shifted back a day."""
    await set_location(hass, *EGVEKINOT, tz="Asia/Anadyr")
    await setup_templates(hass, "daylight_level")
    wrong = []
    date = dt.date(2026, 1, 1)
    while date.year == 2026:
        got = await at_noon(hass, freezer, date)
        if differs(got, oracle.day(*EGVEKINOT, date, tz="Asia/Anadyr")):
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


async def test_dst_change_that_skips_local_midnight(hass: HomeAssistant, freezer) -> None:
    """America/Santiago 2026-09-06: 00:00 does not exist. The level must still move to the new date that day."""
    await set_location(hass, *SANTIAGO, tz="America/Santiago")
    tz = zoneinfo.ZoneInfo("America/Santiago")
    freezer.move_to(dt.datetime(2026, 9, 5, 23, 59, 30, tzinfo=tz))   # before set-up: triggers schedule from here
    await setup_templates(hass, "daylight_level")
    await recalc(hass)
    assert hass.states.get(LEVEL).attributes["peak_elevation"] == oracle.day(
        *SANTIAGO, dt.date(2026, 9, 5), tz="America/Santiago").peak
    first_minute = dt.datetime(2026, 9, 6, 1, 0, 30, tzinfo=tz)   # 04:00:30 UTC: the first local minute of the day
    assert first_minute.utcoffset() == dt.timedelta(hours=-3)
    freezer.move_to(first_minute)
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()
    assert hass.states.get(LEVEL).attributes["peak_elevation"] == oracle.day(
        *SANTIAGO, dt.date(2026, 9, 6), tz="America/Santiago").peak


async def test_local_date_in_a_far_east_time_zone(hass: HomeAssistant, freezer) -> None:
    """Pacific/Auckland at 00:00:30 local is still the previous day in UTC; the level follows the local date."""
    await set_location(hass, *MCMURDO, tz="Pacific/Auckland")
    tz = zoneinfo.ZoneInfo("Pacific/Auckland")
    freezer.move_to(dt.datetime(2026, 3, 10, 23, 59, 30, tzinfo=tz))   # before set-up: triggers schedule from here
    await setup_templates(hass, "daylight_level")
    await recalc(hass)
    freezer.move_to(dt.datetime(2026, 3, 11, 0, 0, 30, tzinfo=tz))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()
    assert hass.states.get(LEVEL).attributes["peak_elevation"] == oracle.day(
        *MCMURDO, dt.date(2026, 3, 11), tz="Pacific/Auckland").peak
