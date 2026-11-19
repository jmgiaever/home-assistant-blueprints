"""Task 4: a raising passage write leaves W recorded and the sensor off; the tick repairs and notifies (D29, D37)."""

import asyncio

from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from .conftest import (BEDROOM, CLEAR, HYTTA, JOACHIM, KITCHEN, LIVING, LOCK_CALL, STATE, VACATE, arrive, at, helper_ts, hm,
                       local_ts, open_data, put, reload_automation, report, set_helper, w_is_none, w_ts)
from .fakes import LOCK, PASSAGE, FakeTTLock

MIN = 60
WINDOW_NOTIFICATION = "cabin_auto_lock_lock_hytta_window"


async def test_t31_a_raising_arrival_write_is_repaired_by_the_tick_with_a_notification(hass, fake: FakeTTLock, policy, clock, freezer, notifications, hooks) -> None:
    freezer.move_to(at(14, 15))
    await policy()                                        # 14:18:30.123
    fake.raise_on("ttlock.configure_passage_mode", times=1)
    fake.event("unlock by fingerprint", operator="Joachim")   # one run: it dies at the write
    await hass.async_block_till_done()
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("14:18", "23:59", "wed")]
    assert w_ts(hass) == local_ts(2026, 9, 23, 23, 59)   # W was recorded before the call (D29)
    assert hass.states.get(PASSAGE).state == "off"
    assert notifications["create"] == []                  # too early to call it a failure (< 30 s)
    assert hass.states.get(STATE).state == "vacant"       # the label step is after the write: deferred to the next run
    hass.states.async_set(KITCHEN, "on")                  # +0 s: H unchanged, no write, no notification, label fixed
    await hass.async_block_till_done()
    assert len(fake.calls_of("ttlock.configure_passage_mode")) == 1
    assert notifications["create"] == []
    assert hass.states.get(STATE).state == "occupied" and len(hooks["on_occupied"]) == 1
    await clock(70, step=70)                              # 14:19:40
    hass.states.async_set(KITCHEN, "off")                 # R0 never writes; the failure is 70 s old → notify
    await hass.async_block_till_done()
    assert len(fake.calls_of("ttlock.configure_passage_mode")) == 1
    assert [c.data["notification_id"] for c in notifications["create"]] == [WINDOW_NOTIFICATION]
    assert hooks["notify"] == []                          # notify actions run only from the safety-net tick
    fake.raise_on("ttlock.configure_passage_mode", times=1)
    await clock(20, step=20)                              # the 14:20:00 tick: notify, then repair (raises again)
    assert fake.calls_of("ttlock.configure_passage_mode")[-1] == open_data("14:20", "23:59", "wed")
    assert w_ts(hass) == local_ts(2026, 9, 23, 23, 59)   # the same E: rewriting the helper changes nothing
    assert hass.states.get(PASSAGE).state == "off"
    assert len(hooks["notify"]) == 1
    assert notifications["dismiss"] == []
    await clock(5 * MIN)                                  # the 14:25:00 tick: notify, repair succeeds, dismiss
    assert fake.calls_of("ttlock.configure_passage_mode")[-1] == open_data("14:25", "23:59", "wed")
    assert len(fake.calls_of("ttlock.configure_passage_mode")) == 3
    assert hass.states.get(PASSAGE).state == "on"
    assert len(hooks["notify"]) == 2
    assert [c.data["notification_id"] for c in notifications["dismiss"]] == [WINDOW_NOTIFICATION]


async def test_t31_the_dismiss_runs_when_an_unlock_repairs_the_window(hass, fake: FakeTTLock, policy, clock, freezer, notifications) -> None:
    freezer.move_to(at(14, 15))
    await policy()
    fake.raise_on("ttlock.configure_passage_mode", times=1)
    fake.event("unlock by fingerprint", operator="Joachim")
    await hass.async_block_till_done()
    await clock(60, step=60)
    hass.states.async_set(KITCHEN, "on")                  # 60 s later: the notification appears
    await hass.async_block_till_done()
    assert [c.data["notification_id"] for c in notifications["create"]] == [WINDOW_NOTIFICATION]
    fake.event("unlock by passcode", operator="Lukas")   # the next unlock repairs it (R1's repair path) and dismisses
    await hass.async_block_till_done()
    assert hass.states.get(PASSAGE).state == "on"
    assert [c.data["notification_id"] for c in notifications["dismiss"]] == [WINDOW_NOTIFICATION]


async def test_t32_a_raising_clear_keeps_w_and_the_next_tick_retries(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(14, 15))
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    fake.reset_calls()
    fake.helper_at_call.clear()
    fake.raise_on("ttlock.configure_passage_mode", times=1)
    await clock(46 * MIN)                                 # the settle at 15:03:31: bolt, then the clear raises
    assert fake.calls == VACATE                           # the clear was attempted (recorded), then the run died
    assert hass.states.get(LOCK).state == "locked"
    assert fake.helper_at_call == [local_ts(2026, 9, 23, 23, 59)]
    assert w_ts(hass) == local_ts(2026, 9, 23, 23, 59)   # W is kept: forgotten only after the call returned (D29)
    assert hass.states.get(PASSAGE).state == "on"         # the lock still holds the window
    await clock(5 * MIN)                                  # the 15:05:00 tick retries the clear
    assert fake.calls == VACATE + [CLEAR]
    assert w_is_none(hass) and hass.states.get(PASSAGE).state == "off"
    assert hass.states.get(STATE).state == "vacant"


async def test_t32_a_silent_clear_failure_notifies_and_the_next_tick_retries(hass, fake: FakeTTLock, policy, clock, freezer, notifications) -> None:
    freezer.move_to(at(14, 15))
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    fake.reset_calls()
    fake.fail("ttlock.configure_passage_mode", times=1)   # the cloud accepts, the lock keeps its window
    await clock(46 * MIN)
    await clock(15, step=5)                               # the 10 s wait for the sensor times out
    assert fake.calls == VACATE
    assert w_is_none(hass)                                # the call returned: W forgotten, the sensor says otherwise
    assert hass.states.get(PASSAGE).state == "on"
    assert notifications["create"][0].data["title"] == "Cabin auto-lock: could not secure the door"
    assert "cleared of its passage window" in notifications["create"][0].data["message"]
    await clock(5 * MIN)                                  # the tick sees the sensor on: clear again
    assert fake.calls == VACATE + [CLEAR]
    assert hass.states.get(PASSAGE).state == "off"
    assert [c.data["notification_id"] for c in notifications["dismiss"]] == ["cabin_auto_lock_lock_hytta"]


async def test_t34_r5_stays_silent_after_a_raising_arrival_write(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    fake.raise_on("ttlock.configure_passage_mode", times=1)
    fake.event("unlock by fingerprint", operator="Joachim")
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(30, step=30)
    fake.auto_locked()
    await hass.async_block_till_done()
    assert fake.calls == []                               # no unlock: the door stays locked (fail towards locked)


async def test_t32_a_persistently_raising_clear_is_reported_after_five_minutes(hass, fake: FakeTTLock, policy, clock, freezer, notifications, hooks) -> None:
    """A settle older than five minutes with a live window is a stuck clear: notify, retry, dismiss on success (final review I3)."""
    freezer.move_to(at(14, 15))
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    fake.reset_calls()
    fake.raise_on("ttlock.configure_passage_mode", times=3)
    await clock(46 * MIN)                                 # the settle at 15:03:31: bolt, then the clear raises
    assert fake.calls == VACATE
    await clock(5 * MIN)                                  # the 15:05 tick: too early to call it stuck; retries (raises)
    assert notifications["create"] == []
    await clock(5 * MIN)                                  # the 15:10 tick: settled for more than 5 min, window live
    assert [c.data["title"] for c in notifications["create"]] == ["Cabin auto-lock: could not end the passage window"]
    assert len(hooks["notify"]) == 1
    assert len(fake.calls_of("ttlock.configure_passage_mode")) == 3
    await clock(5 * MIN)                                  # the 15:15 tick: the clear succeeds; the notification goes
    assert w_is_none(hass) and hass.states.get(PASSAGE).state == "off"
    assert [c.data["notification_id"] for c in notifications["dismiss"]] == ["cabin_auto_lock_lock_hytta"]


async def test_t32_a_blocked_settle_is_not_a_stuck_clear_missing_helper(hass, fake: FakeTTLock, policy, clock, notifications, hooks) -> None:
    """A settle the missing vacancy helper blocks is not a stuck clear: no notification (fix round 1)."""
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    hass.states.async_remove("input_datetime.hytta_vacancy")
    await hass.async_block_till_done()
    notifications["create"].clear()
    await clock(20 * MIN)
    assert notifications["create"] == [] and hooks["notify"] == []


async def test_t32_a_blocked_settle_is_not_a_stuck_clear_activity_on(hass, fake: FakeTTLock, policy, clock, notifications, hooks) -> None:
    """A settle a living-area sensor still `on` blocks is not a stuck clear: no notification (fix round 1)."""
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    hass.states.async_set(KITCHEN, "on")                  # held on, past H + 5 min
    await hass.async_block_till_done()
    notifications["create"].clear()
    for _ in range(165):                                  # held on and still reporting (D78)
        await clock(20, step=20)
        await report(hass, KITCHEN)
    assert notifications["create"] == [] and hooks["notify"] == []
    assert hass.states.get(PASSAGE).state == "on"


async def test_t32_the_first_tick_after_a_load_is_not_a_stuck_clear(hass, fake: FakeTTLock, policy, clock, notifications, hooks) -> None:
    """The first tick after a (re)load performs the deferred settle itself, so it must not report a stuck clear (round 3)."""
    await policy(grace=False)
    fake.set_lock_state("unlocked")                       # occupied before the restart: its run writes a window
    await hass.async_block_till_done()
    await set_helper(hass, dt_util.utcnow().timestamp() - 3600)   # the restored helper says H is long past
    fake.reset_calls()
    await clock(9 * MIN)
    assert CLEAR in fake.calls                            # the first tick after the grace settled
    assert w_is_none(hass)
    assert [c for c in notifications["create"] if c.data["title"] == "Cabin auto-lock: could not end the passage window"] == []
    assert hooks["notify"] == []


async def test_t32_an_unreachable_lock_is_settle_pending_not_a_stuck_clear(hass, fake: FakeTTLock, policy, clock, freezer, notifications, hooks) -> None:
    """An unreachable lock is "settle pending", not a stuck clear, however long the window stays live (round 3)."""
    freezer.move_to(at(14, 15))
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    fake.set_lock_state("unavailable")
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(46 * MIN)                                 # H = 15:03:31: the settle defers
    await clock(15 * MIN)                                 # three more ticks, all past H + 5 min
    assert {c.data["title"] for c in notifications["create"]} == {"Cabin auto-lock: settle pending"}
    assert hooks["notify"] == []


STUCK_CLEAR = "Cabin auto-lock: could not end the passage window"


async def test_t55_a_stuck_clear_pushes_the_notify_actions_once(hass, fake: FakeTTLock, policy, clock, freezer, notifications, hooks) -> None:
    """With the window running to 23:59 a clear can stay stuck for hours: notify once, keep the notification (D49)."""
    freezer.move_to(at(14, 15))
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    fake.raise_on("ttlock.configure_passage_mode", times=100)   # the cloud keeps failing the clear
    await clock(46 * MIN)                                 # the settle at 15:03:31: bolt, then the clear raises
    await clock(60 * MIN)                                 # twelve more ticks, every one retries and raises
    assert STUCK_CLEAR in [c.data["title"] for c in notifications["create"]]
    assert len(hooks["notify"]) == 1                      # the 15:10 tick only
    assert hass.states.get(PASSAGE).state == "on"


async def test_t56_an_arrival_failure_is_reported_only_while_occupied(hass, fake: FakeTTLock, policy, clock, freezer, notifications, hooks) -> None:
    freezer.move_to(at(14, 15))
    await policy()                                        # 14:18:30
    fake.raise_on("ttlock.configure_passage_mode", times=100)   # gateway offline for good: every write raises
    fake.event("unlock by fingerprint", operator="Joachim")   # W = 23:59 recorded, sensor off, H = 15:03:31
    await hass.async_block_till_done()
    await clock(45 * MIN)                                 # 15:03:30: repairs raised every tick while occupied
    created = len([c for c in notifications["create"] if c.data["notification_id"] == WINDOW_NOTIFICATION])
    pushed = len(hooks["notify"])
    assert created > 0 and pushed > 0
    await clock(60 * MIN)                                 # settled at 15:03:31 (the clear raises); an hour of ticks
    assert len([c for c in notifications["create"] if c.data["notification_id"] == WINDOW_NOTIFICATION]) == created
    assert len(hooks["notify"]) == pushed                 # no "retrying" message once nothing is retried


async def test_t57_a_stuck_boot_clear_is_reported(hass, fake: FakeTTLock, policy, clock, notifications) -> None:
    """HA lost W (boot mark) while the lock held the day window, and the boot clear keeps failing (D49)."""
    await policy(grace=False)
    fake.set_lock_state("unlocked")                       # occupied before the restart: its run writes the day window
    await hass.async_block_till_done()
    assert hass.states.get(PASSAGE).state == "on"
    await hass.services.async_call("input_datetime", "set_datetime",
                                   {"entity_id": "input_datetime.hytta_passage_until", "datetime": "2000-07-01 00:00:00"}, blocking=True)
    await set_helper(hass, dt_util.utcnow().timestamp() - 3600)   # the restored H is long past
    fake.raise_on("ttlock.configure_passage_mode", times=100)
    await clock(15 * MIN)                                 # the first settle tick tries the boot clear; later ticks too
    assert STUCK_CLEAR in [c.data["title"] for c in notifications["create"]]


async def test_t58_the_stuck_clear_push_happens_once_however_late_the_tick_runs(hass, fake: FakeTTLock, policy, clock, freezer, notifications, hooks) -> None:
    """The push is judged on the tick's minute, not on the run's clock: a late run neither skips nor repeats it (D49)."""
    freezer.move_to(at(14, 15))
    await policy()                                        # 14:18:30.123
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    await clock(6 * MIN + 39.877, step=60)                # 14:25:10.000
    fake.raise_on("ttlock.configure_passage_mode", times=100)
    fake.event("lock by lock key")                        # R2: H := 14:25:10, bolt; the clear raises, the window stays live
    await hass.async_block_till_done()
    await clock(305, step=305)                            # the 14:30 tick runs late, at 14:30:15: past H + 5 min by the run's clock, not by its minute
    assert hooks["notify"] == []
    await clock(300, step=300)                            # the 14:35 tick runs late, at 14:35:15: past H + 10 min by the run's clock
    assert len(hooks["notify"]) == 1
    await clock(30 * MIN)
    assert len(hooks["notify"]) == 1


# ---- D94: a raising passage write ends the run under HA >= 2026.10 too (spec D94, §11.1) ----

async def _occupied_at_1418(hass, fake: FakeTTLock, policy, freezer) -> None:
    """14:18:30.123: unlocked by Joachim; W = 23:59, the window live, H = 15:03:31; the calls cleared."""
    freezer.move_to(at(14, 15))
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    fake.reset_calls()


async def test_t119_a_home_assistant_error_at_the_arrival_write_ends_the_run(hass, fake: FakeTTLock, policy, clock, freezer, notifications, hooks) -> None:
    """A HomeAssistantError (an unavailable entity, a ServiceValidationError) at the arrival write ends the run like
    RequestFailed (T31): W recorded, no label yet; the next tick raises the arrival-window notice and repairs."""
    freezer.move_to(at(14, 15))
    await policy()                                        # 14:18:30.123
    fake.raise_on("ttlock.configure_passage_mode", times=1, error=HomeAssistantError)
    fake.event("unlock by fingerprint", operator="Joachim")
    await hass.async_block_till_done()                    # would hang in the 10 s wait if the run continued
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("14:18", "23:59", "wed")]
    assert w_ts(hass) == local_ts(2026, 9, 23, 23, 59)
    assert hass.states.get(PASSAGE).state == "off"
    assert notifications["create"] == []
    assert hass.states.get(STATE).state == "vacant" and hooks["on_occupied"] == []   # the label is after the write
    await clock(90, step=90)                              # the 14:20:00 tick, 90 s after W: notify, then repair
    assert [c.data["notification_id"] for c in notifications["create"]] == [WINDOW_NOTIFICATION]
    assert fake.calls_of("ttlock.configure_passage_mode")[-1] == open_data("14:20", "23:59", "wed")
    assert hass.states.get(PASSAGE).state == "on"
    assert hass.states.get(STATE).state == "occupied" and len(hooks["on_occupied"]) == 1   # the deferred label


async def test_t120_a_home_assistant_error_at_the_clear_keeps_w_and_is_retried(hass, fake: FakeTTLock, policy, clock, freezer, notifications, hooks) -> None:
    """A HomeAssistantError at the settle's clear ends the run with the bolt locked and W kept (T32): every tick
    retries, the 15:10 tick reports the stuck clear with one push, and the clear that succeeds forgets W."""
    await _occupied_at_1418(hass, fake, policy, freezer)
    fake.raise_on("ttlock.configure_passage_mode", times=3, error=HomeAssistantError)
    await clock(46 * MIN)                                 # the settle at 15:03:31: bolt, then the clear raises
    assert fake.calls == VACATE and hass.states.get(LOCK).state == "locked"
    assert w_ts(hass) == local_ts(2026, 9, 23, 23, 59)   # kept: the forget is after the clear (D29)
    await clock(10 * MIN)                                 # 15:05 retries (raises); 15:10 reports, retries (raises)
    assert [c.data["title"] for c in notifications["create"]] == [STUCK_CLEAR]
    assert "The door is also unlocked." not in notifications["create"][0].data["message"]   # the bolt is locked
    assert len(hooks["notify"]) == 1
    assert len(fake.calls_of("ttlock.configure_passage_mode")) == 3
    await clock(5 * MIN)                                  # the 15:15 tick: the clear succeeds
    assert w_is_none(hass) and hass.states.get(PASSAGE).state == "off"
    assert [c.data["notification_id"] for c in notifications["dismiss"]] == ["cabin_auto_lock_lock_hytta"]


async def test_t121_a_clear_that_raises_while_the_window_is_already_off(hass, fake: FakeTTLock, policy, clock, freezer, notifications) -> None:
    """clear_due rests on W, not on the sensor, so the settle clears even when the sensor already reads off (the
    lock dropped the window, or a clear took effect before the raise). A raise there ends the run with W kept; the
    next tick's clear forgets W, before the stuck-clear time gate opens, so no notice follows."""
    await _occupied_at_1418(hass, fake, policy, freezer)
    await clock(42 * MIN)                                 # 15:00:30.123: after the last tick before H
    fake.lose_window()                                    # the sensor reads off before the settle
    fake.raise_on("ttlock.configure_passage_mode", times=1)
    await clock(4 * MIN)                                  # the settle at 15:03:31: bolt, then the clear raises
    assert fake.calls == VACATE and hass.states.get(LOCK).state == "locked"
    assert w_ts(hass) == local_ts(2026, 9, 23, 23, 59)   # kept, although the sensor reads off
    assert hass.states.get(PASSAGE).state == "off"
    await clock(6 * MIN)                                  # 15:05 clears and forgets W; 15:10 is ≥ H + 5 min; 15:10:30
    assert fake.calls == VACATE + [CLEAR]
    assert w_is_none(hass)
    assert notifications["create"] == []                  # past the stuck-clear time gate (H + 5 min), W forgotten


async def test_t123_gateway_offline_the_bolt_and_the_clear_both_raise(hass, fake: FakeTTLock, policy, clock, freezer, notifications, hooks) -> None:
    """With the gateway offline the bolt raises too (continued past, retried in the run) and the clear ends the run:
    the door stays unlocked with W kept and no notice at H; the stuck-clear notice names the open bolt, with one
    push; once the gateway is back the next tick locks, clears, forgets W and dismisses (review I1)."""
    await _occupied_at_1418(hass, fake, policy, freezer)
    fake.raise_on("lock.lock", times=100)
    fake.raise_on("ttlock.configure_passage_mode", times=100)
    await clock(45 * MIN)                                 # 15:03:30.123
    await clock(60, step=5)                               # the settle at 15:03:31: bolt, wait, retry, wait, clear; 15:04:30
    assert fake.calls == [LOCK_CALL, LOCK_CALL, CLEAR]
    assert hass.states.get(LOCK).state == "unlocked"
    assert w_ts(hass) == local_ts(2026, 9, 23, 23, 59)
    assert notifications["create"] == []
    await clock(7 * MIN, step=5)                          # 15:05 settles again (raises); 15:10 is ≥ H + 5 min; 15:11:30
    assert [c.data["title"] for c in notifications["create"]] == [STUCK_CLEAR]
    assert notifications["create"][0].data["message"].endswith("The door is also unlocked.")
    assert len(hooks["notify"]) == 1
    fake.stop_raising()                                   # the gateway is back
    await clock(5 * MIN, step=5)                          # the 15:15 tick: lock, clear, forget W, dismiss
    assert hass.states.get(LOCK).state == "locked"
    assert w_is_none(hass) and hass.states.get(PASSAGE).state == "off"
    assert [c.data["notification_id"] for c in notifications["dismiss"]] == ["cabin_auto_lock_lock_hytta"]
    assert len(hooks["notify"]) == 1


# ---- D95 (branch review I1, Fix A review I1/I2): a settle that first applies more than 5 min after H sets H := now ----

def stepper(hass, freezer):
    """until() in 5 s steps (as T123's clock(step=5)): every tick and timer fires within 5 s of its time."""

    async def to(hour: int, minute: int, second: int = 0) -> None:
        target = hm(hour, minute, second)
        assert target > dt_util.utcnow().timestamp(), "to() needs a target in the future"
        while (now := dt_util.utcnow().timestamp()) < target:
            nxt = dt_util.utc_from_timestamp(min(now + 5, target))
            freezer.move_to(nxt)
            async_fire_time_changed(hass, nxt)
            for _ in range(20):
                await asyncio.sleep(0)

    return to


async def _t126_scene(hass, fake: FakeTTLock, policy, freezer, to, m: int = 60) -> None:
    """Probe b: M = 60; living on 09:10 (H 10:10) re-reporting to 10:40 (active to 11:40, then by V = 45 to 11:25);
    the gateway offline; Joachim not_home 10:45. With m = 120 (Hytta's own M) H is 11:10, active to 12:40."""
    freezer.move_to(at(9, 0)); await policy(present=(JOACHIM,), **{**HYTTA, "motion_delay": m})
    await to(9, 5); await arrive(hass, fake)
    await to(9, 10); await put(hass, LIVING, "on")                 # H 10:10, no idle ever
    for m in range(20, 101, 10):                                   # 09:20 … 10:40
        await to(9 + m // 60, m % 60); await report(hass, LIVING)
    fake.raise_on("lock.lock", times=100000); fake.raise_on("ttlock.configure_passage_mode", times=100000)
    await to(10, 45); assert fake.calls == []
    await put(hass, JOACHIM, "not_home")                           # R6 at 10:50: H is 40 min past


async def _t125_scene(hass, fake: FakeTTLock, policy, freezer, to) -> None:
    """Probe a: Joachim home; living on 09:10 (H 11:10) re-reporting to 10:30 (active until 12:30); the gateway
    offline from 12:00."""
    freezer.move_to(at(9, 0)); await policy(present=(JOACHIM,), **HYTTA)
    await to(9, 5); await arrive(hass, fake)
    await to(9, 10); await put(hass, LIVING, "on")                 # H 11:10, no idle ever
    for h, m in [(9, 15), (9, 25), (9, 35), (9, 45), (9, 55), (10, 5), (10, 15), (10, 25), (10, 30)]:
        await to(h, m); await report(hass, LIVING)                 # active until 12:30
    fake.raise_on("lock.lock", times=100000); fake.raise_on("ttlock.configure_passage_mode", times=100000)
    await to(12, 0); assert fake.calls == []


async def test_t125_a_late_settle_with_the_gateway_offline_pushes_once(hass, fake: FakeTTLock, policy, freezer, notifications, hooks) -> None:
    """Probe a: the lazy activity (D78) holds the settle 80 min past H; the settle at 12:30 sets H := 12:30 and fails,
    so the stuck-clear notice comes from 12:35 with exactly one push."""
    to = stepper(hass, freezer)
    await _t125_scene(hass, fake, policy, freezer, to)
    await to(13, 30)
    assert STUCK_CLEAR in [c.data["title"] for c in notifications["create"]]
    assert len(hooks["notify"]) == 1
    assert helper_ts(hass) == hm(12, 30)                           # the settle's H := now, not moved again


async def test_t125b_the_late_settle_push_comes_5_min_later_even_with_sub_second_time(hass, fake: FakeTTLock, policy, freezer, notifications, hooks) -> None:
    """Re-review n1: in live HA a tick runs a few ms after its minute and input_datetime keeps microseconds, so an
    H := now of T + 4 ms made the 12:35 tick miss start_ts >= H + 300 and pushed at 12:40. D95 writes a whole second
    (now_ts | int), so the push still comes at T + 5 min."""
    to = stepper(hass, freezer)
    await _t125_scene(hass, fake, policy, freezer, to)
    await to(12, 29, 55)
    assert helper_ts(hass) == hm(11, 10) and hooks["notify"] == []
    late = dt_util.utc_from_timestamp(hm(12, 30) + 0.004)          # the 12:30 tick runs 4 ms late, as in live HA
    freezer.move_to(late)
    async_fire_time_changed(hass, late)
    for _ in range(20):
        await asyncio.sleep(0)
    assert dt_util.utcnow().timestamp() - hm(12, 30) > 0.003       # the settle ran with a fractional now
    await to(12, 34, 55)
    assert hooks["notify"] == []
    await to(12, 35, 30)
    assert len(hooks["notify"]) == 1                               # T + 5, not T + 10
    await to(13, 30)
    assert len(hooks["notify"]) == 1
    assert helper_ts(hass) == hm(12, 30)                           # a whole second, not 12:30:00.004


async def test_t126_r6_with_h_long_past_and_the_gateway_offline_pushes_once(hass, fake: FakeTTLock, policy, freezer, notifications, hooks) -> None:
    """Probe b: R6 at 10:50 cannot lock and leaves H; the settle at 11:25 (the activity ends by V) sets H := 11:25,
    so with the door unlocked and nobody home the stuck-clear notice comes with exactly one push (11:30)."""
    to = stepper(hass, freezer)
    await _t126_scene(hass, fake, policy, freezer, to)
    await to(11, 24, 55)
    assert fake.calls_of("lock.lock") != [] and helper_ts(hass) == hm(10, 10)   # R6 and its retries tried, H kept
    await to(11, 25, 30)
    assert helper_ts(hass) == hm(11, 25)                           # the settle's first late application
    await to(12, 30)
    assert STUCK_CLEAR in [c.data["title"] for c in notifications["create"]]
    assert len(hooks["notify"]) == 1
    assert hass.states.get(LOCK).state == "unlocked"


async def test_t130_a_reload_while_away_does_not_re_arm_the_push(hass, fake: FakeTTLock, policy, freezer, notifications, hooks) -> None:
    """After a reload t_d is clamped to load + 120 s, so R6 re-confirms at 12:38; that is no settle onset, H stays."""
    to = stepper(hass, freezer)
    await _t126_scene(hass, fake, policy, freezer, to)
    await to(12, 30)
    assert len(hooks["notify"]) == 1
    await to(12, 31); await reload_automation(hass)
    await to(13, 0)
    assert len(hooks["notify"]) == 1
    assert helper_ts(hass) == hm(11, 25)


async def test_t130b_a_reload_while_away_with_hytta_values_re_arms_once(hass, fake: FakeTTLock, policy, freezer, notifications, hooks) -> None:
    """Probe g (fix-wave re-review N1), the documented residue: T130 with Hytta's M = 120. The last living report is
    10:40; the settle first applies at 11:25 (V = 45 after the 10:45 departure) and pushes at 11:30. After a reload
    at 12:31 t_d is clamped to 12:33, so A = M until 12:38 and the 10:40 report (111 min old) blocks again; the
    12:40 settle finds the 12:35 block, sets H := 12:40 and pushes a second time. No door change: one extra push."""
    to = stepper(hass, freezer)
    lock_states: list[str] = []

    @callback
    def _lock_changed(event) -> None:
        if event.data["entity_id"] == LOCK and event.data["new_state"] is not None:
            lock_states.append(event.data["new_state"].state)

    hass.bus.async_listen("state_changed", _lock_changed)
    await _t126_scene(hass, fake, policy, freezer, to, m=120)
    await to(12, 30)
    assert len(hooks["notify"]) == 1
    assert helper_ts(hass) == hm(11, 25)
    await to(12, 31); await reload_automation(hass)
    await to(13, 30)
    assert len(hooks["notify"]) == 2                               # the residue: re-armed once
    assert helper_ts(hass) == hm(12, 40)
    assert hass.states.get(LOCK).state == "unlocked"
    assert "locked" not in lock_states                             # the door never changed
    assert 0 < len(fake.calls_of("lock.lock")) < 100000            # every bolt attempt raised


async def test_t131_a_departure_after_a_late_settle_does_not_push_again(hass, fake: FakeTTLock, policy, freezer, notifications, hooks) -> None:
    """Probe e: the settle at H 11:11 fails with the gateway offline and pushes at 11:20; Joachim leaves at 11:33 and
    R6 at 11:38 applies with H long past, which moves no H and pushes nothing more."""
    to = stepper(hass, freezer)
    freezer.move_to(at(9, 0)); await policy(present=(JOACHIM,), **HYTTA)
    await to(9, 5); await arrive(hass, fake)
    await to(9, 10); await put(hass, LIVING, "on")
    await to(9, 11); await put(hass, LIVING, "off")                # H 11:11
    fake.raise_on("lock.lock", times=100000); fake.raise_on("ttlock.configure_passage_mode", times=100000)
    await to(11, 33)
    assert STUCK_CLEAR in [c.data["title"] for c in notifications["create"]]
    assert len(hooks["notify"]) == 1                               # the 11:20 tick
    await put(hass, JOACHIM, "not_home")                           # R6 at 11:38
    await to(12, 0)
    assert len(hooks["notify"]) == 1
    assert helper_ts(hass) == hm(11, 11)


async def test_t129_an_on_time_settle_leaves_h_unchanged(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """D95 moves H only for a late first application: a settle at the first tick after H (the lazy activity ended
    between H and that tick), and a settle at H itself, keep H, and so do the ticks that follow them."""
    freezer.move_to(at(9, 0)); await policy(present=(JOACHIM,), **HYTTA)
    await until(9, 5); await arrive(hass, fake)
    await until(9, 10); await put(hass, LIVING, "on")              # H 11:10
    await until(9, 12); await report(hass, LIVING)                 # active until 11:12, past H
    await until(11, 14, 59)
    assert fake.calls == [] and helper_ts(hass) == hm(11, 10)
    await until(11, 15, 1)                                         # the first tick after H settles, its run 1 s late
    assert fake.calls == VACATE
    await until(11, 45)                                            # six more ticks, each one more than 5 min past H
    assert helper_ts(hass) == hm(11, 10)
    await put(hass, LIVING, "off")                                 # H 13:45; the cabin settles at H
    await until(13, 44, 59)
    assert helper_ts(hass) == hm(13, 45)
    await until(14, 30)                                            # the settle at 13:45 and nine ticks after it
    assert helper_ts(hass) == hm(13, 45)


async def test_t132_a_bedtime_onset_ends_the_lazy_activity_without_a_push(hass, fake: FakeTTLock, policy, freezer, until, notifications, hooks) -> None:
    """Probe h (fix-wave re-review N2), D95's known gap (a): Joachim home, the living sensor stuck on since 19:00
    (H 21:00) and re-reporting to 22:00, the gateway offline; the bedroom onset at 22:00:30 ends the lazy activity
    (D78: reports before t_B + 45 s no longer count). D95's look-back keeps that bedroom gate, so the pre-bedtime
    reports are no activity 5 min earlier either: H stays 21:00 and the stuck-clear notice repeats with no push.
    Without the gate (mutant OWN-g) every look-back sees activity and H steps forward with a push every 10 min."""
    freezer.move_to(at(18, 50)); await policy(present=(JOACHIM,), **HYTTA)
    await until(18, 55); await arrive(hass, fake)
    await until(19, 0); await put(hass, LIVING, "on")              # H 21:00, no idle ever
    for m in range(10, 181, 10):                                   # 19:10 … 22:00
        await until(19 + m // 60, m % 60); await report(hass, LIVING)
    fake.raise_on("lock.lock", times=100000); fake.raise_on("ttlock.configure_passage_mode", times=100000)
    await until(22, 0, 30); await put(hass, BEDROOM, "on")
    await until(22, 1, 40); await put(hass, BEDROOM, "off")
    await until(23, 59)
    assert STUCK_CLEAR in [c.data["title"] for c in notifications["create"]]
    assert hooks["notify"] == []
    assert helper_ts(hass) == hm(21, 0)
