# Cabin auto-lock policy — amendment 1: passage-window occupancy

**Status:** draft for review, 2026-09-23. Amends `docs/superpowers/specs/2026-09-16-cabin-auto-lock-design.md` (the
*base spec*). Where this document is silent, the base spec stands. Decisions continue the base numbering (D28–D40);
a decision here that names a base decision replaces it.
**Evidence:** `docs/superpowers/spikes/2026-09-22-passage-mode-spike.md` and the acceptance report
`docs/superpowers/acceptance/2026-09-17-cabin-auto-lock-hytta.md`.
**Target:** the same blueprint file, deployed to Hytta as a new version of the existing instance.

## 1. Why

The base design makes "occupied" mean *auto-lock switched off*. That is fine while Home Assistant is healthy, but
nothing re-arms the lock if HA dies after an arrival: the door then stays unlocked, or freely unlockable, until HA
returns or someone locks it by hand. The exposure is unbounded, and outages are real on this site (the Pi was off the
network from 16:00 to 20:38 on 2026-09-16; the gateway loses power for the outlet now and then). The base spec's
§11 claim that an outage costs "one extra code, never an open door" holds only when the outage begins with the door
armed.

The lock has a mechanism whose deadline survives without HA: a **passage-mode window**. During the window an
authorised unlock stays open (no countdown); when the window ends the firmware throws the bolt by itself, with the
gateway unplugged (spike check 1: bolt at exactly 22:32:00 by the lock's clock). This amendment makes the window the
occupancy mechanism and keeps auto-lock **permanently armed**. Then:

- with HA healthy, the door behaves as before: free during the stay, settled M after the last living-area motion;
- with HA dead, the firmware locks the door at the last deadline HA managed to write, at the latest at 23:59 (or at
  the night time), and only a credential opens it after that;
- every failure leans towards locked: a failed arrival write leaves the 30 s auto-lock in force, a failed extension
  locks at the previous deadline.

The user's words: *security before obscurity*. The accepted costs: one code after midnight on a late night, one code
after a failed extension while inside, and the lock's own guest-hours schedule is displaced (§4.5).

## 2. Verified context added by the spike (2026-09-22, live lock, `hass-ttlock` v0.15.0)

| Item | Fact |
|---|---|
| Window write | `ttlock.configure_passage_mode` (target the lock entity; `enabled`, `auto_unlock`, `all_day`, `start_time`, `end_time`, `days`) goes cloud → gateway → lock; on success the integration updates `binary_sensor.*_passage_mode` at once (HTTP 200 in 1–2 s). One window per lock; minutes of day; a weekday set |
| Firmware relock | The lock locks itself at the window's end minute (`AUTOMATIC_LOCK_TIMEOUT` record at 22:32:00 for a 22:28–22:32 window) with the gateway unplugged. The relock is silent (no voice prompt) |
| Countdown | A window written 2 s after an unlock does **not** cancel the countdown already running: the door relocked ~30 s after the unlock (handle-verified). An unlock made while a window is already active stays open (no countdown) |
| Simulated auto-lock | HA's `locked` / `Auto Lock` 30 s after an unlock is the integration's simulation (`coordinator._handle_auto_lock`, scheduled at the unlock webhook when `auto_lock_delay()` is not `None`); it is skipped when the passage sensor is on at the moment of the unlock. It is not evidence of the bolt |
| Lock records | Unlocks and button presses are uploaded within 3–4 s; countdown relocks are not uploaded at all (none within 20 min); the window-end relock appeared 3 min late. HA cannot observe firmware relocks promptly: the blueprint keeps its own clock |
| Failures | API errors raise `custom_components.ttlock.api.RequestFailed`, a plain `Exception`, **not** a `HomeAssistantError`. HA's script engine continues past an error only for `HomeAssistantError` subclasses (`helpers/script.py`: "Only Home Assistant errors can be ignored"), so `continue_on_error: true` does not help: **the automation run aborts at the failed call**, later steps of that run never execute, queued runs continue. This also applies to the base design's `configure_autolock` and `lock.lock` calls, whose in-run retry never runs on an API error (the 5-minute safety net is what retries them) |
| Gateway | After a power cycle the cloud kept answering errcode -3002 "The gateway is offline" for 20+ min while the gateway answered pings on the LAN; a reload of the TTLock config entry fixed it at once. The user unplugs the gateway now and then (power outlets) |
| Passage sensor | `binary_sensor.*_passage_mode` = "a window covers now" computed from the stored config and the clock at every coordinator update (webhooks, polls, service calls), not on a timer: it can read `on` for a while after a window ended; it has no attributes (the window's times are not exposed) |
| App | The phone's TTLock app relays lock events over Bluetooth when it is near the door; an app "remote" unlock at the door is a `BLUETOOTH_UNLOCK` and proves nothing about the gateway |

## 3. What changes

| Base spec | Amended |
|---|---|
| Occupied = auto-lock `off` (D3) | Occupied = the lock holds a passage window covering now with end *W* ≥ *H*; auto-lock stays armed (D28, D32) |
| R1 disarms; settle arms | R1 opens/extends the window; settle locks the bolt and **ends** the window; auto-lock is re-armed only if found off (D32) |
| One helper (*H*) | Two helpers: *H* (unchanged) and *W* = "passage window until", the end HA last wrote (D29) |
| R5 requires auto-lock `off` | R5 requires the passage sensor `on` (D35) |
| Passage sensor = guest hours, optional, suppresses the settle (D8) | Passage sensor = HA's own window, **required**, never suppresses the settle; guest hours withdrawn (D34) |
| Resting policy: bolt, arm, seconds (D24) | Resting policy: bolt only; the window always ends at a settle; auto-lock seconds are the single *S* (D33) |
| Night: HA locks at the night time | Same, and the window's end is clamped to the night time so the firmware enforces it too (D30) |
| — | New input `passage_slack` (D31); windows clamped to 23:59 (D30); write cadence bounded (D31); lazy failure notification (D37) |

Unchanged: R0 (motion + M, presence + P, D27 presence semantics), the monotonic-max timer *H*, classification and the
label/hooks (D20/D21), explicit lock (D5/D25), night (D6), trusted operators (D2), the queued mode and the 5-minute
safety net (D22), the test harness and the mutation discipline (D14), the repo (D13).

## 4. Behaviour

### 4.1 States

| State | On the lock | Label | Experience |
|---|---|---|---|
| **Occupied** | auto-lock **armed** (*S* s); a passage window `[start, W]` on today's weekday with *H* ≤ *W* ≤ *H* + slack (clamped) | `occupied` | the first unlock of a stay relocks after *S* s and R5 reopens it once (as today); every later unlock stays open. If HA dies, the firmware locks at *W* |
| **Resting** | bolt locked if `resting_lock_bolt`; no window; auto-lock armed | `resting` | household here but quiet; the next entry costs one credential and returns to Occupied |
| **Vacant** | bolt locked; no window; auto-lock armed | `vacant` | nobody here |

HA never disarms auto-lock and never unlocks except R5. Policies only strengthen: settles lock, end windows and
re-arm; only R1 opens a window and only R0/R1 extend one, and an extension never moves the deadline beyond
*H* + slack.

### 4.2 The window

Definitions (all local time; *H* as in the base spec):

- `slack` = `passage_slack` minutes (default 15).
- `end(H)` = *H* + slack, rounded **up** to the whole minute, then clamped to today's 23:59 and, if night is enabled
  and the night time is still ahead today, to the night time.
- `start` = the current time rounded **down** to the whole minute, recomputed at **every** write.
- *W* = the value of the passage helper (D29): the end HA last wrote, or the sentinel `2000-01-01 00:00:00` ("none").
  Any value before 2001-01-01 means none.
- `live` = the passage sensor is `on`.

**Invariant (HA healthy, writes succeeding):** while `now < H`, *W* = `end(H')` for the last *H'* that exceeded the
previous *W*, so *H* ≤ *W* ≤ *H* + slack unless a clamp (23:59, night time) pulls *W* below *H* on purpose. The firmware
never locks before the timer except at a clamp, and never later than `slack` after it; HA's own settle at *H* is the
precise lock, the firmware the backstop. Once `now ≥ H` and the settle has run, *W* = none and no window exists in the lock.

**Write rule.** `write_window()` = compute `end(H)`; if `end(H)` ≤ `start` (only possible in the last minute before
a clamp) do nothing; otherwise set the helper *W* := `end(H)` **first**, then call `configure_passage_mode` with
`enabled: true`, `auto_unlock: false`, `all_day: false`, `start_time: start`, `end_time: end(H)`,
`days: [today]`, then wait ≤ 10 s for `live`. No retry inside the run: if `live` does not follow, the repair rules
below take over at their bounded rate. The helper is written before the call so that an aborted run (§2,
failures) leaves the attempt on record: "*W* in the future while not `live`" is the signature of a failed write.

Who calls it:

| Caller | Condition | Purpose |
|---|---|---|
| R1 (trusted unlock) | *W* = none, or *extend*, or *repair* | open the window at arrival, extend it, or repair a failed write |
| R0 (motion / presence push) | *W* ≠ none and *extend* | extend an existing window; **never opens one** (after an explicit lock, motion must not create a window; only an unlock re-occupies, as in the base design) |
| Safety net (every 5 min) while `now < H` | *W* ≠ none and (*extend* or *repair*) | repair a failed write or a lost window at a bounded rate |

where *extend* = *H* > *W* **and** `end(H)` > *W* (the second part stops no-op writes once *W* sits on a clamp: with
*W* = 23:59 every push has *H* > *W* but the same `end(H)`), and *repair* = not `live` and `now < W` (a write was
recorded and the lock does not show it; the value may be unchanged, so the no-op check does not apply).

Write cadence: R0 rewrites only when *H* passes *W*, i.e. at most once per `slack` while activity continues
(H advances with every motion, W = H + slack at the last write). With the default 15 min that is ≤ 4 writes/h during
continuous activity, ~50 on a fully active day, plus one at arrival and one at the settle. Repairs are bounded by the
5-minute tick and by unlocks. No write is ever issued from two rules for the same reason, and no rule loops.

**End rule.** `end_window()` = if *W* ≠ none or `live` or *first-settle-after-reload* (§4.6): call
`configure_passage_mode` with `enabled: false`, wait ≤ 10 s for not `live`, and only **after** the call returned set
*W* := none. The helper is written after the call so that a failed clear keeps *W* and the next settle retries.

### 4.3 Rules (replaces base §4.3's table; helpers as defined there)

`vacate()` = lock the bolt if not `locked` (wait ≤ 10 s) → if the auto-lock switch is `off`:
`configure_autolock(enabled: true, seconds: S)` (wait ≤ 10 s) → `end_window()` → secure/dismiss (D26). Order: bolt,
re-arm, then end the window: a clear that raises must never skip the re-arm (final review I1).
`rest()` = the same, but the bolt only if `resting_lock_bolt`. The window **always** ends (D33).
`classify()`, `apply()`, `label()`, `refresh_label()` unchanged.

| # | Name | Triggers | Conditions | Actions |
|---|---|---|---|---|
| **R0** | Track activity | as base (activity sensors; persons per D27) | as base | `H := max(H, now + M)` / `+ P`; `write_window()` if *W* ≠ none and *H* > *W*; `label(occupied)` |
| **R1** | Occupy | as base (`UNLOCK` string, or the lock entity turning `unlocked`) | trusted-operator gate as base | `H := max(H, now + M)`; `write_window()` if *W* = none or *H* > *W* or (not `live` and `now < W`); `label(occupied)` |
| **R2** | Vacate now | `EXPLICIT_LOCK` string | — | `vacate()`; `H := now`; `refresh_label()` |
| **R3** | Settle + refresh label | time reaches *H*; lock entity returns from `unavailable`; safety net every 5 min; HA start (label only, + 2 min grace) | — | when `now ≥ H`, no activity sensor `on`, grace passed: if the lock, the passage sensor **or** the switch is `unavailable` → "settle pending" notification; else `apply(classify())`. When `now < H` (occupied): the safety-net repair of §4.2 and the notification projection of §4.4. Then always `refresh_label()`. **The passage sensor never suppresses a settle** |
| **R4** | Vacate at night | time equals the night time | night enabled | `vacate()`; `refresh_label()` |
| **R5** | Undo stale countdown | `AUTO_LOCK` string | enabled; **passage sensor `on`**; previous value `UNLOCK` and changed < 90 s ago; the passage sensor turned `on` less than 90 s ago (the arrival's own window), which bounds R5 by construction (final review I2) | `lock.unlock` once |

Why R5's guard is the sensor: the sensor turns on synchronously when the arrival write succeeds (1–2 s after the
unlock) and the countdown relocks at +30 s, so a successful write always satisfies it; a failed write leaves the
sensor off, R5 stays silent, and the door stays locked (fail towards locked). No ping-pong: R5's own unlock is made
while the window is live, so neither the lock nor the integration produces another `Auto Lock` (§2).

The `passage_off` trigger of the base design is removed (the sensor is HA's own window; the settle at *H* comes
first, and the safety net covers a missed one).

### 4.4 Failure handling (amends base §4.7)

- A TTLock call that fails at the API aborts the run (§2). Design consequence: **no step after a TTLock call may be
  load-bearing**; every rule must be correct when its run dies at the call, and the next run must be able to finish
  the job. Hence: *W* written before an opening write and after a closing one (§4.2); the settle idempotent and retried
  by the 5-minute tick; the label refreshed by the next run.
- Repairs and retries are rate-bounded by construction (§4.2): at most one attempt per unlock, per `slack`, and per
  5-minute tick. No tight loop against the cloud (user rule: ≥ 190 s between probes).
- **Arrival-window failure notification (lazy, D37):** a projection evaluated at the end of every run that reaches it
  and by every safety-net tick: if not `live` and `now < W` and the helper changed ≥ 30 s ago and the grace has passed
  → `persistent_notification.create` with a fixed id per instance ("arrival window failed; the door auto-locks;
  retrying"), idempotent on repeats. The optional `notify_actions` run only from the safety-net tick, so at most once
  per 5 min while the failure persists. Dismissed by a run that started with a *stale* window (W recorded, sensor off)
  and ended with the sensor on or *W* none (a repair, or a settle that cleared it); an ordinary tick never dismisses.
- A failed **extension** leaves *W* ahead of the lock's real end. The firmware locks at the real end (≤ M + slack early),
  the sensor turns off at the next coordinator update, and the safety net repairs within 5 min; a person inside pays
  one code at the next entry, followed by the countdown + R5 undo. Fails towards locked; accepted.
- A failed **clear** (settle) keeps *W*; the door is already locked by the preceding `lock.lock`; the next tick
  retries. If the clear fails for good and HA dies later, a stale window remains on that weekday: a credentialed unlock
  during `[start, W]` on that weekday stays open until *W*. Bounded hole, ≤ the window's length, one weekday.
- **Stuck clear (I3):** when a settle is older than 5 min (`exec_ts ≥ H + 300`) and the sensor still reads `on` with
  *W* recorded — and the settle is not merely blocked: the vacancy helper is readable and no activity sensor is `on`,
  the automation has been loaded longer than 7 min (the first tick after a load performs the deferred settle itself)
  and the lock and switch are reachable — a settle-id notification "could not end the passage window" is created
  before the retry (`notify_actions` from the tick); the next successful settle dismisses it (D26).
- The "settle pending" branch adds the passage sensor to the unreachable check (it shares the integration's
  availability).
- Upstream follow-up (not depended on): a PR to `hass-ttlock` deriving `RequestFailed` from `HomeAssistantError`
  would make `continue_on_error` effective and let runs finish; the design above stays correct with or without it.

### 4.5 Guest hours withdrawn (replaces base §4.5, D8)

The lock holds one passage schedule and this design uses it, so the TTLock app's own guest hours can no longer coexist
with the blueprint. Hytta has none. If a site needs guest hours later, the blueprint can merge a configured guest
schedule into the window it writes (a future input; the settle would then clamp instead of clear). Until then: the
README says that enabling the instance takes over the lock's passage schedule.

### 4.6 Restart and reload

As base §4.8, plus (amended during implementation, 2026-09-23): the `homeassistant: start` trigger fires only while HA
is starting (never on a reload), and its run records a **boot mark** in the passage helper (`2000-07-01 00:00:00`,
which every other rule still reads as "none") when *W* is none. The first settle that sees the mark runs
`end_window()` **unconditionally** (one cloud write per start) and forgets the mark; while the lock, the switch or the
passage sensor is `unavailable` the clear is deferred (the mark stays, "settle pending" is posted). Reason: HA may
have died with a window live and lost the last helper write (restore-state is dumped on a clean stop only);
clearing once after a start closes that gap when the cabin is vacant, and an age-based rule could not tell a start
from a reload. If the cabin is still occupied at boot (`now < H`), nothing is cleared: R1 overwrites the mark when it
opens a window, and a wrong *W* is repaired by the rules of §4.2.

### 4.7 Worked scenarios (amends base §4.9; numbers refer to the base list)

1. **Arrival.** 14:15:00 `unlock by passcode` → R1: H = 15:00, window 14:15–15:15 written (sensor on 14:15:02).
   14:15:30 `Auto Lock` (real + simulated) → R5: `lock.unlock` → door open, no further countdown. Motion all afternoon:
   H advances continuously; the window is rewritten at 14:30, 14:45, … (once per 15 min), each to H + 15.
4. **HA down mid-stay (replaces guest hours).** Last write at 16:02: W = 17:02 (H = 16:47). HA dies 16:10. Living-area
   motion until 17:30 is invisible; the firmware locks at 17:02. Whoever is inside opens with a code; that unlock relocks
   after 30 s (no HA, no window, no R5): the cabin is back to "code per entry" until HA returns. When HA returns at
   19:00: H restored = 16:47 < now → the first settle after the grace locks (already locked), clears the stale window,
   re-arms if needed; the next code re-occupies. Nothing was ever left open.
5. **Night on at 23:00.** Windows written after 22:45 end at 23:00 at the latest; at 23:00 R4 locks and clears, and
   with HA dead the firmware would have locked at 23:00 anyway.
12. **Late night, HA healthy.** Occupied at 23:40, H = 00:25 → W clamped to 23:59 → the firmware locks at 23:59 while
    the household is inside; leaving is always possible (inside handle); the next entry from outside costs one code →
    R1 writes 00:0x–00:40 for the new weekday. HA's own settle still happens at 00:25 if the living areas are quiet.
13. **Gateway unplugged at arrival.** Unlock 14:15:00 → the write raises -3002 → the run dies with W = 15:15 recorded,
    sensor off. 14:15:30 the countdown relocks; R5 stays silent (sensor off). Motion at 14:16 (R0: H = 15:01 < W → no
    extension) reaches the projection: notification at 14:16 (≥ 30 s after the recorded attempt). 14:20 tick: not live,
    now < W → repair attempt, fails again (that run dies; the notification persists). Gateway back 14:31 → 14:35 tick
    repairs → window live → notification dismissed; the next entry: unlock → countdown → R5 undo → open.
14. **Explicit lock, then the dog.** 21:00 `lock by lock key` → R2: bolt, clear, H := now. 21:03 living-room motion →
    R0: H = 21:48, W = none → **no window**; label `occupied`; the door stays locked and armed. 21:10 fingerprint →
    R1 → window 21:10–22:03.

## 5. Interface changes (amends base §5)

| Input | Change |
|---|---|
| `passage_mode_sensor` | **required** (was optional); domain `binary_sensor`, integration `ttlock` |
| `passage_helper` (new) | entity, domain `input_datetime`, **required**, date **and** time: "passage window until"; README shows the creation next to the vacancy helper |
| `passage_slack` (new) | number 5–60 min, default 15: how far past *H* the firmware deadline is written; bounds both the extra time a dead HA leaves the door open and the write rate (≤ 1 per `passage_slack`) |
| `armed_seconds` (S) | kept: the countdown HA re-arms when it finds auto-lock disabled; HA never disables it |
| `resting_arm_auto_lock`, `resting_armed_seconds` | **removed** (auto-lock is always armed at *S*) |
| `resting_lock_bolt` | kept (default true). README warns that `false` leaves an unlocked door unlocked: with no window and no unlock event there is no countdown |
| `night_time` | also clamps the window's end (§4.2) |
| `stale_countdown_unlock`, `stale_countdown_window` | kept; the guard is the passage sensor (§4.3) |
| everything else | unchanged |

Helper contract for *W*: written with `input_datetime.set_datetime` (`timestamp:` whole seconds), read through the
`timestamp` attribute; `unavailable`/`unknown` reads as none. The sentinel `2000-01-01 00:00:00` is written by
`end_window()`; the README documents it so nobody "fixes" the odd date by hand.

## 6. Implementation notes (deltas to base §6)

- New trigger ids: none; removed: `passage_off`. The `ha_start` run gains the boot-mark write.
- Window arithmetic lives in `variables:` as whole-second timestamps: `w_ts`, `w_none`, `end_ts` (H + slack, ceiled to
  the minute, clamped), `start_hhmm`, `end_hhmm`, `today_key` (`mon`…`sun` from `now().isoweekday()`), `live`,
  `window_due` (three branches), `window_stale`, `boot_pending`, `window_failed`, `clear_due`. All window state is
  read in an action-level `variables:` step at execution time (never at trigger time: a queued run must not act on a
  stale snapshot), on one execution clock `exec_ts`; a bare `false` in a Jinja branch is a truthy string under HA's
  native parsing, so boolean branches emit `{{ false }}`.
- Every TTLock call keeps `continue_on_error: true` (it still helps for `HomeAssistantError`s such as an unavailable
  entity) and is followed by a `wait_template` on the observable state; the ordering rules of §4.2 make the run's
  death at the call harmless.
- The helper write before an opening write uses the same whole-second rounding as *H* (final review I1 of the base).
- The blueprint still contains no entity ids or site specifics.

## 7. Tests (deltas to base §7)

Changed: T9 becomes "the settle ignores the passage sensor and ends the window"; T11 R5 requires the sensor on, not
the switch off; T18/T24/T25/T26 reduce to the two `resting_lock_bolt` values; T2 (occupy via the lock entity) must
also open a window. Every existing test that asserted `configure_autolock(enabled: false)` is rewritten: the call must
**never** occur (a suite-wide assertion in the fake).

New (T28–T40): T28 arrival writes exactly one window with `enabled`, `auto_unlock: false`, `all_day: false`,
`start_time` = floor(now), `end_time` = ceil(H + slack), `days` = [today], and *W* is set before the call (fake
records the helper at call time); T29 pushes within `slack` produce no write, the first push past *W* produces one,
and R0 never writes when *W* = none; T30 clamps: 23:59 and a night time ahead today, not one already passed, and no
write when end ≤ start; T31 a raising service aborts the run, *W* stays recorded, no retry before the next tick, the
tick retries, the notification appears after 30 s and is dismissed when the sensor turns on; T32 the settle locks,
then ends the window, then sets *W* := none only after the call; a raising clear keeps *W* and the next tick retries;
T33 the first tick after a reload clears once and the following ticks do not; T34 R5 is silent when the arrival write
failed; T35 auto-lock found `off` at a settle is re-armed at *S*, and no test path ever disarms; T36 `start` is
recomputed at every write; T37 a second unlock during a live window writes nothing; T38 motion after an explicit lock
opens no window; T39 failed extension: sensor off with *W* ahead → the tick repairs; T40 unavailable passage sensor
counts as unreachable at a settle.

Mutations added (each must turn a test red): write on every push (drop `H > W`); let R0 open a window when *W* = none;
drop the 23:59 clamp; drop the night clamp; set *W* := none before the clear call; skip `end_window()` in `vacate()`;
make R5 ignore the sensor; re-introduce a `configure_autolock(enabled: false)`; drop the boot-clear; drop the ≥ 30 s
condition of the notification.

## 8. Deployment to Hytta and acceptance (amends base §8)

1. Remove the spike probe automation `spike_ttlock_idle_write_probe…` (it writes `enabled: false` hourly and would
   clear live windows) and restore `automations.yaml` from its backup or delete the entry; reload.
2. Create `input_datetime.hytta_passage_until` (date + time) like the vacancy helper.
3. Update the instance: add `passage_helper`, `passage_slack` (15), drop the two removed resting inputs; keep the rest.
   Deploy with the existing script (`prod --restart`, `docker restart -t 60`).
4. Acceptance battery **B** with M = 2, P = 1, slack = 5 temporarily; lock-clock times from `ttlock.list_records`,
   HA times from the recorder:
   B1 arrival: unlock → sensor on latency, *W* = ceil(H + 5); Auto Lock at +30 s → R5 → door open past the countdown.
   B2 extension cadence: keep the living areas active for 20 min → exactly 4 writes, each to H + 5; no write between.
   B3 settle at H: `lock.lock`, then passage off (sensor off), *W* = none; no `configure_autolock` call.
   B4 HA down: occupy, note *W*, `docker stop` HA before H, no motion → the lock's record shows the firmware relock at
   *W*; start HA → first tick after the grace clears the window (trace shows one `enabled: false` write), label settles.
   B5 gateway unplugged at arrival: write fails, countdown relocks, R5 silent, notification at the next motion or tick; replug,
   the next tick repairs (sensor on), notification dismissed; next entry: countdown + R5 undo.
   B6 explicit lock while occupied: bolt + passage off + *W* none; motion afterwards opens no window.
   B7 night: enable night at now + 3 min → the next write clamps to it; at the night time R4 locks; disable again.
   B8 restore M = 45, P = 20, slack = 15, night off; confirm the instance values and the probe automation is gone.
5. Report measured numbers; the write count of B2 and the failure numbers of B5 decide the default slack and whether
   the upstream `HomeAssistantError` PR is worth doing first.

## 9. Decisions record (continues base §9)

| # | Decision | Reason |
|---|---|---|
| D28 | **Occupied = a passage window in the lock**, `[start, W]` on today's weekday with *H* ≤ *W* ≤ *H* + slack; auto-lock stays armed. Replaces D3 | With HA down, the base design leaves the door disarmed indefinitely; the firmware enforces a window end by itself (spike check 1). The user chose security over convenience: "at least this WILL lock the door eventually by H or latest by midnight" |
| D29 | A second **required** `input_datetime` helper holds *W*, the window end HA last wrote; it is written **before** an opening write and **after** a closing one; the sentinel 2000-01-01 means none | The integration exposes no window times and its API errors abort the run (plain `Exception`), so the only way to know what the lock holds and to leave a trace of a failed attempt is HA's own record, ordered so that every failure reads as "window missing" (repairable) rather than "window present" (unsafe) |
| D30 | Window geometry: `start` = now floored to the minute at **every** write; `end` = *H* + slack ceiled to the minute, clamped to 23:59 and to the night time; `auto_unlock: false`; today's weekday only. No window when end ≤ start | The lock takes minutes and one weekday set; the smallest stale hole is a window that starts at the last write; the firmware's end minute is exact (22:32:00); clamping makes midnight and the night time firmware-enforced. A midnight continuation would need the lock to auto-unlock at 00:00, i.e. an unlock not caused by a person, and its semantics are unverified: not built (one code after midnight accepted) |
| D31 | `passage_slack` input, 5–60 min, default 15; R0 extends only when *H* > *W*, so writes happen at most once per slack; repairs only per unlock and per 5-minute tick | The firmware deadline must track *H* within a bound, and each tracking write is a cloud + Bluetooth round trip (rate limits unknown, the user asked for ≥ 190 s between cloud attempts). 15 min bounds a dead HA to 15 extra minutes and an active day to ~50 writes; the acceptance numbers (B2, B5) may move the default |
| D32 | HA **never disarms** auto-lock; a settle re-arms it at *S* only when it finds the switch off | Auto-lock is the last line of defence when HA and the window are gone; re-arming only at settles avoids fighting a person who disabled it in the app during a stay while still restoring it before the cabin is left |
| D33 | Resting policy reduced to `resting_lock_bolt`; the window always ends at a settle. Amends D24 | With auto-lock always armed the arm/seconds options have no meaning, and keeping a window open past a settle would give at most `slack` extra minutes, not the "door free while the household is around" D24 wanted; that policy needs a keep-alive loop and is future work |
| D34 | The passage sensor is HA's own window indicator, **required**; it never suppresses a settle; guest hours (D8) withdrawn | The lock holds one schedule; the blueprint now owns it. Hytta has no guest hours; merging a guest schedule into the window is a future input |
| D35 | R5's guard is "passage sensor on" (was "auto-lock off"), and the passage sensor turned on within the stale window. Amends D9 | The countdown is not cancelled by the window write (spike check 2); the sensor turns on synchronously when the write succeeded and stays off when it failed, so the guard is exact and fails towards locked |
| D36 | The `ha_start` run records a boot mark in the passage helper; the first settle that sees it ends the window unconditionally (deferred while the lock is unreachable); other settles end it when *W* ≠ none or the sensor is on | HA may die with a window live and lose the last helper write; one write per start closes that hole without a periodic write. Keyed to the start trigger because an age-based rule fires after every reload and cannot tell a start apart (found by the tests, 2026-09-23) |
| D37 | The arrival-window failure notification is a lazy projection (window recorded, sensor off, ≥ 30 s old), dismissed by a run that started with such a stale window and ended with the sensor on or *W* none | The failing run cannot post anything (it is dead at the call); a projection evaluated by every later run needs no state and cannot outlive a repaired window (same shape as D26). Dismissing on every tick was rejected: it is noise in every trace and made exact-call tests meaningless. The stuck-clear projection (§4.4) waits until the automation has been loaded for 7 min: the first safety-net tick after a load (age 2–7 min) performs the deferred settle itself, so reporting a stuck clear there would push a false alarm on every restart with a stale window |
| D38 | Rate limits come from structure (one attempt per unlock, per `slack`, per tick), not from a backoff timestamp | A backoff needs a "last attempt" record; the helper's `last_changed` does not move when the same value is rewritten, so a timestamp-based backoff would either loop or need a third helper |
| D39 | `passage_off` trigger removed; the `lock_available` trigger and the 5-minute safety net remain the retry path | The sensor is no longer an external schedule; the settle at *H* precedes the window's end by construction |
| D40 | Upstream: propose `RequestFailed(HomeAssistantError)` to `hass-ttlock`; the blueprint must not depend on it | Would let runs survive API errors and retry in-run; a version pin on the cabin decides when it helps |

## 10. To verify on the device (amends base §10)

| # | Question | Impact if "no" |
|---|---|---|
| V5 | Does a re-write of the window (new start/end) while the door is open and passage active leave the door open? | If the lock relocks on a config change, every extension would lock the door. Fallback: write once at arrival with end = 23:59 (or the night time) and let HA's settle do all timing; this keeps the midnight bound but loses the *H* + slack bound |
| V6 | Does an HA-initiated `lock.unlock` (R5, "unlock by gateway") during a live window stay open like a passcode unlock? | If not, R5 must be followed by nothing (the door relocks again) and the first entry of a stay costs two codes |
| V7 | Does `enabled: false` while the door is open relock it, or leave it as is? | Either is fine: `vacate()` locks the bolt first |
| V8 | Idle-write reliability (spike check 4, hourly probe running until 2026-09-24) | Sets expectations for B5 and the notification frequency |

## 11. Limitations (deltas to base §11)

- The base §11 sentence "one extra code, never an open door" now holds for every outage, with the bound *W* ≤ H +
  slack (or 23:59 / the night time).
- A window is lost across midnight; late nights cost one code (D30).
- The lock's own guest-hours schedule is unavailable while the instance is enabled (D34).
- With `resting_lock_bolt: false` an unlocked door stays unlocked after the window ends (no event, no countdown).
- Residual stale-window hole: a clear that keeps failing until HA dies leaves `[start, W]` on one weekday (§4.4).
