"""W-5 R6 (D79–D85): once nobody tracked has been present for D, lock (vacant) unless something moved or unlocked
since the departure. Values: HYTTA, Joachim home and Lukas not_home unless a test says otherwise."""

import asyncio
from datetime import datetime, timezone

import pytest
from pytest_homeassistant_custom_component.common import async_capture_events, async_fire_time_changed_exact

from .conftest import (BEDROOM, HYTTA, JOACHIM, KITCHEN, LIVING, LUKAS, STATE, VACATE, arrive, at, helper_ts, hm,
                       open_data, put, reload_automation, report, restore_fresh)
from .fakes import LOCK, PASSAGE, SWITCH, TRIGGER, FakeTTLock

SITE = {"in_zones": ["zone.stabburet", "zone.home"]}


async def scene(hass, fake, freezer, policy, until, **overrides) -> None:
    """13:45 arrival (window live, door unlocked); living 13:49:30–13:50:00 (H 15:50)."""
    freezer.move_to(at(13, 40))
    await policy(present=(JOACHIM,), **{**HYTTA, **overrides})
    await until(13, 45); await arrive(hass, fake)
    await until(13, 49, 30); await put(hass, LIVING, "on")
    await until(13, 50, 0); await put(hass, LIVING, "off")


def no_lock(fake) -> bool:
    return fake.calls_of("lock.lock") == []


async def test_t91_the_last_phone_leaves_and_r6_locks_d_later(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until)
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 5, 59)
    assert fake.calls == []                                       # the 14:05 tick is before t_d + D
    await until(14, 6, 0)                                         # the departure trigger (for: D), between ticks
    assert fake.calls == VACATE
    assert helper_ts(hass) == pytest.approx(hm(14, 6, 0), abs=1)
    assert hass.states.get(STATE).state == "vacant"


async def test_t91b_a_departure_timer_that_fires_early_still_locks(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """Plan call 2 (review m4): the for-timer runs on the loop's monotonic clock; when it fires while the wall clock
    still reads 14:05:59.6, the 1 s tolerance lets R6 lock instead of waiting for the 14:10 tick."""
    await scene(hass, fake, freezer, policy, until)
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 5, 59)
    early = datetime.fromtimestamp(hm(14, 5, 59) + 0.6, tz=timezone.utc)
    freezer.move_to(early)                                        # now() reads 14:05:59.6 inside the run
    async_fire_time_changed_exact(hass, datetime.fromtimestamp(hm(14, 6, 0), tz=timezone.utc))   # fires the 14:06:00 timer
    for _ in range(20):
        await asyncio.sleep(0)
    assert fake.calls == VACATE


async def test_t92_a_flip_shorter_than_d_never_locks(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until)
    await until(14, 4, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 6, 0); await put(hass, JOACHIM, "home")       # the 14:05 tick fell inside the flip
    await until(14, 30, 0)
    assert fake.calls == []


async def test_t93b_a_sensor_turning_on_after_the_departure_cancels(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until)
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 1, 30); await put(hass, KITCHEN, "on")        # inside c, no report after it (lost idle)
    await until(14, 10, 0)
    assert no_lock(fake)


async def test_t93c_a_re_report_after_t_d_plus_c_cancels(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    freezer.move_to(at(13, 40))
    await policy(present=(JOACHIM,), initial={LIVING: "on"}, **HYTTA)   # stuck on, no reports
    await until(13, 45); await arrive(hass, fake)
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 4, 0); await report(hass, LIVING)             # someone moving under the lost idle
    await until(14, 10, 0)
    assert no_lock(fake)


async def test_t94_the_tail_of_his_way_out_does_not_cancel(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until)
    await until(14, 0, 50); await put(hass, KITCHEN, "on")
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 1, 22); await put(hass, KITCHEN, "off")      # within c of t_d
    await until(14, 5, 59)
    assert no_lock(fake)
    await until(14, 6, 0)
    assert fake.calls == VACATE


async def the_11_16_departure(hass, fake, freezer, policy, until) -> None:
    """11-16 shape: a bedroom change at 09:00, living on from 09:00:30 and kitchen on from 09:34 (lost idles), their
    last reports at 10:40, departure 10:48:54."""
    freezer.move_to(at(8, 50))
    await policy(present=(JOACHIM,), **HYTTA)
    await until(8, 55); await arrive(hass, fake)
    await until(8, 58, 0); await put(hass, BEDROOM, "on")
    await until(9, 0, 0); await put(hass, BEDROOM, "off")
    await until(9, 0, 30); await put(hass, LIVING, "on")
    await until(9, 34, 0); await put(hass, KITCHEN, "on")
    await until(10, 40, 0); await report(hass, LIVING); await report(hass, KITCHEN)
    await until(10, 48, 54); await put(hass, JOACHIM, "not_home")


async def test_t95_stuck_sensors_from_before_the_departure_do_not_cancel(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await the_11_16_departure(hass, fake, freezer, policy, until)
    await until(10, 53, 53)
    assert no_lock(fake)
    await until(10, 53, 54)
    assert fake.calls == VACATE                                   # 11-16 in the field: 23:59


async def test_t96_a_webhook_only_unlock_cancels(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until)
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 3, 0)
    fake.unlocked_by("unlock by passcode", "Lukas")               # the lock entity stays unlocked (no change)
    await hass.async_block_till_done()
    await until(14, 10, 0)
    assert no_lock(fake)


async def test_t96b_a_poll_only_unlock_cancels(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until)
    await until(13, 55, 0); fake.set_lock_state("locked"); await hass.async_block_till_done()   # locked by hand, window live
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 3, 0); fake.set_lock_state("unlocked"); await hass.async_block_till_done()  # a poll; no record
    await until(14, 10, 0)
    assert no_lock(fake)


async def test_t97_someone_else_tracked_present_means_no_r6(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until)
    await until(13, 55, 0); await put(hass, LUKAS, "home")
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 30, 0)
    assert no_lock(fake)


async def test_t98_an_unavailable_person_is_not_present(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until)
    await until(13, 55, 0); await put(hass, LUKAS, "unavailable")
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 6, 0)
    assert fake.calls == VACATE


async def test_t99_a_zone_outside_the_home_zone_is_a_departure(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until)
    await until(14, 1, 0); await put(hass, JOACHIM, "Work", {"in_zones": ["zone.work"]})
    await until(14, 6, 0)
    assert fake.calls == VACATE


async def test_t100_an_on_site_zone_is_present(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until)
    await until(14, 1, 0); await put(hass, JOACHIM, "Stabburet", SITE)
    await until(14, 31, 0)
    assert no_lock(fake)


async def restart_nobody_home(hass, fake, policy, freezer) -> None:
    """The automation loads at 14:00:30 with nobody present; persons and sensors are restored at 14:00:33."""
    freezer.move_to(at(14, 0))
    await policy(grace=False, **HYTTA)
    fake.set_lock_state("unlocked")                               # occupied before the restart: the window is written
    await hass.async_block_till_done()


async def test_t101_after_a_restart_r6_waits_for_load_plus_120_s_plus_d(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await restart_nobody_home(hass, fake, policy, freezer)
    await until(14, 0, 33)
    for entity, state in ((JOACHIM, "not_home"), (LUKAS, "not_home"), (KITCHEN, "off"), (LIVING, "off"), (BEDROOM, "off")):
        restore_fresh(hass, entity, state)
    await hass.async_block_till_done()
    fake.reset_calls()
    await until(14, 9, 59)
    assert no_lock(fake)                                    # t_d = load + 120 s = 14:02:30; + D = 14:07:30
    await until(14, 10, 0)
    assert fake.calls == VACATE


async def test_t101b_after_a_restart_motion_after_the_clamp_cancels(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await restart_nobody_home(hass, fake, policy, freezer)
    await until(14, 0, 33)
    for entity, state in ((JOACHIM, "not_home"), (LUKAS, "not_home"), (KITCHEN, "off"), (LIVING, "off"), (BEDROOM, "off")):
        restore_fresh(hass, entity, state)
    await hass.async_block_till_done()
    await until(14, 3, 0); await put(hass, KITCHEN, "on")
    fake.reset_calls()
    await until(14, 30, 0)
    assert no_lock(fake)


async def test_t103_no_presence_entities_no_r6(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until, presence_entities=[])
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(15, 0, 0)
    assert no_lock(fake)
    assert helper_ts(hass) == hm(15, 50, 0)                       # living pushed by M, no cap


async def test_t104_a_bedroom_on_since_before_the_departure_is_no_evidence(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until)
    await until(13, 55, 0); await put(hass, BEDROOM, "on")        # H 14:10
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 6, 0)
    assert fake.calls == VACATE


async def test_t104b_a_bedroom_on_edge_after_the_departure_cancels(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until)
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 2, 0); await put(hass, BEDROOM, "on")         # H 14:17
    await until(14, 10, 0)
    assert no_lock(fake)


async def test_t128_a_bedroom_sensor_on_at_t_d_going_off_after_c_cancels_r6(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """Review m8: clause 2 of D81 reads the bedroom too: a bedroom `on` at t_d that goes off after t_d + c is motion."""
    await scene(hass, fake, freezer, policy, until, initial={BEDROOM: "on"})   # on since setup: before t_d, no edge
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 3, 30); await put(hass, BEDROOM, "off")       # 150 s after t_d (> c = 120 s)
    await until(14, 6, 0)
    assert no_lock(fake)
    assert helper_ts(hass) == hm(14, 51, 0)                       # the D91 cap: now + V
    await until(14, 50, 59)
    assert no_lock(fake)


async def test_t105_r6_on_a_locked_door_with_no_window_makes_no_call(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    freezer.move_to(at(13, 40))
    await policy(present=(JOACHIM,), **HYTTA)
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 6, 0)
    assert fake.calls == []
    assert hass.states.get(STATE).state == "vacant"


async def test_t106_a_co_revival_of_the_lock_is_not_an_unlock(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until)
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 2, 0)
    for entity in (LOCK, SWITCH, PASSAGE, TRIGGER):               # one coordinator update: all unavailable
        hass.states.async_set(entity, "unavailable")
    await hass.async_block_till_done()
    await until(14, 6, 0)
    assert fake.calls == []                                       # "settle pending"
    await until(14, 8, 0)                                         # one coordinator update: all back
    fake.set_switch(True)
    fake.refresh_passage()
    hass.states.async_set(TRIGGER, "unlock by fingerprint")       # its old value, with a fresh last_changed
    fake.set_lock_state("unlocked")                               # last: the lock_available run sees the rest back
    await hass.async_block_till_done()
    await until(14, 10, 0)
    assert fake.calls == VACATE


async def test_t106b_a_co_revival_before_t_d_plus_d_is_not_an_unlock(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """H1 (controller ruling): as T106, but the lock's entities revive at 14:04, before t_d + D = 14:06. Their fresh
    last_changed lies within 5 s of the switch's, so neither the trigger sensor nor the lock counts as an unlock since
    the departure (D82) and R6 still locks. T106 cannot tell: R6 has set H := 14:06 before its 14:08 revival."""
    await scene(hass, fake, freezer, policy, until)
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 2, 0)
    for entity in (LOCK, SWITCH, PASSAGE, TRIGGER):               # one coordinator update: all unavailable
        hass.states.async_set(entity, "unavailable")
    await hass.async_block_till_done()
    await until(14, 4, 0)                                         # one coordinator update: all back
    fake.set_switch(True)
    fake.refresh_passage()
    hass.states.async_set(TRIGGER, "unlock by fingerprint")       # its old value, with a fresh last_changed
    fake.set_lock_state("unlocked")                               # last: the lock_available run sees the rest back
    await hass.async_block_till_done()
    await until(14, 5, 59)
    assert fake.calls == []                                       # not yet t_d + D
    await until(14, 6, 0)
    assert fake.calls == VACATE                                   # the departure run itself locks
    await until(14, 10, 0)
    assert fake.calls == VACATE                                   # and the 14:10 tick adds nothing


async def test_t108_gps_attribute_updates_neither_fire_nor_restart_the_departure(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    events = async_capture_events(hass, "automation_triggered")
    await scene(hass, fake, freezer, policy, until)
    events.clear()
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home", {"latitude": 1.0})
    for minute in range(2, 11):                                   # attribute-only updates every minute
        await until(14, minute, 0); await put(hass, JOACHIM, "not_home", {"latitude": 1.0 + minute / 1000})
        if minute == 6:
            assert fake.calls == VACATE                           # R6 at t_d + D, not restarted
    await until(14, 20, 0)
    runs = [e for e in events if JOACHIM in str(e.data.get("source", ""))]
    assert len(runs) == 2                                         # activity_presence at 14:01, departure at 14:06


async def test_t109_after_r6_an_arrival_opens_the_window_as_today(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until)
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 6, 0)
    assert fake.calls == VACATE
    fake.reset_calls()
    await until(15, 0, 0)
    await put(hass, JOACHIM, "home")
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("15:00", "23:59", "wed")]


async def test_t110_night_then_r6_lock_once(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    freezer.move_to(at(22, 40))
    await policy(present=(JOACHIM,), night_enabled=True, night_time="23:00:00", **HYTTA)
    await until(22, 45); await arrive(hass, fake)
    await until(22, 49, 30); await put(hass, LIVING, "on")
    await until(22, 50, 0); await put(hass, LIVING, "off")
    await until(22, 58, 0); await put(hass, JOACHIM, "not_home")
    await until(23, 0, 0)
    assert fake.calls == VACATE                                   # R4
    await until(23, 3, 0)
    assert fake.calls == VACATE                                   # R6 finds nothing to do: one bolt, one clear


async def test_t113_d_0_locks_at_the_change_itself(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until, departure_delay=0)
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    assert fake.calls == VACATE


async def test_t113b_d_0_a_one_minute_flip_also_locks(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until, departure_delay=0)
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 2, 0); await put(hass, JOACHIM, "home")
    assert fake.calls == VACATE                                   # K8: the cost of option 3


async def test_t115_a_reload_defers_a_pending_departure_lock(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """P3: the reload loses the for-timer and clamps t_d to reload + 120 s = 14:06; R6 at the first tick ≥ 14:11, the
    14:15 tick. Without the clamp (t_d 14:01) it would lock at the 14:10 tick (review I2: a reload at 14:03 could not
    tell the two apart)."""
    await scene(hass, fake, freezer, policy, until)
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 4, 0); await reload_automation(hass)
    await until(14, 10, 0)
    assert no_lock(fake)
    await until(14, 14, 59)
    assert no_lock(fake)
    await until(14, 15, 0)
    assert fake.calls == VACATE


async def test_rf5_a_tracked_arrival_inside_d_cancels_r6(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """Review Focus 5: Lukas (tracked, away since the setup) arrives while R6 is pending."""
    await scene(hass, fake, freezer, policy, until)
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 3, 0); await put(hass, LUKAS, "home")         # an arrival after 22 min: P, below H
    assert helper_ts(hass) == hm(15, 50, 0)
    await until(14, 30, 0)
    assert no_lock(fake)
