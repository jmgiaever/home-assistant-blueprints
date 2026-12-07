# Whole-branch review: W-8 hot tub heater recovery (1d424d6)

**Reviewed:** `feat/w8-hot-tub-recovery` at `1d424d64802bf6b41d7dc12ac8bc6c25621fbeed`, the diff `master...1d424d6`
(`master` = `ec2ddb0`, already an ancestor, so there was nothing to merge in). The built files are
`automation/hot_tub_heater_recovery.yaml`, `tests/hot_tub/*` (82 tests), `scripts/mutation_check_hot_tub.py` (74
mutants), three tests added to `tests/test_32_mutation_check.py` and a README section. I checked them against the
approved spec `docs/superpowers/specs/2026-12-05-hot-tub-heater-recovery-design.md` (draft 4 with amendments 1–3:
D1–D61, R1–R13, T1–T44) and the plan `docs/superpowers/plans/2026-12-05-hot-tub-heater-recovery.md` (Tasks 1–12;
Tasks 13 and 14, the deploy and the acceptance, are not built). `yaml:N` means
`automation/hot_tub_heater_recovery.yaml` line N at `1d424d6`, and "spec line N" means a line of the spec file.

**Reviewer:** an independent subagent. I wrote none of the spec, the plan or the build.

**Rules kept:**
- No network call went to the cabin (`lav918-1.kgv14.dev`, `192.168.254.254`). I opened no token or `*.oauth` file.
  Nothing was pushed.
- I did not touch `.worktrees/w8-build`. Everything ran in `.worktrees/w8-branch-review-scratch`, detached at
  `1d424d6`, and in two `git archive` copies of `1d424d6` in my scratchpad (`exp` for probes, `mut` for my mutants).
  The scratch worktree was removed at the end.
- Outside the repo, I made four `gh search prs` calls on `home-assistant/core` to date two features for the
  min_version check (one failed on an unknown `--json` field). No private data went into them.
- The only repo file I changed is this report.

## Verdict: approve_with_changes

The build is faithful to the approved spec, and its tests are strong:
- **Runs:** `82 passed` on HA 2026.10.4 and `82 passed` on 2026.11.1. The whole repo suite gives `609 passed`
  (82 and 3 new, plus 524: `master`'s count in the W-12 review; I did not re-run `master`). The battery gives `all 74 mutations killed`. `test_32` gives `16 passed`. `ruff check .` is
  clean.
- **My mutants:** 5 of the 10 that are not in the battery are killed by the suite. I wrote one test for each of the 5
  survivors; each passes on the blueprint and kills its mutant.
- **Templates:** an unknown, unavailable or missing entity, an empty optional input and the T19 corpus do not raise.
  One malformed hand edit does (m2).
- **Outside the feature:** only additions (a README section, one Development line, three tests appended to
  `test_32`) and a new script. Nothing existing changed.

What needs changing before merge-out. Most of these are gaps in the spec's own rules, and the build implements those
rules faithfully. I reproduced each one on the harness unless I say otherwise:
- **Five Important.** Four of them switch the heater on, or reboot the puck, when the spec's goals say it must not:
  - I1: an unclean shutdown loses up to 15 min of helper writes, including his cancel and his hand stop. The next
    attempt then switches the heater on. Not reproduced: the evidence is HA's source.
  - I2: a hand stop written after an R6d `dead` lasts one tick. When the node comes back still latched, a new episode
    switches the heater off and on, with no message.
  - I3: after R6d, R11 resumes at once, so the R9 schedule is skipped. After the limit, a flapping node got 5
    reboots in 12.5 min instead of one an hour.
  - I4: an overheat reported while the episode is `dead` gets no 10-min cool-off. The heater was switched on 73 s
    after the overheat.
  - I5 is the opposite case: a puck whose power comes back while it is `dead`, with its entities still available,
    reports its relay `off`. That cancels the episode. The heater stays off, and he gets "switched off, so recovery
    has stopped".
- **Six Minor:**
  - m1: his `off` after a reload mid-attempt is ignored, and the next attempt switches the heater on.
  - m2: a hand-written `told` that is `null`, a number or a bool wedges every run in a template error.
  - m3: a *Wanted* that reads `unavailable` at step 4 does not stop the `turn_on`.
  - m4: `due is number` accepts a JSON `true`. I judge it harmless.
  - m5: five one-token safety slips survive the suite. A test is given for each.
  - m6: small text and README gaps.

I3 and I4 have a small code fix plus a one-line amendment to R11 (and R5b). I1 has a small code fix plus a note in
§2.5. I2 and I5 need the controller's ruling, because each trades one anti-goal against another (A1 against G1).

Counts: **Critical 0 · Important 5 · Minor 6.**

## What I ran, and what came out

All runs used the repo venv (`.venv` of the main checkout: HA 2026.10.4, pytest-homeassistant-custom-component
0.13.375, ruff 0.16.8) from the scratch worktree root, unless marked 2026.11.1. Items 1–6, 8 and 9 ran under
`flock -w 3600 /tmp/claude-1000/chim-suites.lock`, each with its own acquisition, on 2026-12-07 between 09:47 and
10:19 CET. The probes (item 7) are one module of about 8 s. I ran it without the lock, as the plan does for a single
module. The final run is quoted. An earlier run had PROBE-OH2's last assert the other way round, which is how
I found that its order keeps the 10 min.

| # | Check | Result |
|---|---|---|
| 1 | `ruff check .` | `All checks passed!`, exit 0 |
| 2 | `pytest -q -p no:cacheprovider tests/hot_tub`, HA 2026.10.4 | `82 passed in 96.56s (0:01:36)`, exit 0 |
| 3 | `pytest -q -p no:cacheprovider tests/test_32_mutation_check.py` | `16 passed in 0.37s`, exit 0 |
| 4 | The whole repo suite, `pytest -q -p no:cacheprovider` | `609 passed in 265.93s (0:04:25)`, exit 0 |
| 5 | `python scripts/mutation_check_hot_tub.py` (each mutant against its named killers only; baseline first) | `baseline  59 named killers: green`, 74 lines `killed`, then `all 74 mutations killed`, exit 0 (it ended 10:16:41) |
| 6 | My 10 mutants X1–X10, each against the **whole** `tests/hot_tub` (`-x`) | 5 `KILLED`, 5 `SURVIVED`. The table is in "Mutation check" below |
| 7 | Probes (`test_99_review.py`, on the `exp` copy; it asserts what the blueprint **does** and prints the numbers) | `10 passed in 8.22s`. The printed lines are quoted in the findings |
| 8 | Killer tests k3, k4, k5, k8 and k9 (`test_98_killers.py`), first unmutated, then each against its mutant | unmutated `5 passed in 1.53s`; with X3, X4, X5, X8 and X9 applied, each named killer gives `1 failed, 4 deselected` (rc 1): all five killed |
| 9 | `tests/hot_tub` on HA **2026.11.1**. The W-8 plan has no recipe for this, so I used W-12's (plan Task 5 Step 5, the W-10 recipe) verbatim, except that the base directory is my scratchpad and the suite is `tests/hot_tub` | `shimmed …/common.py`, `2026.11.1`, `82 passed, 1 warning in 83.58s (0:01:23)`, `pytest EXIT 0`. The warning is `PytestAssertRewriteWarning … anyio`, as W-12's recipe says. The throwaway venv was removed (`rm -r`) |

## Findings

### I1 (Important): an unclean shutdown loses up to 15 min of helper writes, including a cancel or his stop

**Where:** every Write (`yaml:489-504`, `yaml:735-750`), and his own write of `{"p":"idle"}` (§5.6). The spec relies
on `RestoreEntity` for G4 and A5 (§2.5, §4, §5.5). It never says when the restore store is written.

**Evidence (HA 2026.10.4 source, not reproduced on the harness):**
- `helpers/restore_state.py:30`: `STATE_DUMP_INTERVAL = timedelta(minutes=15)`.
- `:234-262`: the store is written once at start, then every 15 min, and at `EVENT_HOMEASSISTANT_STOP`. Nothing writes
  it on a state change.
- `components/input_text/__init__.py:243-254`: the helper restores from that store.
- A power cut, or a crash, runs no stop handler. The helper then comes back as it was at the last 15-min dump.
- The spec names the cabin's restarts as the reason for approach A: "the fuse on 5 Dec, the brown-out in November"
  (§4).

**Failure scenario:**
1. After the `limit` message, he switches the heater off. R5 writes a cancelled idle. Or he writes his stop.
2. Within 15 minutes, the cabin's power drops and takes HA with it.
3. At boot the helper restores the older `wait` episode.
4. When power is back, the first tick past `due` runs an attempt and switches the heater on. That is anti-goal A1.
5. The same loss also explains smaller symptoms:
   - a lost `told` sends a second `limit` message;
   - a lost R10 sends a second `recovered` message.

**Fix options:**
- Call `homeassistant.save_persistent_states` with `continue_on_error` after the Write.
  - It exists on 2026.10.4: `components/homeassistant/__init__.py:114-116, 182`, `services.yaml:60`.
  - Writes are a handful per episode, so the cost is small.
  - If writing the store on every transition seems too much, call it at least for the writes that end an episode or
    change `told`.
- For his stop, the blueprint writes nothing until a release, so it needs one of these:
  - a line in the README and in the stop hint ("then run `homeassistant.save_persistent_states`");
  - or one save at the first tick that sees a bare idle. That needs a marker, so that it is not done every minute.
- Add a note in §2.5. The README's "Restart-proof" holds only for a clean restart.

### I2 (Important): a hand stop after an R6d `dead` lasts one tick; a still-latched device restarts recovery

**Where:**
- `yaml:576-584`: step 2's clear idles HA's fault copies locally. It works while the node is dead (§2.1, plan P5).
- `yaml:371-377`: P1 releases a bare idle at the first tick at which the faults read `off`.
- `yaml:386-401`: R1's trigger path starts an episode from any fault `off` → `on`, with the heater's stale `on` as
  *wanted*.

**Why:** D57 releases a stop "when the fault sensors read `off`", meaning the fault is over. After R6d they read `off`
for a different reason: the attempt's own local clear idled them, and no report came from the device. The stop is
therefore released at the next tick. If the node comes back without a power cycle, the device still holds its latch
and repeats it every 30 s (§2.2). HA's copy then goes `off` → `on`, which R1 takes as a new trip. This is the case D55
and the `dead` text's stop hint exist for: "A dead node cannot report the off that R5 needs …" (§5.6). It is the same
class as re-review B1, where a state that is not the device's (there: `unavailable`) ended a stop. B1 was rated
Important.

**Failure scenario:**
1. The node dies at attempt 1's first command (T30's case; on 4–5 Dec the node was dead while the heater ran, §2.4).
2. R6d sends `dead`. Following the message, he sets the helper to `{"p":"idle"}`.
3. The radio path recovers and the latched over-current arrives.
4. A new episode runs: reboot, clear, heater off and on. *n* is back at 0 and `told` is `[]`, so he is told nothing.

**Evidence:** PROBE-STOP. In it, `puck.alive()` is followed by `puck.trip(OC)` to model the re-sent latch:
`after the stop the helper read {'p': 'idle', 'k': 0, 'k0': 1790172240}; then {'p': 'probe', 'n': 1, …, 'r': 'held',
'told': [], …}; switch-ons after the stop 1; messages ['dead']`. The suite cannot see this:
`FakePuck.alive()` always models a power cycle and ends every latch (`tests/hot_tub/fakes.py:327-336`).

**It depends on** whether the node comes back by radio (the latch is held) or after a power cut (the latch is gone).
§2.4 has both kinds.

**Fix:** this needs a ruling. Options:
- (a) A stop written while the node is unreachable holds until rearm only. The tick release and R1's trigger path
  both stay blocked until he (or W-9) switches the heater on.
- (b) Accept it, and change the `dead` text and the README to say so: if the device comes back still in fault,
  recovery starts again, so switch the heater off once it answers.

### I3 (Important): after R6d, R11 resumes at once, so the R9 schedule (hourly after the limit) is skipped

**Where:** `yaml:713-722` (R6d writes `due=0`) and `yaml:471-477` (R11 writes `due=now_ts`). The spec says the same
(spec line 254: R6d "*n* stays counted"; line 261: R11 "`due` = now").

**Why:** resuming at once is right after R4, because that attempt was due anyway. It is wrong after R6d. That attempt
has already run and failed, and R9's pause for failure *n* is never applied. With a node that flaps, the puck is
rebooted as often as it flaps. That breaks A3 ("retries faster than the schedule") and §1 ("It hammers a puck that is
dead on the network"). It is silent: `dead` is sent once and `limit` was already told.

**Failure scenario:**
1. After the limit (attempts are hourly), each attempt's first command fails, and zwave-js marks the node dead (R6d).
2. The node is heard again a minute later. R11 runs, and the next tick reboots the puck again.
3. This repeats as long as the node flaps.

**Evidence:** PROBE-FLAP: `5 reboot attempts in 12.5 min after the limit (slow_retry 60 min); n = 8; messages ['dead']`.

**Fix:**
- R6d writes `due = now + fail_delay` (R9 for failure *n*) instead of 0, and R11 writes `due = max(now, s.due)`.
- R4's `due` is already ≤ now, so T11 and T12 are unchanged. T30 still holds: the next attempt comes `quick_retry`
  later.
- Amend R6d/R11 and D19 to match. Add PROBE-FLAP as a test, and a mutant that puts back `due=now_ts`.

### I4 (Important): an overheat reported while the episode is `dead` gets no 10-min cool-off

**Where:**
- `yaml:402-411`: R5b postpones `due` only `if (oh and s.p == 'wait')`.
- `yaml:471-477`: R11 writes `due=now_ts` whatever `c` and `tt` say.
- `yaml:412-417`: R3 reads neither the overheat sensor nor `c`/`tt`.

The spec says the same (spec line 252: "in `wait`"; line 261). It contradicts G3, D26 and his Q1.a1 ("Overheat
recovers too, but its first attempt waits 10 minutes").

**Failure scenario:**
1. The episode is in `dead`.
2. The puck overheats, and its report reaches HA. R5b sets `c` = `oh` and `tt` = now. `due` stays 0.
3. The node status goes `alive`, or the next tick finds it reachable. R11 sets `due` = now.
4. The next tick runs the attempt: reboot, clear (the heat-alarm idle button clears HA's copy), and the 35-s check.
   The check passes unless the puck re-sends a held overheat (V6 is unknown).
5. The heater is switched off and on about a minute after the overheat.

**Evidence:**
- PROBE-OH (overheat, then `alive`): `heater switched on 73 s after the overheat; helper {'p': 'try', 'n': 2, …,
  'c': 'oh', 'tt': 1790172035, 'st': 1790172060, …}`.
- PROBE-OH2 (`alive`, then the overheat): both runs ran, and the attempt came 673 s after, so this order keeps the 10
  min.
- Two cases give PROBE-OH's outcome but were not reproduced:
  - with PROBE-OH2's order, the overheat trigger is dropped by `mode: single` while the `alive` run is still busy
    (the harness's synchronous fake cannot race it);
  - an overheat that comes back `unavailable → on`, so no trigger fires (D35).

**Bound:** D45 holds. The puck's own protection opens the relay, so the harm is an early reboot and `on`, not a relay
held closed in an overheat. The path needs an overheat, which has never been seen in 30 days.

**Fix:**
- R11 writes `due = max(now, tt + cool_oh_s) if c == 'oh' else now`. Combined with I3's fix, that is
  `max(now, s.due, …)`.
- Amend R5b/R11 (D36). Add a test: T28's overheat case started from `dead`.

### I5 (Important): a power return in `dead` reports the relay `off`, which cancels the episode and leaves the heater off

**Where:** rule 2 (`yaml:321-346`) and R5 (`yaml:378-385`). In `dead`, an `on` → `off` that is not an own `off` and
has no fault within 10 s is a cancel.

**Why:** two parts of the spec disagree:
- §5.5's last row and D35 promise that a node coming back after a power cut "neither trips nor cancels; inside an
  episode the attempt restores the heater". That holds only for `unavailable → off`, i.e. a driver restart.
- §2.1 says the entities **stay available** while the node is dead (4–5 Dec). So a puck that loses power and comes
  back reports its relay as `on` → `off` from a stale `on`. It does report its relay after a restart: on 1 Dec it
  reported `off` 7 s after the reboot write (§2.2, 23:48:26.6).
- D42 accepted "a device-originated `off` with no fault cancels" as a known limit. Its reason was a relay that
  refuses the `on`, "unlikely there" because of Supervision. Supervision does not make this case unlikely, and this
  is the cold-spell case the blueprint exists for (§1).

**Failure scenario:**
1. The puck's power is cut mid-episode (as on 5 Dec), and the node goes `dead`.
2. Power returns. The puck reports its power-failure state, `off`.
3. The episode is cancelled. He gets "switched off, so recovery has stopped", which is wrong: nobody switched it off.
   The heater stays off. In `wait`, before anything was told, the cancel is silent.

**Evidence:** PROBE-POWER: `helper {'p': 'idle', 'r': 'cancel', 'k': 1, …}; heater off; messages ['dead', 'stop']`.
T27 and T31 cover only `unavailable → off`.

**Depends on** the puck's power-failure setting and on whether it reports its state after a power cut. I did not verify
either.

**Fix:** this needs a ruling. Options:
- (a) In `dead`, an `on` → `off` counts as the node's return (R11), and the attempt restores the heater. §5.6 already
  says a dead node cannot report his `off`. The cost is his `off` sent in the seconds between the node's return and R11.
- (b) Keep the behaviour, and correct §5.5/D35 and the `stop` text ("… was switched off or lost power, so recovery has
  stopped").

### m1 (Minor): his `off` after a reload or restart mid-attempt is ignored, and the next attempt switches the heater on

**Where:** rule 2 handles `wait`, `probe` and `dead` only (`yaml:324`). No rule takes `tid == 'off'` in `try`.

**Why:** with `mode: single`, a run that reads `p` = `try` can only exist after the attempt's own run has died (a
reload, a restart, or the automation turned off and on). D21's known gap covers an `off` "while HA is down or
reloading". This one comes *after* the reload: the trigger fires, and the run ignores it.

**Evidence:** PROBE-STALE (a reload during the watch, his `off` 5 s later): `heater switched on again [283.0] s after
his off; helper {'p': 'probe', 'n': 2, …}`.

**Fix:** let rule 2 also take `try`. The own-`off` grace also needs a reference for the reboot's late `off` (for
example `st` + `reboot_settle` + 10 s). Add PROBE-STALE as a test. The README's "two exceptions" become three.

### m2 (Minor): a `told` that is `null`, a number or a bool wedges every run in a template error

**Where:** `yaml:297`, `'told': d.get('told', []) | list`. `usable` (`yaml:290-292`) does not check `told`. A hand
edit such as `{"p":"idle","told":null}` (or `5`, or `true`) makes the Read step raise
`TypeError: 'NoneType' object is not iterable` on every run, ticks included. Recovery is off until the helper is fixed
by hand. D4 says a hand edit "must not wedge the automation in a template error".

**Evidence:** PROBE-NULL: `helper {"p":"idle","k":0,"k0":0,"told":null}; calls []; 14 ERROR lines` in 6 minutes,
with a real trip in between: no episode, and two ERROR lines a minute.

**Fix:** coerce `told` (a list of strings, otherwise `[]`), or require it in `usable`. Add the value to T19's corpus.

### m3 (Minor): step 4 switches the heater on while *Wanted* reads `unavailable` or `unknown`

**Where:** `yaml:602` cancels only on `is_state(wanted_id, 'off')`. §5.1 says *wanted* is "that entity reads `on`,
read again … before the attempt's only `turn_on`". R3 does require `on` (`yaml:417`), but step 4 does not.

**Evidence:** PROBE-WANTED (*Wanted* set to `unavailable` 20 s into the attempt): `switch-ons 1; helper {'p':
'probe', …}`.

**Impact:** none at Hytta now, because *Wanted* stays empty until W-9 (§9.1). It matters for W-9's thermostat.

**Fix:** at step 4, do not switch on unless *Wanted* reads `on`. Either cancel, or fail the attempt without the
`turn_on`; that is a ruling for W-9's seam.

### m4 (Minor, judged harmless): `due is number` accepts a JSON `true` or `false`

**Where:** `yaml:292`. Jinja's `number` test is `isinstance(value, Number)`, and a bool is a Number. `jinja2/tests.py`
says so (`:121`, `:130`, `:162-164`). `{"p":"wait","due":true}` is therefore usable, and `| int(0)` makes `due` 1.

**Judgement: harmless.**
- Only a hand edit can write a JSON bool; the blueprint writes integers.
- The result is exactly that of a hand-written `{"p":"wait","due":0}`, which RF4 pins as intended. PROBE-TRUE and
  PROBE-ZERO print the same helper (`p` `try`, `n` 1, no warning, one attempt).
- It raises no template error.

It is a literal deviation from §5.2 ("a numeric `due`"). If wanted, the fix is
`parsed.get('due') is number and parsed.get('due') is not boolean`, with `true` added to T19's corpus.

### m5 (Minor): five one-token safety slips survive the whole suite

These are X3, X4, X5, X8 and X9 in the table below. Each guards an anti-goal:
- **X3** (the overheat pause): when both faults read `on` at the attempt's outcome, over-current wins, and the next
  attempt comes after 1 min instead of 10.
- **X4** (the overheat pause): past the limit, an overheat failure retries every `cooloff_overheat` (10 min) instead
  of `max(slow_retry, cooloff_overheat)` (60 min).
- **X5** (the hand stop): the stop releases when over-current reads `off` while overheat still reads `on`.
- **X8** (the *Wanted* gate): R3 attempts while *Wanted* is `unavailable`.
- **X9** (the hourly retry): past the limit, a trip in the probe retries after `backoff` instead of `slow_retry`. T10b
  checks only `n ≥ 5` and one `limit` message.

The tests k3, k4, k5, k8 and k9 (code at the end) pass on the blueprint and kill their mutants (run item 8).
Add them, and add X3–X5, X8 and X9 to the battery with those killers.

### m6 (Minor): text and documentation gaps

- **The helper-guard notification is never dismissed.** The guard (`yaml:269-282`) creates
  `hot_tub_recovery_…_helper`, and nothing dismisses it once the helper is fixed. D40 does not ask for a dismiss, so
  this is a nit.
- **The README overstates two claims:**
  - "Restart-proof" holds only for a clean restart (I1).
  - "Switching the heater off ends the episode, with two exceptions" leaves out the stale `try` (m1) and the power
    return (I5).
- **The W-8 plan has no 2026.11.1 run of `tests/hot_tub`.** §2.5 accepts that ("S2 and S6 check it on Hytta"). Run
  item 9 fills the gap with `82 passed`.

## Mutation check (my mutants, not in the battery)

Each mutant was applied to a `git archive` copy of `1d424d6`. I asserted the anchor count, then ran the **whole**
`tests/hot_tub` with `-x`; the first failing test is named.

| # | Mutant | Area | Result |
|---|---|---|---|
| X1 | `cool_oh_s` read in seconds, not minutes (`cooloff_overheat \| int`) | overheat cool-off | **KILLED** by `test_02_start.py::test_t25_overheat_wins_when_both_read_on` (1 failed, 18 passed) |
| X2 | R5b keeps `c` = `oh` but no longer postpones `due` | overheat cool-off | **KILLED** by `test_02_start.py::test_t28_trips_during_wait` |
| X3 | Outcome `c_fail`: over-current wins when both read `on` | overheat cool-off | **SURVIVED** (82 passed); killed by k3 |
| X4 | `[base, cool_oh_s] \| max` → `cool_oh_s` for an overheat (both copies) | overheat + hourly | **SURVIVED** (82 passed); killed by k4 |
| X5 | P1 release ignores the overheat sensor | hand-stop release | **SURVIVED** (82 passed); killed by k5 |
| X6 | `rearm_heater` without `from: "off"` (`unavailable → on` ends a stop) | hand-stop release | **KILLED** by `test_06_cancel.py::test_b1_a_restart_with_an_unavailable_window_does_not_end_a_stop` |
| X7 | Without *Wanted*, `wanted_tick` is `true` (the tick path ignores the heater) | wanted gate | **KILLED** by `test_01_helper.py::test_rf5_a_missing_heater_switch_is_quiet` (first under `-x`) |
| X8 | R3: `wanted_tick` → `not unwanted` (*Wanted* `unavailable` counts) | wanted gate | **SURVIVED** (82 passed); killed by k8 |
| X9 | R8 past the limit uses `backoff` instead of `fail_delay` | hourly retry | **SURVIVED** (82 passed); killed by k9 |
| X10 | The outcome's `slow_s if n_fail >= limit` → `backoff_s` (outcome copy only) | hourly retry | **KILLED** by `test_04_schedule.py::test_t5_one_limit_message_then_hourly` |

The battery's own 74 mutants are not repeated here. Run item 5 has its result.

## README and min_version

**The inputs table matches the blueprint.** All 19 inputs are listed, with the same names and the same defaults:
- 60 s and 10 min (the two cool-offs);
- 10 s, 3 s and 60 s (reboot settle, off/on gap, watch);
- 60 min, 1 min and 10 min (hold window, quick retry, back-off);
- 3 (attempt limit) and 60 min (slow retry);
- `[]` ("none") for the optional inputs.

**The prose matches too:**
- the sequence and the timings;
- the "at least 2" floor of the repeat message (D61);
- the helper rule (max length 255, no initial value);
- D57's release ("until the heater (or *Wanted*) is switched on again, or until the fault sensors read off");
- the b2 residual;
- the `r` codes;
- the Development line.

`test_09_docs.py` pins the badge, the stop text and the input names. The only text issues are those in m6.

**min_version `2026.10.0`, and the README's "2026.10 or newer", hold for everything the blueprint relies on:**

| Relied on | Available since | Checked how |
|---|---|---|
| `variables` action assigning to outer scopes (the plan's note, `helpers/script_variables.py:112-122`) | HA PR #141114, "Make variables action not restricted to local scopes", merged 2025-03-23 (2025.4) | `gh search prs` |
| `from_json(default=…)` (`yaml:289`) | HA PR #146211, "Add default to from_json", merged 2025-06-24 (2025.7) | `gh search prs` |
| `triggers:`/`actions:`/`- trigger:` keys, input sections with `collapsed`, `sequence` action, `stop` with `error`, `continue_on_error`, `action` selector, `time_pattern`, `input_text` restore, the `max` attribute | 2024 or earlier (from memory, not looked up) | present and exercised in 2026.10.4 by the suite |
| Behaviour differing between 2026.10 and 2026.11 (action-level `enabled:` templates, D41; the `visible:` input key, §11) | not used | `test_t26` asserts no `visible:`; grep finds no `enabled:` |

The blueprint is tested on 2026.10.4 and, in run item 9, on 2026.11.1. It is not tested on 2026.10.0–.3, which are
patch releases.

## Changes outside the feature

`git diff master 1d424d6 --stat` lists 19 files with 7763 insertions and **no deletions**. Outside `tests/hot_tub`,
the blueprint and `docs/`, three files change:
- **`README.md` (+62):** one new section placed before `## Development`, and one line added to Development
  (`uv run python scripts/mutation_check_hot_tub.py`). Nothing existing is edited.
- **`tests/test_32_mutation_check.py` (+27):** appended only. It loads the new script and checks three things: the
  ids, the anchors, and that the named killers exist. `scripts/mutation_check.py` is reused unchanged.
- **`scripts/mutation_check_hot_tub.py`:** new.

Nothing harmful. The whole repo suite passes (`609 passed`), so the new package `tests/hot_tub/` (with its own
`conftest.py`, which overrides `hass_config_dir` and `clock`) does not disturb the other suites.

## Checked, no finding

- **Helper guard (D40):**
  - missing, `unavailable` or `max` < 255 → the fixed-id notification, no device call, no log line (T35, T36;
    battery M50, M52);
  - a read-back after both Writes, compared inside one template.
- **Unusable helper (D4, R13):**
  - the T19 corpus falls back to idle with one warning (M30, M61);
  - a bare `{"p":"idle"}` is usable;
  - `k`/`k0` missing means 0 and now.
- **Templates on unknown, unavailable or missing values:**
  - a missing heater switch is quiet (RF5);
  - `states[heater_id].last_changed` is read only after `is_state(…, 'off')`, so the short-circuit guards it;
  - the empty optional inputs normalise to `''` or `[]` (T22, M33, M62);
  - a node status that reads `unknown` or `unavailable` counts as reachable, which is D18 as written.
- **Mode and loops:**
  - `mode: single`, `max_exceeded: silent` (T24, M35);
  - every wait and delay is bounded (`trip_grace`, `watch`, the fixed delays), so no wait can hold the automation.
    I did not check a service call that never returns, for example a hanging notify action;
  - no restart loop: R12 counts a cut-off attempt as a failure, and the schedule applies (T14).
- **Message bounds:**
  - `limit` and `dead` are sent once each through `told`;
  - `stop` and `recovered` are sent once, at the episode's end;
  - `repeat` is sent only when `k` equals the threshold (T5, T11, T42, M8, M18, M64).
- **Order (D43):** helper write → persistent notification → `notify_actions` last (T38, M51, M66). A notify that
  raises `ServiceNotFound` cannot skip an attempt, because no event-bearing transition sets `go`.
- **Restart and reload per §5.5 rows:**
  - `wait` (T13, via HA's own `RestoreStateData` load);
  - `try` (T14, R12);
  - `probe` (T29, T31);
  - `dead` (T11, T12);
  - the `from:` filters (T27, M40, M41).
  I1 is the exception: it concerns the restore store's timing, not these rules.
- **The hand stop (D57):**
  - holds through a restart (A1r), the `unavailable` window (B1) and a stale fault while dead (RF1);
  - ends on the heater's (or *Wanted*'s) `off` → `on` (A1, A1w);
  - a hand edit during an attempt wins (P2, RF2).
  I2 is the gap.
- **The *Wanted* gate:**
  - R1's trigger and tick paths;
  - R5 in `wait`, `probe` and `dead`, by trigger or by tick;
  - R3 and step 4's `off` check (T17, T33, M27, M28, M48, M54).
  m3 and X8 are the gaps.
- **The hourly retry after the limit:**
  - R6 (T5);
  - R12 (`test_t14_a_stale_third_attempt_sends_the_limit`);
  - a limit of 1 (RF3, P8).
  I3 and X9 are the gaps.
- **The overheat cool-off:**
  - R1 (T8, X1);
  - R5b in `wait` (T28, X2);
  - R9's floor (T23);
  - cause precedence at Read (T25, M36).
  I4, X3 and X4 are the gaps.
- **A4:** the 35-s latch check blocks the `turn_on` (T9, T37, M15, M53).
- **A6:** the fresh `on` and reachability (T30, T31, M45, M46).
- **The 255 limit:** `told` ⊆ {`limit`, `dead`} because `stop` is never stored, so the object stays well under it.
  *n* grows by one an hour, which adds digits, not keys.
- **T9's ordering:** the step-3 fault leaves the heater untouched, and step 4's `P2` check precedes every heater
  command.
- **The `due is number` question:** judged in m4.

## Test code (for the fix wave)

The killers (`tests/hot_tub/test_98_killers.py` in my copy). They pass on `1d424d6`; each kills its X-mutant:

```python
"""W-8 branch review: one test per reviewer mutant that survives tests/hot_tub (not part of the branch)."""

from homeassistant.core import HomeAssistant

from .conftest import WANTED, episode, helper, set_helper, settle, starts, switch_ons, trip
from .fakes import OC, OH, FakePuck


async def test_k3_both_faults_in_the_watch_use_the_overheat_pause(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                                                  recovery) -> None:
    await recovery()
    await trip(puck)
    await clock.until(lambda: switch_ons(puck), 200, "the switch-on")
    await clock.advance(20)
    puck.trip(OC)                                               # the watch sees over-current first …
    puck.trip(OH)                                               # … and overheat reads on at the outcome
    await settle()
    await clock.until(lambda: helper(hass)["p"] == "wait", 30, "the failure")
    state = helper(hass)
    assert (state["c"], state["due"] - state["te"]) == ("oh", 600)


async def test_k4_an_overheat_failure_past_the_limit_waits_slow_retry(hass: HomeAssistant, puck: FakePuck, seen,
                                                                       clock, recovery) -> None:
    await recovery()
    now = int(clock.now())
    await set_helper(hass, episode(n=3, due=now, c="oh", told=["limit"], tt=now - 3700, te=now - 3600, r="trip"))
    puck.trip_on_switch_on(1, sensor=OH)
    await clock.until(lambda: helper(hass)["p"] == "wait" and helper(hass)["n"] == 4, 300, "failure 4")
    state = helper(hass)
    assert (state["r"], state["c"], state["due"] - state["te"]) == ("trip", "oh", 3600)


async def test_k5_a_stop_holds_while_the_overheat_reads_on(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                                           recovery) -> None:
    await recovery(helper_value='{"p":"idle"}', initial={OH: "on"})
    await clock.advance(600)
    assert helper(hass) == {"p": "idle"} and puck.calls == []


async def test_k8_no_attempt_while_wanted_is_unavailable(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                                         recovery) -> None:
    await recovery(wanted_entity=WANTED)
    await trip(puck)
    await clock.advance(30)
    hass.states.async_set(WANTED, "unavailable")
    await clock.advance(300)
    assert starts(puck) == [] and helper(hass)["p"] == "wait"


async def test_k9_a_trip_in_the_probe_past_the_limit_waits_slow_retry(hass: HomeAssistant, puck: FakePuck, seen,
                                                                     clock, recovery) -> None:
    await recovery()
    now = int(clock.now())
    await set_helper(hass, episode(p="probe", n=4, due=now + 3000, st=now - 600, te=now - 500, r="held",
                                   told=["limit"]))
    await trip(puck)
    state = helper(hass)
    assert (state["p"], state["r"], state["due"] - state["tt"]) == ("wait", "trip", 3600)
```

The probes (`tests/hot_tub/test_99_review.py` in my copy). They assert what `1d424d6` does, so a fix turns
PROBE-OH, -FLAP, -STALE, -NULL, -STOP, -WANTED and -POWER red; turn their final asserts around and they become the
fix wave's tests:

```python
"""W-8 whole-branch review (reviewer's probes, not part of the branch). Each test asserts what the blueprint at
1d424d6 DOES, and prints the numbers; a passing test here documents the behaviour, it does not endorse it."""

import logging

from homeassistant.core import HomeAssistant

from .conftest import (WANTED, episode, events, helper, loud, reload_automation, set_helper, settle, starts,
                       switch_ons, trip)
from .fakes import HEATER, NODE, OC, OH, FakePuck


async def test_probe_overheat_while_dead_skips_the_10_min_cool_off(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                                                   recovery) -> None:
    """An episode in `dead`; the device reports an overheat (so it is heard again) and the node reads alive."""
    await recovery()
    now = int(clock.now())
    puck.dead("raise")
    await set_helper(hass, episode(p="dead", n=1, due=0, c="oc", tt=now - 600, te=now - 600, told=["dead"]))
    await clock.advance(5)
    t_oh = clock.now()
    puck.trip(OH)                                               # R5b in dead: c = oh, due untouched
    await settle()
    puck.alive()                                                # node status → alive: R11, due = now
    await settle()
    first_on = await clock.until(lambda: switch_ons(puck), 900, "the heater's switch-on")
    print(f"\nPROBE-OH heater switched on {first_on - t_oh:.0f} s after the overheat; helper {helper(hass)}")
    assert first_on - t_oh < 600


async def test_probe_overheat_reported_with_alive_first(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                                        recovery) -> None:
    """Same, with zwave-js's order: the node is marked alive first, then the notification arrives."""
    await recovery()
    now = int(clock.now())
    puck.dead("raise")
    await set_helper(hass, episode(p="dead", n=1, due=0, c="oc", tt=now - 600, te=now - 600, told=["dead"]))
    await clock.advance(5)
    t_oh = clock.now()
    puck.alive()
    puck.trip(OH)
    await settle()
    first_on = await clock.until(lambda: switch_ons(puck), 900, "the heater's switch-on")
    print(f"\nPROBE-OH2 heater switched on {first_on - t_oh:.0f} s after the overheat; helper {helper(hass)}")
    assert first_on - t_oh >= 600                               # this order keeps the 10 min (both runs ran)


async def test_probe_after_the_limit_a_flapping_node_is_rebooted_at_its_flap_rate(hass: HomeAssistant,
                                                                                   puck: FakePuck, seen, clock,
                                                                                   recovery) -> None:
    """After the limit (hourly), each attempt kills the node (R6d), and the node reads alive 60 s later (R11)."""
    await recovery()
    now = int(clock.now())
    await set_helper(hass, episode(n=3, due=now, tt=now - 4000, te=now - 3600, r="trip", told=["limit"]))
    t0 = clock.now()
    for _ in range(4):
        puck.die_at_next_call("raise")
        await clock.until(lambda: helper(hass)["p"] == "dead", 400, "dead")
        await clock.advance(60)
        puck.alive()
        await clock.until(lambda: helper(hass)["p"] == "try", 200, "the next attempt")
    span = clock.now() - t0
    reboots = len(starts(puck))
    print(f"\nPROBE-FLAP {reboots} reboot attempts in {span / 60:.1f} min after the limit (slow_retry 60 min); "
          f"n = {helper(hass)['n']}; messages {events(seen)}")
    assert reboots >= 4 and span < 30 * 60


async def test_probe_his_off_after_a_reload_mid_attempt_is_overridden(hass: HomeAssistant, puck: FakePuck, seen,
                                                                     clock, recovery) -> None:
    """A reload during the watch leaves a stale `try`; he switches the heater off 5 s later."""
    await recovery()
    await trip(puck)
    await clock.advance(90 + 60)                                # attempt 1 is in its watch, heater on
    assert helper(hass)["p"] == "try"
    await reload_automation(hass)
    await clock.advance(5)
    puck.set(HEATER, "off")                                     # his off
    t_off = clock.now()
    ons = len(switch_ons(puck))
    await clock.advance(600)
    later = [t - t_off for t in switch_ons(puck)[ons:]]
    print(f"\nPROBE-STALE heater switched on again {later} s after his off; helper {helper(hass)}")
    assert later and hass.states.get(HEATER).state == "on"


async def test_probe_a_helper_with_told_null_wedges_every_run(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                                              recovery, caplog) -> None:
    await recovery(helper_value='{"p":"idle","k":0,"k0":0,"told":null}')
    await clock.advance(61)
    await trip(puck)
    await clock.advance(300)
    errors = loud(caplog, logging.ERROR)
    print(f"\nPROBE-NULL helper {hass.states.get('input_text.hot_tub_heater_recovery').state}; calls {puck.calls}; "
          f"{len(errors)} ERROR lines, first: {errors[:1]}")
    assert puck.calls == [] and errors


async def test_probe_due_true_is_usable(hass: HomeAssistant, puck: FakePuck, seen, clock, recovery) -> None:
    await recovery(helper_value='{"p":"wait","due":true}')
    await clock.advance(31)
    print(f"\nPROBE-TRUE helper {helper(hass)}; warnings {len(seen.log)}; attempt starts {len(starts(puck))}")
    assert seen.log == [] and helper(hass)["p"] == "try"


async def test_probe_due_zero_is_the_same(hass: HomeAssistant, puck: FakePuck, seen, clock, recovery) -> None:
    await recovery(helper_value='{"p":"wait","due":0}')
    await clock.advance(31)
    print(f"\nPROBE-ZERO helper {helper(hass)}; warnings {len(seen.log)}; attempt starts {len(starts(puck))}")
    assert seen.log == [] and helper(hass)["p"] == "try"


async def test_probe_a_stop_after_r6d_is_undone_when_the_latch_comes_back(hass: HomeAssistant, puck: FakePuck,
                                                                          seen, clock, recovery) -> None:
    """The node dies at the attempt's first command (T30): the local clear leaves HA's copy off. He sends the stop the
    dead message tells him to. The node comes back without a power cycle and the device re-sends its latch."""
    await recovery()
    puck.die_at_next_call("raise")
    await trip(puck)
    await clock.until(lambda: helper(hass)["p"] == "dead", 300, "dead")
    assert hass.states.get(OC).state == "off" and events(seen) == ["dead"]
    await set_helper(hass, '{"p":"idle"}')                      # his stop
    await clock.advance(120)
    released = helper(hass)
    ons = len(switch_ons(puck))
    puck.alive()
    puck.trip(OC)                                               # the held latch, re-sent: off → on in HA
    await settle()
    await clock.advance(400)
    print(f"\nPROBE-STOP after the stop the helper read {released}; then {helper(hass)}; "
          f"switch-ons after the stop {len(switch_ons(puck)) - ons}; messages {events(seen)}")
    assert len(switch_ons(puck)) > ons


async def test_probe_wanted_unavailable_at_step_4_switches_on(hass: HomeAssistant, puck: FakePuck, seen, clock,
                                                              recovery) -> None:
    await recovery(wanted_entity=WANTED)
    await trip(puck)
    await clock.until(lambda: starts(puck), 200, "attempt 1")
    await clock.advance(20)
    hass.states.async_set(WANTED, "unavailable")
    await clock.advance(200)
    print(f"\nPROBE-WANTED Wanted {hass.states.get(WANTED).state}; switch-ons {len(switch_ons(puck))}; "
          f"helper {helper(hass)}")
    assert switch_ons(puck)


async def test_probe_a_power_return_off_report_cancels_a_dead_episode(hass: HomeAssistant, puck: FakePuck, seen,
                                                                      clock, recovery) -> None:
    """The puck loses power in `dead` with its entities still available (no driver restart, spec §2.1); when power
    returns it reports its relay off (its power-failure state) as on → off, with no fault (the latch ended)."""
    await recovery()
    puck.trip_on_switch_on(1)
    await trip(puck)
    await clock.until(lambda: starts(puck), 200, "attempt 1")
    await clock.advance(80)
    puck.dead("silent")                                         # entities stay available, switch stale on
    await clock.until(lambda: helper(hass)["p"] == "dead", 200, "dead")
    await clock.advance(600)
    puck.alive()
    puck.set(HEATER, "off")                                     # the relay's power-failure state, reported
    await clock.advance(3600)
    print(f"\nPROBE-POWER helper {helper(hass)}; heater {hass.states.get(HEATER).state}; messages {events(seen)}; "
          f"switch-ons {len(switch_ons(puck))}")
    assert helper(hass)["p"] == "idle" and hass.states.get(HEATER).state == "off"
```

## Fix-wave re-review of a170860

**Reviewed:** the fix wave `1d424d6..a170860a6733363190caaff7da733797490dd7ca` on `feat/w8-hot-tub-recovery` (13
commits: `4ba3be0` I1, `7f5a6d4` I3, `619cdfd` I4, `0600291` I2, `4317726` I5, `b9384a6` m1, `181e5e6` m2, `e1228a4`
m3, `80d2e61` m5, `e27fcb9` m6, `147f8e0` spec amendment 4, `dcb53cc` battery docstring, `a170860` m3 follow-up),
against this review's findings above, and spec amendment 4 (`git diff 32e18db 147f8e0 -- docs/superpowers/specs/…`;
the spec has not changed since `147f8e0`). I am the reviewer slot that wrote the plan re-reviews; I wrote none of
the fix wave.

**Rules kept:** I did not touch `.worktrees/w8-build` (read and `git archive` only). Every run was in a `git archive`
copy of `a170860` in my scratchpad, under `flock -w 3600 /tmp/claude-1000/chim-suites.lock`. No call went to Hytta,
and nothing was pushed. The only repo file I changed is this report.

### Verdicts

- **Spec amendment 4 (`147f8e0`): re-approved.** Every ruling stays within his decisions 1–5 and the earlier Ds, and
  the amendment describes the code at `a170860` (checked rule by rule below). One wording nit (n1), not a blocker.
- **Fix wave: approve.** Each of I1–I5 and m1–m3, m5, m6 is fixed as ruled, m4 is unchanged as ruled, and each fix
  has a test that fails when I revert that fix hunk (23 reverts, all caught). The battery kills 103 of 103. I found
  nothing the fix wave broke. Two nits and two observations below; none needs a change before merge.

### What I ran

At `a170860` (HA 2026.10.4, the repo venv; I did not run 2026.11.1 this round):

| Run | Result |
|---|---|
| `pytest tests/hot_tub -q` | `125 passed in 127.63s` (82 before the wave, 43 added) |
| `pytest tests/test_32_mutation_check.py -q` | `16 passed` |
| `ruff check tests/hot_tub scripts/mutation_check_hot_tub.py tests/test_32_mutation_check.py` | `All checks passed!` |
| `python scripts/mutation_check_hot_tub.py` | exit 0, `all 103 mutations killed` (74 before, 29 new rows: I1, I2, I2r, I2e, I2m, I2a, I2w, I3, I3d, I4, I5, I5r, I5w, I5d, I5p, m1, m1w, m1n, m1a, m1s, m2, m3, X3, X4, X5, X8, X9, m6, m6q) |

I did not run the whole repo suite (the controller runs it at `a170860`).

**My reverts** (`r4/mutants.py` in my scratchpad: each one replaces the fix's exact text, asserting how many times it
occurs, in a fresh copy, then runs the finding's tests; "caught" = at least one named test fails):

| Revert | Caught by |
|---|---|
| I1: both `save_persistent_states` steps removed | `test_i1_an_episode_start_saves_the_restore_store`, `test_i1_the_save_comes_after_the_write_and_before_the_message` |
| I2 whole: P1h never marks | 4 `test_i2_*` and 4 in `test_06_cancel.py` (`rf1`, `a1_a_restart`, `b1_a_restart`, `a1_after_a_stop`) |
| I2: P1's tick release ignores `held` | 4 `test_i2_*`, `test_rf1_a_hand_stop_while_dead_holds` |
| I2: R1's trigger path ignores `held` | `test_i2_a_stop_while_dead_holds_when_the_node_comes_back_by_radio`, `…_the_held_stop_ends_…`, `…_before_the_first_tick_still_holds` |
| I2: P1h also on a rearm run | `test_i2_a_rearm_while_dead_before_any_tick_releases_the_stop` |
| I3 whole: R6d `due=0`, R11 `due=now` | both `test_i3_*` |
| I3: R11 `due=now` only | both `test_i3_*`, `test_i4_an_overheat_while_dead_keeps_the_10_min_cool_off` |
| I3: R6d `due=0` only | both `test_i3_*` |
| I4: R5b's cool-off in `wait` only | `test_i4_an_overheat_while_dead_keeps_the_10_min_cool_off` |
| I5 whole: rule 2 takes `dead` again, R11 without `off`, `node_back` false | 4 `test_i5_*` (the two "his off still cancels" tests pass, as they should) |
| I5: `node_back` false | 3 `test_i5_*` |
| I5: the window only while the node reads `dead` (`or` → `and`) | 3 `test_i5_*` |
| I5: R11 without the `off` | `test_i5_a_power_return_off_while_the_node_still_reads_dead_resumes` |
| m1 whole: rule 2 without `try` | 5 `test_m1_*` |
| m1: `own_try` false | `test_m1_the_reboots_late_off_after_a_reload_is_the_attempts_own` |
| m1: `fault_new` dropped | `test_m1_an_alarm_first_trip_in_a_stale_try_is_not_a_cancel` |
| m1: the settle counted without a reboot step | `test_m1_without_a_reboot_switch_the_window_has_no_settle` |
| m2: `told` back to `d.get('told', []) \| list` | `test_m2_…[null]`, `[5]`, `[true]` |
| m3: step 4 "wanted unread" removed | both `test_m3_*` |
| m3: R3w keeps the counted `n` | both `test_m3_*` |
| m6: no dismiss | `test_m6_the_helper_notice_is_dismissed_once_the_helper_is_valid` |
| m6: dismiss at every tick | `test_m6_a_valid_helper_unchanged_for_2_min_makes_no_dismiss` |

m5 is test-only: `k3`, `k4`, `k5`, `k8` and `k9` are my tests, word for word, and the battery's X3, X4, X5, X8 and X9
rows are killed by them (battery log).

### Finding by finding

- **I1 — fixed as ruled.** Both Write blocks end with `homeassistant.save_persistent_states` (`continue_on_error`)
  after the read-back, so a mismatch stops before it, and before Tell. P1h's marker goes through the same Write. I
  checked the service in HA 2026.10.4's source: `components/homeassistant/__init__.py:181-183` registers it with
  plain `hass.services.async_register` (not an admin service), and it awaits `RestoreStateData.async_dump_states`,
  which writes the store and logs its own errors. So the fix works outside the mock, and a failed save cannot stop
  the run. The test's `seen.order` listener checks that every `set_value` is followed by the save, and that the save
  comes before `test.notify`.
- **I2 — fixed as ruled (option a).** `held` (a bare idle with `h` = 1) is excluded from P1's tick release and from
  R1's trigger path, and only the rearm releases it, to a normal idle without `h`. P1h marks only a bare idle, only
  once (`not held`), and never on a rearm run, so a rearm while the node is dead is not swallowed. The marker is the
  fix wave's mechanism, not the ruling's, and the amendment says so. I agree with its reason: the stateless
  alternative (the node status changed after the helper) would hold every stop across every HA restart, since the
  node status is written after the helper is restored. That is the same class of trap as round 1's A1 mechanism. The
  residuals (a stop written after the node is back but before the re-sent latch; no node status sensor; a missed
  `alive` run) are stated in §20, and none of them is new to the fix wave.
- **I3 — fixed as ruled.** R6d writes `due = now + fail_delay`, from the Outcome's `n_fail`/`c_fail`, so it is the R9
  delay including slow retry past the limit and the overheat floor. R11 writes `max(now, due)`. R4 still writes 0, and
  R4 can only fire once `now ≥ due`, so it never drops a pending delay.
- **I4 — fixed as ruled.** R5b's `max(due, now + cooloff_overheat)` now applies in `dead` too, and R11's max keeps it.
  Both orders are tested. Reverting only R11's max also fails the I4 test, so the two fixes pin each other.
- **I5 — fixed as ruled (option a), plus the implementer's `node_back` window.** In `dead`, rule 2 no longer takes the
  heater's `off`; R11 takes it with no reachability check and resumes at `max(now, due)`. If the node still reads
  `dead`, the due tick's R4 goes back to `dead` once, with no message, and no write loop follows (tested). The
  `node_back` window (`wait`, `probe`, stale `try`: node reads `dead`, or within `trip_grace` of the node status's
  last change) goes beyond the ruling's "in dead", and §20 marks it as the implementer's reading. I judge it within
  the ruling's purpose. The review's own PROBE-POWER had the order `alive` first, then the relay's `off`. With "in
  dead" alone, that order would still cancel, which is exactly the case the ruling exists for. The two "his off still
  cancels" tests (30 s after the return in `wait`, and in `probe`) bound the window.
- **m1 — fixed as ruled.** Rule 2 takes a stale `try`; a cancel there writes an idle with `r` = `cancel`, so R12
  counts nothing. `own_try` gives the stale `try` the live attempt's semantics (an `off` before the planned switch-on
  plus the grace is overridden, as in D21's gap). `fault_new` keeps an alarm-first trip from reading as his `off`,
  since no rule sets `tt` in `try`. All three are pinned by their own reverts. The residuals are stated in §5.3 and §20.
- **m2 — fixed as ruled.** null, a number and a bool read as `[]` with no error, and a list keeps its string items.
  See n2 for the string and object cases.
- **m3 — fixed as ruled.** At step 4, a *Wanted* that reads neither `on` nor `off` sets `r` = `wait`, which leads to
  R3w: `wait` with `n` = *n* − 1 and `due` = now, no switch command and no message. `a170860` narrowed the condition
  from "not `on`" to "neither `on` nor `off`". That changes no behaviour, because an `off` has already set `r` =
  `cancel`, but it stops the new step from masking battery row M28. R3w's `n` − 1 is correct, because `s` there is
  the `try` object, which R3 counted. The R3w loop residual is stated for W-9.
- **m4 — no change, as ruled.** The blueprint has no `due is number` change.
- **m5 — fixed as ruled.** My five killers, verbatim, plus the five battery rows, all killed.
- **m6 — fixed as ruled.** The guard's `else` dismisses `…_helper` on ticks within 120 s of the helper's
  `last_updated`. Both directions are tested: dismissed after the helper is created, and no dismiss after 2 min
  untouched. The README lines now match the code: the "Restart-proof" line, the exceptions in "Never on by itself",
  the dead-node line, the stop paragraph and the *Wanted* row.

### Spec amendment 4 against his decisions and the earlier Ds

- **Decision 1** (both faults recover; overheat waits 10 min first): I4 enforces it in `dead`, where it was broken. I5
  restores the heater after a power return, which is the cold-weather case in his words.
- **Decision 2** (a message, then hourly until it works): I3 keeps the hourly retry across `dead` periods, where a
  flapping node broke it.
- **Decision 3** (a helper that survives restarts): I1 extends that to an unclean stop.
- **Decisions 4 and 5**: untouched.
- **D55/D57** (his stop holds): I2 (a) and m1 make it hold in two more cases. I2's marker narrows no earlier release:
  a stop written while the node answers still ends on `off` (`test_i2_a_stop_while_reachable_…`,
  `test_i2_a_restart_does_not_hold_…`), and B1 still holds (`test_i2_b1_…`).
- **D42's accepted cost** (his own `off` around the node's return is overridden) is the controller's, stated with
  its reason, and §20 states how far the window reaches as built. See n1.

Text against code, rule by rule: R5, R5b, R6d, R11, R3w, §5.2's `due`/`told`/`h` rows and idle shapes, the guard
paragraph, §5.3 step 4, §5.5's idle, try and dead rows, and D4, D19, D21, D35, D36, D40, D42, D49, D50, D56 and D57
each say what `a170860` does. One check on §20's statement that the blueprint at `e27fcb9` was taken as the record:
the `a170860` follow-up came after the amendment, and the amendment's m3 text ("neither `on` nor `off`") matches
`a170860`, not `e1228a4`.

### Nits and observations (no change needed before merge)

- **n1 (wording, I5 window without a node status sensor).** Without a node status sensor, `dead` lasts until the
  next tick after the heater reads available again, so "the node's return" covers his `off` for up to 60 s after the
  return, not 10 s. The same applies with a sensor if the `alive` run is dropped (`mode: single`). My probe (two
  scratch tests in `r4/test_zz_probes.py`, FULL inputs without `node_status_sensor`, run on `a170860` under the
  lock: `2 passed`) shows it. A dead episode, the heater `unavailable` → `on` at :35, and his `off` 20 s later, before
  the tick, gave the output `phase after his off: wait | later phase: probe | new switch-ons: 1`: the attempt
  switched the heater on again. The control, with his `off` 70 s after the return (after the tick's R11), gave
  `{'p': 'idle', 'r': 'cancel'} | new switch-ons: 0 | events: ['stop']`. This is within the controller's accepted
  cost ("his own off in the seconds around the node's return"), and §20 does say "Without a node status sensor only
  `dead` has it". But §5.6 and the README say "within 10 s of its status changing" / "within about 10 s", which
  under-states it for that setup. Hytta has the sensor. If the text is touched again, one clause would cover it
  ("without a node status sensor, until the next tick after it answers"). No code change.

- **n2 (test gap, m2).** The implementer's reading for a `told` that is a string or an object (it reads as `[]`) has
  no test that fails without it. With the old `| list`, `"limit"` reads as `['l','i','m','i','t']` and `{"a":1}` as
  `['a']`. Neither raises, so the `"x"`, `"limit"` and `{"a":1}` cases of `test_m2_…` pass on the reverted code (only
  null, 5 and true fail). This is harmless: neither list contains `limit`, `dead` or `stop`. A one-line assertion
  (`helper(hass)["told"] == []` after a write) would pin the reading.
- **o1 (observation).** m6's dismiss also runs on the two ticks after every blueprint Write, because a Write updates
  `last_updated`. That is a few `call_service` events per transition, not one a minute. D40 lists "set" among the
  triggers, so the text already covers it.
- **o2 (observation, stated in §20).** A power return in `probe` counts as a failed restart (R10f `notup`). Past the
  limit, that means the heater stays off until the hold window ends, plus the 60-min slow retry, and `limit` may be
  sent for a restart that did not fail. This is better than before the wave, when that `off` cancelled the episode.
  §20's narrow rule (`probe` + `off` + `node_back` → `wait` now, uncounted) is worth a follow-up, given the
  cold-weather aim.

## Merge review of 34c15a8 (W-8 onto master)

Reviewer slot 4, 2026-12-07. Merge commit `34c15a8d6be9` has two parents: `a170860` (the head approved above) and `5d946f5` (master). Their merge base is `ec2ddb0`. I only read the commits; I ran no suite.

**Verdict: approve.**

1. **W-8's own files are unchanged.** `git diff a170860 34c15a8 -- automation/hot_tub_heater_recovery.yaml tests/hot_tub scripts/mutation_check_hot_tub.py` is empty.
2. **Outside W-8's own files, the merge touches README.md, plus W-8's own change to `tests/test_32_mutation_check.py`.**
   - `git diff 5d946f5 34c15a8` with the brief's excludes lists `README.md` (+68) and `tests/test_32_mutation_check.py` (+27).
   - The second file is W-8's own change, carried over unchanged. `git diff a170860 34c15a8 -- tests/test_32_mutation_check.py` is empty, and master did not touch it after the merge base.
   - The brief's exclude list simply misses this file. This is not a finding.
   - README.md is the only file both sides changed after `ec2ddb0`.
   - `git show --remerge-diff 34c15a8` shows the resolution is only in README.md, in two conflict hunks:
     - the sections: the network-block section goes first, then the hot tub section;
     - the Development block: both `mutation_check_*` lines are kept.
3. **The README is whole on both sides.** I compared it section by section, in a script:
   - Every `##` section of each parent is byte-identical in the merge. The one exception is Development, which is the union of both sides' lines with nothing extra.
   - Every line each side added after the merge base is present in the merge: 68 lines from a170860 and 37 from 5d946f5, none missing.
   - No conflict markers are left in README.md, tests, scripts or automation.
   - The spacing between headings follows the file's existing pattern.

Since 1 and 2 show nothing, I did not rerun the suite. I rely on the controller's run at 34c15a8: 709 passed, 1 xfailed; hot tub 103/103; network block 43/43; ruff clean.
