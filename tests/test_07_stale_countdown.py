"""T11 an Auto Lock right after occupying is undone once; not outside the window, not when the window failed, not when disabled."""

from homeassistant.core import HomeAssistant

from .fakes import LOCK, PASSAGE, FakeTTLock


async def arrive(hass: HomeAssistant, fake: FakeTTLock) -> None:
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    assert hass.states.get(PASSAGE).state == "on"
    fake.reset_calls()


async def test_t11_auto_lock_inside_window_is_undone(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    await arrive(hass, fake)
    await clock(30, step=30)
    fake.auto_locked()
    await hass.async_block_till_done()
    assert fake.calls_of("lock.unlock") == [{"entity_id": [LOCK]}]
    assert hass.states.get(LOCK).state == "unlocked"


async def test_t11_auto_lock_outside_window_is_left_alone(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    await arrive(hass, fake)
    await clock(120, step=30)
    fake.auto_locked()
    await hass.async_block_till_done()
    assert fake.calls_of("lock.unlock") == []


async def test_t34_no_unlock_when_the_arrival_window_failed(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    fake.raise_on("ttlock.configure_passage_mode", times=2)   # both runs of the physical unlock die at the write
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    assert hass.states.get(PASSAGE).state == "off"
    fake.reset_calls()
    await clock(30, step=30)
    fake.auto_locked()                                    # the countdown relocks; the door must stay locked (D35)
    await hass.async_block_till_done()
    assert fake.calls_of("lock.unlock") == []


async def test_t11_feature_can_be_disabled(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy(stale_countdown_unlock=False)
    await arrive(hass, fake)
    await clock(30, step=30)
    fake.auto_locked()
    await hass.async_block_till_done()
    assert fake.calls_of("lock.unlock") == []


async def test_t11_undo_does_not_ping_pong(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy()
    await arrive(hass, fake)
    await clock(30, step=30)
    fake.auto_locked()
    await hass.async_block_till_done()
    fake.event("unlock by gateway")                       # the cloud echoing HA's own unlock
    await hass.async_block_till_done()
    assert len(fake.calls_of("lock.unlock")) == 1
    assert fake.calls_of("ttlock.configure_passage_mode") == []   # the window is live: nothing to write


async def test_t11_repeated_auto_locks_are_undone_only_within_the_window_of_the_arrival(hass, fake: FakeTTLock, policy, clock) -> None:
    """R5 is for the countdown of the arrival unlock; it must not loop for as long as echoes keep coming (final review I2)."""
    await policy()
    await arrive(hass, fake)                              # the passage sensor turned on now
    await clock(30, step=30)
    fake.auto_locked()
    await hass.async_block_till_done()
    fake.event("unlock by gateway")                       # the cloud echoing R5's unlock
    await hass.async_block_till_done()
    await clock(30, step=30)                              # +60 s
    fake.auto_locked()
    await hass.async_block_till_done()
    fake.event("unlock by gateway")
    await hass.async_block_till_done()
    assert len(fake.calls_of("lock.unlock")) == 2
    await clock(60, step=30)                              # +120 s: the arrival is older than the stale window
    fake.auto_locked()
    await hass.async_block_till_done()
    assert len(fake.calls_of("lock.unlock")) == 2         # the previous unlock string is fresh, the arrival is not


async def test_t11_no_undo_when_the_window_vanished_during_the_countdown(hass, fake: FakeTTLock, policy, clock) -> None:
    """The window is gone (sensor off) although it only just turned off: R5 stays silent, the door stays locked (D35)."""
    await policy()
    fake.unlocked_by("unlock by fingerprint", "Joachim")
    await hass.async_block_till_done()
    assert hass.states.get(PASSAGE).state == "on"
    fake.reset_calls()
    await clock(10, step=10)
    fake.set_passage(on=False)                            # the lock reports the window gone, 10 s into the countdown
    await hass.async_block_till_done()
    await clock(20, step=20)
    fake.auto_locked()                                    # the countdown relocks
    await hass.async_block_till_done()
    assert fake.calls_of("lock.unlock") == []             # fail towards locked
