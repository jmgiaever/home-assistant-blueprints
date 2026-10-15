"""Task 4: a raising passage write leaves W recorded and the sensor off; the tick repairs and notifies (D29, D37)."""

from homeassistant.util import dt as dt_util

from .conftest import CLEAR, KITCHEN, STATE, VACATE, at, local_ts, open_data, set_helper, w_is_none, w_ts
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
    await clock(55 * MIN)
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
