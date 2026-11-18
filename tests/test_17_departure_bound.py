"""W-5 D91: once a departure is confirmed nothing keeps the door free longer than V; D87: the label reads vacant while
the departure is confirmed and clear. Values: HYTTA, Joachim home and Lukas (untracked) moving, unless stated."""

from .conftest import (BEDROOM, HYTTA, JOACHIM, KITCHEN, LIVING, STATE, VACATE, arrive, at, helper_ts, hm, put,
                       reload_automation, report, ticks)
from .fakes import FakeTTLock
from .test_16_departure import scene, the_11_16_departure


async def test_t93_motion_since_the_departure_cancels_and_caps_h_at_now_plus_v(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until)
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 3, 0); await put(hass, KITCHEN, "on")
    await until(14, 3, 40); await put(hass, KITCHEN, "off")      # pushed by M (not yet confirmed)
    assert helper_ts(hass) == hm(16, 3, 40)
    await until(14, 6, 0)
    assert fake.calls_of("lock.lock") == []
    assert helper_ts(hass) == hm(14, 51, 0)                       # the cap
    await until(14, 50, 59)
    assert fake.calls_of("lock.lock") == []
    await until(14, 51, 0)
    assert fake.calls == VACATE


async def test_t95_label_vacant_after_the_departure_lock(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """Review N2: not occupied from the 10:40 reports, not resting from the 09:00 bedroom change."""
    await the_11_16_departure(hass, fake, freezer, policy, until)
    await until(10, 53, 54)
    assert hass.states.get(STATE).state == "vacant"
    for h, m in ticks(10, 55, 12, 0):
        await until(h, m)
        assert hass.states.get(STATE).state == "vacant", f"{h}:{m:02d}"


async def test_t102_departure_lock_off_still_caps(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await scene(hass, fake, freezer, policy, until, departure_lock=False)
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 6, 0)
    assert fake.calls_of("lock.lock") == []
    assert helper_ts(hass) == hm(14, 51, 0)
    assert hass.states.get(STATE).state == "vacant"               # D87: the label clause ignores departure_lock
    await until(14, 50, 59)
    assert fake.calls_of("lock.lock") == []
    await until(14, 51, 0)
    assert fake.calls == VACATE


async def test_t107_the_label_keeps_the_bedroom_window_m(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """D86: an untracked sleeper keeps the label resting for M after the last bedroom change, not R."""
    freezer.move_to(at(9, 0))
    await policy(**{**HYTTA, "departure_lock": False})            # nobody tracked present
    await until(9, 20, 0); await put(hass, BEDROOM, "on")
    await until(9, 21, 6); await put(hass, BEDROOM, "off")
    await until(9, 40, 0)                                         # 18:54 after the change
    assert hass.states.get(STATE).state == "resting"


async def test_t111_an_untracked_occupant_after_the_departure(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """P1: the 14:03:32 push uses M (not yet confirmed), so H = 16:03:32; the cap at 14:06 sets 14:51:00."""
    await scene(hass, fake, freezer, policy, until)
    await until(14, 0, 30); await put(hass, KITCHEN, "on")       # Joachim
    await until(14, 0, 40); await put(hass, KITCHEN, "off")      # H 16:00:40
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 3, 0); await put(hass, KITCHEN, "on")        # Lukas, untracked
    await until(14, 3, 32); await put(hass, KITCHEN, "off")
    assert helper_ts(hass) == hm(16, 3, 32)
    await until(14, 6, 0)
    assert fake.calls_of("lock.lock") == []
    assert helper_ts(hass) == hm(14, 51, 0)
    await until(14, 20, 0); await put(hass, KITCHEN, "on")
    await until(14, 20, 32); await put(hass, KITCHEN, "off")    # pushed by V now
    assert helper_ts(hass) == hm(15, 5, 32)
    await until(15, 5, 31)
    assert fake.calls_of("lock.lock") == []
    await until(15, 5, 32)
    assert fake.calls == VACATE


async def test_t112_after_a_confirmed_departure_activity_lasts_v(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    freezer.move_to(at(12, 50))
    await policy(present=(JOACHIM,), **HYTTA)
    await until(12, 55); await arrive(hass, fake)                 # H 13:40
    await until(13, 0, 0); await put(hass, JOACHIM, "not_home")
    await until(13, 2, 0); await put(hass, KITCHEN, "on")        # Lukas: R6 is cancelled at 13:05
    await until(13, 2, 32); await put(hass, KITCHEN, "off")
    await until(13, 5, 0)
    assert helper_ts(hass) == hm(13, 50, 0)
    await until(13, 50, 0)
    assert fake.calls == VACATE                                   # the bounded settle
    await until(13, 59, 0)
    fake.unlocked_by("unlock by passcode", "Lukas")               # H 14:44 (U)
    await hass.async_block_till_done()
    fake.reset_calls()
    await until(14, 0, 0); await put(hass, LIVING, "on")         # A = V: H 14:45; the idle is lost
    await until(14, 10, 0); await report(hass, LIVING)           # active until 14:55, not 16:10
    await until(14, 54, 59)
    assert fake.calls_of("lock.lock") == []
    await until(14, 55, 0)
    assert fake.calls == VACATE


async def test_t114_a_flip_with_motion_inside_keeps_m(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """Review N3: A = V only once the departure is confirmed."""
    await scene(hass, fake, freezer, policy, until)
    await until(14, 4, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 4, 30); await put(hass, KITCHEN, "on")
    await until(14, 5, 2); await put(hass, KITCHEN, "off")
    await until(14, 6, 0); await put(hass, JOACHIM, "home")
    assert helper_ts(hass) == hm(16, 5, 2)


async def test_t116_a_reload_judges_a_cancelled_departure_afresh(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """P3: t_d moves to reload + 120 s = 14:22; nothing has moved since, so R6 locks at the 14:30 tick, not at 14:51."""
    await scene(hass, fake, freezer, policy, until)
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 3, 0); await put(hass, KITCHEN, "on")
    await until(14, 3, 40); await put(hass, KITCHEN, "off")
    await until(14, 6, 0)
    assert helper_ts(hass) == hm(14, 51, 0)
    await until(14, 20, 0); await reload_automation(hass)
    await until(14, 29, 59)
    assert fake.calls_of("lock.lock") == []
    await until(14, 30, 0)
    assert fake.calls == VACATE


async def test_t96c_a_cancelling_unlock_still_caps_h(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """Spec T96's "the cap applies" (review m3): the 14:03 passcode unlock cancels R6, and H is capped at 14:51."""
    await scene(hass, fake, freezer, policy, until)
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 3, 0)
    fake.unlocked_by("unlock by passcode", "Lukas")               # H stays 15:50 (U ends 14:48)
    await hass.async_block_till_done()
    await until(14, 6, 0)
    assert fake.calls_of("lock.lock") == []
    assert helper_ts(hass) == hm(14, 51, 0)


async def test_rf4_a_vanished_tracker_bounds_the_door_by_v(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """Review Focus 4: a removed person entity counts as not present. t_d does not move, so the living motion at 13:50
    counts as motion since; R6 is cancelled and the cap bounds the door to V."""
    await scene(hass, fake, freezer, policy, until)
    await until(14, 1, 0); hass.states.async_remove(JOACHIM); await hass.async_block_till_done()
    await until(14, 5, 0)                                         # the tick: confirmed, cancelled, capped
    assert fake.calls_of("lock.lock") == []
    assert helper_ts(hass) == hm(14, 50, 0)
    await until(14, 50, 0)
    assert fake.calls == VACATE


async def test_d91_an_unlock_after_a_confirmed_departure_is_bounded_by_v(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """D91 (Task 6 review I1): with U = 60 > V = 45, an unlock after a confirmed departure pushes by min(U, V). The cap
    runs only on R6's triggers, so a push by U would hold until the 14:15 tick's cap at 15:00, 49 min after the unlock."""
    await scene(hass, fake, freezer, policy, until, unlock_delay=60)
    await until(14, 1, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 6, 0)
    assert fake.calls == VACATE                                   # R6
    await until(14, 11, 0)
    fake.unlocked_by("unlock by passcode", "Lukas")               # untracked, trusted
    await hass.async_block_till_done()
    assert helper_ts(hass) == hm(14, 56, 0)                       # now + V, not now + U (15:11)
    fake.reset_calls()
    await until(14, 55, 59)
    assert fake.calls_of("lock.lock") == []
    await until(14, 56, 0)
    assert fake.calls == VACATE
