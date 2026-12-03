"""template/daylight_level.yaml over time: local midnight, location, reload, restart, and the almanac rule against
the real sun integration (spec §4.4, D7, D9, D11, D23; tests D3–D6)."""

from __future__ import annotations

import datetime as dt

import pytest
import yaml
from homeassistant.const import EVENT_HOMEASSISTANT_START, EVENT_HOMEASSISTANT_STARTED
from homeassistant.core import CoreState, HomeAssistant, State
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from . import solar_oracle as oracle
from .template_helpers import (
    LEVEL,
    PERIOD,
    load_restore_state,
    recalc,
    reload_templates,
    set_location,
    setup_templates,
    template_config,
    unload_templates,
)

OSLO = (59.91, 10.75)


@pytest.fixture(autouse=True)
async def _unload(hass: HomeAssistant):
    yield
    await unload_templates(hass)


def local(date: dt.date, hour: int = 12, minute: int = 0, second: int = 0) -> dt.datetime:
    return dt.datetime(date.year, date.month, date.day, hour, minute, second, tzinfo=dt_util.get_default_time_zone())


async def tick_to(hass: HomeAssistant, freezer, when: dt.datetime) -> None:
    freezer.move_to(when)
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()


# ---- D3: the day is the local calendar day, and it turns at 00:00 local ----


async def test_d3_polar_night_starts_at_local_midnight(hass: HomeAssistant, freezer) -> None:
    lat, lon = oracle.TROMSO
    first = oracle.first_day(lat, lon, "polar_night", dt.date(2026, 10, 1))
    eve = first - dt.timedelta(days=1)
    await set_location(hass, lat, lon)
    freezer.move_to(local(eve, 23, 59, 0))    # before set-up, so the hourly trigger schedules from here
    await setup_templates(hass, "daylight_level")
    await recalc(hass)
    assert hass.states.get(LEVEL).state == oracle.day(lat, lon, eve).state == "astronomical_dusk"
    # 00:00:01 local is 23:00:01 UTC on the eve in November: the UTC date has not turned yet
    await tick_to(hass, freezer, local(first, 0, 0, 1))
    assert hass.states.get(LEVEL).state == "polar_night"


async def test_d3_midnight_across_the_dst_change(hass: HomeAssistant, freezer) -> None:
    """2026-10-25 03:00 CEST -> 02:00 CET: both midnights around it use the local date."""
    await set_location(hass, *OSLO)
    freezer.move_to(local(dt.date(2026, 10, 24), 23, 59, 30))
    await setup_templates(hass, "daylight_level")
    await recalc(hass)
    for date in (dt.date(2026, 10, 25), dt.date(2026, 10, 26)):
        await tick_to(hass, freezer, local(date, 0, 0, 1))
        assert hass.states.get(LEVEL).attributes["peak_elevation"] == oracle.day(*OSLO, date).peak, date


# ---- D4: location and reload ----


async def test_d4_zone_home_appearing_makes_it_available(hass: HomeAssistant, freezer) -> None:
    await set_location(hass, *oracle.TROMSO)
    await setup_templates(hass, "daylight_level", zone=False)
    freezer.move_to(local(dt.date(2026, 9, 25)))
    await recalc(hass)
    assert hass.states.get(LEVEL).state == "unavailable"
    assert await async_setup_component(hass, "zone", {})
    await hass.async_block_till_done()
    assert hass.states.get(LEVEL).state == "astronomical_dusk"


async def test_d4_location_change_recalculates(hass: HomeAssistant, freezer) -> None:
    await set_location(hass, *oracle.TROMSO)
    await setup_templates(hass, "daylight_level")
    freezer.move_to(local(dt.date(2026, 12, 21)))
    await recalc(hass)
    assert hass.states.get(LEVEL).state == "polar_night"
    await set_location(hass, *OSLO)   # core config update -> zone.home latitude/longitude change
    s = hass.states.get(LEVEL)
    want = oracle.day(*OSLO, dt.date(2026, 12, 21))
    assert (s.state, s.attributes["peak_elevation"]) == ("astronomical_dusk", want.peak)


async def test_d4_longitude_only_change_recalculates(hass: HomeAssistant, freezer) -> None:
    """Isolates the longitude trigger from the latitude one (plan Task 4 Review Focus): near the equinox a 12-hour
    shift of solar noon moves the declination-driven peak by ~0.2°, so a longitude-only change must be seen."""
    await set_location(hass, 69.65, 18.96)
    await setup_templates(hass, "daylight_level")
    freezer.move_to(local(dt.date(2026, 3, 20)))
    await recalc(hass)
    before = hass.states.get(LEVEL).attributes["peak_elevation"]
    await hass.config.async_update(longitude=-156.0)   # latitude unchanged
    await hass.async_block_till_done()
    after = hass.states.get(LEVEL).attributes["peak_elevation"]
    assert after == oracle.day(69.65, -156.0, dt.date(2026, 3, 20)).peak
    assert after != before


async def test_d4_template_reload_recalculates_at_once(hass: HomeAssistant, freezer) -> None:
    config_file = hass.config.path("configuration.yaml")
    with open(config_file, "w") as f:
        yaml.safe_dump(template_config("daylight_level"), f)
    await set_location(hass, *oracle.TROMSO)
    await setup_templates(hass, "daylight_level")
    freezer.move_to(local(dt.date(2026, 6, 21)))
    await recalc(hass)
    assert hass.states.get(LEVEL).state == "midnight_sun"
    freezer.move_to(local(dt.date(2026, 12, 21)))   # no midnight trigger fired in between
    await hass.services.async_call("template", "reload", blocking=True)
    await hass.async_block_till_done()
    assert hass.states.get(LEVEL).state == "polar_night"


# ---- D5: the almanac rule end to end with the real sun integration (D7) ----


async def observe_day(hass: HomeAssistant, freezer, date: dt.date) -> tuple[set[str], str]:
    """Step 10 minutes at a time through `date`; return the period_of_day states seen and the level."""
    freezer.move_to(local(date, 0, 0, 30))
    await recalc(hass)
    level = hass.states.get(LEVEL).state
    seen = set()
    for _ in range(143):   # 00:10:30 … 23:50:30, all on `date`
        await tick_to(hass, freezer, dt_util.now() + dt.timedelta(minutes=10))
        seen.add(hass.states.get(PERIOD).state)
    return seen, level


# sun.sun is a polling Entity added through an EntityComponent (components/sun/__init__.py:59-61); in 2026.8.3 that
# platform's poll timer outlives the test whatever we unload, so the harness may only warn about it here.
@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_d5_polar_night_agrees_with_period_of_day(hass: HomeAssistant, freezer) -> None:
    """On the first almanac polar-night day period_of_day (fed by the real sun.sun) never shows `day`; on a lit day
    before it, it does."""
    lat, lon = oracle.TROMSO
    first = oracle.first_day(lat, lon, "polar_night", dt.date(2026, 10, 1))
    lit = first - dt.timedelta(days=1)
    while oracle.day(lat, lon, lit).peak < -0.3:   # a margin the 10-minute sampling cannot miss (day is > -0.44)
        lit -= dt.timedelta(days=1)
    await set_location(hass, lat, lon)
    freezer.move_to(local(lit, 0, 0, 30))
    assert await async_setup_component(hass, "sun", {"sun": {}})
    await setup_templates(hass, "daylight_level", "period_of_day")

    seen, level = await observe_day(hass, freezer, lit)
    assert level == "astronomical_dusk"
    assert "day" in seen

    seen, level = await observe_day(hass, freezer, first)
    assert level == "polar_night"
    assert "day" not in seen
    assert {"sunrise", "sunset"} <= seen   # rising still flips at solar noon


async def test_d5_ha_reports_no_sunrise_on_almanac_lit_days(hass: HomeAssistant) -> None:
    """Characterises HA 2026.8.3 / astral 2.2 (spec §2.1): its sunrise check reports no sunrise for about five days
    more at each end of the polar night than the almanac. If this fails, HA's sunrise changed: revisit spec §2.1,
    D7 and the README note."""
    from homeassistant.helpers.sun import get_astral_event_date

    lat, lon = oracle.TROMSO
    await set_location(hass, lat, lon)
    first = oracle.first_day(lat, lon, "polar_night", dt.date(2026, 10, 1))
    eve = first - dt.timedelta(days=1)
    assert oracle.day(lat, lon, eve).state != "polar_night"            # the almanac: the sun rises on the eve
    assert get_astral_event_date(hass, "sunrise", eve) is None          # HA: no sunrise
    assert get_astral_event_date(hass, "sunrise", first - dt.timedelta(days=10)) is not None


# ---- D6: restart ----


async def test_d6_start_replaces_a_stale_restored_state(hass: HomeAssistant, hass_storage, freezer) -> None:
    await set_location(hass, *oracle.TROMSO)
    # The previous run: the sensor and its registry entry exist (a live registry outlives a restart)
    freezer.move_to(local(dt.date(2026, 6, 21)))
    await setup_templates(hass, "daylight_level")
    assert er.async_get(hass).async_get(LEVEL) is not None
    await unload_templates(hass)
    # The restart in September: HA loads the state saved in June, then sets the entity up before the start
    await load_restore_state(hass, hass_storage, (
        State(LEVEL, "midnight_sun", {"level": -4}),
        {"native_value": "midnight_sun", "native_unit_of_measurement": None},
    ), last_seen=local(dt.date(2026, 6, 21)))
    freezer.move_to(local(dt.date(2026, 9, 25)))
    hass.set_state(CoreState.not_running)
    await reload_templates(hass, "daylight_level")
    assert hass.states.get(LEVEL).state == "midnight_sun"          # restored from June
    hass.bus.async_fire(EVENT_HOMEASSISTANT_START)
    await hass.async_block_till_done()
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STARTED)
    await hass.async_block_till_done()
    assert hass.states.get(LEVEL).state == "astronomical_dusk"
