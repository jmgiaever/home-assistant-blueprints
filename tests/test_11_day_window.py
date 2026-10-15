"""Amendment 2: one day window per arrival. R0 never writes; R1 and the tick write only while the lock shows no live
window; the 00:00 tick carries an occupied cabin across midnight (D41–D44, D46)."""

from datetime import datetime

import pytest
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.util import dt as dt_util

from .conftest import (BLUEPRINT, CLEAR, JOACHIM, KITCHEN, LIVING, PASSAGE_HELPER, VACATE, at, local_ts, open_data,
                       w_is_none, w_ts)
from .fakes import LOCK, PASSAGE, FakeTTLock

MIN = 60
BOOT_MARK = "2000-07-01 00:00:00"      # what the ha_start run records; "none" for every other rule (D36)


async def motion(hass, entity: str = KITCHEN) -> None:
    hass.states.async_set(entity, "on")
    await hass.async_block_till_done()
    hass.states.async_set(entity, "off")
    await hass.async_block_till_done()


async def set_w(hass, ts: float) -> None:
    await hass.services.async_call("input_datetime", "set_datetime", {"entity_id": PASSAGE_HELPER, "timestamp": ts}, blocking=True)


async def late_arrival_then_relock(hass, fake: FakeTTLock, clock) -> None:
    """Arrival at 23:43:30 (window 23:43–23:59, W = 23:59); at 23:59:10 the firmware's relock record arrives (field:
    23:59:05–13 on all four nights), a webhook that recomputes the sensor to off."""
    fake.unlocked_by("unlock by passcode", "Lukas")
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(15 * MIN + 40, step=20)                   # 23:59:10
    fake.auto_locked()
    await hass.async_block_till_done()
    assert hass.states.get(PASSAGE).state == "off"


async def test_t47_the_blueprint_has_no_passage_slack_input() -> None:
    assert "passage_slack" not in BLUEPRINT.read_text()


async def test_t41_a_long_active_stay_writes_the_window_once(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(14, 15))
    await policy()                                        # 14:18:30
    fake.unlocked_by("unlock by passcode", "Lukas")
    await hass.async_block_till_done()
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("14:18", "23:59", "wed")]
    fake.reset_calls()
    for i in range(48):                                   # 8 h: living-area motion every 10 min, presence every hour
        await clock(10 * MIN)
        await motion(hass, LIVING if i % 2 else KITCHEN)
        if i % 6 == 0:
            hass.states.async_set(JOACHIM, "home" if (i // 6) % 2 == 0 else "not_home")
            await hass.async_block_till_done()
    assert fake.calls == []                               # 22:18:30: H tracked all day, the lock was never rewritten
    assert hass.states.get(PASSAGE).state == "on"
    await clock(46 * MIN)                                 # quiet from 22:18:30: the settle at 23:03:31
    assert fake.calls == VACATE
    assert w_is_none(hass)


async def test_t42_r0_never_writes_not_even_to_repair_a_failed_arrival_write(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(14, 15))
    await policy()                                        # 14:18:30
    fake.raise_on("ttlock.configure_passage_mode", times=1)
    fake.event("unlock by fingerprint", operator="Joachim")   # the arrival write raises: W = 23:59 recorded, sensor off
    await hass.async_block_till_done()
    assert w_ts(hass) == local_ts(2026, 9, 23, 23, 59)
    fake.reset_calls()
    await motion(hass, KITCHEN)
    hass.states.async_set(JOACHIM, "home")
    await hass.async_block_till_done()
    await motion(hass, LIVING)
    assert fake.calls == []                               # the repair belongs to R1 and the tick
    await clock(90, step=90)                              # the 14:20 tick repairs
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("14:20", "23:59", "wed")]
    assert hass.states.get(PASSAGE).state == "on"


async def test_t42_r0_never_writes_late_at_night(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(23, 10))
    await policy()                                        # 23:13:30
    fake.unlocked_by("unlock by passcode", "Lukas")       # window 23:13–23:59
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(17 * MIN)                                 # 23:30:30
    await motion(hass)                                    # H = 00:15:31 > W = 23:59: nothing to extend
    await clock(29 * MIN)                                 # 23:59:30: W has passed
    fake.refresh_passage()                                # a poll: the window ended
    await motion(hass)
    assert fake.calls == []


async def test_t30b_the_0000_tick_renews_the_day_window_once_the_relock_record_arrived(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(23, 40))
    await policy()                                        # 23:43:30
    await late_arrival_then_relock(hass, fake, clock)     # 23:59:10, sensor off, H = 00:28:31
    await clock(60, step=50)                              # the 00:00 tick: W is yesterday's day end, the sensor off
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("00:00", "23:59", "thu")]
    assert w_ts(hass) == local_ts(2026, 9, 24, 23, 59)
    assert fake.window["start_time"] == "00:00"           # T36: start is recomputed at every write
    await clock(5 * MIN)
    await motion(hass)                                    # R0 writes nothing
    assert len(fake.calls_of("ttlock.configure_passage_mode")) == 1


async def test_t30b_no_renewal_while_the_sensor_still_reads_on(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(23, 40))
    await policy()                                        # 23:43:30
    fake.unlocked_by("unlock by passcode", "Lukas")
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(17 * MIN)                                 # 00:00:30: no coordinator update since 23:43, the sensor is stale on
    assert fake.calls == []
    fake.refresh_passage()                                # a poll at 00:03
    await clock(5 * MIN)                                  # the 00:05 tick renews
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("00:05", "23:59", "thu")]


async def test_t48_a_failed_renewal_is_repaired_by_the_next_tick(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(23, 40))
    await policy()
    await late_arrival_then_relock(hass, fake, clock)
    fake.raise_on("ttlock.configure_passage_mode", times=1)
    await clock(60, step=50)                              # the 00:00 renewal raises: W = Thu 23:59 recorded, sensor off
    assert w_ts(hass) == local_ts(2026, 9, 24, 23, 59)
    assert hass.states.get(PASSAGE).state == "off"
    await clock(5 * MIN)                                  # the 00:05 tick repairs
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("00:00", "23:59", "thu"),
                                                             open_data("00:05", "23:59", "thu")]
    assert hass.states.get(PASSAGE).state == "on"


async def test_t49_the_renewal_ends_at_the_night_time(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(23, 40))
    await policy(night_enabled=True, night_time="23:00:00")   # arrival after the night time: E = 23:59
    await late_arrival_then_relock(hass, fake, clock)
    await clock(60, step=50)
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("00:00", "23:00", "thu")]


async def test_t50_a_cabin_that_settled_before_midnight_gets_no_renewal(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(23, 10))
    await policy()                                        # 23:13:30
    fake.unlocked_by("unlock by passcode", "Lukas")       # H = 23:58:31
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(47 * MIN)                                 # 00:00:30: settled at 23:58:31, the 00:00 tick finds W none
    assert fake.calls == VACATE
    assert w_is_none(hass)


async def test_t50b_a_settled_cabin_whose_clear_raised_gets_no_renewal(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    """The tick renews only while the cabin is occupied (D43: now < H), even with yesterday's day end in W."""
    freezer.move_to(at(23, 10))
    await policy()                                        # 23:13:30
    fake.unlocked_by("unlock by passcode", "Lukas")       # H = 23:58:31, window 23:13–23:59
    await hass.async_block_till_done()
    fake.reset_calls()
    fake.raise_on("ttlock.configure_passage_mode", times=1)
    await clock(46 * MIN)                                 # 23:59:30: settled at 23:58:31; the clear raised (W = 23:59 kept)
    assert fake.calls == VACATE
    fake.refresh_passage()                                # a poll: the window ended at 23:59
    await clock(6 * MIN)                                  # the 00:00 and 00:05 ticks: settled, so no renewal
    assert fake.calls == VACATE + [CLEAR]                 # the 00:00 settle only retried the clear


async def test_t51_a_restored_older_w_never_rewrites_the_live_renewal(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(23, 40))
    await policy()
    await late_arrival_then_relock(hass, fake, clock)
    await clock(60, step=50)                              # 00:00:00 renewal: the lock holds 00:00–23:59 thu, live
    assert len(fake.calls_of("ttlock.configure_passage_mode")) == 1
    await set_w(hass, local_ts(2026, 9, 23, 23, 59))      # a restart restored W from before the renewal
    await motion(hass)                                    # someone is up: still occupied
    await clock(10 * MIN)                                 # the 00:05 and 00:10 ticks
    fake.event("unlock by fingerprint", operator="Joachim")   # and an unlock (the webhook recomputes: on)
    await hass.async_block_till_done()
    assert len(fake.calls_of("ttlock.configure_passage_mode")) == 1   # neither the tick nor R1 wrote onto it


async def test_t52_only_yesterdays_day_end_is_renewed(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(0, 5))
    await policy()                                        # Wed 00:08:30, no window
    await motion(hass)                                    # occupied (H = 00:53:31) without a window
    await set_w(hass, local_ts(2026, 9, 21, 23, 59))      # a stale W from Monday (HA was down across a midnight)
    await clock(5 * MIN)                                  # the 00:10 tick
    assert fake.calls == []                               # motion never opens a window, also not via a stale W
    await set_w(hass, local_ts(2026, 9, 22, 23, 59))      # yesterday's day end: a stay carried across midnight
    await clock(5 * MIN)                                  # the 00:15 tick renews
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("00:15", "23:59", "wed")]


async def test_t53_no_renewal_once_todays_night_time_has_passed(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(23, 40))
    await policy(night_enabled=True, night_time="00:00:00")
    await late_arrival_then_relock(hass, fake, clock)     # E = 23:59 (the night time was not ahead at the arrival)
    await motion(hass)                                    # someone is up: H = 00:44:11
    fake.raise_on("ttlock.configure_passage_mode", times=1)
    await clock(60, step=50)                              # 00:00: R4 (door already locked) clears; the clear raises
    assert w_ts(hass) == local_ts(2026, 9, 23, 23, 59)    # W kept, the sensor off: yesterday's day end
    await clock(5 * MIN)                                  # the 00:05 tick: the night time 00:00 has passed
    assert [c["enabled"] for c in fake.calls_of("ttlock.configure_passage_mode")] == [False]   # R4's clear, no renewal


async def test_t54_a_night_time_with_seconds_ends_the_window_on_the_minute(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(22, 20))
    await policy(night_enabled=True, night_time="22:30:30")   # 22:23:30
    fake.unlocked_by("unlock by passcode", "Lukas")
    await hass.async_block_till_done()
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("22:23", "22:30", "wed")]
    assert w_ts(hass) == local_ts(2026, 9, 23, 22, 30)    # W is what the lock holds (D41)
    fake.reset_calls()
    await clock(6 * MIN + 40, step=20)                    # 22:30:10: the window ended; the night time is still ahead
    fake.event("unlock by fingerprint", operator="Joachim")   # W passed, sensor off, but E = 22:30 ≤ start: no write
    await hass.async_block_till_done()
    assert fake.calls_of("ttlock.configure_passage_mode") == []


async def test_t43_an_unlock_writes_a_new_window_when_w_has_passed(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(22, 20))
    await policy(night_enabled=True, night_time="23:00:00")   # 22:23:30
    fake.unlocked_by("unlock by passcode", "Lukas")       # window 22:23–23:00
    await hass.async_block_till_done()
    fake.reset_calls()
    fake.raise_on("ttlock.configure_passage_mode", times=1)
    await clock(37 * MIN)                                 # 23:00:30: R4 locked, the clear raised (W = 23:00 kept)
    assert fake.calls == VACATE
    assert w_ts(hass) == local_ts(2026, 9, 23, 23, 0)
    await motion(hass)                                    # someone is up: H = 23:45:31, no settle
    fake.refresh_passage()                                # the lock's window ended at 23:00 (a poll notices)
    await clock(29 * MIN)                                 # 23:29:30: no tick wrote anything (T45)
    assert fake.calls == VACATE
    fake.event("unlock by fingerprint", operator="Joachim")
    await hass.async_block_till_done()
    assert fake.calls_of("ttlock.configure_passage_mode")[-1] == open_data("23:29", "23:59", "wed")
    assert hass.states.get(PASSAGE).state == "on"


async def test_t44_an_unlock_leaves_a_live_window_alone_when_ha_lost_its_record(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(14, 15))
    await policy()                                        # 14:18:30
    fake.unlocked_by("unlock by passcode", "Lukas")       # the lock holds 14:18–23:59
    await hass.async_block_till_done()
    await hass.services.async_call("input_datetime", "set_datetime",
                                   {"entity_id": PASSAGE_HELPER, "datetime": BOOT_MARK}, blocking=True)
    fake.reset_calls()                                    # a restart restored W from before the arrival; the start run marked it
    await clock(20 * MIN)                                 # 14:38:30
    fake.event("unlock by fingerprint", operator="Joachim")   # the door opens inside the live window
    await hass.async_block_till_done()
    await clock(30, step=30)
    assert fake.calls == []                               # no rewrite onto the live window (D43)
    assert hass.states.get(PASSAGE).state == "on"
    await clock(46 * MIN)                                 # the settle at 15:23:31: lock, then the boot clear
    assert fake.calls == VACATE
    assert w_is_none(hass) and hass.states.get(PASSAGE).state == "off"


async def test_t44b_an_arrival_writes_although_the_sensor_is_unavailable(hass, fake: FakeTTLock, policy, freezer) -> None:
    freezer.move_to(at(14, 15))
    await policy()                                        # 14:18:30, W none
    hass.states.async_set(PASSAGE, "unavailable")         # the sensor glitched; HA has no window on record
    await hass.async_block_till_done()
    fake.event("unlock by fingerprint", operator="Joachim")   # W none and the sensor not on: R1 writes (D43)
    await hass.async_block_till_done()
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("14:18", "23:59", "wed")]


async def test_t45_the_tick_never_renews_a_window_the_night_time_ended(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(22, 20))
    await policy(night_enabled=True, night_time="23:00:00")   # 22:23:30
    fake.unlocked_by("unlock by passcode", "Lukas")       # window 22:23–23:00
    await hass.async_block_till_done()
    fake.reset_calls()
    fake.raise_on("ttlock.configure_passage_mode", times=1)
    await clock(37 * MIN)                                 # 23:00:30: R4 locked, the clear raised (W = 23:00 kept)
    assert fake.calls == VACATE
    fake.refresh_passage()                                # the lock's window ended at 23:00
    for _ in range(9):                                    # someone is up until 00:30: H stays ahead, no settle
        await motion(hass)
        await clock(10 * MIN)
    assert fake.calls == VACATE                           # the 23:05 … 00:30 ticks renewed nothing, also after midnight
    fake.event("unlock by fingerprint", operator="Joachim")   # 00:30:30: only an unlock reopens
    await hass.async_block_till_done()
    assert fake.calls_of("ttlock.configure_passage_mode")[-1] == open_data("00:30", "23:00", "thu")


async def test_t46_the_tick_never_writes_while_the_window_is_live(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    fake.reset_calls()
    for _ in range(8):                                    # 2 h of ticks with W ahead and the sensor on
        await clock(15 * MIN)
        await motion(hass)
    assert fake.calls == []
    assert hass.states.get(PASSAGE).state == "on"


async def test_t38_r0_never_opens_a_window_after_a_settle(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    await clock(46 * MIN)                                 # settled: locked, window cleared, W none
    fake.reset_calls()
    await motion(hass, LIVING)                            # a guest without a code moves inside, or a false trigger
    assert fake.calls == []
    assert hass.states.get(PASSAGE).state == "off"


async def test_t39b_no_repair_while_the_passage_sensor_is_unavailable(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    fake.reset_calls()
    hass.states.async_set(PASSAGE, "unavailable")         # the lock dropped off the gateway mid-stay
    await hass.async_block_till_done()
    await clock(11 * MIN)                                 # two safety-net ticks: no cloud writes into the void
    assert fake.calls == []
    fake.lose_window()                                    # back, and the lock lost its window
    await hass.async_block_till_done()
    await clock(5 * MIN)                                  # the next tick repairs it once
    assert [c["enabled"] for c in fake.calls_of("ttlock.configure_passage_mode")] == [True]
    assert hass.states.get(PASSAGE).state == "on"
    assert hass.states.get(LOCK).state == "unlocked"
    assert CLEAR not in fake.calls


# ---- Review Focus (plan): inputs the spec implies but no T-test pinned ----

@pytest.mark.parametrize(("now", "w_day", "day"), [
    (datetime(2026, 3, 8, 0, 5), (2026, 3, 7), "sun"),    # the night the clocks spring forward (US/Pacific)
    (datetime(2026, 3, 9, 0, 5), (2026, 3, 8), "mon"),    # control: the morning after the 23-hour day
    (datetime(2026, 11, 1, 0, 5), (2026, 10, 31), "sun"), # the night the clocks fall back
    (datetime(2026, 11, 2, 0, 5), (2026, 11, 1), "mon"),  # control: the morning after the 25-hour day
])
async def test_rf1_the_renewal_finds_yesterdays_day_end_across_dst(hass, fake: FakeTTLock, policy, clock, freezer, now, w_day, day) -> None:
    freezer.move_to(now.replace(second=30, tzinfo=dt_util.DEFAULT_TIME_ZONE))
    await policy()                                        # 00:08:30
    await motion(hass)                                    # occupied (H ahead), no window yet
    await set_w(hass, local_ts(*w_day, 23, 59))           # a stay carried across that midnight
    await clock(5 * MIN)                                  # the 00:10 tick
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("00:10", "23:59", day)]


async def test_rf2_no_renewal_while_the_sensor_is_unavailable_then_one_once_it_reads_off(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(23, 40))
    await policy()                                        # 23:43:30
    fake.unlocked_by("unlock by passcode", "Lukas")       # window 23:43–23:59, H = 00:28:31
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(15 * MIN + 40, step=20)                   # 23:59:10
    hass.states.async_set(PASSAGE, "unavailable")         # the gateway drops out around midnight
    await hass.async_block_till_done()
    await clock(9 * MIN, step=30)                         # 00:08:10: the 00:00 and 00:05 ticks
    assert fake.calls == []                               # no renewal into the void
    fake.refresh_passage()                                # back: the window ended, the sensor reads off
    await hass.async_block_till_done()
    await clock(2 * MIN)                                  # the 00:10 tick renews
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("00:10", "23:59", "thu")]


async def test_rf3_an_ha_start_mid_stay_with_w_intact_writes_nothing_and_the_settle_clears(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()                                        # 07:03:30 (the clock is not moved: see the conventions)
    fake.unlocked_by("unlock by fingerprint", "Joachim")  # window 07:03–23:59, W = 23:59
    await hass.async_block_till_done()
    fake.reset_calls()
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STARTED)      # an HA start with W restored intact: the start run writes no boot mark
    await hass.async_block_till_done()
    assert w_ts(hass) == local_ts(2026, 9, 23, 23, 59)
    await motion(hass)
    await clock(30 * MIN)
    assert fake.calls == []
    await clock(46 * MIN)                                 # the settle
    assert fake.calls == VACATE and w_is_none(hass)


async def test_rf4_an_unlock_in_the_minute_2359_writes_nothing_and_the_0000_tick_renews(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(23, 40))
    await policy()                                        # 23:43:30
    fake.unlocked_by("unlock by passcode", "Lukas")       # window 23:43–23:59
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(16 * MIN, step=30)                        # 23:59:30: the window has ended
    fake.event("unlock by fingerprint", operator="Joachim")   # W passed, sensor off, but E = 23:59 ≤ start
    await hass.async_block_till_done()
    assert fake.calls == []
    await clock(60, step=30)                              # the 00:00 tick renews
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("00:00", "23:59", "thu")]


async def test_rf5_an_unlock_while_the_sensor_is_unavailable_writes_nothing(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")  # the lock holds the day window
    await hass.async_block_till_done()
    fake.reset_calls()
    hass.states.async_set(PASSAGE, "unavailable")         # the gateway hiccups
    await hass.async_block_till_done()
    fake.event("unlock by passcode", operator="Lukas")    # the lock's own window keeps the door open
    await hass.async_block_till_done()
    assert fake.calls == []
    fake.refresh_passage()                                # back: still on
    await hass.async_block_till_done()
    await clock(10 * MIN)
    assert fake.calls == []
