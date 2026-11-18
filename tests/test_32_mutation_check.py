"""scripts/mutation_check.py: only a FAILED test is a kill, and with named killers only a named one (review I2)."""

import importlib.util
import pathlib

REPO = pathlib.Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("mutation_check", REPO / "scripts" / "mutation_check.py")
mc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mc)

SAMPLE = ("..F.F.E\n=========================== short test summary info ============================\n"
          "FAILED tests/test_16_departure.py::test_t91_x - assert [] == [('lock.lock', {})]\n"
          "FAILED tests/test_18_room_interface.py::test_t117_delays[departure_delay-5-0-60] - assert (1, 60) == (0, 60)\n"
          "ERROR tests/test_14_rooms.py::test_t80_y - AssertionError\n2 failed, 1 error in 3.21s\n")

# n1: the shape of a real run (`pytest -q -rfE -x`, the D32 mutant against tests/test_10_window.py, cut down): the
# test body passed and only the `policy` fixture's teardown assert caught the mutant. The -rfE row is cut to the
# terminal width; the message is on the E line in the ERRORS section.
SAMPLE_TEARDOWN = (
    "..E\n"
    "==================================== ERRORS ====================================\n"
    "_________ ERROR at teardown of test_t30_window_end_is_clamped_to_2359 __________\n"
    "\n"
    "    def finalizer() -> None:\n"
    '        """Yield again, to finalize."""\n'
    "    \n"
    "        yield _setup\n"
    "    \n"
    "        if hass.states.get(AUTOMATION) is not None:\n"
    '            await hass.services.async_call("automation", "turn_off", {"entity_id": AUTOMATION}, blocking=True)\n'
    "            await hass.async_block_till_done()\n"
    '>       assert fake.disarms == 0, "the automation disabled auto-lock (D32 forbids it)"\n'
    "E       AssertionError: the automation disabled auto-lock (D32 forbids it)\n"
    "E       assert 1 == 0\n"
    "E        +  where 1 = <tests.fakes.FakeTTLock object at 0x7510775060d0>.disarms\n"
    "\n"
    "tests/conftest.py:308: AssertionError\n"
    "---------------------------- Captured stderr setup -----------------------------\n"
    "INFO:homeassistant.loader:Loaded homeassistant from homeassistant.components.homeassistant\n"
    "------------------------------ Captured log call -------------------------------\n"
    "INFO     homeassistant.components.automation.hytta_auto_lock_policy:script.py:2301 Hytta auto-lock policy: "
    "Running automation actions\n"
    "=========================== short test summary info ============================\n"
    "ERROR tests/test_10_window.py::test_t30_window_end_is_clamped_to_2359 - Asser...\n"
    "!!!!!!!!!!!!!!!!!!!!!!!!!! stopping after 1 failures !!!!!!!!!!!!!!!!!!!!!!!!!!!\n"
    "2 passed, 1 error in 8.40s\n")

# a teardown error with any other message (a lingering timer, a fixture crash) is not the guard
SAMPLE_OTHER_TEARDOWN = SAMPLE_TEARDOWN.replace(
    "E       AssertionError: the automation disabled auto-lock (D32 forbids it)\n",
    "E       AssertionError: Detected lingering timers\n")


def test_outcome_reads_pytests_short_summary() -> None:
    assert mc.outcome(SAMPLE) == (
        ["tests/test_16_departure.py::test_t91_x",
         "tests/test_18_room_interface.py::test_t117_delays[departure_delay-5-0-60]"],
        ["tests/test_14_rooms.py::test_t80_y"])


def test_a_named_killer_that_only_errors_is_not_a_kill() -> None:
    assert mc.judge("m", ["tests/test_14_rooms.py::test_t80_y"], 1, SAMPLE) == (
        "ERRORED   m: tests/test_14_rooms.py::test_t80_y", False)


def test_a_parametrized_named_killer_counts() -> None:
    verdict, kill = mc.judge("m", ["tests/test_18_room_interface.py::test_t117_delays"], 1, SAMPLE)
    assert kill
    assert verdict == "killed    m by tests/test_18_room_interface.py::test_t117_delays[departure_delay-5-0-60]"


def test_without_named_killers_the_first_failed_test_is_named() -> None:
    assert mc.judge("m", [], 1, SAMPLE)[0].startswith("killed    m by tests/test_16_departure.py::test_t91_x")


def test_a_green_run_survives_and_a_timeout_is_no_kill() -> None:
    assert mc.judge("m", ["tests/a.py::test_b"], 0, "1 passed") == ("SURVIVED  m (named: tests/a.py::test_b)", False)
    assert mc.judge("m", [], None, "") == ("TIMEOUT   m", False)


def test_n1_the_policy_fixtures_teardown_guard_is_a_kill() -> None:
    assert mc.guard_errors(SAMPLE_TEARDOWN) == ["tests/test_10_window.py::test_t30_window_end_is_clamped_to_2359"]
    assert mc.judge("m", [], 1, SAMPLE_TEARDOWN) == (
        "killed    m by tests/test_10_window.py::test_t30_window_end_is_clamped_to_2359 (teardown guard)", True)
    live = SAMPLE_TEARDOWN.replace("the automation disabled auto-lock (D32 forbids it)",
                                   "the automation wrote onto a live window (D43/D46 forbid it)")
    assert mc.judge("m", [], 1, live)[1]


def test_n1_any_other_teardown_error_is_still_errored() -> None:
    assert mc.guard_errors(SAMPLE_OTHER_TEARDOWN) == []
    assert mc.judge("m", [], 1, SAMPLE_OTHER_TEARDOWN) == (
        "ERRORED   m: tests/test_10_window.py::test_t30_window_end_is_clamped_to_2359", False)


def test_n1_each_teardown_is_judged_on_its_own_block() -> None:
    other = SAMPLE_OTHER_TEARDOWN.split("=========================== short test summary info")[0]
    guarded = SAMPLE_TEARDOWN.split("==================================== ERRORS")[1].replace(
        "test_t30_window_end_is_clamped_to_2359", "test_t37_a_second_unlock_during_a_live_window_writes_nothing")
    both = (other + "==================================== ERRORS" + guarded
            ).replace("ERROR tests/test_10_window.py::test_t37_a_second_unlock_during_a_live_window_writes_nothing",
                      "ERROR tests/test_10_window.py::test_t30_window_end_is_clamped_to_2359\n"
                      "ERROR tests/test_10_window.py::test_t37_a_second_unlock_during_a_live_window_writes_nothing")
    assert mc.outcome(both)[1] == ["tests/test_10_window.py::test_t30_window_end_is_clamped_to_2359",
                                   "tests/test_10_window.py::test_t37_a_second_unlock_during_a_live_window_writes_nothing"]
    assert mc.guard_errors(both) == ["tests/test_10_window.py::test_t37_a_second_unlock_during_a_live_window_writes_nothing"]


def test_n1_the_guard_messages_are_the_ones_conftest_asserts() -> None:
    conftest = (REPO / "tests" / "conftest.py").read_text()
    for message in mc.GUARD_MESSAGES:
        assert f'"{message}"' in conftest
