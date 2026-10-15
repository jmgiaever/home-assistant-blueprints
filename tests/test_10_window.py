"""Task 2: the window is the occupancy (D28–D30, D32, D34, D35): geometry, clamps, W recorded before/after."""

from .conftest import CLEAR, KITCHEN, LOCK_CALL, VACATE, arm, at, local_ts, open_data, w_is_none, w_ts
from .fakes import LOCK, PASSAGE, SWITCH, FakeTTLock

MIN = 60


async def test_t28_arrival_writes_one_window_with_w_recorded_before_the_call(hass, fake: FakeTTLock, policy, freezer) -> None:
    freezer.move_to(at(14, 15))
    await policy()                                        # 14:18:30.123456 after the grace
    fake.unlocked_by("unlock by passcode", "Lukas")       # two runs: lock entity, then the string
    await hass.async_block_till_done()
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("14:18", "23:59", "wed")]
    assert fake.calls_of("ttlock.configure_autolock") == []        # never disarmed (D32)
    assert hass.states.get(SWITCH).state == "on"
    assert hass.states.get(PASSAGE).state == "on"
    assert w_ts(hass) == local_ts(2026, 9, 23, 23, 59)             # E: the end of the day, independent of H (D41)
    assert fake.helper_at_call == [local_ts(2026, 9, 23, 23, 59)]  # W was written BEFORE the call (D29)


async def test_t28_settle_locks_then_clears_the_window_then_forgets_w(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(14, 15))
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    fake.reset_calls()
    fake.helper_at_call.clear()
    await clock(46 * MIN)                                 # H = 15:03:31: settle (nobody home, bedroom quiet)
    assert fake.calls == VACATE
    assert fake.helper_at_call == [local_ts(2026, 9, 23, 23, 59)]  # W still held when the clear was sent (D29)
    assert w_is_none(hass) and hass.states.get(PASSAGE).state == "off"
    assert hass.states.get(LOCK).state == "locked"


async def test_t30_window_end_is_clamped_to_2359(hass, fake: FakeTTLock, policy, freezer) -> None:
    freezer.move_to(at(23, 40))
    await policy()                                        # 23:43:30
    fake.event("unlock by passcode", operator="Lukas")
    await hass.async_block_till_done()
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("23:43", "23:59", "wed")]
    assert w_ts(hass) == local_ts(2026, 9, 23, 23, 59)


async def test_t30_no_window_when_the_end_would_not_be_after_the_start(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(23, 55))
    await policy()                                        # 23:58:30
    await clock(60)                                       # 23:59:30: start = 23:59, end clamps to 23:59
    fake.event("unlock by passcode", operator="Lukas")
    await hass.async_block_till_done()
    assert fake.calls_of("ttlock.configure_passage_mode") == []
    assert w_is_none(hass)
    assert hass.states.get(PASSAGE).state == "off"
    fake.auto_locked()                                    # the countdown relocks; R5 stays silent (sensor off)
    await hass.async_block_till_done()
    assert fake.calls_of("lock.unlock") == []


async def test_t30_night_time_ahead_clamps_the_window_and_night_clears_it(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(22, 20))
    await policy(night_enabled=True, night_time="23:00:00")   # 22:23:30
    fake.unlocked_by("unlock by passcode", "Lukas")       # the door is open during the stay
    await hass.async_block_till_done()
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("22:23", "23:00", "wed")]
    assert w_ts(hass) == local_ts(2026, 9, 23, 23, 0)
    fake.reset_calls()
    await clock(37 * MIN)                                 # crosses 23:00: R4 vacates
    assert fake.calls == VACATE
    assert w_is_none(hass)


async def test_t30_night_time_already_passed_does_not_clamp(hass, fake: FakeTTLock, policy, freezer) -> None:
    freezer.move_to(at(23, 10))
    await policy(night_enabled=True, night_time="23:00:00")   # 23:13:30
    fake.event("unlock by passcode", operator="Lukas")
    await hass.async_block_till_done()
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("23:13", "23:59", "wed")]


async def test_t35_settle_rearms_auto_lock_only_when_it_finds_it_off(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    fake.set_switch(on=False)                             # someone disabled auto-lock in the TTLock app
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(46 * MIN)
    assert fake.calls == [LOCK_CALL, arm(30), CLEAR]
    assert hass.states.get(SWITCH).state == "on" and hass.states.get(SWITCH).attributes["seconds"] == 30
    assert fake.disarms == 0


async def test_t37_a_second_unlock_during_a_live_window_writes_nothing(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    await clock(5 * MIN)
    fake.reset_calls()
    fake.unlocked_by("unlock by passcode", "Lukas")       # H moves 5 min, still inside the written window
    await hass.async_block_till_done()
    assert fake.calls == []


async def test_t38_motion_after_an_explicit_lock_opens_no_window(hass, fake: FakeTTLock, policy) -> None:
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    fake.event("lock by lock key")
    await hass.async_block_till_done()
    assert fake.calls_of("lock.lock") == [{"entity_id": [LOCK]}]
    assert w_is_none(hass) and hass.states.get(PASSAGE).state == "off"
    fake.reset_calls()
    hass.states.async_set(KITCHEN, "on")
    await hass.async_block_till_done()
    hass.states.async_set(KITCHEN, "off")
    await hass.async_block_till_done()
    assert fake.calls == []
    assert w_is_none(hass)


async def test_t40_unavailable_passage_sensor_counts_as_unreachable_at_a_settle(hass, fake: FakeTTLock, policy, notifications) -> None:
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    hass.states.async_set(PASSAGE, "unavailable")
    await hass.async_block_till_done()
    fake.reset_calls()
    fake.event("lock by lock key")
    await hass.async_block_till_done()
    assert fake.calls == []
    assert notifications["create"][0].data["title"] == "Cabin auto-lock: settle pending"


async def test_t35_a_raising_clear_does_not_skip_the_rearm(hass, fake: FakeTTLock, policy, clock) -> None:
    """Bolt, then re-arm, then end the window: a clear that raises must not leave auto-lock off (final review I1)."""
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    fake.set_switch(on=False)                             # disabled in the app during the stay
    await hass.async_block_till_done()
    fake.reset_calls()
    fake.raise_on("ttlock.configure_passage_mode", times=1)
    await clock(46 * MIN)                                 # the settle: bolt, re-arm, then the clear raises
    assert fake.calls == [LOCK_CALL, arm(30), CLEAR]
    assert hass.states.get(SWITCH).state == "on"
    assert not w_is_none(hass) and hass.states.get(PASSAGE).state == "on"
    await clock(5 * MIN)                                  # the next tick retries the clear
    assert fake.calls == [LOCK_CALL, arm(30), CLEAR, CLEAR]
    assert w_is_none(hass) and hass.states.get(PASSAGE).state == "off"
