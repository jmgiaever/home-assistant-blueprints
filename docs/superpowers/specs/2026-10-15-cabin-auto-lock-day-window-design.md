# Cabin auto-lock policy — amendment 2: one day window per arrival

**Status:** draft, 2026-10-15; revised after the spec review and a scoped re-review the same day (all findings
adopted, §12; the re-review was green). Amends
`docs/superpowers/specs/2026-09-23-cabin-auto-lock-passage-window-design.md` (*amendment 1*), which amends
`docs/superpowers/specs/2026-09-16-cabin-auto-lock-design.md` (the *base spec*). Where this document is silent,
amendment 1 stands. Decisions continue the numbering (D41–D49); a decision here that names an earlier decision
replaces it.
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
the day (or the night time), and HA ends it at the settle exactly as before. The three unintended causes disappear:
no rule writes onto a live window, there are no extensions to fail, and a lost *W* no longer shortens anything. The
user chose this on 2026-10-15 over keeping the extensions behind a spike at the door.

The accepted cost (D45): whenever HA cannot end the window at the settle — HA dead, or the lock unreachable because
the gateway is unplugged or the cloud fails — the firmware deadline is the end of the day (or the night time) instead
of *H* + 15 min, and an unlocked door stays unlocked until then.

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
| Midnight | 2026-10-05, 10-10, 10-12, 10-14 at 23:59:00 (D30). On all four nights HA received the relock as `Auto Lock` at 23:59:05–13 and the passage sensor turned `off` with it (a webhook recomputes the sensor), i.e. **before** the 00:00 tick. The 00:00 tick then wrote a new window for the new day and the door **stayed locked** for at least 40 min afterwards (no `unlocked` state): a window written onto a locked door does not open it (`auto_unlock: false`) |
| Outages | 2 of the 4 failed extensions coincided with the gateway or the lock being offline; the user unplugs the gateway now and then (amendment 1 §2) |
| R5 | 2 arrivals (2026-10-09 14:29, 10-10 16:39): R5's `lock.unlock` did not open the door (`unlocking` → `locked`); a credential 3–8 min later. Out of scope here (§6) |

## 3. What changes

| Amendment 1 | Amendment 2 |
|---|---|
| Window end = *H* + slack, ceiled, clamped to 23:59 and the night time (D30) | Window end *E* = today's 23:59, or the night time (rounded down to the minute) when night is enabled and the night time is still ahead today (D41) |
| R0 extends the window when *H* > *W* (D31) | R0 never writes to the lock (D42) |
| R1 writes when *W* is none, or *extend*, or *repair* | R1 writes when the lock shows no live window: (*W* none and the sensor not `on`) or (*W* recorded and the sensor `off`) (D43) |
| The tick extends or repairs while occupied | The tick repairs, or renews yesterday's day window after midnight, while occupied; both need the sensor `off` (D43) |
| A night guard stops R0 and the tick re-opening a window the night time ended (only until midnight) | Replaced: the renewal needs *W* = yesterday's 23:59 and today's night time not yet passed (D43) |
| Input `passage_slack` | Removed (D44) |
| HA dead or lock unreachable at the settle: the firmware locks at ≤ *H* + slack | The firmware locks at *E* (D45) |
| Arrival-failure notification while *W* is ahead; stuck-clear notification with `notify_actions` every tick | Arrival-failure only while occupied; stuck clear also covers the boot mark; its `notify_actions` run once (D49) |
| — | Test fake: counts enabling writes onto its own live window (suite fails on any); a webhook recomputes the sensor (D46) |

Unchanged: *H* and its pushes (M, P, D27), classification, the label and hooks, R2 explicit lock, R3 settle (bolt →
re-arm if off → clear → *W* := none), R4 night, R5 and its guard, `start` = now floored to the minute, `days:
[today]`, `auto_unlock: false`, `all_day: false`, no write when end ≤ start, *W* written **before** an opening call
and **after** a closing one (D29), the boot mark and boot clear (D36), the 30 s delay and the dismissal rule of the
arrival-failure notification (D37), the 5-minute safety net and the 2-minute grace, auto-lock never disarmed (D32).

## 4. Behaviour

### 4.1 States (amends amendment 1 §4.1)

| State | On the lock | Experience |
|---|---|---|
| **Occupied** | auto-lock armed (*S* s); a passage window `[start, E]` on today's weekday | the first unlock of a stay relocks after *S* s and R5 reopens it once (as today); every later unlock that day stays open. If HA dies or cannot reach the lock, the firmware locks at *E* |
| **Resting**, **Vacant** | unchanged: no window; auto-lock armed; the bolt per policy | unchanged |

HA never disarms auto-lock and never unlocks except R5. A window is opened by R1, renewed after midnight by the tick,
repaired by R1 or the tick; nothing extends a window; settles end it.

### 4.2 The window (replaces amendment 1 §4.2's end rule and caller table)

Definitions (local time):

- *E* = today's 23:59, or the night time rounded **down** to the whole minute when night is enabled and the night time
  is still ahead today. "Still ahead" is judged on the night time as configured (with its seconds); only *E* is
  rounded. (The rounding keeps *W* equal to the end the lock holds, which takes minutes; judging on the configured
  time keeps an unlock between the rounded and the real night time from writing a window to 23:59 just before R4.)
- `start` = now rounded down to the whole minute, recomputed at every write (unchanged).
- *W*, the sentinel and the boot mark as in amendment 1. *W* "recorded" = not none.
- `live` = the passage sensor reads `on`; `off` = it reads `off` (not `unavailable`). The integration recomputes the
  sensor at every coordinator update: every webhook (each lock record, e.g. an unlock or the firmware's relock), every
  poll and every service call; never on a timer (amendment 1 §2).
- `repair` = *W* recorded, `off`, and now < *W* (unchanged).
- `renew` = *W* equals **yesterday's** 23:59 (calendar arithmetic: today's 23:59 minus one day), `off`, and not (night
  enabled and today's night time has passed).

**Write rule.** `write_window()` = if *E* ≤ `start` do nothing; otherwise set *W* := *E* **first**, then call
`configure_passage_mode` with `enabled: true`, `auto_unlock: false`, `all_day: false`, `start_time: start`,
`end_time: E`, `days: [today]`, then wait ≤ 10 s for `live`. No retry inside the run. (Only the end changed.)

Who calls it:

| Caller | Condition | Purpose |
|---|---|---|
| R1 (trusted, fresh unlock) | (*W* none and not `live`) or (*W* recorded and `off`) | open the window at arrival; open a new one once *W* has passed; repair a failed write. A live window is left alone, also when *W* is none or older than what the lock holds (HA lost its record, §4.4) |
| Safety net, while `now < H`, loaded ≥ 2 min | `repair` or `renew` | repair a failed write; carry an occupied cabin across midnight (§4.5) |
| R0 (motion / presence) | never | — |

**Invariant.** With *W* recorded, every enabling write needs the sensor to read `off`; with *W* none, it needs the
sensor not to read `on`. So no rule writes while HA sees a live window, which is the act that relocked the door in the
field (§1). At an unlock the webhook has just recomputed the sensor; at midnight the firmware's relock record does
(§2). Writes per stay: one opening write and one clear, plus one renewal per night the cabin is still occupied after
midnight, plus repair attempts (at most one per unlock and per 5-minute tick, as before).

**End rule.** Unchanged (amendment 1 §4.2): a settle calls `enabled: false` when *W* is recorded, or `live`, or the
boot mark is set, and sets *W* := none only after the call returned.

### 4.3 Rules (amends amendment 1 §4.3)

| # | Name | Actions (changed parts in bold) |
|---|---|---|
| **R0** | Track activity | `H := max(H, now + M)` / `+ P`; `label(occupied)`. **No write to the lock** |
| **R1** | Occupy | `H := max(H, now + M)`; `write_window()` **if (*W* none and not `live`) or (*W* recorded and `off`)**; `label(occupied)` |
| **R3** | Settle + refresh label | as amendment 1; when `now < H` (occupied) the safety-net **repair or renewal** of §4.2 and the notification projections of §4.4 |

R2, R4 and R5 are unchanged. Amendment 1's night guard (`night_ended_window`: "the night time has passed today and
*W* ≤ it") is removed. It compared against *today's* night time and so stopped protecting at midnight: a night
vacate whose clear raised, followed by activity past 00:00, let amendment 1's tick re-open the window (reproduced in
the spike for this amendment). Under this amendment a window the night time ended has *W* = that night time, never
yesterday's 23:59, so `renew` cannot carry it; `repair` needs now < *W*; and `renew` is also refused once today's
night time has passed, which covers night times between 00:00 and 00:04 (they would otherwise race the 00:00 tick).
A night time of exactly 23:59 is indistinguishable from the day clamp (accepted).

### 4.4 Failure handling (amends amendment 1 §4.4)

- **A failed opening, renewal or repair write:** unchanged: the run dies at the call with *W* recorded; a raising call
  produces no coordinator update, so the sensor keeps reading `off`; the next unlock or tick repairs (at most every
  5 min). The arrival-failure notification (D37's 30 s delay and dismissal) is now created **only while occupied**
  (`now < H`, D49): after the settle nothing is retried, so "retrying" would be false; the settle's clear handles *W*.
- **Failed extension:** no longer exists (amendment 1's bullet is withdrawn).
- **Restart that lost *W*:**
  - *W* restored as none (the boot mark, as on 2026-10-07) while the lock's window is live: motion writes nothing,
    an unlock writes nothing (the sensor reads `on`), and the first settle's boot clear (D36) ends the window. Cost: no
    renewal at midnight (*W* is none), so a stay crossing midnight pays one credential after 23:59.
  - *W* restored as an **older** value (e.g. yesterday's 23:59 while the lock already holds today's renewal, or the
    night time after an arrival the restore lost): both writers wait for the sensor to read `off`, so nothing writes
    onto the live window; when that window ends, the rules continue from the sensor and *W*.
  - If the lock's live window ends before *E* (a window from before this amendment's deploy, or one set in the TTLock
    app), the firmware locks at its end, the sensor turns `off`, and the next unlock opens a fresh window: fails towards
    locked, one credential.
- **Lock unreachable at the settle** (gateway unplugged, cloud errors) with HA alive: the bolt call raises and the run
  dies before the clear; the door stays as it is (an unlocked door unlocked) and the window lives until *E*. The tick
  retries every 5 min (amendment 1). If the lock entity reads `unavailable`, "settle pending" is posted; otherwise
  the stuck-clear notification appears at *H* + 5 min.
- **Stuck clear** (amends I3 of amendment 1): reported also when only the boot mark is pending (a lost *W* with a live
  window), from the first tick whose minute is at or after *H* + 5 min. Its `notify_actions` run **once**: at the tick
  whose minute lies in `[H + 5 min, H + 10 min)`. Both bounds are judged on the tick's minute, not on the run's
  clock, so a run that starts late neither skips nor repeats the push. The persistent notification stays until a
  settle succeeds (D49). The projection waits until the automation has been loaded for 7 min (amendment 1), so a
  reload in the 7 min before that tick, or a restart that finds *H* long past, leaves only the persistent
  notification.
- **Failed clear:** unchanged, but the residual hole of amendment 1 is now `[start, E]` on that weekday (up to a day,
  recurring weekly) until a clear succeeds or HA's boot clear runs (D45). A settle whose clear raised leaves *W* =
  today's 23:59; if motion then keeps the cabin occupied past midnight, the 00:00 tick renews the window for the new
  day (accepted: the stuck-clear notification has fired).

### 4.5 Midnight (amends amendment 1 scenario 12)

At 23:59 the firmware locks the door: the day's window ends, and its relock record reaches HA within seconds (field:
23:59:05–13), turning the sensor `off`. If the cabin is still occupied (`now < H`), the 00:00 tick renews: *W* := the
new day's *E*, window `[00:00, E]`. The door stays locked (field evidence, four nights; `auto_unlock: false`); every
later credential unlock that day stays open. If the relock record is late, or absent because the door was already
locked at 23:59 (no relock happens; e.g. R5 failed at the arrival and nobody opened the door since), the renewal waits
for the first tick after the next coordinator update (the poll, at most 15 min, or any lock event). If the renewal
raises, the sensor stays `off` and the 00:05 tick repairs it. If the cabin settled before midnight, the settle cleared the window and nothing is renewed; the next
unlock opens a window.

An unlock during the minute 23:59 writes nothing (*E* ≤ `start`). If the cabin already held today's window (*W* =
23:59), the 00:00 tick renews; an arrival in that minute gets no window and the next credential after midnight opens
one (§6). If that unlock's countdown relock arrives after the renewal turned the sensor on, R5 undoes it, which
lets in the person who just used a credential (benign).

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
    firmware locks; 23:59:08 the relock record turns the sensor `off`. The 00:00 tick (*H* = 00:25): renews
    `[00:00, 23:59]` for Thursday; the door stays locked; the next entry from outside stays open. 00:25, living areas
    quiet → settle: lock (already locked), clear, *W* := none.
13. **Gateway unplugged at arrival.** As amendment 1, with *W* = 23:59 recorded; the repair after the replug makes the
    window live; the next entry stays open without a countdown.
14. **Explicit lock, then the dog.** Unchanged: R0 opens nothing.
15. **Restart that lost *W*.** 09:07 unlock → window 09:07–23:59. 09:11 HA restarts, the restore gives *W* none, the
    start run writes the boot mark. 09:31 unlock → the sensor reads `on` → R1 writes nothing → the door stays open.
    10:50 the settle: lock, boot clear (one `enabled: false`), *W* := none.
16. **Gateway unplugged at the settle.** Occupied, door unlocked, window to 23:59. 15:00 the gateway is unplugged; the
    household leaves. *H* = 15:45: the settle's `lock.lock` raises. The door stays unlocked. 15:50 the stuck-clear
    notification and one `notify_actions` push (or "settle pending" if the lock entity reads `unavailable`); every
    tick retries. 17:10 the gateway is back: the next tick locks, clears, dismisses. Never replugged: the firmware
    locks at 23:59.

## 5. Interface changes (amends amendment 1 §5)

| Input | Change |
|---|---|
| `passage_slack` | **removed** |
| `passage_helper` | description: "the end of the window this automation last wrote (the end of the day, or the night time)" |
| `night_time` | now the only thing that moves the window's end earlier than 23:59; seconds are ignored for the window |
| everything else | unchanged |

The blueprint description and the README say that the window runs to 23:59 (or the night time), that HA's settle
ends it, and that a dead HA or an unreachable lock leaves it until then; the README's inputs table loses the slack row.

## 6. Out of scope (with reasons)

- **R5 retry** (2 of 39 arrivals): the failure is an unlock that did not execute (`unlocking` → `locked`), whose cause
  is not in the data; a retry inside the run cannot follow a raising call (amendment 1 §2). Separate investigation.
- **The arrival in the minute before midnight** (1 of 39): a window cannot span midnight (`days: [today]`); the next
  credential opens one.
- **A window start offset for the lock's clock lag:** the lag mattered for writes onto a live window, which no longer
  happen; every arrival window went live.
- **Per-tick `notify_actions` for an arrival failure while occupied** (amendment 1 behaviour, unchanged): a long stay
  with the gateway unplugged pushes every 5 min, as before.
- **A `notify_actions` push for a window HA cannot end while the lock or its auto-lock switch is `unavailable`, or
  after a restart or reload that finds *H* past the push tick** (whole-branch review I1): a persistent notification
  still appears (settle pending, or the stuck-clear notification), and the Hytta instance sets no `notify_actions`.
  D45 makes such a window last until *E*, so a push anchored on the automation's load time is the follow-up.
- Guest-hours merge, a resting keep-alive, the upstream `RequestFailed` PR (D40): unchanged future work.

## 7. Tests (amends amendment 1 §7)

Harness (D46):

- `tests/fakes.py`: `FakeTTLock` counts enabling `configure_passage_mode` calls made while the schedule it holds covers
  now (`live_writes`, never reset), counted **before** the call's outcome is decided, so writes that raise or fail
  silently count too. `event()` (and therefore `unlocked_by()` and `auto_locked()`) recomputes the passage sensor
  first, as a webhook's coordinator update does, unless a test made the sensor `unavailable`. A helper
  `lose_window()` (schedule dropped, sensor recomputed) replaces `set_passage(False)` wherever a test models "the
  lock lost its window" (`test_t39b…`, test_07's "window vanished").
- `tests/conftest.py`: `passage_slack` leaves `DEFAULT_INPUTS`; the `policy` teardown asserts `fake.live_writes == 0`
  next to the existing "never disarmed" assertion.

Changed: T28 the arrival write has `end_time` "23:59" and *W* = local 23:59; T31/T32 the same values ("15:19"/"15:20"
→ "23:59"); T9 models the foreign window with a real schedule in the fake (the webhook refresh would erase a forced
sensor) and asserts that the unlock leaves it alone, then the settle clears it (its old tail, a forced sensor `off`
after the clear, was already a no-op); T30b becomes the midnight renewal (the relock record at 23:59:10, then one write `00:00–23:59` for
Thursday at the 00:00 tick; nothing from R0 afterwards; no renewal while the sensor still reads `on`). T29 and T39
(extension cadence, failed extension) are withdrawn with the extension; T30c is folded into T45.

New (T41–T57):

| # | Test |
|---|---|
| T41 | a long active stay writes once: living-area motion every 10 min and presence changes for 8 h → one `configure_passage_mode` until the settle's clear |
| T42 | R0 never writes: motion and presence after a failed arrival write (the tick repairs, R0 does not), and late at night with *H* > *W* = 23:59 and after *W* has passed |
| T43 | R1 writes when *W* has passed: night 23:00, R4's clear raises (*W* = 23:00 kept), activity keeps *H* ahead (no settle), a poll turns the sensor `off`, an unlock at 23:29 writes `[23:29, 23:59]` |
| T44 | a live window with *W* = boot mark is left alone by an unlock (no write, no R5); the settle's boot clear ends it |
| T44b | *W* none and the sensor `unavailable`: an arrival still writes the window (*W* none and the sensor not `on`) |
| T45 | the tick never renews a window the night time ended: night 23:00, R4's clear raises, activity until 00:30 → no write before or after midnight; an unlock at 00:30 writes `[00:30, 23:00]` for Thursday |
| T46 | 2 h of ticks with *W* ahead and the sensor `on` → no lock call |
| T47 | the blueprint declares no `passage_slack` input |
| T48 | a failed 00:00 renewal is repaired by the 00:05 tick |
| T49 | with night 23:00 and an arrival after it, the renewal writes `[00:00, 23:00]` |
| T50 | a cabin that settled before midnight gets no renewal |
| T50b | a cabin that settled before midnight with its clear raising (*W* = yesterday's 23:59 kept): the 00:00 tick renews nothing, it only retries the clear (D43: the tick writes only while now < *H*) |
| T51 | a restore that brings back yesterday's 23:59 while the lock holds today's renewal: neither the tick nor an unlock writes |
| T52 | only yesterday's 23:59 is renewed: a *W* from two days ago is not (motion never opens a window), yesterday's is |
| T53 | night time 00:00: R4's clear raises at 00:00, the 00:05 tick does not renew |
| T54 | night time 22:30:30: the window ends "22:30" and *W* = 22:30:00; an unlock at 22:30:10 (window ended, night time still ahead) writes nothing |
| T55 | a clear that keeps raising for an hour after *H*: the stuck-clear notification, `notify_actions` once |
| T56 | an arrival failure with the gateway gone for good: notifications and pushes while occupied, none after the settle |
| T57 | a stuck boot clear (boot mark, live window, the clear raising) is reported |
| T58 | explicit lock at 14:25:10 (*H* off the minute), the clear keeps raising; the 14:30 tick runs late at 14:30:15 (past *H* + 5 min by the run's clock, not by its minute) and the 14:35 tick late at 14:35:15 (past *H* + 10 min by the run's clock): exactly one push, at 14:35 |

Mutations (each must turn at least one test red). Added: R0 opens a window when *W* is none; R0 writes when *H* passes
*W*; *E* tracks *H* again; drop the night clamp (re-anchored); keep the night time's seconds; judge "still ahead" on
the rounded night time; `repair` ignores the sensor; never renew; renew while the sensor reads `on`; renew any earlier
23:59; renew after today's night time; R1 rewrites a live window when *W* is none; R1 writes whenever *W* is recorded;
R1 ignores a passed *W*; R1 writes on every fresh unlock; report an arrival failure after the settle; push a stuck
clear on every tick; time the stuck-clear push on the run's clock; never report a stuck boot clear; judge the
stuck-clear start on the run's clock; find yesterday's day end 24 h back; renew while the sensor is unavailable;
write the boot mark on every start; R1 opens only when the sensor reads `off` (these five from the plan review:
they back T58's lower bound, the DST rows of RF1, RF2, RF3 and T44b); renew or repair after the cabin settled (from
the Task 2 review: backs T50b). Retired with the code they targeted: "write the window on every push", "let R0 open a window after a
settle", "let R0 extend a window the night rule ended", "let the tick extend a window the night rule ended", "drop the
23:59 clamp". Re-anchored where the text changed: "repair while the passage sensor is unavailable" and the three
stuck-clear mutations. The rest stay as they are.

## 8. Deployment and acceptance (replaces amendment 1 §8 steps 3–5)

Deploy (needs the SSH master to the cabin, i.e. one YubiKey touch, and the HA API). Never half-complete:

1. Preflight, read-only: the lock, the switch and the passage sensor are not `unavailable`; record *W*, *H*, the
   sensor and the door. Prefer a moment with *W* = none (cabin settled). If an amendment-1 window is live at the
   deploy, it ends at its old end (≤ *H* + 15 min); the first entry after that costs one credential (once).
2. Back up the remote blueprint and `automations.yaml`; install the blueprint (remote sha256 = local); rewrite the
   instance input without `passage_slack`; `check_config`. On any error: restore both backups and stop **before** the
   reload. Then `automation.reload` (a reload writes no boot mark and calls nothing on the lock); verify the automation
   is `on` and the log has no new blueprint errors.
3. Record the deploy in a new acceptance file.

Acceptance battery (replaces amendment 1's B1–B8, which never ran). Temporarily M = 2, P = 1 (night off unless
stated); lock-clock times from `ttlock.list_records` (≥ 190 s apart), HA times from the recorder:

| # | Check | Expected |
|---|---|---|
| B1 | Arrival: unlock with the passcode, stand still | sensor `on` ≤ 3 s; *W* = today 23:59; `Auto Lock` at ~+30 s → R5 → the door open past the countdown; exactly one `configure_passage_mode` |
| B2 | No rewrites: walk the living areas for 20 min with the door unlocked | zero `configure_passage_mode` calls; no `AUTOMATIC_LOCK_TIMEOUT` record in the span; the door still `unlocked` at the end |
| B3 | Settle at *H*: living areas quiet for 2 min | `lock.lock`, then `enabled: false` (sensor `off`), *W* = none; no `configure_autolock` |
| B4 | HA down: night on at now + 15 min, reload, occupy; make sure the door is `unlocked` (R5 worked, or open it again); `docker stop -t 60` before *H*; no motion; wait past the night time; `docker start` | the lock's record shows `AUTOMATIC_LOCK_TIMEOUT` at the night time :00; after the start the first settle clears the window (one `enabled: false`) and the label settles; night off again |
| B5 | Gateway unplugged at arrival; keep the living areas active until after the replug and the next tick | the write raises, *W* = 23:59 recorded, sensor `off`; the countdown relocks, R5 silent; the `_window` notification at the next motion or tick ≥ 30 s later; replug → the next tick repairs (sensor `on`), notification dismissed; the next entry stays open without a countdown. If the cloud keeps answering -3002 after the replug, reload the TTLock config entry and note it |
| B6 | Explicit lock while occupied, then motion | bolt + `enabled: false` + *W* none; the motion writes nothing |
| B7 | A second credential unlock during the stay | no write (the trace shows the window rule false), the door stays open, no `Auto Lock` |
| B8 | Gateway unplugged at the settle: occupied, door unlocked, no automation reload in the 10 min before *H*, unplug, stay quiet | at *H* the bolt call raises (or "settle pending"); the stuck-clear notification from the first tick at or after *H* + 5 min, with one push; replug → the next tick locks, clears and dismisses |
| B9 | Restore the preflight values of M, P, night and night time (45, 20, off, 23:00) | the instance values confirmed in a trace; `passage_slack` absent |
| B10 | Field week (passive, the 7 days after the day B9 completes, so the battery's temporary settings and gateway unplugs stay out of it), measured with the committed tools `scripts/cabin_field/fetch.py` and `scripts/cabin_field/field_week.py` | (a) `AUTOMATIC_LOCK_TIMEOUT` records that are neither at *E*:00 (23:59:00 or the night time) nor within 40 s after a successful unlock made while the sensor did not read `on`: **0** (was 14 in 10 days). This is the measure of the complaint. It can count high (a window that ended on a locked door leaves the sensor `on` until the next poll), so each hit is inspected, after V11 is checked; it can count low when the sensor read a stale `off` or `unavailable` at an unlock. (b) changes of *W* made while the sensor read `on`: 0 (was 199). This is a proxy only: a rewrite with the value *W* already holds leaves no recorder trace, so the code-level guarantee is D46 and B2/B7 check writes in traces. (c) *W* changes per stay, with the same blind spot. (d) `notify_actions` pushes, with their causes |

Report every number measured; anything not measured is reported as not verified.

## 9. Decisions record (continues amendment 1 §9)

| # | Decision | Reason |
|---|---|---|
| D41 | **Window end *E* = today's 23:59, or the night time rounded down to the minute when night is enabled and the configured night time is still ahead.** The window is written once per arrival and never extended. Replaces D28's bound *H* ≤ *W* ≤ *H* + slack and D30's end rule; D30's start, weekday, `auto_unlock` and "no write when end ≤ start" rules stand | Field data (§2): tracking *H* caused 14 of the 18 firmware relocks in 10 days, all during stays (9 rewrites of a live window, 4 unseen failed extensions, 1 restart that lost *W*). This is the fallback amendment 1 named in V5. The user chose it on 2026-10-15 over keeping the extensions behind a door spike. The rounding keeps *W* equal to what the lock holds (it takes minutes); otherwise a night time with seconds leaves *W* up to 59 s ahead of the real end |
| D42 | **R0 never writes to the lock.** Replaces D31's cadence | R0's only write was the extension; with *E* independent of *H* there is nothing to extend, and motion must still never open a window (T38, T52) |
| D43 | **R1 writes when (*W* none and the sensor not `on`) or (*W* recorded and the sensor `off`); the tick, while occupied, when `repair` or `renew` (*W* = yesterday's 23:59, the sensor `off`, today's night time not passed); nothing else writes `enabled: true`.** Amendment 1's night guard is removed | Every enabling write then happens while HA sees no live window, so none can relock an open door, also after a restore that brings back an older *W* (review finding 1). The sensor is fresh when it matters: an unlock is a webhook, and the 23:59 relock record arrived within 5–13 s on all four field nights. Renewing only yesterday's day window carries a late night across midnight (amendment 1's behaviour, field-verified to leave the door locked) and nothing else: not a window the night time ended, not a stale *W* from days ago, and not after a night time between 00:00 and 00:04 |
| D44 | **The `passage_slack` input is removed;** the deploy removes it from the instance | Nothing reads it; a dead input misleads whoever configures the blueprint |
| D45 | **Accepted cost:** whenever HA cannot end the window at the settle — HA dead, or the lock unreachable (gateway unplugged, cloud errors) with HA alive — the door stays free (an unlocked door unlocked) until *E* instead of *H* + slack; a window HA could not clear recurs weekly on its weekday over `[start, E]` until a clear or HA's boot clear. Amends amendment 1 §1 and §11 | The user's choice; the deadline is still enforced by the firmware without HA (midnight, or the night time, which a site can set earlier for a tighter bound). Frequency: outages coincided with 2 of the 4 failed extensions in 10 days, and the gateway is unplugged now and then; the relocks this removes happened 14 times in the same 10 days |
| D46 | **The test fake counts enabling writes onto its own live window (before the outcome) and the suite fails on any; a webhook recomputes the fake's passage sensor** | That write is the act that relocked the door in the field; a suite-wide assertion catches every path, including ones no single test names. The rules now read the sensor, so the fake must refresh it where the integration does, or tests would run on a stale value the real system never has |
| D47 | **Out of scope:** an R5 retry, the arrival in the minute before midnight, a start offset for the lock's clock lag, per-tick pushes for an arrival failure while occupied, a push for a window HA cannot end while the lock is unavailable or after a restart past the push tick (§6) | Each has its own cause or no evidence of harm under this design; bundling them would hide which change fixed the complaint |
| D48 | **Acceptance B1–B10 replaces amendment 1's never-run B1–B8; B10, a passive field week, is the success measure, and its metric (a), the unexplained relocks, is the decisive one** | The complaint is a frequency ("often"); only field counts can show it is gone. The metrics exclude what the rules allow: a countdown after a successful unlock made while no window was live, and windows that end at *E*. The write counts are a proxy (same-value rewrites leave no recorder trace) |
| D49 | **Notification lifetimes:** the arrival-failure notification only while occupied (`now < H`); the stuck-clear projection also when only the boot mark is pending, from the first tick whose minute is at or after *H* + 5 min; its `notify_actions` run once, at the tick whose minute lies in `[H + 5 min, H + 10 min)`. Amends D37 and amendment 1's I3 | With *E* at the end of the day a failure can now last hours: the stuck-clear projection would push every 5 min until 23:59 (~100 pushes where amendment 1 made ~2), and the arrival-failure projection would keep saying "retrying" after the settle, when nothing retries. A stuck boot clear now leaves a window up to a day long, so it must be reported (review finding 3). The tick's minute (not the run's clock) decides, because *H* is not on a minute (an explicit lock sets it to the event time) and a run may start late: on the run's clock one push could become zero or two (re-review 2) |

## 10. To verify on the device (amends amendment 1 §10)

| # | Question | Status |
|---|---|---|
| V5 | Does a re-write of a live window while the door is open leave it open? | **Answered: not always** (9 of 170, §2). This design no longer writes onto a live window |
| V9 | Does a window written onto a locked door at 00:00 leave it locked? | **Answered: yes** on four nights (§2); B10 keeps counting |
| V10 | Does the relock record keep arriving within seconds of 23:59 (so the renewal happens at 00:00)? | Four of four nights in the field (§2), all with the door unlocked at 23:59; with the door already locked there is no record and the renewal waits for the poll. B10 records the renewal times |
| V11 | Does the lock's clock follow the change from summer time on 2026-10-25, the first clock change with day windows live? | Open. Before reading B10 (a), check that `server_date − lock_date` on records after 10-25 is seconds, not an hour: a lock an hour off ends every window an hour off, which can show up in (a) |
| V6, V7, V8 | as amendment 1 | unchanged; B1/B3 observe V6 and V7 again |

## 11. Limitations (amends amendment 1 §11)

- With HA dead, or the lock unreachable at the settle, the door is free until 23:59 or the night time (D45).
- A clear that keeps failing until HA dies leaves `[start, E]` on that weekday, recurring weekly until HA returns.
- A window is lost across midnight; a cabin still occupied after midnight gets the new day's window from the first
  tick after the relock record (or, with the door already locked at 23:59, after the next poll, ≤ 15 min), and an
  arrival in the minute before midnight gets none. After a restart that lost *W*, there is no renewal (one credential
  after midnight).
- The stuck-clear push is skipped when the automation was reloaded in the 7 min before its tick (D49).
- With `notify_actions` set, a window HA cannot end gets no push while the lock or its auto-lock switch is
  `unavailable`, nor after a restart or reload past the push tick (§6); a persistent notification still appears.
- "The tick's minute" is the run's start time floored to the minute. A tick run that waits 60 s or more in the queue
  (behind a run whose calls time out) can be judged on the next minute, so the one push can become none or two.
  `trigger.now` would be exact, but no test in this harness can tell it apart from the start time: accepted.
- R5 still fails occasionally at arrival (2 of 39); the household then needs a second credential.

## 12. Spec review, 2026-10-15 (one independent review; all findings adopted)

| # | Finding | Resolution |
|---|---|---|
| 1 | A restore of an older *W* lets the renewal or R1 write onto a live window | both writers need the sensor `off` when *W* is recorded (D43); T51 |
| 2 | The cost applies whenever the lock is unreachable, not only when HA dies | D45, §1, §4.4, §11, scenario 16; B8 |
| 3 | Notifications last until *E*: per-tick pushes for hours; "retrying" after the settle; stuck boot clear unreported | D49; T55–T57 |
| 4 | B9's metric contradicted the rules (stale sensor at midnight) | finding 1's rule makes "writes while `on`" zero by construction; the relock metric excludes what the rules allow (B10) |
| 5 | §4.5's 23:59 sentence read as "a 23:59 arrival gets a renewal" | reworded (§4.5) |
| 6 | Night times 00:00–00:04 race the renewal | `renew` refused once today's night time has passed (D43); T53 |
| 7 | "23:59" matched any past day | `renew` needs yesterday's 23:59 (D43); T52 |
| 8 | The renewal could write into an unreachable lock | the sensor must read `off` (D43) |
| 9 | "The 00:05 tick repairs a failed renewal" assumed a sensor that was usually stale | with the sensor `off` required before the renewal, it stays `off` after a raise; T48 |
| 10 | A lost *W* also loses the midnight renewal | documented (§4.4, §11) |
| 11 | T43 as written did not exercise *W* passed; mutation drift; counter placement; fake fidelity; missing tests | T43 keeps the cabin active; §7 retire/re-anchor list; counted before the outcome; `event()` recomputes the sensor (D46); T48–T50 |
| 12 | Deploy without blueprint backup/rollback; B4/B5 preconditions | §8 step 2; B4 needs the door unlocked, B5 continuous motion |
| 13 | A night time with seconds leaves *W* ahead of the lock's end | *E* uses the night time rounded down to the minute (D41); T54 |

Scoped re-review of the revised spec against the spike (green; four minor findings, adopted). The reviewer also
corrected its own premise for findings 4 and 9: at this site the sensor already reads `off` before the 00:00 tick
(§2); the adopted rules stay as they are.

| # | Finding | Resolution |
|---|---|---|
| R1 | "Still ahead" judged on the rounded night time lets an unlock just before R4 write a window to 23:59 | judged on the configured time, only *E* rounded (§4.2, D41); T54 extended |
| R2 | The one-shot push depends on the run's clock (fractional *H*, late runs) and is lost after a recent reload | judged on the tick's minute (§4.4, D49); reload caveat documented, B8 precondition; T58 |
| R3 | T9 no longer exercised "*W* none and live without a boot mark" | T9 uses a real foreign window and asserts no write at the unlock (§7) |
| R4 | The renewal assumes a relock record, which needs an unlocked door at 23:59 | §4.5, §11, V10 |

The plan review (2026-10-16) applied the plan's literal text stage by stage. These findings changed this spec:

| Finding | Resolution |
|---|---|
| T58 did not pin the lower bound of the one-push rule | T58 runs the 14:30 tick late (§7); mutation "judge the stuck-clear start on the run's clock" |
| RF1's DST rows, RF2, RF3 and one D43 clause were backed by no mutation | four mutations and T44b (§7) |
| B9 did not restore the night time that B4 changes | B9 restores the preflight values (§8) |
| B10 relied on session-scoped analysis scripts | committed, tested tools (`scripts/cabin_field/`, §8) |
| The start time stands in for the tick's time | limit documented (§11) |
| B10's write count cannot see same-value rewrites; failed codes and an `unavailable` sensor were misclassified | B10 (b)/(c) are labelled a proxy, (a) is the measure; unlocks count only when successful and made while the sensor did not read `on` (§8) |

## 13. Whole-branch review, 2026-10-16 (one independent review after Tasks 1–5)

| Finding | Resolution |
|---|---|
| I1: no `notify_actions` push for a window HA cannot end while the lock is unavailable, or after a restart or reload past the push tick, though D45 makes it last until *E* | Not on this branch: §6, D47, §11; the README states when the push happens. Hytta sets no `notify_actions` |
| M1: the arrival-failure notification kept saying "retrying every 5 minutes" after the settle | Reworded: it retries every 5 minutes only while occupied |
| M3: the battery's temporary settings could fall into the field week | B10 starts the day after B9 (§8) |
| M4: 2026-10-25 is the first clock change with day windows live | V11 (§10) |
| M5: no mutation for the repair's bound before *W* | Added (54 mutations) |
| M6: B10 (a) can over-count | Each hit is inspected (§8, `field_week.py`) |
| Field tools: `records()` kept user names and ids; `no_attributes` and the 40 s boundary were unpinned | `records()` keeps only what is read; three tests |
