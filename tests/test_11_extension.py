"""Task 3: R0 extends once per slack, never opens; the tick extends/repairs; midnight reopens the clamped window (D31, D38)."""

from .conftest import KITCHEN, LIVING, LOCK_CALL, at, local_ts, open_data, w_ts
from .fakes import PASSAGE, FakeTTLock


async def test_t39b_no_repair_while_the_passage_sensor_is_unavailable(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    fake.reset_calls()
    hass.states.async_set(PASSAGE, "unavailable")         # the lock dropped off the gateway mid-stay
    await hass.async_block_till_done()
    await clock(11 * MIN)                                 # two safety-net ticks: no cloud writes into the void
    assert fake.calls == []
    fake.set_passage(False)                               # back, and the lock lost its window
    await hass.async_block_till_done()
    await clock(5 * MIN)                                  # the next tick repairs it once
    assert [c["enabled"] for c in fake.calls_of("ttlock.configure_passage_mode")] == [True]
    assert hass.states.get(PASSAGE).state == "on"

MIN = 60


async def test_t29_pushes_inside_the_slack_do_not_write_and_the_first_push_past_w_does(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(14, 15))
    await policy()                                        # 14:18:30
    fake.unlocked_by("unlock by passcode", "Lukas")       # W = 15:19
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(10 * MIN)                                 # 14:28:30
    hass.states.async_set(KITCHEN, "on")                  # H = 15:13:31 < W: no write
    await hass.async_block_till_done()
    assert fake.calls == []
    await clock(6 * MIN)                                  # 14:34:30
    hass.states.async_set(KITCHEN, "off")                 # H = 15:19:31 > W: extend to ceil(15:34:31) = 15:35
    await hass.async_block_till_done()
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("14:34", "15:35", "wed")]
    assert w_ts(hass) == local_ts(2026, 9, 23, 15, 35)
    assert fake.window["start_time"] == "14:34"           # T36: start is recomputed at every write


async def test_t29_presence_pushes_extend_too(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    from .conftest import JOACHIM
    freezer.move_to(at(14, 15))
    await policy()
    fake.unlocked_by("unlock by passcode", "Lukas")       # W = 15:19
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(41 * MIN)                                 # 14:59:30; H = 15:03:31 still ahead
    hass.states.async_set(JOACHIM, "home", {"in_zones": ["zone.home"]})   # arrival: H = 15:19:31 > W
    await hass.async_block_till_done()
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("14:59", "15:35", "wed")]


async def test_t38_r0_never_opens_a_window_after_a_settle(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    await clock(46 * MIN)                                 # settled: locked, window cleared, W none
    fake.reset_calls()
    hass.states.async_set(LIVING, "on")                   # a guest without a code moves inside, or a false trigger
    await hass.async_block_till_done()
    hass.states.async_set(LIVING, "off")
    await hass.async_block_till_done()
    assert fake.calls == []
    assert hass.states.get(PASSAGE).state == "off"


async def test_t30b_after_the_2359_clamp_the_next_day_reopens_the_window(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(23, 40))
    await policy()                                        # 23:43:30
    fake.unlocked_by("unlock by passcode", "Lukas")       # W clamped to 23:59; the firmware locks at 23:59
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(17 * MIN)                                 # 00:00:30 Thursday; the 00:00 tick sees H = 00:28:31 > W
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("00:00", "00:44", "thu")]
    await clock(5 * MIN)                                  # 00:05:30
    hass.states.async_set(KITCHEN, "on")                  # H = 00:50:31 > W = 00:44: extend
    await hass.async_block_till_done()
    assert fake.calls_of("ttlock.configure_passage_mode") == [open_data("00:00", "00:44", "thu"),
                                                             open_data("00:05", "01:06", "thu")]


async def test_t30c_r0_and_the_tick_never_extend_a_window_the_night_rule_ended(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(22, 20))
    await policy(night_enabled=True, night_time="23:00:00")   # 22:23:30
    fake.unlocked_by("unlock by passcode", "Lukas")       # W clamped to 23:00
    await hass.async_block_till_done()
    fake.reset_calls()
    fake.raise_on("lock.lock", times=1)                   # the night vacate dies at the bolt: W is kept
    await clock(37 * MIN)                                 # 23:00:30: R4 ran and died; the coincident tick wrote nothing
    assert fake.calls == [LOCK_CALL]
    assert w_ts(hass) == local_ts(2026, 9, 23, 23, 0)
    hass.states.async_set(KITCHEN, "on")                  # H = 23:45:31 > W and the 23:59 clamp > W: extend would be true
    await hass.async_block_till_done()
    await clock(5 * MIN)                                  # the 23:05 tick
    assert fake.calls == [LOCK_CALL]                      # neither R0 nor the tick reopened a window the night rule ended


async def test_t39_a_failed_extension_is_repaired_by_the_tick_once_the_lock_window_ended(hass, fake: FakeTTLock, policy, clock, freezer) -> None:
    freezer.move_to(at(14, 15))
    await policy(passage_slack=60)                        # 14:18:30; W = ceil(15:03:31 + 60 min) = 16:04
    fake.unlocked_by("unlock by passcode", "Lukas")
    await hass.async_block_till_done()
    assert w_ts(hass) == local_ts(2026, 9, 23, 16, 4)
    fake.reset_calls()
    for _ in range(4):                                    # motion at 14:33, 14:48, 15:03, 15:18: H ≤ 16:03:31 < W
        await clock(15 * MIN)
        hass.states.async_set(KITCHEN, "on")
        await hass.async_block_till_done()
        hass.states.async_set(KITCHEN, "off")
        await hass.async_block_till_done()
    assert fake.calls == []
    fake.raise_on("ttlock.configure_passage_mode", times=1)
    await clock(2 * MIN + 30)                             # 15:21:00
    hass.states.async_set(KITCHEN, "on")                  # H = 16:06:00 > W: extension → the run dies at the call
    await hass.async_block_till_done()
    assert len(fake.calls_of("ttlock.configure_passage_mode")) == 1
    assert w_ts(hass) == local_ts(2026, 9, 23, 17, 7)    # H = 16:06:01, end = ceil(17:06:01); W recorded before the call (D29)
    assert hass.states.get(PASSAGE).state == "on"         # the lock still holds the old window (14:18–16:04)
    await clock(9 * MIN)                                  # 15:30:00: motion keeps H ≤ W, so no extension …
    hass.states.async_set(KITCHEN, "off")
    await hass.async_block_till_done()
    for _ in range(3):                                    # … through 15:45, 16:00, 16:15
        await clock(15 * MIN)
        hass.states.async_set(KITCHEN, "on")
        await hass.async_block_till_done()
        hass.states.async_set(KITCHEN, "off")
        await hass.async_block_till_done()
    assert len(fake.calls_of("ttlock.configure_passage_mode")) == 1
    fake.refresh_passage()                                # 16:15: the lock's window ended at 16:04 (a poll notices)
    assert hass.states.get(PASSAGE).state == "off"
    hass.states.async_set(KITCHEN, "on")                  # R0 has no repair path
    await hass.async_block_till_done()
    assert len(fake.calls_of("ttlock.configure_passage_mode")) == 1
    await clock(5 * MIN)                                  # 16:20:00 tick: not live and now < W → repair
    assert fake.calls_of("ttlock.configure_passage_mode")[-1] == open_data("16:20", "18:01", "wed")   # H = 17:00:31 from the 16:15:30 motion
    assert hass.states.get(PASSAGE).state == "on"
