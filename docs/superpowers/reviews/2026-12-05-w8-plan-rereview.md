# Re-review: W-8 spec amendment 1 (ff72704) and the plan fix wave (3feb52a)

**Reviewed:**
- Spec amendment 1: `ff72704aab4b3a642e3b6c412e8d1a6f8f0932cb`, the diff `c1a55a3..ff72704` on
  `docs/superpowers/specs/2026-12-05-hot-tub-heater-recovery-design.md`. That file is the only one changed between
  `ff03816` and `ff72704`.
- The plan fix wave: `3feb52aea5a730eae320fd7fd6b78d11757186d9`, the diff `ff03816..3feb52a` on
  `docs/superpowers/plans/2026-12-05-hot-tub-heater-recovery.md`. It is checked against my review of `ff03816`
  (`docs/superpowers/reviews/2026-12-05-w8-plan-review.md`, `8a477c6`).

**Reviewer:** W-8 slot 4. I wrote neither the spec, the plan nor D61.
**Rules:** read-only. Nothing was sent to HA, the Pi or Hytta, and the token file was not opened. Everything ran in
my session scratch directory with the repo venv: HA 2026.10.4, pytest-homeassistant-custom-component 0.13.375,
Python 3.14. The heavy runs went under `flock -w 3600 /tmp/claude-1000/chim-suites.lock`. In the repo, only this
file changed.

## Verdicts

| Item | Verdict |
|---|---|
| D57 (P1, a hand stop holds) | **Not re-approved as written** (A1, Important). The stop is within D55's intent, but its re-arm rule is not: after a stop, the safeguard stays off until someone presses the clear button, and nothing tells him |
| D58 (P2, an attempt yields to a hand edit) | **Re-approved** |
| D59 (P6, an idle that ends an episode keeps `r`) | **Re-approved** |
| D60 (P7, T44 ends `notup`) | **Re-approved** |
| D61 (P8, `repeat` needs at least 2 faults; the controller's ruling on I4) | **Re-approved**, on my own judgment (below) |
| Plan `3feb52a` | **approve_with_changes**. All 15 findings are fixed, and I verified each one by running the code. The one change carries A1 into the plan (P1's rule, RF1, the README); a minor list follows |

Counts. Amendment: Critical 0 · Important 1 · Minor 1. Plan: Critical 0 · Important 0 (A1 is counted once, on the
amendment) · Minor 3.

## How I ran the plan

I did not reuse the writer's scratch copy. I rebuilt everything from the plan text at `3feb52a`:
1. `git archive 3feb52a` into a scratch repo.
2. A script cut every fenced block out of the plan and followed each task's Step 3 literally: "Replace Task 1's
   placeholder `actions:`…", "Insert after option `R13 unusable helper`", "Replace `Outcome` with this", and so on,
   finding each block by its `alias:` and its indentation.
   - Every instruction found its anchor. `Write` is the one anchor with two hits, and the plan names the first or the
     second copy each time.
   - The resulting blueprint has the blocks in the order of the plan's shape table: Guard, Read, `Decide: the
     heater's off`, Decide variables, the `choose` R13, P1, R5, R1, R5b, R3, R4, R10u, R10, R10f, R8, R11, R12, then
     Write, Tell, Attempt, Steps 1–3, P2, Step 4 wanted, Step 4/5, P2, Outcome (R7, R5, R6d, R6), Write, Tell.
3. `fakes.py`, `conftest.py`, the ten test modules, the README section with its `## Development` line, the
   description paragraph, `scripts/mutation_check_hot_tub.py` and the `test_32` append were taken verbatim from the
   plan.

That a blueprint assembled mechanically from the steps passes the suite is itself the evidence for I6: every
implementation step carries the code it needs.

| Run | Result |
|---|---|
| `python -m pytest tests/hot_tub -q` | **`77 passed in 148.30s`** |
| `python -m pytest tests/test_32_mutation_check.py -q` | **`16 passed in 1.02s`** |
| `ruff check tests/hot_tub scripts/mutation_check_hot_tub.py tests/test_32_mutation_check.py` | **`All checks passed!`** |
| `python scripts/mutation_check_hot_tub.py` (the battery, 70 rows) | **`baseline  55 named killers: green`**, then **70 `killed` lines and `all 70 mutations killed`**, exit 0. M36, M60, M67, M68, P1, P2 and P8 are among them; P8 is killed by both RF3 and the P8 test |
| Per-task replay, red then green (below) | **Every red and every green matches the plan's "Expected (replayed)" lines, counts and test names** |
| M36 by hand | **killed**. The real blueprint passes T25 and T43 (`2 passed`). With `cause_now` → `'oc' if fault_oc else 'oh'` (both copies, lines 294 and 334), T25 fails: `assert ('wait', 'oc', 1790172120) == ('wait', 'oh', 1790172660)`, which is `due` t+90 against t+630 |
| M60 by hand | **killed**. With rule 2's `timeout` → `seconds: 0` (line 327 only), T43 fails: `assert ('wait', 'oh', 1790172154, 2) == ('wait', 'oh', 1790172030, 1)`, a new episode (`t0` = t+124, `k` 2). **The same mutant passes `ff03816`'s assertion `(p, c) == ("wait", "oh")`**, which I re-ran on it. So the I2 fix is what kills M60 |

**The per-task replay.** I made my own replay. After each task's Step 3 the assembler saved the blueprint, and for
each *N* the script ran:
- red: task *N*'s module on the blueprint after task *N*−1, with the original README for *N* = 10;
- green: every module up to *N* on the blueprint after task *N*.

| Task | Red (plan's expected) | Red (mine) | Green (plan) | Green (mine) |
|---|---|---|---|---|
| 1 | collection fails | (not run) | 4 passed | `4 passed` |
| 2 | 9 failed, 2 passed | `9 failed, 2 passed`, the same 9 names | 15 passed | `15 passed` |
| 3 | 4 failed, 2 passed | `4 failed, 2 passed` (T16, T18, T25, T28) | 21 passed | `21 passed` |
| 4 | 8 failed | `8 failed`, the same 8 | 29 passed | `29 passed` |
| 5 | 7 failed, 1 passed | `7 failed, 1 passed` (T3 passes) | 37 passed | `37 passed` |
| 6 | 7 failed | `7 failed`, the same 7 | 44 passed | `44 passed` |
| 7 | 9 failed, 6 passed | `9 failed, 6 passed`, the same 9 | 59 passed | `59 passed` |
| 8 | 8 failed, 2 passed | `8 failed, 2 passed`, the same 8 | 69 passed | `69 passed` |
| 9 | 2 failed, 2 passed | `2 failed, 2 passed` (both T14s) | 73 passed | `73 passed` |
| 10 | 4 failed | `4 failed`, the same 4 | 77 passed | `77 passed` |

The reds in Tasks 7 (T16, T28, T43, T44 pass early) and 9 (T13, T24) are named in the plan, with the mutations that
are their real proof. The battery kills those mutations.

## Spec amendment 1, decision by decision

I checked every touched line of `c1a55a3..ff72704` against his answers (card decisions 1–5) and the approved text.
§17's claim, that nothing else in the approved text changes, holds: the diff touches only the status line, §5.2's
idle shape, R1, §5.3 step 4, the §5.5 idle row, §5.6, §6.2's `repeat` row, §7, T44, D53's note, D57–D61 and §17.

### A1 (Important). D57: the stop holds, but the safeguard does not come back

**What D57 gets right.** D55 promises that `{"p":"idle"}` ends an episode. Draft 4 broke that promise in exactly the
`limit` and `dead` cases, and P1's hold is the fix. That part is within D55's intent and needs nothing from him.

**What it adds that he has not seen.** D57 releases the hold only when no fault sensor reads `on`. Two facts from the
spec's own §2 make that a long wait:
- The over-current sensor is HA's cached copy. It goes `off` only when the clear button is pressed (§2.1, "Clear"
  button; §2.2: it read `on` for 24 minutes on 1 Dec, until his clear).
- After a failed attempt it reads `on` (D57's own rationale), and RF1 asserts that it still reads `on` after the
  node returns.

So after his stop, the blueprint is **disarmed for that heater until someone presses the clear button**:
- The tick path is blocked by the bare idle.
- The trigger path needs `off` → `on`, which a sensor that already reads `on` cannot give.

§5.6's new sentence "a new trip still starts one (D57)" is therefore not true in the case D57 exists for.

**Reproduced.** This is a scratch test on the plan's own blueprint and harness, not part of the plan.
1. Trip, three failed attempts (`trip_on_switch_on(3)`), until `told` = `["limit"]` and `p` = `wait`. The helper is
   then `{'p': 'wait', 'n': 3, …, 'r': 'trip', 'told': ['limit'], …}` and OC reads `on`.
2. His stop: `{"p":"idle"}`. 300 s later OC still reads `on`.
3. He switches the heater off and on by hand, without pressing clear (the heater runs), and an hour passes.
4. A new real over-current (`puck.trip(OC)`), then 3 h.

Result: `after new trip {'p': 'idle'} ['limit'] 0`. There was no episode, no command and no message: `1 passed` on the
assertions `helper == {"p": "idle"}` and no new calls.

The same holds after a stop while the node is dead (RF1's own setup) once the node comes back:
- The power cut has reset the puck, so the heater may well run when he switches it on.
- The cached `on` stays until a clear.

In a cold spell, this is the outcome §1 lists as a failure: the heater left off, silently. Nothing in the `limit`
or `dead` texts or in the README says that a stop has to be followed by a clear.

**It also widens D57's stated side effect.** D57 names only §5.5's idle row and §7's W-9 path. In fact it covers
every later fault on that heater until the clear.

**Fix, one of the following.** The controller's call. Option (b) leaves him a silent gap, so with (b) he should hear
about it in his plan-approval message.
- **(a) (my pick).** The hold also ends when the heater switch (or `wanted_entity`, when set) changes to `on` after
  the stop, that is with `last_changed` later than the helper's `last_changed`. A stop then holds while nobody wants
  the heater. Once he, or W-9, switches it on again, the normal idle rules apply. A stale fault with the heater on
  then starts one normal episode on the tick (D48: reboot, clear, off and on), which re-arms the safeguard. The
  change is small:
  - one condition in P1's rewrite option;
  - a test in which he switches the heater on after a stop with OC still `on` (my scratch test, inverted);
  - a battery row that removes the new condition.
- **(b).** Keep the rule, and say it:
  - In §5.6 and §7, say that after a stop, recovery stays off until the fault reads `off`. For over-current, that
    means until the clear button is pressed.
  - Remove "a new trip still starts one" or qualify it.
  - The README's "Stopping an episode" and the `limit` and `dead` texts add "then press {clear button} once the
    cause is fixed, or recovery stays off".

Either way, the amendment's text should state the case above, and RF1 or a new test should pin the chosen behaviour.

### D58 (P2): re-approved

Only a hand edit can change the helper while `try` runs (`mode: single`). A stop during steps 1–3 leaves the heater
as the reboot left it (off, §2.2), and that is what a stop means. A stop during the watch leaves it on and unwritten.
The checks sit before the heater's `off` and before the outcome write, so the short gap between them (D21's ~45-s
exception, already in the README) is unchanged. RF2 and mutation P2 pin it. This is within D55's intent.

### D59 (P6): re-approved

The only change he could see is a key in the helper's history. It makes §5.2 agree with T1 and T32 and keeps D51
true. The longest object stays under 255.

### D60 (P7): re-approved

It is test-only. My `8a477c6` trace stands: after a step-3 failure, R6 sets `tt` = `te`, so the spec's T44 cannot
kill M59, and `notup` can. T44's intent is unchanged.

### D61 (P8): re-approved, judged independently

The controller cannot re-approve its own ruling, so I judged it from the facts:
- D53 was the spec writer's call (review m6), not one of his answers.
- His answer Q2 (decision 2) asks for a message at the limit and when it recovers.
- A2 bounds the messages.
- With `attempt_limit` 1, D53 as written sends "1 faults in the last 24 h. Something keeps tripping it." at the
  first trip of every day. The text is false for one fault, and it duplicates the `limit` message he gets at the
  first failure anyway.

The floor of 2 changes nothing at his default of 3 and only removes messages. Option (b), README only, keeps a
message that A2 exists to prevent. The README row ("at least 2"), R1, §6.2 and D53's note all agree.
`test_p8_a_limit_of_one_repeats_at_the_second_fault` and RF3 pin it, and mutation P8 is killed by both (battery
above).

### a1 (Minor). The amendment's count line

The status line says "Decisions are D1–D61 … tests T1–T44". The plan adds RF1–RF5, the T31 and T14 variants, and
M67, M68 and P8 as plan-only ids. That is fine for a plan, but §17 could say that they exist, so the spec's §8
mutation list is not read as complete.

## The plan fix wave, finding by finding

| Finding | Fixed? | Evidence |
|---|---|---|
| I1 M36 survives T25 | **Yes** | T25 now sets both sensors `on` before setup and reads them in one tick evaluation, `(p, c, due)` = `("wait", "oh", t + 30 + 600)`. Killed by hand (above) and in the battery |
| I2 M60 survives T43 | **Yes** | asserts `(p, c, t0, k)` = `("wait", "oh", t, 1)`. Killed by hand; the old assertion lets the mutant through (above) |
| I3 T20 cannot pass | **Yes** | checks only `"Unexpected error" not in caplog.text`, with a comment citing `script.py:621-622`. Green in the 77 |
| I4 RF3 red at Task 8 | **Yes**, through P8/D61 | RF3 keeps `== ["limit"]` and is green. The new P8 test is green. Mutant P8 is killed (battery) |
| I5 no teardown, blueprint not installed | **Yes** | `recovery` is a yield fixture that turns the automation off; `puck` yields and calls `fake.cancel()`; `hass_config_dir` is overridden; `BLUEPRINT_PATH` = `jmgiaever/hot_tub_heater_recovery.yaml` (conftest lines 28, 168-181, 205-245). The 77 tests pass with **no teardown errors** |
| I6 no implementation code | **Yes** | every Step 3 carries YAML. My mechanical assembly from those steps alone passes 77/77. `fakes.py` and `conftest.py` are whole. `MUTATIONS` has 70 written rows and no placeholder. A grep for `placeholder`, `TODO`, `TBD`, `# …` and "the body is yours" finds only Task 1's skeleton `actions:`, which is real YAML that Task 2 replaces |
| m1 P-calls only in the plan | **Yes** | D57–D61 in the spec's own commit `ff72704`. D57's text has the A1 problem above |
| m2 P4 "the same either way" | **Yes** | P4 now names the dead-node-at-due case and calls the order the safer reading |
| m3 two message branches untested | **Yes** | `test_t31_the_hold_ends_while_dead_after_the_limit` (Task 6) and `test_t14_a_stale_third_attempt_sends_the_limit` (Task 9); M67 and M68 killed (battery) |
| m4 constraints against P6 | **Yes** | "plus `r` after R10 or a cancel (P6, D59)" |
| m5 R10's fault check twice | **Yes** | Task 4's R10 has no `not fault_on`; Task 5's replacement adds it |
| m6 Task 8's reds | **Yes** | every Step 2 now quotes the replay's red list. My replay matches every task's list (table above) |
| m7 `problems_in_list` prose | **Yes** | the docstring and the interface line say what the code checks (an anchor not found; a no-op mutant) |
| m8 deploy Step 5's stop | **Yes** | it reports what is installed and gives Steps 6–8 as commands. Re-disabling the button is named as another whole-entry Z-Wave JS reload, his call |
| m9 README overstates the off | **Yes** | the bullet names both exceptions and points to "Stopping an episode" |

**His standing rules:**
- **Real code in every step**: yes (I6 above).
- **Red, then green**: every task has Step 1 (the tests), Step 2 (run them, with the expected red), Step 3 (the code),
  Step 4 (the run, green), Step 5 (the commit). My replay confirms each red fails first and each green passes (table above).
- **The deploy waits for his explicit go**: Task 13 Step 0 asks one pick-one question on the card, "deploy now" or
  "not yet", and nothing runs before "deploy now", not even the preflight. The go names the session that deploys.
- **The Z-Wave JS reload is named**: the question carries "enabling … reloads the whole Z-Wave JS config entry about
  30 s later … the door lock's included". The rollback also names re-disabling as another reload.

### Plan minors

**p1. P1's rule and its tests follow A1.** Whatever the controller picks for A1 lands in the plan's P1 option
(blueprint line 363 in my assembly: `bare and tid == 'tick' and not fault_on`), in RF1 and in the battery. With (b),
it lands in the README's "Stopping an episode" and the `limit` and `dead` texts, which the tests compare verbatim.

**p2. T12's bound differs from spec T12's text.** The test asserts the attempt within `back + 120` s. Spec T12 says
"same as T11", which is "within 60 s". The plan follows R11 ("the attempt runs at the next tick"). Without a node
status sensor there is no `alive` trigger, so R11 itself waits for a tick, and 120 s is the R-table's answer.
- The plan's provenance note explains it, but neither the spec nor the plan-call list records it.
- One line in the plan calls, or the next spec touch, would do. Behaviour is unchanged.

**p3. Task 13 Step 1 gives no reopen command.** It says to offer him "the reopen through `offer_command`" without
the command. Through GNOME's agent the YubiKey is refused. Since 2026-11-18 the `lav918-1` alias in `~/.ssh/config`
(IdentityAgent none, the sk key, ControlPath `~/.ssh/cm/lav918-d`) is the working route. The step should name the
exact reopen command the deploying session offers, so it does not have to rediscover it. I did not run it.

## Not checked

- **HA 2026.11.1.** I ran only on the repo's pin, 2026.10.4. S2 and S6 at Hytta cover the gap (W-11).
- **The whole-repo suite** (`pytest -q` over all modules). I ran `tests/hot_tub` and `test_32` only. Task 12 Step 3
  runs it on the build branch.
- **Task 12–14 commands.** None were run, because they act on Hytta. I read Step 0's gating, Step 5's stop and the
  rollback.
- **A1's fix.** Neither option is built. My scratch test shows the gap; it does not show a fix.
- **Mutations by hand.** Only M36 and M60. The other 68 rest on the battery's run above.

---

# Round 2: spec amendment 2 (83805bc) and plan fix wave 2 (b572e44)

**Reviewed:**
- spec `83805bcd7f043fe84119abf4686934af8f5f03c1`, the diff `ff72704..83805bc`, spec file only;
- plan `b572e4444c43474bce0666150c01eebbe2e6c251`, the diff `3feb52a..b572e44`, and its section "Re-review fix wave
  2".

The controller ruled option (a) on A1. The rules are as in round 1: read-only on Hytta, the token file not opened,
everything in my scratch directory with the repo venv (HA 2026.10.4), and the heavy runs under the flock.

## Two corrections to round 1 first

1. **My suggested mechanism for A1 was wrong.** I wrote "`last_changed` later than the helper's". The writer's
   pushback holds, and I reproduced it: an HA restart gives the helper a new `last_changed`, and the Z-Wave entities
   get one after it. With that reading, a restart after a stop on a dead node ends the stop, and the dead node is
   told `dead` again. Details below.
2. **In round 1 I missed a second way out of the stop: "no fault reads `on`."** That release came in with
   amendment 1. `unavailable` is not `on`, so a stop also ends at any tick where the fault sensors read
   `unavailable`. An HA restart can produce exactly that (B1).

## Verdicts

| Item | Verdict |
|---|---|
| D57 as amended (83805bc) | **Re-approved with one required change (B1, Important)**. The trigger mechanism is sound, closes A1 and is the right reading of the ruling. But the stop's other release, "no fault reads `on`", still lets a restart end it, against §5.5's new row "A restart does not end that stop". The change is one condition: release when the fault sensors read `off`. I ran it against the whole suite |
| Rest of amendment 2 (§5.5, §5.6, §6.3, §7, §17 a1, §18) | **Re-approved**. Nothing in it goes beyond his answers (decisions 1–5); B1's change touches §5.5's idle row and D57's justification only |
| Plan b572e44 | **approve_with_changes**. A1's tests, A1, A1w, A1r, P9 (p2) and the reopen command (p3) all hold. The change carries B1 into P1's condition, a test and a battery row |

Counts. Amendment 2: Important 1 (B1) · Minor 2 (b2, b3). Plan: B1 again, counted once · Minor 0 new.

## What I ran (round 2)

I rebuilt from the plan text at `b572e44`, with the same assembler as in round 1:
- `git archive b572e44`, then every task's Step 3 followed literally.
- Task 7's three new insert points all found their anchors: after the `unwanted` trigger, after `Read`'s
  `unwanted:`, and after `Read`.
- The blueprint has `rearm_heater` and `rearm_wanted` as triggers and `rearmed` in `Read`.
- P1's condition is `bare and ((tid == 'tick' and not fault_on) or rearmed)`.
- No other rule reads `rearm_*` (I grepped every `tid` use), so the new triggers do nothing outside a bare idle.

| Run | Result |
|---|---|
| `python -m pytest tests/hot_tub -q` | **`81 passed in 144.22s`** |
| `python -m pytest tests/test_32_mutation_check.py -q` | **`16 passed`** |
| `ruff check` (hot_tub, the script, test_32) | **`All checks passed!`** |
| the battery | **`baseline  58 named killers: green`**, then **73 `killed` lines and `all 73 mutations killed`**, exit 0. A1 is killed by `test_a1_switching_the_heater_on_after_a_stop_rearms`, A1w by `test_a1_with_wanted_only_wanted_switched_on_ends_the_stop` and A1r by `test_a1_a_restart_does_not_end_a_stop` |
| per-task replay | Every red and green matches the plan's "Expected (replayed)" lines, counts and test names: 4; 9f/2p, 15; 4f/2p, 21; 8f, 29; 7f/1p, 37; 7f, 44; **12f/7p, 63**; 8f/2p, 73; 2f/2p, 77; 4f, **81** |

**The restart case, both ways, by hand.** I ran `test_a1_a_restart_does_not_end_a_stop`, which simulates the
restart's writes with `force_update=True`. I checked that this really gives a fresh `last_changed`:
`core.py:2457-2459`, `same_state = … and not force_update`.
- **Trigger (the plan):** `1 passed`. The stop holds.
- **Literal reading** (`rearmed` → `is_state(w, 'on') and states[w].last_changed > states[helper_id].last_changed`):
  `1 failed`, with `RESTART {'p': 'dead', …, 'told': ['dead'], …} ['dead', 'dead']`. That is the loop D57 exists to
  stop. The same literal reading passes the A1 test, so both readings close A1's direct case; only the trigger also
  survives a restart.

## B1 (Important). A restart can still end a stop, through "no fault reads `on`"

**Where it happens:**
- HA writes `unavailable` at `EVENT_HOMEASSISTANT_START` for every registered entity that is not yet in the state
  machine (`helpers/entity_registry.py:2827-2837`, `_write_unavailable_states`).
- When Z-Wave JS has not finished loading by then, the heater, the fault sensors and the node status read
  `unavailable` until it does.
- At the cabin, power cuts restart the Pi with HA and zwave-js-ui together. A tick in that window sees `bare`,
  `tid == 'tick'` and `not fault_on`, and P1 rewrites the stop as a normal idle.
- When Z-Wave JS loads, the dead node's switch and its stale fault read `on` again (§2.1: available while dead). The
  `unavailable` → `on` change fires no trigger, and the tick then starts an episode (R1, D48).
- That episode goes `dead` and sends `dead` again. When the node returns, the next attempt switches the heater on
  after his stop.

**Reproduced** (scratch test `test_zz_restart_window.py`, not part of the plan):
- Setup: RF1's setup, then his stop while the node is dead.
- The restart: the helper is re-written, then the heater, OC and the node status are set to `unavailable` for one
  tick (61 s), then back to `on`/`on`/`dead`, followed by 3 h.
- On the plan's blueprint: `in window {'p': 'idle', 'k': 0, …}` (the stop is gone), then `after {'p': 'dead', …,
  'told': ['dead'], …} ['dead', 'dead']`, which is `1 failed`.

**Fix.** Release on faults that read `off`, not on faults that do not read `on`. P1's condition becomes:
`bare and ((tid == 'tick' and is_state(oc_id, 'off') and (oh_id == '' or is_state(oh_id, 'off'))) or rearmed)`.

With that one change:
- My window test passes.
- `tests/hot_tub` gives **`82 passed`** (the 81 and mine), including every A1 test, RF1 and
  `test_a1_after_a_stop_while_dead_the_heater_waits_for_his_on`.
  - That last test still holds because its node returns with the heater `off` and the fault stale `on`. Under the
    fix the stop now holds through the `unavailable` spell instead of ending in it. Nothing runs until his `on`,
    which is what the test asserts.

**What has to change:**
- D57's sentence "a node coming back (`unavailable` → `on`; its faults then read `unavailable`, not `on`, so the stop
  has already ended at a tick)" changes accordingly.
- §5.5's idle row: "no fault reading `on`" becomes "the faults reading `off`".
- The plan gets a test for the window and a battery row (`'off'` → `not on`), and the A1 mutation's anchor is updated.

**He would see the difference only as "the stop holds".** That is D55/D57's purpose, so it is within the
controller's ruling.

## Amendment 2 against his answers and the brief's questions

- **Is the trigger sound?** Yes:
  - `from: "off"` `to: "on"` does not fire on a restart (there is no old state, or `unavailable` → `on`), nor on a
    node's return.
  - It fires for his `on`, and for W-9's `wanted` `on`.
  - Inside an attempt the heater's own `off` → `on` is dropped by `mode: single`.
  - Outside a bare idle `rearmed` matches no rule.
  - One cost: a rearm run holds the single slot for milliseconds, so a fault trigger in the same instant is dropped.
    The tick catches it anyway (T18), as for any missed trip.
- **Does it close A1?** Yes. `test_a1_switching_the_heater_on_after_a_stop_rearms` is my round-1 case inverted: one
  normal episode runs, it holds, and a later trip starts another. Mutation A1 removes the release, and the test
  kills it.
- **Does it keep D57's purpose?** Yes for the restart the plan models, no for a restart with an `unavailable` window
  (B1). After B1's change, yes for both.
- **The residual** (an `on` while HA is down, while the automation is off, or during a run): acceptable.
  - Each case needs his `on` to be the only one and to land in a window he controls or that lasts milliseconds.
  - The stop then lasts until the faults read `off` or the next `off` → `on`.
  - Worth one sentence in the README rather than a question to him (b2).
- **§5.5, §5.6, §7, §18 against decisions 1–5:**
  - Decision 1 ("recover only if the heater was on"; the thermostat decides) is kept: the stop ends only on an `on`.
  - Decisions 2–5 are untouched.
  - §7 now says W-9's `wanted` `off` → `on` ends a stop, which is the W-9 seam he accepted.

**b2 (Minor). Say the residual where he reads it.** Add to the README's "Stopping an episode": "If you switch the
heater on while Home Assistant is down or the automation is off, switch it off and on again once it is back."

**b3 (Minor, for the W-9 era). With *Wanted* set, his own heater `off` → `on` does not end a stop.** Only
`rearm_wanted` counts (A1w pins it). A thermostat that keeps wanting heat through a cold spell never gives an
`off` → `on`, so after his stop and his manual fix, recovery stays off until the thermostat cycles or the faults read
`off`. Accepting either trigger costs nothing: with *Wanted* `off`, the normal idle starts no episode. `wanted_entity`
stays empty at deploy (§9.1), so this can wait for W-9's own review.

## The plan's round-1 minors

- **p2:** recorded as plan call P9, which names R11's tick and the 120-s bound. Fixed.
- **p3:** Task 13 Step 1 now names the exact command (`ssh -fNM -S ~/.ssh/cm/lav918-d -o IdentityAgent=none …
  -i ~/.ssh/id_ed25519_sk giaever-online@192.168.254.254`, offered through `offer_command`). It matches the house's
  recorded working route. I did not run it. Fixed.
- **p1:** P1's rule, RF1 and the README now follow A1. The README says when a stop ends, and
  `test_readme_says_how_to_stop_an_episode` asserts it. B1's change extends this.

## Not checked (round 2)

- **The restart window at Hytta.** I did not check that Z-Wave JS loads after `EVENT_HOMEASSISTANT_START` there:
  reading HA's history needs the token, which I did not open. B1 rests on HA's source and on the harness, not on a
  logged Hytta restart.
- **The B1 fix as a battery row.** I ran the suite on it, not a mutation.
- **HA 2026.11.1, the whole-repo suite, and Tasks 12–14**, as in round 1.

---

# Round 3 (scoped): spec amendment 3 (32e18db) and plan fix wave 3 (352b0c9)

**Reviewed:**
- spec `32e18dbb6c9f3292034485284fdca8d2a8a34433`, the diff `83805bc..32e18db`;
- plan `352b0c9a417617e41dcfcd18978927b6600f5053`, the diff `b572e44..352b0c9`.

Only what changed is reviewed here. The rules are as before: read-only on Hytta, the token not opened, my scratch
directory, the repo venv (HA 2026.10.4), and the heavy runs under the flock.

## Verdicts

| Item | Verdict |
|---|---|
| Amendment 3 | **Re-approved**. D57's tick release is now "the fault sensors read `off`" (over-current `off`, and overheat `off` when set). That is my B1 fix word for word, and §5.5, §5.6 and D57 agree. The b2 residual is stated in D57 and in the README. The b3 note for W-9 is in §7 with no behaviour change. §19 maps the changes. Nothing here goes beyond his decisions 1–5: the change only makes his stop hold through a restart |
| Plan 352b0c9 | **approve**. B1's test, mutation B1 and the updated A1 anchor all hold (below). No new findings |

One consequence that amendment 3 states itself, which I accept: a fault sensor that never reads `off` again
(removed, or stuck `unknown`) holds a stop until his `on`. That fails safe in the direction D55 asks for, and his `on`
still ends it.

## What I ran (round 3)

I rebuilt from the plan text at `352b0c9` with the round-2 assembler.
- The step instructions are unchanged from `b572e44`.
- Only these fenced blocks differ: `test_06_cancel.py`, P1's option, the README section, `test_09_docs.py`, the
  `test_32` append and the battery script.
- The assembled P1 condition is
  `bare and ((tid == 'tick' and is_state(oc_id, 'off') and (oh_id == '' or is_state(oh_id, 'off'))) or rearmed)`.

| Run | Result |
|---|---|
| `python -m pytest tests/hot_tub -q` | **`82 passed`** |
| `python -m pytest tests/test_32_mutation_check.py -q` | **`16 passed`** (its anchor check covers the new A1 anchor `" or rearmed) }}"` and B1's) |
| `ruff check` (hot_tub, the script, test_32) | **`All checks passed!`** |
| the battery | **`baseline  59 named killers: green`**, then **74 `killed` lines and `all 74 mutations killed`**, exit 0. B1 is killed by `test_b1_a_restart_with_an_unavailable_window_does_not_end_a_stop`, and A1 (new anchor) by `test_a1_switching_the_heater_on_after_a_stop_rearms` |
| Task 7 red (test_06 on the blueprint after Task 6), then green | `12 failed, 8 passed`, then `64 passed`. Both match the plan's Expected lines. The B1 test is among the early passes, as the restart test is: nothing ends a stop before Task 7, and mutation B1 is its proof |
| B1 by hand (`'off'` → `not fault_on`) | **Both** `test_b1_…` and the strengthened `test_a1_after_a_stop_while_dead_the_heater_waits_for_his_on` fail |

**The tests.**
- `test_b1_…` is my round-2 scratch test with one more assertion: the stop must still hold inside the 61-s window,
  not only after it. That makes it slightly stronger than mine.
- `test_a1_after_a_stop_while_dead_…` now asserts that the stop holds through the node's `unavailable` spell (the
  helper is `{"p":"idle"}` exact). The README's residual sentence ("switch it off and on again once it is back") is
  asserted by `test_09_docs.py`.

## Not checked (round 3)

- No full per-task replay this round; I replayed Task 7 only, since that is where the code changed.
- I did not check the Hytta restart timing (round 2's caveat stands).
- HA 2026.11.1, the whole-repo suite and Tasks 12–14 were not run.
