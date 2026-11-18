"""W-5 lazy activity (D78): a living sensor blocks the settle while it reads on with a genuine re-report (≥ 5 s after
its last change) later than the last bedroom on-edge + 45 s and less than A ago. Values: HYTTA, Joachim home."""

from homeassistant.util import dt as dt_util

from .conftest import (BEDROOM, HYTTA, JOACHIM, KITCHEN, LIVING, STATE, VACATE, arrive, at, helper_ts, hm, put,
                       reload_automation, report, set_helper, ticks)
from .fakes import FakeTTLock


async def start(freezer, policy, hour, minute, **overrides) -> None:
    freezer.move_to(at(hour, minute))
    await policy(present=(JOACHIM,), **{**HYTTA, **overrides})


async def test_t87_the_11_17_morning_no_lock_while_he_is_up(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """Review C1 with W-6's device-side reports (S10): the bedroom's stuck on-edge must not lock him while he is up."""
    await start(freezer, policy, 9, 0, initial={LIVING: "on"})   # living stuck on since 02:21:46, no reports
    await until(9, 5); await arrive(hass, fake)                   # H 09:50
    await until(9, 8, 31); await put(hass, KITCHEN, "on")         # H 11:08:31
    await until(9, 36, 52); await report(hass, KITCHEN)           # before the bedroom onset + 45 s: not activity
    await until(9, 37, 57); await put(hass, BEDROOM, "on")        # S5: stuck from here; H 09:52:57
    assert helper_ts(hass) == hm(9, 52, 57)
    await until(9, 41, 11); await report(hass, LIVING)            # a re-report under the lost idle: no trigger
    for h, m in ticks(9, 45, 10, 20):
        await until(h, m)
        assert fake.calls == [] and hass.states.get(STATE).state == "occupied", f"{h}:{m:02d}"
    await until(10, 20, 5); await put(hass, KITCHEN, "off")      # the bedroom on-edge is 42 min old: no veto
    assert helper_ts(hass) == hm(12, 20, 5)
    for h, m in ticks(10, 25, 12, 20):
        await until(h, m)
        assert fake.calls == [] and hass.states.get(STATE).state == "occupied", f"{h}:{m:02d}"
    await until(12, 20, 4)
    assert fake.calls == []


async def test_t87b_a_report_before_bedtime_is_not_activity(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await start(freezer, policy, 21, 40)
    await until(21, 45); await arrive(hass, fake)
    await until(21, 50); await put(hass, LIVING, "on")            # H 23:50
    await until(21, 59, 50); await report(hass, LIVING)
    await until(22, 0, 0); await put(hass, BEDROOM, "on")         # H 22:15
    await until(22, 14, 59)
    assert fake.calls == []
    await until(22, 15, 0)
    assert fake.calls == VACATE


async def test_t87c_getting_up_under_a_stuck_living_sensor(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """Review N1: t_B from on-edges (an off bedroom counts from last_changed − 60 s), so its own idle at 07:01:06 does not
    discard his first reports."""
    await start(freezer, policy, 6, 50, initial={LIVING: "on"})
    await until(6, 55); await arrive(hass, fake)
    await until(7, 0, 0); await put(hass, BEDROOM, "on")          # H 07:15
    for s in (20, 40, 60):
        await until(7, s // 60, s % 60); await report(hass, LIVING)
    await until(7, 1, 6); await put(hass, BEDROOM, "off")         # t_B = 07:00:06
    await until(7, 1, 20); await report(hass, LIVING)
    await until(7, 1, 30); await report(hass, LIVING)             # active until 09:01:30
    await until(7, 15, 0)
    assert fake.calls == []
    await until(9, 4, 59)
    assert fake.calls == []
    await until(9, 5, 0)
    assert fake.calls == VACATE


async def test_t87d_a_bedroom_re_report_is_not_activity(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """D21/D78: only living sensors are activity (the Heiman re-reports 10 times in 162 episodes, S2)."""
    await start(freezer, policy, 21, 50)
    await until(21, 55); await arrive(hass, fake)
    await until(22, 0, 0); await put(hass, BEDROOM, "on")         # H 22:15
    await until(22, 5, 0); await report(hass, BEDROOM)
    await until(22, 14, 59)
    assert fake.calls == []
    await until(22, 15, 0)
    assert fake.calls == VACATE


async def test_t88_continuous_activity_longer_than_m_never_settles(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """Review I1: no M cap; a sensor that keeps reporting blocks for as long as it reports."""
    await start(freezer, policy, 7, 50)
    await until(7, 55); await arrive(hass, fake)
    await until(8, 0, 0); await put(hass, KITCHEN, "on")          # H 10:00
    for i in range(1, 541):                                       # every 20 s until 11:00:00
        s = 8 * 3600 + 20 * i
        await until(s // 3600, s // 60 % 60, s % 60); await report(hass, KITCHEN)
    await until(11, 0, 32); await put(hass, KITCHEN, "off")      # H 13:00:32
    assert fake.calls == []
    await until(13, 0, 31)
    assert fake.calls == []
    await until(13, 0, 32)
    assert fake.calls == VACATE


async def test_t88b_activity_runs_a_from_the_last_report(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await start(freezer, policy, 5, 50)
    await until(6, 0, 0); await put(hass, LIVING, "on")           # stuck from here; H 08:00
    await until(9, 1, 0); await report(hass, LIVING)              # active until 11:01
    await until(9, 15, 0); await arrive(hass, fake)               # H 10:00
    assert helper_ts(hass) == hm(10, 0, 0)
    await until(11, 4, 59)
    assert fake.calls == []
    await until(11, 5, 0)
    assert fake.calls == VACATE


async def restart_scene(hass, fake, policy, freezer) -> None:
    """HA restarts at 10:00:30: living restored on (created fresh, last_reported == last_changed), H long past."""
    freezer.move_to(at(10, 0))
    await policy(grace=False, present=(JOACHIM,), initial={LIVING: "on"}, **HYTTA)
    fake.set_lock_state("unlocked")                               # occupied before the restart
    await hass.async_block_till_done()
    await set_helper(hass, dt_util.utcnow().timestamp() - 3600)
    fake.reset_calls()


async def test_t88c_a_restored_on_is_not_activity(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await restart_scene(hass, fake, policy, freezer)
    s = hass.states.get(LIVING)
    assert s.last_reported == s.last_changed                      # P2: the fixture created it fresh
    await until(10, 4, 59)
    assert fake.calls == []                                       # the grace
    await until(10, 5, 0)
    assert fake.calls == VACATE


async def test_t88f_a_start_up_double_write_within_5_s_is_not_activity(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """P2: a same-state write 2 s after the restore is no re-report (the Shelly's blind time is 5 s)."""
    await restart_scene(hass, fake, policy, freezer)
    await until(10, 0, 32); await report(hass, LIVING)
    await until(10, 4, 59)
    assert fake.calls == []
    await until(10, 5, 0)
    assert fake.calls == VACATE


async def test_t88d_the_label_reads_occupied_while_a_living_sensor_is_active(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    await start(freezer, policy, 10, 0)
    await until(10, 5, 0); await put(hass, LIVING, "on")
    await set_helper(hass, hm(10, 6, 0))                          # H passes at 10:06
    await until(10, 8, 0); await report(hass, LIVING)             # active until 12:08
    await until(10, 10, 0)
    assert hass.states.get(STATE).state == "occupied"
    await until(12, 10, 0)
    assert hass.states.get(STATE).state == "resting"


async def test_t88e_a_reload_keeps_earlier_reports(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """Review N6: D78 reads no load time, so a reload does not drop his reports (plan call 4: the reload changes the
    config, as a UI save or a deploy does)."""
    await start(freezer, policy, 9, 50, initial={LIVING: "on"})
    await until(9, 55); await arrive(hass, fake)
    await until(9, 58, 0); await report(hass, LIVING)             # active until 11:58
    await set_helper(hass, hm(9, 58, 30))                         # H passes while active
    await until(10, 0, 0); await reload_automation(hass)
    await until(11, 59, 59)
    assert fake.calls_of("lock.lock") == []
    await until(12, 0, 0)
    assert fake.calls == VACATE


async def test_rf1_an_unavailable_bedroom_sensor_still_marks_bedtime(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """Review Focus 1, plan call 1: an unavailable bedroom sensor counts as an on-edge at its last change (towards
    locked), so a living report from before bedtime cannot keep the door free."""
    await start(freezer, policy, 21, 40)
    await until(21, 45); await arrive(hass, fake)
    await until(21, 50); await put(hass, LIVING, "on")
    await until(21, 59, 50); await report(hass, LIVING)
    await until(22, 0, 0); await put(hass, BEDROOM, "on")         # H 22:15
    await until(22, 5, 0); await put(hass, BEDROOM, "unavailable")
    await until(22, 15, 0)
    assert fake.calls == VACATE


async def test_rf2_a_living_sensor_back_from_unavailable_counts_from_its_next_report(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """Review Focus 2: a round trip makes no edge; the next re-report of someone moving counts again."""
    await start(freezer, policy, 10, 0)
    await until(10, 5); await arrive(hass, fake)
    await until(10, 6, 0); await put(hass, LIVING, "on")
    await until(10, 10, 0); await put(hass, LIVING, "unavailable")
    await until(10, 10, 30); await put(hass, LIVING, "on")       # no trigger (from unavailable)
    await until(10, 10, 40); await report(hass, LIVING)
    await set_helper(hass, hm(10, 11, 0))
    await until(12, 5, 0)
    assert fake.calls == []                                       # active until 12:10:40
    await until(12, 15, 0)
    assert fake.calls == VACATE


async def test_d78_a_living_report_within_b_of_bedtime_does_not_count(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """Review I1 (Task 4): b = 45 s from the other side. A living report 30 s after the bedroom on-edge is the tail of
    the walk to bed, not activity (on since 21:50, so P2 holds); b → 0 would keep the door free for A."""
    await start(freezer, policy, 21, 40)
    await until(21, 45); await arrive(hass, fake)
    await until(21, 50); await put(hass, LIVING, "on")            # H 23:50
    await until(22, 0, 0); await put(hass, BEDROOM, "on")         # t_B 22:00:00; H 22:15
    await until(22, 0, 30); await report(hass, LIVING)            # before t_B + 45 s: not activity
    await until(22, 14, 59)
    assert fake.calls == []
    await until(22, 15, 0)
    assert fake.calls == VACATE


async def test_d78_an_idle_bedroom_marks_bedtime_60_s_before_its_off(hass, fake: FakeTTLock, policy, freezer, until) -> None:
    """Review I1 (Task 4): the 60 s hold from the other side. The bedroom idles at 22:02:00, so t_B = 22:01:00 and the
    living report at 21:59:50 (P2 holds: on since 21:50) is before t_B + 45 s; a longer hold would count it."""
    await start(freezer, policy, 21, 40)
    await until(21, 45); await arrive(hass, fake)
    await until(21, 50); await put(hass, LIVING, "on")            # H 23:50
    await until(21, 59, 50); await report(hass, LIVING)
    await until(22, 0, 0); await put(hass, BEDROOM, "on")         # H 22:15
    await until(22, 2, 0); await put(hass, BEDROOM, "off")        # t_B = 22:01:00
    await until(22, 14, 59)
    assert fake.calls == []
    await until(22, 15, 0)
    assert fake.calls == VACATE
