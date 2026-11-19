"""W-5 rooms (D72–D77): living motion pushes H by A, the first bedroom motion pulls it to now + R, an unlock pushes
by U, an arrival by P; departures, on-site moves and flips push nothing. Values: spec §7 (HYTTA), Joachim home."""

from .conftest import (BEDROOM, BEDROOM2, HYTTA, JOACHIM, KITCHEN, LIVING, STATE, VACATE, arrive, at, helper_ts, hm,
                       put, report)
from .fakes import FakeTTLock


async def start(freezer, policy, hour: int, minute: int, **overrides) -> None:
    freezer.move_to(at(hour, minute))                     # set up at hh:mm:30.123, grace until hh:mm+3:30.123
    await policy(present=(JOACHIM,), **{**HYTTA, **overrides})


async def test_t80_awake_after_kitchen_motion_keeps_the_door_free_for_m(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await start(freezer, policy, 10, 30)
    await until(10, 35); await arrive(hass, fake)
    await until(10, 38, 1); await put(hass, KITCHEN, "on")
    await until(10, 39, 33); await put(hass, KITCHEN, "off")
    assert helper_ts(hass) == hm(12, 39, 33)
    await until(11, 24, 34)                               # the deployed design locked here on 11-17
    assert fake.calls == []
    await until(12, 39, 32)
    assert fake.calls == []
    await until(12, 39, 33)
    assert fake.calls == VACATE                           # resting (he is home): bolt and clear


async def test_t80b_an_hour_of_living_room_silence_does_not_settle_with_m_120(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """P4 (W-6): node 3 sent nothing from 10:38 to 11:38 on 11-17 while he lay still on the couch 2 m away."""
    await start(freezer, policy, 10, 30)
    await until(10, 35); await arrive(hass, fake)
    await until(10, 38, 0); await put(hass, LIVING, "on")
    await until(10, 38, 20); await put(hass, LIVING, "off")
    await until(11, 38, 20)
    assert fake.calls == []
    assert hass.states.get(STATE).state == "occupied"
    assert helper_ts(hass) == hm(12, 38, 20)


async def bedtime_scene(hass, fake, freezer, policy, until) -> None:
    """21:45 arrival (H 22:30); living 21:59:30–22:00:00 (H 00:00:00)."""
    await start(freezer, policy, 21, 40)
    await until(21, 45); await arrive(hass, fake)
    await until(21, 59, 30); await put(hass, LIVING, "on")
    await until(22, 0, 0); await put(hass, LIVING, "off")
    assert helper_ts(hass) == hm(0, 0, 0, day=24)


async def test_t81_the_first_bedroom_motion_brings_the_settle_to_now_plus_r(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await bedtime_scene(hass, fake, freezer, policy, until)
    await until(22, 10, 0); await put(hass, BEDROOM, "on")
    assert helper_ts(hass) == hm(22, 25, 0)
    await until(22, 24, 59)
    assert fake.calls == []
    await until(22, 25, 0)
    assert fake.calls == VACATE


async def test_t82_a_restless_night_never_extends_h(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await bedtime_scene(hass, fake, freezer, policy, until)
    await until(22, 10, 0); await put(hass, BEDROOM, "on")
    await until(22, 11, 6); await put(hass, BEDROOM, "off")
    await until(22, 20, 0); await put(hass, BEDROOM, "on")
    assert helper_ts(hass) == hm(22, 25, 0)
    await until(22, 21, 6); await put(hass, BEDROOM, "off")
    await until(22, 24, 0); await put(hass, BEDROOM, "on")
    assert helper_ts(hass) == hm(22, 25, 0)


async def test_t83_the_bedroom_never_moves_an_earlier_h_later(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await start(freezer, policy, 21, 10)
    await until(21, 20); await arrive(hass, fake)         # H 22:05 (U)
    await until(22, 0, 0); await put(hass, BEDROOM, "on")
    assert helper_ts(hass) == hm(22, 5, 0)


async def test_t84_the_kitchen_tail_after_the_bedroom_onset_is_vetoed(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await start(freezer, policy, 21, 50)
    await until(21, 55); await arrive(hass, fake)
    await until(22, 0, 0); await put(hass, KITCHEN, "on")       # H 00:00:00
    await until(22, 0, 20); await put(hass, BEDROOM, "on")      # H 22:15:20
    await until(22, 0, 52); await put(hass, KITCHEN, "off")     # 32 s after the onset: no push
    assert helper_ts(hass) == hm(22, 15, 20)


async def test_t84b_a_bedroom_off_edge_does_nothing(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await start(freezer, policy, 21, 50)
    await until(21, 55); await arrive(hass, fake)
    await until(22, 0, 0); await put(hass, BEDROOM, "on")       # H 22:15
    await until(22, 5, 0); await put(hass, KITCHEN, "on")       # H 00:05
    await until(22, 6, 0); await put(hass, BEDROOM, "off")
    assert helper_ts(hass) == hm(0, 5, 0, day=24)


async def test_t84c_an_idle_after_a_long_silence_is_motion(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """S9: a received Shelly idle always follows a real detection about 32 s earlier."""
    await start(freezer, policy, 20, 50, initial={KITCHEN: "on"})   # stuck on, no reports
    await until(20, 55); await arrive(hass, fake)
    await until(21, 0, 0); await put(hass, BEDROOM, "on")
    await until(21, 1, 6); await put(hass, BEDROOM, "off")
    await until(22, 0, 0); await put(hass, KITCHEN, "off")
    assert helper_ts(hass) == hm(0, 0, 0, day=24)


async def test_t84d_the_veto_needs_a_bedroom_on_edge_not_its_idle(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await start(freezer, policy, 6, 50)
    await until(6, 55); await arrive(hass, fake)
    await until(7, 0, 0); await put(hass, BEDROOM, "on")
    await until(7, 1, 6); await put(hass, BEDROOM, "off")
    await until(7, 1, 10); await put(hass, KITCHEN, "on")
    await until(7, 1, 42); await put(hass, KITCHEN, "off")
    assert helper_ts(hass) == hm(9, 1, 42)


async def test_t127_a_living_on_edge_is_never_vetoed(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """Review m7: the D73 veto exempts a living on-edge; only the off-edge tail of a bedroom onset is vetoed."""
    await start(freezer, policy, 21, 50)
    await until(21, 55); await arrive(hass, fake)
    await until(22, 0, 0); await put(hass, BEDROOM, "on")       # H 22:15
    await until(22, 0, 20); await put(hass, KITCHEN, "on")      # 20 s after the onset, but an on-edge: pushed by M
    assert helper_ts(hass) == hm(0, 0, 20, day=24)


async def test_t85_an_old_bedroom_on_edge_does_not_veto(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await start(freezer, policy, 21, 50)
    await until(21, 55); await arrive(hass, fake)
    await until(22, 0, 0); await put(hass, BEDROOM, "on")       # stays on
    await until(22, 5, 0); await put(hass, KITCHEN, "on")
    await until(22, 6, 0); await put(hass, KITCHEN, "off")
    assert helper_ts(hass) == hm(0, 6, 0, day=24)


async def test_t86_an_off_edge_after_a_lost_idle_pushes(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await start(freezer, policy, 7, 50)
    await until(7, 55); await arrive(hass, fake)
    await until(8, 0, 0); await put(hass, LIVING, "on")
    await until(8, 0, 10); await report(hass, LIVING)           # the last report; the idle is lost
    await until(11, 0, 0); await put(hass, LIVING, "off")
    assert helper_ts(hass) == hm(13, 0, 0)


async def test_t89_an_unlock_pushes_by_u(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await start(freezer, policy, 13, 50)
    await until(14, 0, 0); await arrive(hass, fake)
    assert helper_ts(hass) == hm(14, 45, 0)
    await until(14, 44, 59)
    assert fake.calls == []
    await until(14, 45, 0)
    assert fake.calls == VACATE


async def test_t90a_an_on_site_move_does_not_push(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await start(freezer, policy, 13, 50)
    before = helper_ts(hass)
    await until(14, 0, 0)
    await put(hass, JOACHIM, "Stabburet", {"in_zones": ["zone.stabburet", "zone.home"]})
    assert helper_ts(hass) == before


async def test_t90b_a_departure_does_not_push(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await start(freezer, policy, 13, 50)
    before = helper_ts(hass)
    await until(14, 0, 0); await put(hass, JOACHIM, "not_home")
    assert helper_ts(hass) == before


async def test_t90c_an_arrival_after_30_min_pushes_by_p(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await start(freezer, policy, 13, 50)
    await until(14, 0, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 30, 0); await put(hass, JOACHIM, "home")
    assert helper_ts(hass) == hm(14, 50, 0)


async def test_t90d_a_return_within_d_does_not_push(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await start(freezer, policy, 13, 50)
    before = helper_ts(hass)
    await until(14, 0, 0); await put(hass, JOACHIM, "not_home")
    await until(14, 2, 0); await put(hass, JOACHIM, "home")
    assert helper_ts(hass) == before


async def test_rf3_two_bedroom_sensors_use_the_latest_on_edge(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """Review Focus 3: one bedroom sensor stuck on since the setup, the other fires at bedtime."""
    await start(freezer, policy, 21, 50, resting_sensors=[BEDROOM, BEDROOM2], initial={BEDROOM: "on", BEDROOM2: "off"})
    await until(21, 55); await arrive(hass, fake)
    await until(22, 0, 0); await put(hass, KITCHEN, "on")       # H 00:00:00
    await until(22, 0, 20); await put(hass, BEDROOM2, "on")     # H 22:15:20
    await until(22, 0, 52); await put(hass, KITCHEN, "off")     # vetoed by BEDROOM2's on-edge
    assert helper_ts(hass) == hm(22, 15, 20)
