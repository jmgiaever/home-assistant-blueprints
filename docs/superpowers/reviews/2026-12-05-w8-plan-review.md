# Plan review: W-8 hot tub heater recovery (ff03816)

**Reviewed:** `docs/superpowers/plans/2026-12-05-hot-tub-heater-recovery.md` at `ff03816` (branch
`spec/w8-hot-tub-recovery`, 2304 lines), against the approved spec at `c1a55a3` (draft 4 plus his Q5 answer). Plan
line numbers are `ff03816`'s; spec line numbers are `c1a55a3`'s.
**Reviewer:** independent subagent (the reviewer of `bc15d09` and `24fd6a0`).
**Rules:** read-only. Nothing was sent to HA, the Pi or Hytta, and the token file was not opened. The checks against
HA ran in a scratch directory with the repo venv (HA 2026.10.4, pytest-homeassistant-custom-component 0.13.375).
Nothing in the repo checkout was changed except this file.

**Verdict: revise.** The plan's structure is sound. Every D-number, T1–T44 with T10b, and all 67 mutation ids are
mapped to tasks. The 49 named killers all exist as test functions in the plan. The order of tasks and the
red-then-green steps follow his rule. The deploy waits for his explicit go, and the go covers the Z-Wave JS reload.
Plan calls P1–P7 are sound. The problems are in the tests and the harness, and in the code the plan leaves out:
- Two mutations survive their named killers: M36 (I1) and M60 (I2).
- Two tests can never be green as written: T20 (I3), and RF3 once Task 8 lands (I4).
- The harness has no teardown, so every automation test errors at teardown (I5).
- No implementation step carries code, against his plan rule (I6).

I1–I5 are small edits, and I give a concrete fix for each. I6 is the larger change.

Counts: **Critical 0 · Important 6 · Minor 9.**

## What I verified, and how

| Check | Result | Evidence |
|---|---|---|
| Every D1–D56 is mapped | **Yes**, all 56 | the appendix map (2251-2304) against spec §10 |
| Every T1–T44 and T10b has a test in a task | **Yes**, all 45 | the file-structure table (199-217) and the test bodies |
| Every M1–M64, M66, P1, P2 has a battery row and a named killer that exists | **Yes**: 67 rows, 49 distinct killer names, every one a `def` in the plan | script over the plan text (rows parsed from 2010-2077, defs from every code block) |
| Each named killer fails on its mutant, on the plan's own templates and tests | **65 of 67**. M36 and M60 survive (I1, I2) | traced each row by hand against the plan's templates (270-321), the R-rules and the test bodies. M33, M35 and M36 were also run (below) |
| The plan's Python is clean | **Yes** for the 11 complete test and script files (ruff `F`, `E9`). The flagged names are in fragments only: the `Clock` excerpt, `NOTIFY`/`FULL`, and the `test_32` append, which relies on that file's imports | ruff over every python block of the plan |
| `usable`, `s`, `bare` on the T19 corpus, `{"p":"idle"}`, RF4's `{"p":"wait","due":0}` and a full `try` object | **As the plan says**: the corpus is unusable and gives the idle `s`; `{"p":"idle"}` is usable and `bare`; RF4's object is usable; the `try` object round-trips; no template error | E2: the plan's variables, verbatim, in an automation run on HA 2026.10.4 |
| The write and read-back (`{{ new \| to_json }}`, then `states(helper_id) == new \| to_json`, then P2's `try_obj \| to_json`) | **Holds**: both comparisons true, and a 2-entry `told` object is 124 chars. Comparing with a variable that holds the rendered JSON is **false**, as the plan warns (line 43) | E3 |
| `fail_delay`, `limit_now`, `own_off`, `k_new` | **Render as intended** (60/600/3600, 600 for `oh`, the told guard, the `te` clause, the 24-h edge) | E8 |
| `clear_ids` normalisation, a guarded `last_changed` on a missing heater | **Hold** (`[]`, `['button.a']`, `False` without error) | E4 |
| M33's mutant (`oh_id` = `[]`) errors | **Yes**: `is_state([], 'on')` raises a TemplateError, so T22's no-warning check kills it | E4 |
| M35 (queued) shows in `current` | **Yes**: 1, then 2 with a queued trigger | E1b |
| Two back-to-back state writes (T25's `puck.trip(OH); puck.trip(OC)`) | **The first run reads the second sensor `off`**: the trigger's run executes eagerly inside the first `async_set`, before the second write | E1. See I1 |
| A `continue_on_error` service step that raises `HomeAssistantError` | **Continues, and is still logged at ERROR** as "Error executing script. Error for call_service at pos 1" (`helpers/script.py:621-622` logs before it checks `continue_on_error`) | E5, E6. See I3 |
| `- sequence: !input notify_actions` with `continue_on_error` | `HomeAssistantError` inside is swallowed; `ServiceNotFound` ends the run. So T38's `test.missing` variant kills M51 and M66 | E5 |
| An automation with a `time_pattern` trigger set up in a test and never turned off | **The test errors at teardown** with "Lingering timer after test" (`pytest_homeassistant_custom_component/plugins.py:462-471`) | E7. See I5 |
| A day of minute ticks with a ~45-template Read block | **~17 s** wall time for 1441 steps with 50 `sleep(0)` each. T42 (about 25 simulated hours) fits the 120-s `timeout` | E7 |
| Provenance claims (lines 40-49) | **Correct**: `from_json(default=…)`; the dict wrapper; `variables` scope chain; `probatio.Optional(CONF_INITIAL, "")` is `msg`, not `default` (signature checked), so a helper without `initial` restores; `system_log.write` fields | source and E3 |
| `mutation_check.py` reuse | **Fits**: `run_tests`, `judge`, `baseline` exist with the signatures the shell uses. `named()` counts a parametrized `[…]` failure. `test_32` has 13 tests today, so 16 after Task 11 is right | `scripts/mutation_check.py:585-628`, `tests/test_32_mutation_check.py` |
| Deploy gating | **Holds**: Task 13 Step 0 asks one pick-one question, and nothing (not even the preflight) runs before "deploy now". The Z-Wave JS reload of the whole entry, the door lock included, is in the question. The 10-min wait for entities comes before S1 | 2116-2208 |
| His answers | **Kept**: Q4.a1 (heat-alarm button in `clear_buttons`, deploy enables it); Q5.a1 (one `recovered` message after the hold window, no early note; T6 asserts none before) | 1458-1612, 2116-2210 |

E1–E8 are scratch pytest files run with the repo venv's python from a scratch directory (not committed). E1 sets
up a `single` automation with triggers on two sensors. It fires `async_set(OH, "on"); async_set(OC, "on")` and
records what the first run's `variables` read. The result is `[{'oc_on': False, 'oh_on': True, 'tid': 'oh'},
{'oc_on': True, 'oh_on': True, 'tid': 'oc'}]`. E6 calls a raising `switch.turn_on` with `continue_on_error: true`.
The next step runs, and caplog holds `ERROR … Error executing script. Error for call_service at pos 1: node did not
answer`.

## Findings

### Important

**I1. M36 survives T25** (plan 750-758; spec T25, line 464). T25 runs `puck.trip(OH)` and then `puck.trip(OC)`
with no await between them. The `oh` run executes eagerly inside the first state write (E1), so its `Read` sees
`OC` `off`. Under the M36 mutant (`'oc' if fault_oc else 'oh'`), that run also gives `'oh'`: R1 writes `c` = `oh`,
`due` = t+600. The `oc` run that follows is R5b with trigger `oc`. The mutant's `cause_now` is `'oc'`, so R5b
(line 786) only sets `tt`. Both the blueprint and the mutant end at `(wait, oh, t+600)`.
*Fix:* let one evaluation see both sensors `on`. Use the tick path:
`await recovery(initial={OH: "on", OC: "on"}); t = int(clock.now()); await clock.advance(31)`, then assert
`(p, c, due) == ("wait", "oh", t + 30 + 600)`. The mutant gives `c` = `oc` and `due` = t+90.

**I2. M60 survives T43** (plan 1384-1393; spec T43, line 482). Under M60, the heater's `off` at t+120 cancels at
once (idle, `k` 1). The overheat trip at t+124 then starts a **new** episode on the trigger path, because
`wanted_trig` accepts a heater that has read `off` for 4 s (within `trip_grace`, line 285). R1 writes `c` = `oh`
and `due` = t+724. These are the same `p`, `c`, `due` and `tt` that R5b gives on the real blueprint. T43 asserts
only `p` and `c`, so it passes on the mutant.
*Fix:* record `t = int(clock.now())` before the first trip and assert that the episode continued:
`(p, c, t0, k) == ("wait", "oh", t, 1)`. The mutant gives `t0` = t+124 and `k` = 2.

**I3. T20 cannot pass on a correct blueprint** (plan 882-891). Its last assertion requires `"Error executing script"
not in caplog.text`. HA logs exactly that, at ERROR, for every step that raises, `continue_on_error` or not
(`helpers/script.py:621-622`; E6). So Task 4's Step 4 "all pass" fails, and M31's baseline is red.
*Fix:* drop that clause and keep `"Unexpected error" not in caplog.text`, which is the house's check for the same
fact (`tests/test_00_harness.py:96`). The helper reading `(wait, notup, 1)` already proves that the run completed.
M31 is still killed, because the run aborts in `try`.

**I4. RF3 goes red at Task 8** (plan 1064-1073 against 1468). With `attempt_limit` 1, Task 8's rule `repeat` at
R1 when `k_new == limit` fires at the very first trip (`k_new` = 1). `events(seen)` is then
`["repeat", "limit"]`, and RF3's `== ["limit"]` fails. That is correct per spec D53 (line 606), but it also means
that with a limit of 1 he gets "Hot tub heater: 1 faults in the last 24 h. Something keeps tripping it." at the
first trip of every day. That is noise A2 was meant to prevent.
*Fix:* make RF3 assert `events(seen).count("limit") == 1` (or expect both events), and put the edge to the
coordinator as a plan call. Option (a): `repeat` needs `k` ≥ 2 (`k_new == [limit, 2] | max`). Option (b): keep the
spec, and the README says so.

**I5. The harness has no teardown and does not install the blueprint** (plan 418-441, 563-570).
- The `recovery` fixture never turns the automation off, and `FakePuck` never cancels its scheduled events.
  pytest-homeassistant-custom-component fails any test that leaves a timer pending
  (`plugins.py:462-471`), and E7 reproduces that with a bare `time_pattern` automation. The first `recovery` test
  (T22, Task 1) therefore ends "4 passed, 1 error", not "4 passed".
- Every test that ends with a latched fault (repeats every 30 s) or a pending delayed trip errors the same way.
  T2, T15, T16 and T17 are examples. The battery's baseline would be red.
- The root `hass_config_dir` installs only `cabin_auto_lock.yaml` (`tests/conftest.py:126-136`). `BLUEPRINT_PATH`
  is used (line 428) but is not among the constants the plan's conftest defines (341-344).

*Fix:* in Task 1, specify with code:
- (a) `recovery` as a yield fixture whose teardown calls `automation.turn_off` (house pattern,
  `tests/conftest.py:303-306`, `tests/motion_lights/conftest.py:159-162`);
- (b) `FakePuck` keeps every unsubscribe callback, and the `puck` fixture cancels them at teardown;
- (c) a `hass_config_dir` override that copies the blueprint (as `tests/motion_lights/conftest.py:77`), plus
  `BLUEPRINT_PATH = "jmgiaever/hot_tub_heater_recovery.yaml"`.

**I6. No implementation step carries code** (his plan rule: "Real code in every step, no placeholders"). The tests,
the `Clock`, the shared templates, the runner shell and the deploy script are real code. What is missing:
- Every implementation step is prose: Task 1 Step 3 (563-570; and "The body is yours" for the fake, 352), Task 2
  Step 3 (665-675), Task 3 Step 3 (784-788), Task 4 Step 3 (929-932) and Tasks 5–9 Step 3 (1078, 1201, 1446, 1616,
  1706).
- The blueprint's `Decide` chain, the `Attempt` with its watch and P2 checks, `Tell`, `fakes.py` and most of
  `conftest.py` appear nowhere.
- Task 11's `MUTATIONS` is a placeholder (`# … one entry per row of the table below …`, line 1934): 65 of 67
  anchors are left to the builder.

The riskiest code can therefore not be reviewed before the build. I1–I5 are what the reviewable parts already
showed.
*Fix:* add the blueprint YAML per task (whole blocks, or the diff to the previous task), `fakes.py` and
`conftest.py` in full, and the 67 `MUTATIONS` rows with anchors taken from that YAML. Then re-run this check on the
riskiest blocks (`Decide` rules 2 and 4, the watch, P2).

### Minor

**m1. P1, P2, P6 and P7 change or fill specified behaviour, but only the plan records them** (138-167).
- They are sound (see the table below).
- P1 also has a consequence the plan does not state: after a hand stop it blocks §7's W-9 restart path ("the next
  tick starts a new episode", spec line 414) until the fault reads `off`.
- His rule puts binding choices and their reasons in the spec's decision record, and Task 12 reviews them only
  after the build.

*Fix:* add D57–D60 (P1, P2, P6, P7) to the spec in a small amendment commit before Task 7, and state P1's §7 side
effect.

**m2. P4's "the behaviour is the same either way" (171) is not exact.** At the due tick, a dead node whose fault
sensor still holds a stale `on` gets R10u (no decision), where R8-first would fail it at once. P4's choice is the
safer reading. Reword the sentence; nothing else changes.

**m3. Two specified message branches have no test and no mutation:**
- R10u's one `dead` message after `limit` (spec line 250, D39 draft 4);
- R12's `limit` when the stale failure reaches the limit (line 253).

*Fix:* add a T31 variant in `test_05_dead.py` with `told: ["limit"]` (one `dead` at the hold end, none at the next
tick), and a T14 variant at `n` = 3 in `test_08_restart.py`.

**m4. The Global Constraints contradict P6 in the same section.** Line 101, "`idle` is written as
`{"p":"idle","k":…,"k0":…}`", conflicts with 158-162. *Fix:* "…plus `r` after R10 or a cancel (P6)".

**m5. R10's fault check is assigned twice.** Task 4 already includes it (808-809), and Task 5 adds it again ("R10
now needs no fault `on`", 956; Step 3, 1078). *Fix:* move it to Task 5 only, where T29 and M44 live.

**m6. Task 8 Step 2 (1614-1615) mislabels two reds.** It says T38 and T40 "may already pass". T38 and
`test_t40_created_at_dead_and_dismissed_at_recovered` both need the `recovered` dismiss that Task 8 adds. Their red
is the right one, not "a finding against Tasks 5–7". *Fix:* list them as expected failures.

**m7. `problems_in_list` does less than its prose says.** The prose (1894-1897) promises a "replacement already
present in the original" check, but the code (1954-1962) only checks `mutate(text) == text`. *Fix:* drop the
sentence, or add the check.

**m8. Deploy Step 5's stop (2189-2190) does not hand over the remainder.** The stop leaves the blueprint file, the
helper and the enabled button in place. His rule: hand over the remainder with exact commands. *Fix:* on that
stop, report what is installed, give Steps 6–8 as exact commands, and say that re-disabling the button is another
Z-Wave JS reload (his call).

**m9. The README overstates "Switching the heater off ends the episode"** (1784-1785). It omits D21's known gap:
without *Wanted*, an `off` in an attempt's first ~45 s is overridden. It also omits the dead-node case. *Fix:* add
one clause pointing to "Stopping an episode".

## Plan calls P1–P7

| Call | Sound? | Note |
|---|---|---|
| P1 a bare idle blocks the tick start while a fault reads `on` | **Yes**. Without it, D55's stop fails exactly in the `limit`/`dead` cases (traced: stale `on` and a latched fault lead R1 to R4, and `dead` is sent again). RF1 and mutation P1 pin it | m1: record it as a decision, with the §7 side effect |
| P2 an attempt yields to a hand edit | **Yes**. Only a hand edit can change the helper during `try` (single mode). E3 confirms that `try_obj \| to_json` matches what was written. RF2 kills P2's mutant | — |
| P3 notification ids from the heater switch | **Yes** | — |
| P4 probe order R10u, R10, R10f, R8 | **Yes**. It makes T29 kill M44 | m2: "same either way" is not exact |
| P5 clears work while dead | **Yes**, per spec §2.1 and D38 | — |
| P6 R10 and cancel idles keep `r` | **Yes**. It resolves the spec's own §5.2 (line 219) against T1 and T32 | m4 |
| P7 T44 ends `notup` | **Yes**. Traced: after a step-3 failure, R6 sets `tt` = `te`, so the spec's T44 cannot kill M59. With `notup`, `tt` stays at the old trip | — |

## Not checked

- **No build.** The plan has no blueprint YAML (I6), so no plan test was run. Apart from E1, E1b and E4, mutation
  kills are traced by reading the tests against the plan's templates and R-rules, not executed. The traces assume
  an implementation that follows the plan's prose.
- I did not re-diff HA 2026.11.1 for this plan. The spec-level differences were covered in `bc15d09`/`24fd6a0`.
  S2 and S6 check them at Hytta.
- I did not check the deploy commands against Hytta's live state, and I did not open the token file
  (read-only brief).
- The `settle()` depth (50 yields) is tested only for short runs (E1, E7). A longer run resumes on the Clock's next
  1-s step in any case.
