"""Task 4: after an HA start the first settle ends the window unconditionally, once; deferred while unreachable (D36)."""

from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.util import dt as dt_util

from .conftest import CLEAR, PASSAGE_HELPER, set_helper, w_is_none, w_ts
from .fakes import FakeTTLock

MIN = 60
BOOT_MARK = "2000-07-01 00:00:00"      # what the ha_start run records; "none" for every other rule (< 2001)


async def set_boot_mark(hass) -> None:
    await hass.services.async_call("input_datetime", "set_datetime", {"entity_id": PASSAGE_HELPER, "datetime": BOOT_MARK}, blocking=True)


def has_boot_mark(hass) -> bool:
    return 950000000 < w_ts(hass) < 978307200


async def test_t33_the_first_settle_after_an_ha_start_clears_a_window_ha_had_forgotten(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy(grace=False)
    await set_boot_mark(hass)
    fake.set_passage(True)                                # HA died with a window live and lost its last helper write
    await hass.async_block_till_done()
    await set_helper(hass, dt_util.utcnow().timestamp() - 3600)
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(110)
    assert fake.calls == []                               # inside the 2-minute grace
    await clock(7 * MIN)                                  # the first settle tick after the load
    assert fake.calls == [CLEAR]
    assert w_is_none(hass)
    await clock(10 * MIN)                                 # later ticks: nothing to do
    assert fake.calls == [CLEAR]


async def test_t33_the_boot_clear_is_unconditional(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy(grace=False)
    await set_boot_mark(hass)                             # sensor off: HA cannot know what the lock holds
    await set_helper(hass, dt_util.utcnow().timestamp() - 3600)
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(9 * MIN)
    assert fake.calls == [CLEAR]                          # one cloud write per start
    assert w_is_none(hass)
    await clock(10 * MIN)
    assert fake.calls == [CLEAR]


async def test_t33_the_boot_clear_is_deferred_while_the_lock_is_unreachable(hass, fake: FakeTTLock, policy, clock, notifications) -> None:
    await policy(grace=False)
    await set_boot_mark(hass)
    fake.set_lock_state("unavailable")
    await hass.async_block_till_done()
    await set_helper(hass, dt_util.utcnow().timestamp() - 3600)
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(9 * MIN)
    assert fake.calls == []
    assert has_boot_mark(hass)                            # the mark survives: deferred, not dropped
    assert notifications["create"][0].data["title"] == "Cabin auto-lock: settle pending"
    fake.set_lock_state("locked")                         # back: the lock_available settle performs the boot clear
    await hass.async_block_till_done()
    assert fake.calls == [CLEAR]
    assert w_is_none(hass)
    assert [c.data["notification_id"] for c in notifications["dismiss"]] == ["cabin_auto_lock_lock_hytta"]


async def test_t33_an_ha_start_marks_the_helper_and_the_first_settle_clears(hass, fake: FakeTTLock, policy, clock) -> None:
    """The homeassistant start trigger fires on the started event (a boot fires it once, a reload never)."""
    await policy(grace=False)
    assert not has_boot_mark(hass)
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STARTED)      # what a booting HA fires once every component is up
    await hass.async_block_till_done()
    assert has_boot_mark(hass)                            # the ha_start run recorded the mark
    await set_helper(hass, dt_util.utcnow().timestamp() - 3600)
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(9 * MIN)
    assert fake.calls == [CLEAR]
    assert w_is_none(hass)


async def test_t33_a_plain_load_leaves_no_mark_and_clears_nothing(hass, fake: FakeTTLock, policy, clock) -> None:
    await policy(grace=False)                             # the harness default: HA is running, as after a reload
    assert w_is_none(hass) and not has_boot_mark(hass)
    await set_helper(hass, dt_util.utcnow().timestamp() - 3600)
    await hass.async_block_till_done()
    fake.reset_calls()
    await clock(9 * MIN)
    assert fake.calls == []                               # nothing pending after a plain load
