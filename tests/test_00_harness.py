"""The harness itself: blueprint loads, automation is on, fake services are wired, raise semantics pinned."""

from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

from .conftest import AUTOMATION, HELPER, PASSAGE_HELPER, STATE, w_is_none
from .fakes import LOCK, PASSAGE, SWITCH, FakeTTLock


async def test_blueprint_loads_and_scene_is_vacant(hass: HomeAssistant, fake: FakeTTLock, policy) -> None:
    await policy()
    assert hass.states.get(AUTOMATION).state == "on"
    assert hass.states.get(LOCK).state == "locked"
    assert hass.states.get(SWITCH).state == "on"
    assert hass.states.get(SWITCH).attributes["seconds"] == 30
    assert hass.states.get(PASSAGE).state == "off"
    assert hass.states.get(STATE).state == "vacant"
    assert hass.states.get(HELPER).attributes["timestamp"] > 0
    assert hass.states.get(PASSAGE_HELPER) is not None and w_is_none(hass)
    assert fake.calls == []


async def test_all_defaults_configuration_loads(hass: HomeAssistant, fake: FakeTTLock, policy) -> None:
    """Every optional input at its default still yields a working automation (the required ones are the lock
    entities and the two helpers)."""
    await policy(last_operator_sensor="", motion_sensors=[], resting_sensors=[], presence_entities=[],
                 trusted_operators=[], notify_actions=[], state_select="", on_occupied=[], on_resting=[], on_vacant=[])
    assert hass.states.get(AUTOMATION).state == "on"


async def test_fake_lock_mirrors_commands(hass: HomeAssistant, fake: FakeTTLock) -> None:
    await hass.services.async_call("lock", "unlock", {"entity_id": LOCK}, blocking=True)
    assert hass.states.get(LOCK).state == "unlocked"
    await hass.services.async_call("ttlock", "configure_autolock", {"entity_id": LOCK, "enabled": False}, blocking=True)
    assert hass.states.get(SWITCH).state == "off"
    assert fake.disarms == 1
    fake.fail("lock.lock", times=1)
    await hass.services.async_call("lock", "lock", {"entity_id": LOCK}, blocking=True)
    assert hass.states.get(LOCK).state == "unlocked"          # first call ignored
    await hass.services.async_call("lock", "lock", {"entity_id": LOCK}, blocking=True)
    assert hass.states.get(LOCK).state == "locked"
    assert [n for n, _ in fake.calls] == ["lock.unlock", "ttlock.configure_autolock", "lock.lock", "lock.lock"]
    assert fake.calls_of("lock.lock")[0]["entity_id"] in (LOCK, [LOCK])   # a direct call passes a string; automations pass a list


async def test_fake_passage_mode_mirrors_the_schedule_and_the_clock(hass: HomeAssistant, fake: FakeTTLock, freezer) -> None:
    from datetime import datetime
    from homeassistant.util import dt as dt_util
    freezer.move_to(datetime(2026, 9, 23, 14, 18, 30, tzinfo=dt_util.DEFAULT_TIME_ZONE))   # a Wednesday
    await hass.services.async_call("ttlock", "configure_passage_mode", {
        "entity_id": LOCK, "enabled": True, "auto_unlock": False, "all_day": False,
        "start_time": "14:18", "end_time": "15:19", "days": ["wed"]}, blocking=True)
    assert hass.states.get(PASSAGE).state == "on"
    assert fake.window["end_time"] == "15:19"
    freezer.move_to(datetime(2026, 9, 23, 15, 19, 0, tzinfo=dt_util.DEFAULT_TIME_ZONE))
    assert hass.states.get(PASSAGE).state == "on"             # the sensor only moves on a coordinator update
    fake.refresh_passage()
    assert hass.states.get(PASSAGE).state == "off"            # the window ended at its end minute
    await hass.services.async_call("ttlock", "configure_passage_mode", {"entity_id": LOCK, "enabled": False}, blocking=True)
    assert fake.window is None and hass.states.get(PASSAGE).state == "off"


async def test_harness_a_raising_service_aborts_the_run_and_the_next_run_completes(hass: HomeAssistant, fake: FakeTTLock, caplog) -> None:
    """Pins the HA fact the failure design rests on (amendment §2): a plain Exception from a service ends the run
    even with continue_on_error (HA continues only past HomeAssistantError); the next run is unaffected."""
    assert await async_setup_component(hass, "input_boolean", {"input_boolean": {"probe": {}}})
    assert await async_setup_component(hass, "automation", {"automation": [{
        "id": "probe", "alias": "probe", "mode": "queued",
        "triggers": [{"trigger": "state", "entity_id": "input_boolean.probe", "to": "on"}],
        "actions": [
            {"action": "ttlock.configure_passage_mode", "target": {"entity_id": LOCK},
             "data": {"enabled": False}, "continue_on_error": True},
            {"action": "lock.lock", "target": {"entity_id": LOCK}},
        ],
    }]})
    await hass.async_block_till_done()
    fake.set_lock_state("unlocked")
    fake.raise_on("ttlock.configure_passage_mode", times=1)
    await hass.services.async_call("input_boolean", "turn_on", {"entity_id": "input_boolean.probe"}, blocking=True)
    await hass.async_block_till_done()
    assert [n for n, _ in fake.calls] == ["ttlock.configure_passage_mode"]     # the run died at the raising call
    assert hass.states.get(LOCK).state == "unlocked"
    assert "Unexpected error while executing automation automation.probe" in caplog.text
    await hass.services.async_call("input_boolean", "turn_off", {"entity_id": "input_boolean.probe"}, blocking=True)
    await hass.services.async_call("input_boolean", "turn_on", {"entity_id": "input_boolean.probe"}, blocking=True)
    await hass.async_block_till_done()
    assert [n for n, _ in fake.calls] == ["ttlock.configure_passage_mode", "ttlock.configure_passage_mode", "lock.lock"]
    assert hass.states.get(LOCK).state == "locked"


async def test_fake_counts_enabling_writes_onto_its_live_window(hass: HomeAssistant, fake: FakeTTLock, freezer) -> None:
    """D46: writes made while the fake's own schedule covers now are counted, before the outcome is decided."""
    from datetime import datetime

    import pytest
    from homeassistant.util import dt as dt_util

    from .fakes import RequestFailed
    freezer.move_to(datetime(2026, 9, 23, 14, 18, 30, tzinfo=dt_util.DEFAULT_TIME_ZONE))   # a Wednesday
    window = {"entity_id": LOCK, "enabled": True, "auto_unlock": False, "all_day": False,
              "start_time": "14:18", "end_time": "23:59", "days": ["wed"]}
    await hass.services.async_call("ttlock", "configure_passage_mode", window, blocking=True)
    assert fake.live_writes == 0                              # nothing held yet: an opening write
    fake.raise_on("ttlock.configure_passage_mode", times=1)
    with pytest.raises(RequestFailed):
        await hass.services.async_call("ttlock", "configure_passage_mode", window, blocking=True)
    assert fake.live_writes == 1                              # onto the live window, counted although it raised
    await hass.services.async_call("ttlock", "configure_passage_mode", {"entity_id": LOCK, "enabled": False}, blocking=True)
    assert fake.live_writes == 1                              # a clear is not an enabling write
    await hass.services.async_call("ttlock", "configure_passage_mode", window, blocking=True)
    freezer.move_to(datetime(2026, 9, 23, 23, 59, 30, tzinfo=dt_util.DEFAULT_TIME_ZONE))
    await hass.services.async_call("ttlock", "configure_passage_mode", window, blocking=True)
    assert fake.live_writes == 1                              # the held window ended at 23:59: not live


async def test_fake_webhook_recomputes_the_passage_sensor(hass: HomeAssistant, fake: FakeTTLock, freezer) -> None:
    """A webhook is a coordinator update: the sensor follows the held schedule, unless a test made it unavailable."""
    from datetime import datetime

    from homeassistant.util import dt as dt_util
    freezer.move_to(datetime(2026, 9, 23, 14, 18, 30, tzinfo=dt_util.DEFAULT_TIME_ZONE))
    await hass.services.async_call("ttlock", "configure_passage_mode", {
        "entity_id": LOCK, "enabled": True, "auto_unlock": False, "all_day": False,
        "start_time": "14:18", "end_time": "15:19", "days": ["wed"]}, blocking=True)
    freezer.move_to(datetime(2026, 9, 23, 15, 19, 5, tzinfo=dt_util.DEFAULT_TIME_ZONE))
    assert hass.states.get(PASSAGE).state == "on"             # stale until a coordinator update
    fake.auto_locked()                                        # the firmware's relock record arrives
    assert hass.states.get(PASSAGE).state == "off"
    hass.states.async_set(PASSAGE, "unavailable")
    fake.event("unlock by fingerprint", "Joachim")
    assert hass.states.get(PASSAGE).state == "unavailable"    # an outage the test set up is kept


async def test_fake_lose_window_drops_the_schedule(hass: HomeAssistant, fake: FakeTTLock, freezer) -> None:
    from datetime import datetime

    from homeassistant.util import dt as dt_util
    freezer.move_to(datetime(2026, 9, 23, 14, 18, 30, tzinfo=dt_util.DEFAULT_TIME_ZONE))
    await hass.services.async_call("ttlock", "configure_passage_mode", {
        "entity_id": LOCK, "enabled": True, "auto_unlock": False, "all_day": False,
        "start_time": "14:18", "end_time": "23:59", "days": ["wed"]}, blocking=True)
    assert hass.states.get(PASSAGE).state == "on"
    fake.lose_window()
    assert fake.window is None and hass.states.get(PASSAGE).state == "off"


def test_harness_runs_ha_2026_10_4() -> None:
    """D88/D94: the harness runs HA 2026.10.4, the newest the test plugin loads. The cabin runs 2026.11.1, which
    shares 2026.10's continue_on_error script semantics (spec D94); the plugin cannot load 2026.11.1."""
    from homeassistant.const import __version__
    assert __version__ == "2026.10.4"
