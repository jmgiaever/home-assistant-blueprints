"""T2 an unlock that repeats the previous string is still seen through the lock entity (D11); one physical unlock = one window."""

from homeassistant.core import HomeAssistant

from .conftest import set_w_none
from .fakes import PASSAGE, FakeTTLock


async def test_t2_repeated_string_occupies_via_lock_entity(hass: HomeAssistant, fake: FakeTTLock, policy) -> None:
    await policy()
    # Yesterday's last event was a fingerprint unlock; HA settled the door itself later (no echo, window cleared).
    fake.event("unlock by fingerprint", operator="Joachim")
    await hass.async_block_till_done()
    fake.window = None
    fake.refresh_passage()                                 # the settle cleared the lock's window ...
    await set_w_none(hass)                                 # ... and forgot W; the string is unchanged
    fake.set_lock_state("locked")
    await hass.async_block_till_done()
    fake.reset_calls()
    fake.unlocked_by("unlock by fingerprint", "Joachim")   # same string: no sensor event, lock entity changes
    await hass.async_block_till_done()
    assert [c["enabled"] for c in fake.calls_of("ttlock.configure_passage_mode")] == [True]
    assert hass.states.get(PASSAGE).state == "on"


async def test_t2_one_physical_unlock_makes_one_call(hass: HomeAssistant, fake: FakeTTLock, policy) -> None:
    await policy()
    fake.unlocked_by("unlock by passcode", "Lukas")     # lock entity AND string change: two runs, one window
    await hass.async_block_till_done()
    assert len(fake.calls_of("ttlock.configure_passage_mode")) == 1


async def test_t2_lock_entity_unlock_respects_trusted_list(hass: HomeAssistant, fake: FakeTTLock, policy) -> None:
    await policy(trusted_operators=["Joachim"])
    fake.unlocked_by("unlock by passcode", "Magnus")
    await hass.async_block_till_done()
    assert fake.calls == []
