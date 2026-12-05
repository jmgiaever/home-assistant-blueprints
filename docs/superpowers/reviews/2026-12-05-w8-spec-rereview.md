# Scoped re-review: W-8 hot tub heater recovery, draft 3 (0cf5e1c)

**Reviewed:** `docs/superpowers/specs/2026-12-05-hot-tub-heater-recovery-design.md` at `0cf5e1c` (branch
`spec/w8-hot-tub-recovery`), against my review of draft 2 (`d09e6b6`; review `bc15d09`). Line numbers are draft 3's.
**Scope:** for each finding (C1, I1–I7, m1–m8): is it fixed, and does any pushback hold? Do the changes add a new
problem? Does the spec read correctly whichever way he answers Q4 and Q5?
**Rules:** read-only. Nothing was sent to HA, the Pi or Hytta. I checked HA source in the repo venv (2026.10.4) and in
HA 2026.11.1 installed `--no-deps --offline` into my scratchpad.

**Verdict: approve_with_changes.** Every original finding is fixed in substance. §14 records no pushback; the writer
accepted all 16, so there was no pushback to test. C1's fix is sound: a fresh `on`, reachability at the end of the
watch, and R10/R10u/R10f (lines 178-180, 236-242, 271-272). The remaining items are text, fixtures and one
incomplete question to him. One is Important. Q4, as put to him, leaves out the unknown that decides it (N1). Fix N1
before the card goes to him. Fix the Minor ones in the plan or in a final spec touch-up.

Counts: **Critical 0 · Important 1 · Minor 11.**

## What I checked anew

| Claim in draft 3 | Result | Evidence |
|---|---|---|
| `switch.py:74-79` is `is_on` reading the driver value; `input_text/__init__.py:242-253` is the restore | **Correct** | read in the repo venv |
| T24 can see `mode` mutants through the `current` attribute | **Yes** | the automation sets `action_script.change_listener = self.async_write_ha_state` (`automation/__init__.py:506`), and `current` = `action_script.runs` (`:526`). Queued runs are appended to `_runs` before they wait (`helpers/script.py:1988-1991`), so `queued` and `parallel` show 2 |
| "Only one run's trace covers the attempt" (T24) | **Needs rewording** | a trigger dropped by `single` still stores a trace, marked `failed_single` (`helpers/script.py:1926-1930`, inside `trace_automation`). See N11 |
| Optional inputs `[]` and no selector validation of input values on 2026.11 | **Holds** | 2026.11.1 `blueprint/models.py` adds only the new input `visible:` key; there is still no selector check of values |
| Longest helper object | **~180 chars**, even with `n` = 99999 and all keys | computed; §5.2 says about 200, D2 still says 120 (N12) |
| Enabling a disabled zwave_js entity (deploy step 4) | **Reloads the whole Z-Wave JS config entry 30 s later** | `config_entries.py` `EntityRegistryDisabledHandler._handle_entry_updated` → `async_call_later(RELOAD_AFTER_UPDATE_DELAY = 30, …)` for an entry that supports unload. See N7 |

## Original findings: status

| Finding | Status | Where |
|---|---|---|
| C1 stale `on` after a node dies | **Fixed** | "Fresh `on`" (178-180), R6d/R7 (236-237), R10/R10u/R10f (240-242), step 5 (270-272), D38/D39, T30/T31 with the FakePuck's raise and silent modes (414-416, 454-455). Residual in N4 |
| I1 cancels dropped by `mode: single` | **Fixed** | step 5 (b) (265-269), `wanted_entity` at R3, step 4 and every tick (231, 233, 263), `unwanted` `from: "on"` (385), the gap restated honestly at ~45 s (283-286, D21). New side effect in N3 |
| I2 grace on the tick path | **Fixed** | 172-175, D48, T34 |
| I3 short or missing helper | **Fixed** | guard and read-back (218-222), D40, T35/T36 |
| I4 `""` defaults, `enabled:` templates | **Fixed** | 329-331, 388, D41, T22/M62 |
| I5 blind 2-s check; heat-alarm button | **Fixed in mechanism**; the question to him is incomplete | 35-s latch check (260-262, D44), §2.1 corrected (48), Q4 (D45, §15). See N1, N6, N7 |
| I6 `ServiceNotFound` aborts the run | **Fixed** (write before message, D43); one sentence is wrong | N5 |
| I7 acceptance leaves the heater off | **Fixed** | S1 preflight and test-instance fallback (504-508, 516, D46); S4/S6 corrected (519-521, D47) |
| m1 grace references, two-sided grace | **Fixed** in the rules (R5, R6, R8, D49, T43); D5's bold text still says `t0` | N12 |
| m2 the reboot's late `off` | **Fixed** | `te`, D50, T44 |
| m3 traces | **Fixed** (outcome code `r`, D51); S3 still reads a trace | N11 |
| m4 mutations without a killer | **Fixed** | M21 redefined (437); T24 `current` (448); D52 + T27 `tt` for M41 (451, 587) |
| m5 test gaps | **Fixed** | T19 corpus, T39–T41, the window [t, t + 60 s) (301, 420), FakePuck exception type |
| m6 late `recovered`, 61–70-min cycles | **Fixed** (D53/D54, Q5); the new `repeat` text overstates | N8 |
| m7 no way to stop | **Fixed** (§5.6, D55); "turn the automation off" only pauses | N9 |
| m8 small text | **Mostly fixed**; some stale text remains | N12 |

## Q4 and Q5 read both ways

- **Q4 = 1 (clear the heat alarm too).** Deploy step 4 enables the button (it causes a Z-Wave reload, N7). §9.1 adds it
  to `clear_buttons`. T37 is the governing test, but needs a fake that holds the alarm across the reboot (N6). The risk
  is V6, which the question does not state (N1).
- **Q4 = 2 (never clear it).** Consistent: the button stays disabled, T9 governs, and the consequence ("you get the
  limit message and must clear it by hand") is stated in Q4 and D45. "The blueprint is the same either way" (580)
  holds.
- **Q5 = 1 (one message after the hour).** Consistent: §6.2's text (375), D54, T6, S9.
- **Q5 = 2 (also an early "back on" note).** **Not specified** (N2). The spec has no event name, no once-per-episode
  rule, no A2 bound and no test for it, so his answer would need another design round.

## Remaining findings

### Important

**N1. Q4's recommended option does not tell him the unknown that decides it (lines 580, 607-608, 655-658; D44, D45, V6).**
Option 1 reads as safe: "wait 35 s to see whether the puck reports it again before switching on". But the 35-s check
works only if the puck repeats an overheat it still holds every 30 s, as it does over-current. That is V6, and it is
unknown. V6 says "Q4 says what that means", and Q4 does not. If the puck does not repeat it, option 1 clears the alarm
locally, sees nothing at 35 s, and switches the heater on while the puck may still be hot. Only the puck's own
protection then stops it, and the watch catches it only if the puck sends a fresh alarm. D45's "D44 guards against one
it still holds" has the same unstated condition. **Fix:** add to option 1, in his terms: "We do not know whether the
puck repeats an overheat it still has. If it does not, this switches the heater on while the puck may still be hot,
and only the puck's own protection stops it." Make D45's sentence conditional on V6. This touches A4 and his informed
choice, so do it before the card goes to him.

### Minor

**N2. Q5 option 2 has no rules (lines 375, 589, 659-661).** If he picks it, the spec needs these:
- the event name (say `back`);
- when it is sent: at R7, only if `limit` or `dead` was told;
- how often: at most once per episode (in `told`), or hourly re-holds spam him;
- the A2 bound (line 142);
- a test.

Write that down as "if Q5 = 2", so his answer can be applied directly.

**N3. A device-originated `off` without a fault now cancels (D42; lines 233, 268-269, 577).** Step 5 (b) and R5 treat
any `on → off` that is not an own `off` and has no fault within 10 s as his. One case: a generic device with optimistic
updates whose relay refuses the `on` (zwave-js shows `on`, then the verify report says `off`). It would cancel the
episode, end recovery and leave the heater off, with a `stop` message only if something was told. At Hytta the Shelly
uses Supervision, so this is unlikely. **Fix:** name it as a known limit in D42. Alternatively, cancel only on an `off`
whose context has a `user_id` or `parent_id` (started through HA), and count a context-free `off` (a device report) as
`notup`. The cost is that an `off` from the puck's own button would then be overridden.

**N4. R10u is silent even when he has been told "trying again every 60 min" (lines 241, 574; D39).** After a `limit`
message, a node that dies in `probe` stops all attempts until it returns, and he is not told. **Fix:** in R10u send
`dead` once if `limit` was already told. Also state R10's assumption after a return: a switch reading `on` is trusted
because the puck reports its relay state at boot. §2.2 shows that for a reboot (`off` 7 s after the write), not for a
power return.

**N5. §6.2 says a failing notify "ends only the message" (lines 363-364).** It ends the **run**: `ServiceNotFound` is
re-raised past `continue_on_error`. It is harmless only because the helper is already written and the message is the
run's last action. **Fix:** require the persistent notification's create or dismiss (and anything else in that run) to
come **before** `notify_actions`, with the message last. T38 should also assert the persistent notification exists
although the notify failed. Otherwise a failing notify at R10 leaves a stale "limit" notification undismissed.

**N6. T37 cannot be built with the FakePuck as described (lines 412-413, 461).** "The reboot write ends the latch",
so the fake never re-sends after the reboot, and T37's held heat alarm cannot occur. M53 would survive. **Fix:** give
the fake a per-fault flag "the latch survives the reboot" (the V2/V6-negative case), and use it in T37.

**N7. Deploy step 4 (Q4 = 1) reloads Z-Wave JS (lines 481-482).** Enabling a disabled zwave_js entity makes HA reload
the whole Z-Wave JS config entry 30 s later. Every Z-Wave entity at Hytta goes `unavailable` and comes back.
**Fix:** say so in step 4 and in what the deploy go covers. Wait until the entities are back before S1, otherwise S1's
posted state can be overwritten mid-check.

**N8. The `repeat` message overstates (lines 229, 376, 588; D53).** It is counted at **episode start** and counts every
episode, including cancelled ones and ones that reached the limit. Yet its text says "Each one recovered by itself".
Separately, §5.6 tells him to write `{"p":"idle"}` by hand, which has no `k`/`k0`. **Fix:** a neutral text ("{k} faults
in the last 24 h"), or count only episodes that ended in R10 without a message. State that a missing `k`/`k0` means 0
and now, and add `{"p":"idle"}` to T19 as a *usable* entry.

**N9. "Turn the automation off" pauses an episode; it does not end it (lines 317-323, 372-373; D55).** The helper keeps
the episode, so re-enabling resumes it, and the next attempt can switch the heater on. **Fix:** the README and the
`dead` text say that turning the automation off pauses it, and that setting the helper to `{"p":"idle"}` ends the
episode. The `limit` text needs one short clause.

**N10. The trigger path's "went `on` → `off`" cannot be read from state (line 172; D5).** A template sees only `off`
and `last_changed`. **Fix:** say the builder uses `off` with `last_changed` within 10 s of the trigger, and accept the
residual (an `unavailable → off` within 10 s before a real `off → on` fault, which needs current through an open relay,
so it is negligible). Otherwise the builder will ask.

**N11. Traces are shorter-lived than S3 and T24 assume (lines 448, 518; D25).** With `stored_traces` at the default (5),
the tick and the `failed_single` traces stored for every trigger dropped during the attempt push the attempt's trace
out within about 5 min. **Fix:** S3 reads the trace at once, or checks the helper's `r` and the switches' logbook
instead. T24 must allow `failed_single` traces; `current` ≤ 1 is the real killer.

**N12. Stale text.**
- D2 says "about 120 characters" (537); the maximum is about 180.
- D5's bold text still says the grace runs from `t0` (540), which is mutant M43; only the appended note says `tt`/`te`.
- D1's reason states the claim its own note withdraws (536). Rewrite it instead of appending.
- D13 says "2-s check" (548); it is now the 35-s latch check.
- D32 cites "(S4)" (567); the reloads are now S5/S6.
- §2.3 says "disabled or absent" (85), but §2.1 now says the button exists, disabled.
- S1's test instance does not say what `overheat_sensor` is (516); say "empty" or the real sensor.
- Builder tip, worth one line in §11: do not use 2026.11's new blueprint input key `visible:`. The 2026.10 schema
  rejects it, and `min_version` is 2026.10.0.
