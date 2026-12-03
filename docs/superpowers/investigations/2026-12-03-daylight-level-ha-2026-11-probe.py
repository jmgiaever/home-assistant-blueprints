"""W-10 probes (investigation only, not part of the suite): why d6 reads `unknown` on HA 2026.11.1.

P1  the plugin's mock_restore_cache_with_extra_data on this HA: where does the mocked state land?
P2  d6 through HA's own restore path: core.restore_state in hass_storage, loaded by RestoreStateData.async_load,
    with the entity's registry entry already there (as on a live instance, whose registry persists).
    P2a: the file as HA 2026.10 wrote it (no entity_registry_id: the first start after the upgrade).
    P2b: the file as HA 2026.11 writes it (with entity_registry_id: every later start).
"""

from __future__ import annotations

import datetime as dt

import pytest
import yaml
from homeassistant.const import EVENT_HOMEASSISTANT_START, EVENT_HOMEASSISTANT_STARTED, __version__
from homeassistant.core import CoreState, HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import restore_state as rs
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import mock_restore_cache_with_extra_data
from homeassistant.core import State

from . import solar_oracle as oracle
from .template_helpers import LEVEL, set_location, setup_templates, template_config, unload_templates


@pytest.fixture(autouse=True)
async def _unload(hass: HomeAssistant):
    yield
    await unload_templates(hass)


def local(date: dt.date, hour: int = 12) -> dt.datetime:
    return dt.datetime(date.year, date.month, date.day, hour, tzinfo=dt_util.get_default_time_zone())


async def test_p1_where_the_mock_lands(hass: HomeAssistant) -> None:
    mock_restore_cache_with_extra_data(hass, ((
        State(LEVEL, "midnight_sun", {"level": -4}),
        {"native_value": "midnight_sun", "native_unit_of_measurement": None},
    ),))
    data = rs.async_get(hass)
    print(f"\nP1 HA {__version__}: attrs with last_states =",
          sorted(k for k in vars(data) if "last_states" in k))
    for k in sorted(k for k in vars(data) if "last_states" in k):
        print(f"P1   {k} = {list(getattr(data, k))}")
    getter = getattr(data, "async_get_stored_state", None)
    print("P1   async_get_stored_state(LEVEL) =",
          getter(LEVEL) if getter else "(no such method: 2026.10 reads data.last_states)")


def _stored_item(entity_registry_id: str | None, with_key: bool) -> dict:
    june = dt_util.as_utc(local(dt.date(2026, 6, 21)))
    item = {
        "state": {
            "entity_id": LEVEL, "state": "midnight_sun",
            "attributes": {"level": -4, "friendly_name": "Daylight level"},
            "last_changed": june.isoformat(), "last_updated": june.isoformat(), "last_reported": june.isoformat(),
            "context": {"id": "01JZZZZZZZZZZZZZZZZZZZZZZZ", "parent_id": None, "user_id": None},
        },
        "extra_data": {"native_value": "midnight_sun", "native_unit_of_measurement": None},
        "last_seen": june.isoformat(),
    }
    if with_key:
        item["entity_registry_id"] = entity_registry_id
    return item


@pytest.mark.parametrize("file_format", ["2026.10 (no entity_registry_id)", "2026.11 (entity_registry_id)"])
async def test_p2_d6_through_the_real_restore_path(hass: HomeAssistant, hass_storage, freezer, file_format) -> None:
    await set_location(hass, *oracle.TROMSO)
    # The previous life: the entity and its registry entry exist (a live registry persists across restarts)
    freezer.move_to(local(dt.date(2026, 6, 21)))
    await setup_templates(hass, "daylight_level")
    entry = er.async_get(hass).async_get(LEVEL)
    assert entry is not None
    await unload_templates(hass)
    # Restart: core.restore_state as the previous HA wrote it, loaded by HA's own code
    hass_storage[rs.STORAGE_KEY] = {
        "version": rs.STORAGE_VERSION, "key": rs.STORAGE_KEY,
        "data": [_stored_item(entry.id, with_key=file_format.startswith("2026.11"))],
    }
    await rs.async_get(hass).async_load()
    freezer.move_to(local(dt.date(2026, 9, 25)))
    hass.set_state(CoreState.not_running)
    # the template integration is still loaded in this hass, so a second async_setup_component is a no-op:
    # re-create the entity with a reload of the YAML (its triggers wait for the start, as at a real start-up)
    with open(hass.config.path("configuration.yaml"), "w") as f:
        yaml.safe_dump(template_config("daylight_level"), f)
    await hass.services.async_call("template", "reload", blocking=True)
    await hass.async_block_till_done()
    print(f"\nP2 HA {__version__} file {file_format}: after set-up {hass.states.get(LEVEL).state}")
    assert hass.states.get(LEVEL).state == "midnight_sun"          # restored from June
    hass.bus.async_fire(EVENT_HOMEASSISTANT_START)
    await hass.async_block_till_done()
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STARTED)
    await hass.async_block_till_done()
    print(f"P2 HA {__version__} file {file_format}: after start {hass.states.get(LEVEL).state}")
    assert hass.states.get(LEVEL).state == "astronomical_dusk"


def _upstream_2026_11_mock(hass: HomeAssistant, states) -> None:
    """HA core 2026.11.1 packages/pytest-homeassistant/pytest_homeassistant/common.py:1342 _mock_restore_cache,
    copied: it fills the fixture's own RestoreStateData (the one whose registry listener is set up) through
    _async_load_stored_states, instead of replacing it with a fresh object's dead `last_states`."""
    import json
    from homeassistant.helpers.json import JSONEncoder
    data = rs.async_get(hass)
    now = dt_util.utcnow()
    stored = []
    for state, extra_data in states:
        d = state.as_dict()
        d = {**d, "attributes": json.loads(json.dumps(d["attributes"], cls=JSONEncoder))}
        stored.append({"state": d, "extra_data": extra_data, "last_seen": now})
    data._async_load_stored_states(stored)


async def test_p3_d6_verbatim_with_the_upstream_2026_11_mock(hass: HomeAssistant, freezer) -> None:
    await set_location(hass, *oracle.TROMSO)
    freezer.move_to(local(dt.date(2026, 9, 25)))
    hass.set_state(CoreState.not_running)
    _upstream_2026_11_mock(hass, ((
        State(LEVEL, "midnight_sun", {"level": -4}),
        {"native_value": "midnight_sun", "native_unit_of_measurement": None},
    ),))
    await setup_templates(hass, "daylight_level")
    print(f"\nP3 HA {__version__}: after set-up {hass.states.get(LEVEL).state}")
    assert hass.states.get(LEVEL).state == "midnight_sun"          # restored from June
    hass.bus.async_fire(EVENT_HOMEASSISTANT_START)
    await hass.async_block_till_done()
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STARTED)
    await hass.async_block_till_done()
    print(f"P3 HA {__version__}: after start {hass.states.get(LEVEL).state}")
    assert hass.states.get(LEVEL).state == "astronomical_dusk"
