# Cabin auto-lock policy — amendment 2: one day window per arrival

**Status:** draft for review, 2026-10-15. Amends `docs/superpowers/specs/2026-09-23-cabin-auto-lock-passage-window-design.md`
(*amendment 1*), which amends `docs/superpowers/specs/2026-09-16-cabin-auto-lock-design.md` (the *base spec*). Where
this document is silent, amendment 1 stands. Decisions continue the numbering (D41–D48); a decision here that names
an earlier decision replaces it.
**Evidence:** field data from Hytta, 2026-10-04 → 2026-10-14 (§2).
**Target:** the same blueprint file, deployed to Hytta as a new version of the existing instance.

## 1. Why

The user's report (2026-10-14): the door "often" does not stay in passage mode after an unlock during a stay. The
field data (§2) shows that arrivals work (38 of 39 got a live window within 1–2 s) and that the door instead
**relocks itself in the middle of a stay**: 18 firmware relocks in 10 days, 14 of them unintended, and every one of
those 14 comes from the window *tracking* the vacancy timer *H*:

| Cause | Relocks | Mechanism |
|---|---|---|
| A rewrite of a live window | 9 | an extension written while the door was open and the window live was followed within ~10 s by the lock's own `AUTOMATIC_LOCK_TIMEOUT` (9 of 170 such writes). Answers amendment 1's V5: *sometimes* |
| A failed extension | 4 | the extension call raised; the firmware locked at the *previous* end, 17–52 min before the end HA had recorded. HA cannot see this earlier: the old window keeps the passage sensor `on`, and a repair needs it `off` |
| A restart that lost *W* | 1 | the restore brought back *W* = none; with *W* none R0 never extends, so the arrival window ran out mid-stay |
| The 23:59 clamp | 4 | by design (D30) |

Amendment 1 named the remedy in V5: *"write once at arrival with end = 23:59 (or the night time) and let HA's settle
do all timing"*. This amendment adopts it. The window no longer tracks *H*; it runs from the arrival to the end of
the day (or the night time), and HA ends it at the settle exactly as before. All three unintended causes disappear by
construction: nothing rewrites a live window, there are no extensions to fail, and a lost *W* no longer shortens
anything. The user chose this on 2026-10-15 over keeping the extensions behind a spike at the door.

The accepted cost: when Home Assistant dies during a stay, the firmware deadline is the end of the day (or the night
time) instead of *H* + 15 min (D45).

## 2. Field evidence (2026-10-04 → 2026-10-14, read-only)

Sources: the HA recorder over the REST API (`/api/history/period`, `significant_changes_only=0`; 10 days retained)
for the lock, its last-trigger and last-operator sensors, the passage sensor, the auto-lock switch, both helpers, the
label, the motion sensors, the gateway status and the automation; the lock's **own** records via
`ttlock.list_records` (151 records, lock-clock times, passcodes redacted from every saved copy); the `hass-ttlock`
v0.15.0 source. **Not available:** the HA log for the days before the 2026-10-13 restart (the SSH master was down) and
automation traces (only the last 5 are kept), so the error text of the failed calls is unknown.

| Item | Fact |
|---|---|
| Arrivals | 39 arrival unlocks; 38 had the passage sensor `on` within 1–2 s, including arrivals after 30–112 min without living-area motion (the user's hypothesis that motion is needed at the unlock is not supported). The miss (2026-10-08 23:59:03) is D30's rule "no window when end ≤ start" |
| Rewrites of a live window | 170 extension writes were made while HA showed the door `unlocked` and the sensor `on`. 9 were followed by an `AUTOMATIC_LOCK_TIMEOUT` record whose lock-clock time lies between 10 s before and 1 s after HA's write time (2026-10-06 10:08, 14:05, 15:11, 16:40, 23:04; 10-10 11:41, 13:06; 10-12 16:20; 10-13 22:48). By second of the minute of the write: 6 of 47 in :00–:09, 3 of 123 later. If the writes caused these relocks, the lock's clock runs up to ~10 s behind HA's (credential unlocks reach the cloud 2–18 s after their lock-clock time: consistent, not proof). The firmware rule is **unknown**; "the new start (HA's floored minute) lies in the lock's future" explains the skew but not every case |
| Failed extensions | 2026-10-08 19:48 (HA's *W* 20:05), 10-09 02:05 (*W* 02:57), 10-09 21:07 (*W* 21:48), 10-10 17:40 (*W* 18:09): the record is at :00 of the previous end; the passage sensor turned `off` at that moment, so the integration never stored the extension. Two coincide with the gateway or the lock being offline |
| Restart that lost *W* | 2026-10-07: arrival 09:07 (*W* = 10:08); HA restarted 09:11 and the restore gave *W* = `2000-01-01` and an older *H*; the start run wrote the boot mark (D36). Motion continued (*H* reached 10:50) but R0 never extends when *W* is none; the firmware locked at 10:08:00 |
| Midnight | 2026-10-05, 10-10, 10-12, 10-14 at 23:59:00 (D30). On all four nights the 00:00 tick wrote a new window for the new day and the door **stayed locked** for at least 40 min afterwards (no `unlocked` state): a window written onto a locked door does not open it (`auto_unlock: false`) |
| R5 | 2 arrivals (2026-10-09 14:29, 10-10 16:39): R5's `lock.unlock` did not open the door (`unlocking` → `locked`); a credential 3–8 min later. Out of scope here (§6) |

## 3. What changes

| Amendment 1 | Amendment 2 |
|---|---|
| Window end = *H* + slack, ceiled, clamped to 23:59 and the night time (D30) | Window end *E* = today's 23:59, or the night time when night is enabled and still ahead today (D41) |
| R0 extends the window when *H* > *W* (D31) | R0 never writes to the lock (D42) |
| R1 writes when *W* is none, or *extend*, or *repair* | R1 writes when (*W* is none and the sensor is not `on`), or *W* has passed, or *repair* (D43) |
| The tick extends or repairs while occupied | The tick repairs, or renews after the 23:59 clamp, while occupied (D43) |
| A night guard stops R0 and the tick re-opening a window the night time ended | Removed: renewal only after the 23:59 clamp covers it, also after midnight (D43) |
| Input `passage_slack` | Removed (D44) |
| HA dead: the firmware locks at ≤ *H* + slack | HA dead: the firmware locks at *E* (D45) |
| — | Suite-wide test assertion: no enabling write while the lock's own window covers now (D46) |

Unchanged: *H* and its pushes (M, P, D27), classification, the label and hooks, R2 explicit lock, R3 settle (bolt →
re-arm if off → clear → *W* := none), R4 night, R5 and its guard, `start` = now floored to the minute, `days:
[today]`, `auto_unlock: false`, `all_day: false`, no write when end ≤ start, *W* written **before** an opening call
and **after** a closing one (D29), the boot mark and boot clear (D36), the notification projections (D37), the
5-minute safety net and the 2-minute grace, auto-lock never disarmed (D32).

## 4. Behaviour

### 4.1 States (amends amendment 1 §4.1)

| State | On the lock | Experience |
|---|---|---|
| **Occupied** | auto-lock armed (*S* s); a passage window `[start, E]` on today's weekday | the first unlock of a stay relocks after *S* s and R5 reopens it once (as today); every later unlock that day stays open. If HA dies, the firmware locks at *E* |
| **Resting**, **Vacant** | unchanged: no window; auto-lock armed; the bolt per policy | unchanged |

HA never disarms auto-lock and never unlocks except R5. A window is opened by R1 or renewed/repaired by R1 and the
tick; nothing extends a window; settles end it.

### 4.2 The window (replaces amendment 1 §4.2's end rule and caller table)

Definitions (local time):

- *E* = today's 23:59, or the night time when night is enabled and the night time is still ahead today.
- `start` = now rounded **down** to the whole minute, recomputed at every write (unchanged).
- *W*, `live`, the sentinel and the boot mark as in amendment 1 (`live` = the passage sensor is `on`).
- `passed` = *W* is not none and now ≥ *W*.
- `repair` = *W* is not none, the sensor reads `off` (not `unavailable`), and now < *W* (unchanged).
- `day_clamped` = *W*'s local time of day is 23:59 (the window ended at the day clamp, not at the night time).

**Write rule.** `write_window()` = if *E* ≤ `start` do nothing; otherwise set *W* := *E* **first**, then call
`configure_passage_mode` with `enabled: true`, `auto_unlock: false`, `all_day: false`, `start_time: start`,
`end_time: E`, `days: [today]`, then wait ≤ 10 s for `live`. No retry inside the run. (Only the end changed.)

Who calls it:

| Caller | Condition | Purpose |
|---|---|---|
| R1 (trusted, fresh unlock) | (*W* none and not `live`) or `passed` or `repair` | open the window at arrival; open a new day's window after a clamp; repair a failed write. A live window while *W* is none (HA lost its record, §4.4) is left alone |
| Safety net, while `now < H`, loaded ≥ 2 min | `repair` or (`passed` and `day_clamped`) | repair a failed write; carry an occupied cabin across midnight (§4.5) |
| R0 (motion / presence) | never | — |

**Invariant (HA healthy):** while occupied, the lock holds `[start, E]` for the day of the last write and *W* = *E*.
Every enabling write is made when the lock holds **no** window covering now: at an arrival (none yet), after a clamp
(the window ended), or after a failed write (none was stored). No write can therefore land on a live window, which is
the act that relocked the door in the field (cause 1 of §1). Writes per stay: one opening write and one clear, plus
one renewal per night the cabin is still occupied at 00:00, plus repair attempts (at most one per unlock and per
5-minute tick, as before).

**End rule.** Unchanged (amendment 1 §4.2): a settle calls `enabled: false` when *W* is not none, or `live`, or the
boot mark is set, and sets *W* := none only after the call returned.

### 4.3 Rules (amends amendment 1 §4.3)

| # | Name | Actions (changed parts in bold) |
|---|---|---|
| **R0** | Track activity | `H := max(H, now + M)` / `+ P`; `label(occupied)`. **No write to the lock** |
| **R1** | Occupy | `H := max(H, now + M)`; `write_window()` **if (*W* none and not `live`) or `passed` or `repair`**; `label(occupied)` |
| **R3** | Settle + refresh label | as amendment 1; when `now < H` (occupied) the safety-net **repair or midnight renewal** of §4.2 and the notification projection |

R2, R4 and R5 are unchanged. The night guard of amendment 1 (`night_ended_window`: "the night time has passed today
and *W* ≤ it") is removed: under this amendment a window ended by the night time has *W* = the night time, which is
never `day_clamped`, so the tick cannot renew it; `repair` needs now < *W*, which no longer holds after the night
time. The old guard compared against *today's* night time and therefore stopped protecting at midnight (a night
vacate whose clear raised, followed by activity past 00:00, let amendment 1's tick re-open the window); the new rule
holds on both sides of midnight.

### 4.4 Failure handling (amends amendment 1 §4.4)

- **A failed opening, renewal or repair write:** unchanged: the run dies at the call with *W* recorded, the sensor stays
  `off`, the tick repairs at most every 5 min, D37's notification reports it after 30 s and is dismissed when the
  window turns live or *W* becomes none. With *E* at the end of the day a failure persists until a repair succeeds or
  the cabin settles.
- **Failed extension:** no longer exists (amendment 1's bullet is withdrawn).
- **Restart that lost *W*** (the restore holds a value older than the last write, as on 2026-10-07): *W* reads none
  (boot mark) while the lock's window is live and already runs to *E*. Motion writes nothing (as before), an unlock
  writes nothing (new: *W* none **and** `live`), the door behaves as occupied, and the first settle's boot clear
  (D36) ends the window. If the lock's live window ends before *E* (a window from before this amendment's deploy, or
  one set in the TTLock app), the firmware locks at its end, the sensor turns `off`, and the next unlock opens a fresh
  window: fails towards locked, one credential.
- **Failed clear:** unchanged, but the residual hole of amendment 1 is now `[start, E]` on that weekday (up to a day,
  recurring weekly) until a clear succeeds or HA's boot clear runs (D45).

### 4.5 Midnight (amends amendment 1 scenario 12)

At 23:59 the firmware locks the door: the day's window ends. If the cabin is still occupied (`now < H`), the 00:00
tick renews: *W* := the new day's *E*, window `[00:00, E]`. The door stays locked (field evidence §2: four nights,
`auto_unlock: false`); every later credential unlock that day stays open. If the renewal raises, the 00:05 tick
repairs it (*W* recorded, sensor `off`). If the cabin settled before midnight, the settle cleared the window and
nothing is renewed; the next unlock opens a window. An unlock during the minute 23:59 writes nothing (*E* ≤
`start`); the cabin is then occupied, and the 00:00 tick renews.

### 4.6 Worked scenarios (amend amendment 1 §4.7)

1. **Arrival.** 14:15:00 `unlock by passcode` → R1: *H* = 15:00, window 14:15–23:59 written, *W* = 23:59 (sensor
   `on` 14:15:02). 14:15:30 `Auto Lock` → R5: `lock.unlock` → door open. Motion all afternoon: *H* advances; **nothing
   is written**. The household leaves at 18:40; at 19:25 the settle locks, clears, *W* := none.
4. **HA down mid-stay.** Window 14:15–23:59. HA dies 16:10. The door stays free until 23:59: an unlocked door stays
   unlocked, a locked door opens to any credential and stays open (it never opens by itself). At 23:59 the firmware
   locks. When HA returns, the first settle after the grace locks (already locked), clears the window, re-arms if
   needed.
5. **Night on at 23:00.** Window 14:15–23:00. At 23:00 R4 locks and clears; with HA dead the firmware locks at 23:00.
12. **Late night.** Occupied at 23:40 (window from the afternoon, *W* = 23:59). Nothing is written at 23:45. 23:59 the
    firmware locks. The 00:00 tick (*H* = 00:25): renews `[00:00, 23:59]` for Thursday; the door stays locked; the next
    entry from outside stays open. 00:25, living areas quiet → settle: lock (already locked), clear, *W* := none.
13. **Gateway unplugged at arrival.** As amendment 1, with *W* = 23:59 recorded; the repair after the replug makes the
    window live; the next entry stays open without a countdown.
14. **Explicit lock, then the dog.** Unchanged: R0 opens nothing.
15. **Restart that lost *W*.** 09:07 unlock → window 09:07–23:59. 09:11 HA restarts, the restore gives *W* none, the
    start run writes the boot mark. 09:31 unlock → the window is live → R1 writes nothing → the door stays open.
    10:50 the settle: lock, boot clear (one `enabled: false`), *W* := none.

## 5. Interface changes (amends amendment 1 §5)

| Input | Change |
|---|---|
| `passage_slack` | **removed** |
| `passage_helper` | description: "the end of the window this automation last wrote (the end of the day, or the night time)" |
| `night_time` | now the only thing that moves the window's end earlier than 23:59 |
| everything else | unchanged |

The blueprint description and the README say that the window runs to 23:59 (or the night time) and that HA's settle
ends it; the README's inputs table loses the slack row and its failure paragraph states the new bound.

## 6. Out of scope (with reasons)

- **R5 retry** (2 of 39 arrivals): the failure is an unlock that did not execute (`unlocking` → `locked`), whose cause
  is not in the data; a retry inside the run cannot follow a raising call (amendment 1 §2). Separate investigation.
- **The arrival in the minute before midnight** (1 of 39): a window cannot span midnight (`days: [today]`); the next
  credential opens one.
- **A window start offset for the lock's clock lag:** the lag mattered for writes onto a live window, which no longer
  happen; every arrival window went live.
- Guest-hours merge, a resting keep-alive, the upstream `RequestFailed` PR (D40): unchanged future work.

## 7. Tests (amends amendment 1 §7)

Harness:

- `tests/fakes.py`: `FakeTTLock` counts enabling `configure_passage_mode` calls made while the window it holds covers
  now (`live_writes`, never reset). A helper `lose_window()` (schedule dropped, sensor recomputed) replaces
  `set_passage(False)` wherever a test models "the lock lost its window", so the fake's schedule and its sensor agree.
- `tests/conftest.py`: `passage_slack` leaves `DEFAULT_INPUTS`; the `policy` teardown asserts `fake.live_writes == 0`
  next to the existing "never disarmed" assertion (D46).

Changed: T28 the arrival write has `end_time` = *E* ("23:59" on the harness day) and *W* = local 23:59; T30 the clamps
become the whole rule (night time ahead → the night time; passed → 23:59; *E* ≤ `start` → no write); T36 (`start`
recomputed at every write) moves to a repair and a renewal; T30b becomes the midnight renewal (one write `00:00–23:59`
for Thursday at the 00:00 tick, nothing from R0 afterwards); T30c is folded into T45. T29 and T39 (extension
cadence, failed extension) are withdrawn with the extension. Tests elsewhere whose expected calls included extension
writes are rewritten without them.

New (T41–T47):

- **T41** a long active stay writes once: arrival, then living-area motion every 10 min and presence changes for 8 h →
  exactly one `configure_passage_mode` call until the settle's clear.
- **T42** R0 never writes: motion and presence with *W* none, with *W* passed, and with *W* ahead and the sensor `off`
  (a failed arrival write) produce no lock call; the repair comes from the next unlock or tick.
- **T43** R1 writes when *W* has passed: night on at 23:00, R4's clear raises (*W* = 23:00 kept, the lock's window
  ended at 23:00), an unlock at 23:30 writes `[23:30, 23:59]`.
- **T44** a live window with *W* none (a restart lost the record) is left alone by an unlock: no write, the door stays
  unlocked, no R5; the first settle after an HA start clears it.
- **T45** the tick renews only after the day clamp: night on at 23:00, R4's clear raises (*W* = 23:00 kept), activity
  until 00:30 → the 23:05 … 00:30 ticks write nothing; an unlock at 00:31 writes the new day's window.
- **T46** the tick never writes while occupied with a live window: 2 h of ticks with *W* ahead and the sensor `on` →
  no lock call (and the suite-wide assertion of D46 holds in every test).
- **T47** the blueprint declares no `passage_slack` input.

Mutations (each must turn at least one test red): R0 writes when *H* > *W* again; *E* depends on *H* (`min(ceil(H +
15 min), E)`); the tick renews any passed *W* (drop `day_clamped`); `repair` ignores the sensor; R1 writes when *W* is
none regardless of `live`; R1 drops the `passed` case; R1 writes on every fresh unlock; drop the night clamp of *E*.
Amendment 1's mutations that target removed code (the slack, the extension
cadence, the night guard) are retired; the rest stay.

## 8. Deployment and acceptance (replaces amendment 1 §8 steps 3–5)

Deploy (needs the SSH master to the cabin, i.e. one YubiKey touch, and the HA API):

1. Preflight, read-only: the lock, the switch and the passage sensor are not `unavailable`; record *W*, *H*, the
   sensor and the door. Prefer a moment with *W* = none (cabin settled). If an amendment-1 window is live at the deploy,
   it ends at its old end (≤ *H* + 15 min); the first entry after that costs one credential (once).
2. Install the blueprint (remote sha256 = local); back up `automations.yaml`; rewrite the instance input without
   `passage_slack`; `check_config` clean; `automation.reload` (a reload writes no boot mark and calls nothing on the
   lock); verify the automation is `on` and the log has no new blueprint errors.
3. Record the deploy in a new acceptance file.

Acceptance battery (replaces amendment 1's B1–B8, which never ran). Temporarily M = 2, P = 1 (night off unless
stated); lock-clock times from `ttlock.list_records` (≥ 190 s apart), HA times from the recorder:

| # | Check | Expected |
|---|---|---|
| B1 | Arrival: unlock with the passcode, stand still | sensor `on` ≤ 3 s; *W* = today 23:59; `Auto Lock` at ~+30 s → R5 → the door open past the countdown; exactly one `configure_passage_mode` |
| B2 | No rewrites: walk the living areas for 20 min with the door unlocked | zero `configure_passage_mode` calls; no `AUTOMATIC_LOCK_TIMEOUT` record in the span; the door still `unlocked` at the end |
| B3 | Settle at *H*: living areas quiet for 2 min | `lock.lock`, then `enabled: false` (sensor `off`), *W* = none; no `configure_autolock` |
| B4 | HA down: night on at now + 15 min, reload, occupy; `docker stop -t 60` before *H*; no motion; wait past the night time; `docker start` | the lock's record shows `AUTOMATIC_LOCK_TIMEOUT` at the night time :00; after the start the first settle clears the window (one `enabled: false`) and the label settles; night off again |
| B5 | Gateway unplugged at arrival | the write raises, *W* = 23:59 recorded, sensor `off`; the countdown relocks, R5 silent; the `_window` notification at the next motion or tick ≥ 30 s later; replug → the next tick repairs (sensor `on`), notification dismissed; the next entry stays open without a countdown. If the cloud keeps answering -3002 after the replug, reload the TTLock config entry and note it |
| B6 | Explicit lock while occupied, then motion | bolt + `enabled: false` + *W* none; the motion writes nothing |
| B7 | A second credential unlock during the stay | no write (the trace shows the window rule false), the door stays open, no `Auto Lock` |
| B8 | Restore M = 45, P = 20, night off | the instance values confirmed in a trace; `passage_slack` absent |
| B9 | Field week (passive, 7 days after the deploy) | `AUTOMATIC_LOCK_TIMEOUT` records that are neither at *E*:00 (23:59:00 or the night time) nor within 40 s of an arrival unlock: **0** (was 14 in 10 days); enabling writes while the sensor read `on`: **0**; enabling writes per stay: 1, plus 1 per occupied midnight, plus repairs |

Report every number measured; anything not measured is reported as not verified.

## 9. Decisions record (continues amendment 1 §9)

| # | Decision | Reason |
|---|---|---|
| D41 | **Window end *E* = today's 23:59, or the night time when night is enabled and still ahead.** The window is written once per arrival and never extended. Replaces D28's bound *H* ≤ *W* ≤ *H* + slack and D30's end rule; D30's start, weekday, `auto_unlock` and "no write when end ≤ start" rules stand | Field data (§2): tracking *H* caused 14 of the 18 firmware relocks in 10 days, all during stays (9 rewrites of a live window, 4 unseen failed extensions, 1 restart that lost *W*). This is the fallback amendment 1 named in V5. The user chose it on 2026-10-15 over keeping the extensions behind a door spike |
| D42 | **R0 never writes to the lock.** Replaces D31's cadence | R0's only write was the extension; with *E* independent of *H* there is nothing to extend, and motion must still never open a window (T38) |
| D43 | **R1 writes when (*W* none and not `live`) or `passed` or `repair`; the tick, while occupied, when `repair` or (`passed` and `day_clamped`); nothing else writes `enabled: true`.** Amendment 1's night guard is removed | Every enabling write then happens while the lock holds no window covering now, so none can relock an open door. *W* none with a live window means HA lost its record (2026-10-07); the window already runs to *E*, rewriting it is the act that relocks, and the boot clear removes it at the settle. Renewing only after the day clamp carries a late night across midnight (amendment 1's behaviour, T30b; field-verified to leave the door locked) and never re-opens a window the night time ended, on either side of midnight. A night time of exactly 23:59 is indistinguishable from the day clamp (accepted) |
| D44 | **The `passage_slack` input is removed;** the deploy removes it from the instance | Nothing reads it; a dead input misleads whoever configures the blueprint |
| D45 | **Accepted cost:** with HA dead during a stay the door stays free (an unlocked door unlocked) until *E* instead of *H* + slack; a window HA could not clear recurs weekly on its weekday over `[start, E]` until a clear or HA's boot clear. Amends amendment 1 §1 and §11 | The user's choice; the deadline is still enforced by the firmware without HA (midnight, or the night time, which a site can set earlier for a tighter bound). The relocks this removes happened 14 times in 10 days; an HA death during a stay is rarer |
| D46 | **The test fake counts enabling writes made while its own window covers now; the suite fails on any** (teardown assertion, like D32's) | That write is the act that relocked the door in the field; a suite-wide assertion catches every path, including ones no single test names |
| D47 | **Out of scope:** an R5 retry, the arrival in the minute before midnight, a start offset for the lock's clock lag (§6) | Each has its own cause or no evidence of harm under this design; bundling them would hide which change fixed the complaint |
| D48 | **Acceptance B1–B9 replaces amendment 1's never-run B1–B8; B9, a passive field week, is the success measure** | The complaint is a frequency ("often"); only field counts can show it is gone |

## 10. To verify on the device (amends amendment 1 §10)

| # | Question | Status |
|---|---|---|
| V5 | Does a re-write of a live window while the door is open leave it open? | **Answered: not always** (9 of 170, §2). This design no longer writes onto a live window |
| V9 | Does a window written onto a locked door at 00:00 leave it locked? | **Answered: yes** on four nights (§2); B9 keeps counting |
| V6, V7, V8 | as amendment 1 | unchanged; B1/B3 observe V6 and V7 again |

## 11. Limitations (amends amendment 1 §11)

- With HA dead during a stay the door is free until 23:59 or the night time (D45).
- A clear that keeps failing until HA dies leaves `[start, E]` on that weekday, recurring weekly until HA returns.
- A window is lost across midnight; a cabin still occupied at 00:00 gets the new day's window from the 00:00 tick, and
  an arrival in the minute before midnight gets none.
- R5 still fails occasionally at arrival (2 of 39); the household then needs a second credential.
