"""R3: the timer settles the door; presence and the bedroom pick the policy; nothing ever weakens the lock."""

import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed_exact

from .conftest import BEDROOM, CLEAR, JOACHIM, KITCHEN, LIVING, LOCK_CALL, LUKAS, VACATE, arm, helper_ts, set_helper
from .fakes import LOCK, SWITCH, FakeTTLock

MIN = 60


async def occupied_with_motion(hass: HomeAssistant, fake: FakeTTLock) -> float:
    """Arrive, trigger living-area motion, return the time of that motion."""
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    hass.states.async_set(KITCHEN, "on")
    await hass.async_block_till_done()
    hass.states.async_set(KITCHEN, "off")
    await hass.async_block_till_done()
    fake.reset_calls()
    return dt_util.utcnow().timestamp()


async def test_t6_settle_fires_on_the_time_trigger_at_a_fractional_start(hass, fake: FakeTTLock, policy, freezer) -> None:
    """Production-faithful: the time trigger fires at floor(H); settle_due must be true at that instant (final review I1)."""
    await policy()
    freezer.tick(timedelta(microseconds=654321))           # an arbitrary sub-second phase
    await occupied_with_motion(hass, fake)
    h = helper_ts(hass)
    assert h == int(h)
    freezer.move_to(datetime.fromtimestamp(h, tz=timezone.utc) + timedelta(milliseconds=2))
    async_fire_time_changed_exact(hass, dt_util.utcnow())
    for _ in range(20):
        await asyncio.sleep(0)
    await hass.async_block_till_done()
    assert fake.calls == VACATE


async def test_t6_settles_at_h_and_not_before(hass: HomeAssistant, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    await occupied_with_motion(hass, fake)
    await clock(44 * MIN)
    assert fake.calls == []
    await clock(2 * MIN)
    assert fake.calls == VACATE
    assert hass.states.get(LOCK).state == "locked" and hass.states.get(SWITCH).state == "on"


async def test_t6_activity_at_h_postpones_until_next_off(hass: HomeAssistant, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    await occupied_with_motion(hass, fake)
    await clock(40 * MIN)
    hass.states.async_set(LIVING, "on")                   # H pushed to +45 from now
    await hass.async_block_till_done()
    await clock(10 * MIN)
    assert fake.calls_of("lock.lock") == []
    hass.states.async_set(LIVING, "off")
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(46 * MIN)
    assert fake.calls == VACATE


async def test_t18_default_policy_locks_and_clears_whoever_is_home(hass: HomeAssistant, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    hass.states.async_set(JOACHIM, "home")
    await hass.async_block_till_done()
    await occupied_with_motion(hass, fake)
    await clock(46 * MIN)
    assert fake.calls == VACATE


async def test_t24_resting_without_the_bolt_ends_the_window_and_leaves_the_door_free(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy(resting_lock_bolt=False)
    hass.states.async_set(JOACHIM, "home")
    await hass.async_block_till_done()
    await occupied_with_motion(hass, fake)
    await clock(50 * MIN)
    assert fake.calls == [CLEAR]                          # resting: the window ends, the bolt stays open (D33)
    assert hass.states.get(LOCK).state == "unlocked"
    fake.reset_calls()
    hass.states.async_set(JOACHIM, "not_home")            # H = now + 20
    await hass.async_block_till_done()
    await clock(19 * MIN)
    assert fake.calls == []
    await clock(2 * MIN)
    assert fake.calls == [LOCK_CALL]                      # vacant: bolt; no window left to clear


async def test_t24_person_in_a_zone_inside_the_home_zone_is_present(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy(resting_lock_bolt=False)
    hass.states.async_set(JOACHIM, "Johanne", {"in_zones": ["zone.johanne", "zone.home"]})
    await hass.async_block_till_done()
    await occupied_with_motion(hass, fake)
    await clock(50 * MIN)
    assert fake.calls == [CLEAR]                          # resting: Joachim is on the site
    assert hass.states.get(LOCK).state == "unlocked"


async def test_t24_person_in_a_zone_elsewhere_is_not_present(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy(resting_lock_bolt=False)
    hass.states.async_set(JOACHIM, "Work", {"in_zones": ["zone.work"]})
    await hass.async_block_till_done()
    await occupied_with_motion(hass, fake)
    await clock(50 * MIN)
    assert fake.calls == VACATE                           # vacant: a zone outside the home zone is away


@pytest.mark.parametrize("resting_lock_bolt", [False, True])
async def test_t25_explicit_lock_is_never_weakened_by_a_resting_refresh(hass, fake: FakeTTLock, policy, clock, resting_lock_bolt) -> None:
    await policy(resting_lock_bolt=resting_lock_bolt)
    hass.states.async_set(LUKAS, "home")
    await hass.async_block_till_done()
    await occupied_with_motion(hass, fake)
    fake.event("lock by lock key")                        # locked, window cleared, armed at 30
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(60 * MIN)                                 # many refreshes while classified resting
    assert fake.calls == []
    assert hass.states.get(SWITCH).attributes["seconds"] == 30


async def test_t19_bedroom_motion_makes_it_resting_when_phones_are_invisible(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy(resting_lock_bolt=False)
    await occupied_with_motion(hass, fake)
    await clock(30 * MIN)
    hass.states.async_set(BEDROOM, "on")                  # going to bed, 15 min before H
    await hass.async_block_till_done()
    hass.states.async_set(BEDROOM, "off")
    await hass.async_block_till_done()
    await clock(16 * MIN)
    assert fake.calls == [CLEAR]                          # resting (no bolt), not vacant


async def test_t20_vacant_needs_bedroom_quiet_for_m(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy(resting_lock_bolt=False)
    hass.states.async_set(BEDROOM, "on")
    await hass.async_block_till_done()
    hass.states.async_set(BEDROOM, "off")                 # bedroom quiet from now, BEFORE the last living-area motion
    await hass.async_block_till_done()
    await occupied_with_motion(hass, fake)                # H = kitchen-off + 45; bedroom quiet slightly longer
    await clock(46 * MIN)                                 # at H the bedroom has been quiet for M: vacant
    assert fake.calls == VACATE


async def test_t22_bedroom_on_at_h_does_not_postpone_the_settle(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    await occupied_with_motion(hass, fake)
    hass.states.async_set(BEDROOM, "on")                  # someone in bed, still moving at H
    await hass.async_block_till_done()
    await clock(46 * MIN)
    assert fake.calls == VACATE                           # resting policy (default bolt), not postponed


async def test_t7_motion_only_configuration(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy(presence_entities=[], resting_sensors=[])
    await occupied_with_motion(hass, fake)
    await clock(46 * MIN)
    assert fake.calls == VACATE


async def test_t7_presence_only_configuration(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy(motion_sensors=[], resting_sensors=[])
    hass.states.async_set(JOACHIM, "home")
    await hass.async_block_till_done()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(50 * MIN)                                 # H passed (unlock + 45): resting (Joachim home) = bolt + clear
    assert fake.calls == VACATE
    fake.reset_calls()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    hass.states.async_set(JOACHIM, "not_home")
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(46 * MIN)
    assert fake.calls == VACATE


async def test_t8_unavailable_sensors_count_as_inactive(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    await occupied_with_motion(hass, fake)
    hass.states.async_set(KITCHEN, "unavailable")
    hass.states.async_set(LIVING, "unavailable")
    hass.states.async_set(BEDROOM, "unavailable")
    hass.states.async_set(JOACHIM, "unavailable")
    await hass.async_block_till_done()
    await clock(46 * MIN)
    assert fake.calls == VACATE


async def test_t9_the_passage_sensor_never_suppresses_a_settle(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    fake.window = {"start_time": "00:00", "end_time": "23:59", "days": ["wed"], "auto_unlock": False, "all_day": False}
    fake.refresh_passage()                                # a foreign window HA has no record of (W none), live
    await hass.async_block_till_done()
    await occupied_with_motion(hass, fake)                # the unlock leaves the live window alone (D43)
    assert fake.window["start_time"] == "00:00"
    await clock(46 * MIN)
    assert fake.calls == VACATE                           # locked at H, and the window was cleared
    assert fake.window is None


async def test_t13_start_grace_then_safety_net(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy(grace=False)
    fake.set_lock_state("unlocked")                       # occupied before the restart (its run writes a window)
    fake.set_switch(on=False)                             # and someone had disabled auto-lock in the app
    await hass.async_block_till_done()
    await set_helper(hass, dt_util.utcnow().timestamp() - 3600)   # ...and the restored helper says H is long past
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(110)
    assert fake.calls == []                               # inside the 2-minute grace
    await clock(7 * MIN)                                  # a safety-net tick after the grace
    assert fake.calls == [LOCK_CALL, arm(30), CLEAR]


async def test_t17_lock_unavailable_at_h_notifies_then_settles_when_back(hass, fake: FakeTTLock, policy, clock, notifications) -> None:
    await policy()
    await occupied_with_motion(hass, fake)
    fake.set_lock_state("unavailable")
    await hass.async_block_till_done()
    await clock(46 * MIN)
    assert fake.calls == []
    assert notifications["create"][0].data["title"] == "Cabin auto-lock: settle pending"
    fake.set_lock_state("unlocked")                       # gateway back
    await hass.async_block_till_done()
    assert fake.calls == VACATE
    assert len(notifications["dismiss"]) == 1


async def test_t28_missing_helper_never_settles(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    await occupied_with_motion(hass, fake)
    hass.states.async_remove("input_datetime.hytta_vacancy")
    await hass.async_block_till_done()
    await clock(60 * MIN)
    assert fake.calls == []
