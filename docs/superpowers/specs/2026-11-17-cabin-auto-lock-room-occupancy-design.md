# Cabin auto-lock policy — room- and presence-aware occupancy (W-5)

**Status:** revision 3, 2026-11-17, after the independent spec review
(`docs/superpowers/reviews/2026-11-17-room-occupancy-spec-review.md`, branch `review/w5-spec`, d9f4278, verdict
*revise*) and its scoped re-review of revision 2 (64c9b9b, *approve with changes*, N1–N7). Every finding is
answered in §14, which maps finding → change. Joachim's answers
are folded in:
- W-5 Q1: the stuck-sensor fix stays in this spec.
- Q2: M = 120 min, adjustable.
- Q3: R = 15 min, adjustable, bolt locked.

**Q4 answered (2026-11-18):** option 1, "Lock 5 min after leaving", so D = 5 min and D80 stands as written. The pre-deploy walk test V22 is a gate (D93).
W-6's journal checks V27/V28 are answered with no counter-example (§12).

**D94 (2026-11-18, found in the build, Joachim's W-5 Q6 answer "Fold the fix into W-5", card decision 5):** since HA
2026.10 a raising TTLock write no longer ends the run under `continue_on_error`, which broke D29 on the cabin's live
2026.11.1; the two `configure_passage_mode` calls drop `continue_on_error` so a raising write ends the run again
(§11.1). The harness runs HA 2026.10.4 (D88 as amended by D94).

**Amends** `docs/superpowers/specs/2026-10-15-cabin-auto-lock-day-window-design.md` (*amendment 2*). Amendment 2
amends amendment 1 (`2026-09-23-…-passage-window-design.md`), which amends the base spec
(`2026-09-16-cabin-auto-lock-design.md`). Where this document is silent, the earlier ones stand, except for the
earlier decisions it names as amended (D92). It does not depend on the amendment 3 draft (W-3, branch
`feat/cabin-lock-amendment-3`, D50–D62) and can merge with it (§9). Decisions start at D70, tests at T80, acceptance
at B19, and checks at V20.

**Classification:** bounded (an amendment to an existing blueprint).
**Target:** `automation/cabin_auto_lock.yaml`, deployed to Hytta as a new version of the existing instance.

## 1. Why

Joachim's answer to W-1 Q3 (2026-11-17), about cause C2 of the W-1 audit
(`docs/superpowers/investigations/2026-11-17-cabin-lock-audit.md`, branch `audit/w1-cabin-lock`):

> «If the last motion was in the living room and/or the kitchen, it should stay unlocked for a longer period. […] If
> the last movement was in the bedroom, it should stay in resting mode as long as I'm in the bedroom. If the last
> movement was in the kitchen or the living room, which shows that I'm available and awake, it should keep the lock
> unlocked for longer. Also, if I leave the home zone and am present at a different place, the door should lock
> immediately if nobody else, like Lucas, is present here.»

His three requirements:

- **R-a (awake):** the last motion in the kitchen or living room means he is awake and available. The door stays
  free longer than today's 45 min.
- **R-b (resting):** the last motion in the bedroom means he is resting, for as long as he stays in the bedroom.
- **R-c (leaving):** when the last person present leaves the home zone, the door locks at once, not after P or M.

How the design works today (master, D1–D49) is the contrast:
- Presence never keeps the door free.
- Every presence change on the site pushes the vacancy timer *H* by P = 20 min.
- The settle comes M = 45 min after the last kitchen or living-room motion transition.
- The bedroom sensor never moves *H*; it only picks *resting* over *vacant*.
- Both resting and vacant lock the bolt (`resting_lock_bolt: true`).

That is why the door locked at 11:24 on 11-17. The kitchen last went off at 10:39:33, the kitchen moved again at
11:33:59, and Joachim was at home throughout.

The evidence (§2) adds a fourth problem, found while preparing this design. It belongs to R-c's purpose and is in
the unsafe direction. **A motion sensor stuck `on` blocks every settle, so the door stays free with nobody home.**
On 11-16 Joachim was away from 10:48 to 22:21. The door read `unlocked` with a live window from 09:31 until the
lock's own 23:59 window end, because the kitchen and living-room sensors read `on` for 16 h and 14 h. His answer
to W-5 Q1 folds the fix (D78) into this spec.

## 2. Evidence (read-only, 2026-11-17)

**Sources.** The HA recorder over the REST API at `https://lav918-1.kgv14.dev`
(`/api/history/period`, `significant_changes_only=0`), 11-10 23:43 → 11-17 12:13 UTC+1, for:
- `person.lav918` and `person.lukas_alexander`, with attributes;
- the three motion sensors;
- the lock, the passage sensor, both helpers and the label.

The token was read from `~/.config/hass-lav918-token` and never printed. Nothing was written to HA or the lock.
The lock's own TTLock records were **not** read for this spec. HA saw the lock through polls only from 11-13 on,
because the webhook is down (audit C1). The recorder copy has no `last_reported`, so device-side reports come from
W-6 (S1–S8).

### 2.1 Presence

| Fact | Value |
|---|---|
| `person.lav918` absences shorter than 3 min (left the home zone and came back) | **7 in 6.5 days**: 0.0–2.5 min, mostly at `gps_accuracy` 200. For 5 of them, kitchen, living-room or bedroom motion was recorded during the absence or within 2 min after it (11-13 15:18, 11-14 12:54, 11-15 14:59, 11-15 15:14, 11-16 09:18), so he was inside. A lock "at once" on leaving would have locked on him about once a day |
| Real departures (absent 48–693 min) | the last kitchen or living-room transition came **5.4–10.2 min before** HA recorded the departure (11-13 15:45, 11-14 13:32, 11-15 15:39, 11-16 10:48; with accuracies 15, 71, 8 and 23 m) |
| Absences of 13–23 min on 11-11 (accuracy 200 m) | not classifiable: the motion sensors were `unavailable` then (audit C3) |
| `person.lukas_alexander` | `not_home` for the whole 6.5 days (and `unknown` twice). Whether Lukas was at the cabin is **not verified**; either way the blueprint cannot see him (UniFi Wi-Fi tracker only, base spec §2) |
| On-site zone moves | `Stabburet` 37, `Garasjen` 39, `Johanne` 18, `Ola Magnus` 18 state rows in 6.5 days, including 04:32 → 05:56 on 11-17 while the bedroom sensor showed him in bed |

### 2.2 Motion sensors

| Sensor | Transitions on → off | On-duration min / p10 / median / p90 | Long `on` episodes (> 30 min) |
|---|---|---|---|
| kitchen (`…kitchen_motion_detection_location_provided`) | 234 | 17 s / 32 s / 43 s / 115 s | 6, up to **982 min** (11-16 09:34 → 11-17 01:56) |
| living room (`…living_room_motion_detection_location_provided`) | 216 | 32 s / 32 s / 57 s / 204 s | 10, up to **849 min** (11-16 10:41 → 11-17 00:50) and 497 min (11-17 02:21 → 10:38) |
| bedroom (`…bedroom_motion_sensor_motion_detection`) | 121 | 60 s / 64 s / 68 s / 120 s | 1 of 147 min; and `on` since 11-17 09:37:57, still `on` at 12:13 |

**Bedroom onset vs. the living idle** (recorder, 122 bedroom on-edges; computed for D73). In 41 of them a living
sensor had been `on` for less than 30 min (not stuck) at the onset. That sensor's idle arrived:
- within 35 s of the bedroom onset in **13** cases (0–35 s; a pure tail: the idle comes 32 s after the last
  detection, S1);
- **46 s to 8 min** after it in 22 more (someone still moving in the kitchen or living room after the bedroom
  fired);
- much later in 6 (a lost idle).

There is a gap between 35 s and 46 s. 21 of the 122 onsets had a kitchen or living-room transition within ±20 s.

**W-6's findings** (`docs/superpowers/investigations/2026-11-17-motion-sensors.md`, branch
`audit/w6-motion-sensors`, b0f7693, §2, §4, §6, §7, §11; relayed 2026-11-17):

| # | Fact |
|---|---|
| S1 | Kitchen and living room are Shelly Wave Motion (blind time 5 s, clear time 30 s, defaults). While motion continues they **re-report every 5–35 s** (median 7–8 s; 97 % ≤ 35 s). The idle arrives 32 s after the last motion report (min 15, median 32, p90 33 s) |
| S2 | The bedroom is a Heiman HS1MS-Z with no parameters: **one report per episode**, idle ≥ 60 s after the last detection (median 66 s), and re-triggers are silent (10 re-reports in 162 episodes) |
| S3 | The long Shelly `on` episodes are **lost idles**, not activity. On 11-16 10:48–22:21 neither Shelly transmitted anything for 11.5 h while HA held both `on`. At least 6.4 % (kitchen) and 10 % (living room) of episodes lost their idle |
| S4 | HA updates `last_reported` on every Shelly re-report even while the state stays `on` (living room at about 12:18: `last_changed` 12:12:54, `last_reported` 12:18:41). The Heiman never re-reports |
| S5 | The bedroom's 3 h span from 11-17 09:37:57 (no transmission after 09:43) covers times he was in other rooms and away: **the span is not him** (a lost idle or a non-human trigger) |
| S6 | 4–5 % of Shelly motion notifications are lost inside a burst, and **16–20 % of the first motion after a pause**, which is the room-change event (S2 frame drops, a −73 dBm noise floor at the controller) |
| S7 | Whether the bedroom sensor sees other rooms: not decidable from data (42 of 162 bedroom onsets fall within ±20 s of a kitchen or living-room transmission) |
| S8 | At 3 of 4 known entries the living-room sensor fired 5–17 s after the unlock, but on 2 of those 3 the notification was lost before HA |
| S9 | **A received Shelly idle always follows a real detection about 32 s earlier.** Of 681 received idles, 664 came 32 s (p90 33 s) after a received motion report. The other 17 followed a report lost in transit (7 had a lux-only broadcast 3–45 s before). None of the 681 came within 5 s of a wake-up. Today's living-room idle at 10:38:20 followed 3,429 s of silence while he was moving (the kitchen fired at 10:38:01). Basis: the device manual and the observed timing; not the firmware source |
| S10 | 11-17 morning, device side (W-6 §7): kitchen re-report 09:36:52; living room lux at 09:40:26 and a **motion re-report at 09:41:11** with no state change (stuck `on` since 02:21:46); kitchen lux-only clusters at 09:43:03 and 10:03:29 (motion notifications lost). He was up and moving throughout |

### 2.3 The 11-16 incident (unsafe direction)

| Time | Event |
|---|---|
| 09:00 | window live (passage sensor `on`, *W* = 23:59) |
| 09:31:00 | lock `unlocked` (seen by poll) |
| 09:34:46 | kitchen `on` (stays on until 11-17 01:56:51) |
| 10:41:25 | living room `on` (stays on until 11-17 00:50:32) |
| 10:48:54 | Joachim leaves the home zone (GPS, 23 m) |
| 11:26:26 | *H* passes; the label goes `vacant` (the label does not check the sensors); **no settle**: `activity_on` is true, so `settle_due` is false |
| 22:21:53 | Joachim back |
| 23:59:00 | the firmware ends the window and locks (HA sees it at 00:06:22) |

The door was free for 12.5 h after *H*, 11.5 h of it with nobody tracked on the site.

### 2.4 Replays (against §5 with Hytta's values M = 120, R = 15, U = 45, V = 45, D = 5)

**11-17 morning, 09:00–11:40.** This is the reviewer's C1 sequence, with W-6's device-side reports (S10).

| Time | Event | *H* / activity |
|---|---|---|
| 09:01:10 | `Stabburet → home`: an on-site move (Stabburet's `in_zones` included `zone.home`), not an arrival | no push (D77) |
| 09:05:00 | kitchen off-edge (no bedroom on-edge within 45 s) | 11:05:00 |
| 09:08:31 | kitchen on-edge | 11:08:31 |
| 09:17:31 | unlock (poll) | unchanged (U < remaining) |
| 09:37:57 | bedroom on-edge (S5) | `min` → **09:52:57** |
| 09:41:11 | living room re-report under a lost idle (no trigger) | living **active** until 11:41:11 (report > 09:37:57 + 45 s) |
| 09:52:57 | *H* passes, but a living sensor is active | **no settle** |
| 10:20:05 | kitchen off-edge (bedroom on, but its on-edge is 42 min old) | 12:20:05 |
| 10:38:01 / 10:38:20 / 10:39:33 | kitchen on, living off, kitchen off | 12:39:33 |
| 11:33:59 → | kitchen activity | pushed on; **no lock while he is up** (the deployed design locked at 11:24:34) |
| 11:55:02 → 12:03:15 | `home → Stabburet → home`; at 11:55:02 `in_zones` included `zone.home` (accuracy 34 m) | an on-site move: present throughout, no R6, no push |

Under the first draft this sequence locked at 10:22:57 (R = 45), or at 09:52:57 with R = 15 (review C1).

The 11:55–12:03 absence is the one he would notice if it had been off-site. Then the departure would be confirmed at
12:00:02 with no motion since 11:55:02 (the bedroom's `on` dates from 09:37:57, which is no evidence), so **R6 would
lock**, and the return at 12:03 would cost a code. That is R-c as asked.

**11-17 night (recorder only).**
- 00:50:32: the living room's idle after a 14 h stuck span pushes *H* to 02:50:32. S9 says that idle is motion;
  he had been home since 22:21. The 00:55 tick renews the day window as it did in reality.
- 02:20–02:24: kitchen visits push *H* to about 04:25.
- 02:31:05: the bedroom on-edge pulls *H* to 02:46:05.
- 02:46:05: the settle locks the bolt and ends the window, unless living reports after 02:31:50 keep a sensor
  active. The recorder cannot show reports; B26 measures this.
- Later kitchen visits (03:32, 04:21) make him awake again. Each following bedroom edge (03:41, 04:27) pulls *H* to
  edge + 15 min.

The deployed design kept the window live all night (00:55 → 11:24), because the stuck living room blocked every
settle.

**11-16 (unsafe direction).** R6 locks at 10:53:54 (*t_d* 10:48:54 + D). The stuck sensors' last reports were
around 10:4x, before *t_d* + c, so they are no evidence (K10).

## 3. Goals, non-goals, anti-goals

- **Goals:**
  - R-a: kitchen or living-room motion keeps the door free for the awake delay M (Hytta 120 min) while someone
    tracked is present.
  - R-b: bedroom motion that comes after the kitchen or living room ends that early. The door then settles R
    (Hytta 15 min) after he went to the bedroom, and restless sleep never delays it. Motion in the kitchen or
    living room, including re-reports from a stuck sensor, makes him awake again.
  - R-c: when no tracked person is left on the site, the door locks D after the last one left, unless something
    moves or unlocks inside. Then nothing keeps it free longer than V (today's 45 min).
  - A stuck sensor no longer keeps the door free indefinitely.
- **Non-goals:**
  - the motion sensors themselves (why they miss a still person, why they stick `on`; W-6);
  - the dead webhook (C1);
  - arrivals that revive an `unavailable` lock (C4, W-3);
  - the 23:59 window end on an occupied cabin (F5);
  - Lukas's tracker;
  - a door sensor.
- **Anti-goals (the safe direction is binding):**
  - A door wrongly kept free is worse than one locked early. **No new rule may keep the door free longer than today
    (45 min after the last motion, or after an unlock) when no tracked person is present.** D91 enforces this.
    Every new delay is bounded.
  - HA still never unlocks except R5 (D12), and policies still only strengthen (D23).
  - Motion still never opens a window (D42).
  - A rule that misreads presence or a sensor fails towards locked.

## 4. Approaches

| | Approach | For | Against |
|---|---|---|---|
| **A** (chosen, D71) | **One deadline *H*, updated per room, plus a lazy "living activity" read at the settle.** Edges move *H*: living pushes (max) by M, or by V when nobody tracked is present; the first bedroom motion pulls (min); an unlock pushes by U; an arrival by P. Re-reports of a living sensor, which fire no trigger, count at the settle as activity for M after the report if they came after the last bedroom change (D78). R6 is state-derived | no new helper; restart-proof through *H* and recorder states; every new path reuses the existing settle and apply-policy code; *H* already moves backwards on an explicit lock (D25) | "the last room" is not stored. It is read from *H* and from the sensors' timestamps (`last_changed`, `last_reported`) |
| B | A third `input_datetime` (or `input_text`) helper holding the last room and the departure time; the settle computes the deadline from it | explicit, easy to read in a trace | a new **required** helper and input (interface change, deploy step, restore and boot cases like D29/D36); more writes. It still could not see re-reports without the lazy read |
| C | Instance settings only: raise M (F2c), set `resting_lock_bolt: false` (F2a), shorten P | no code | R-b cannot shorten anything and R-c cannot lock early. F2a leaves the door free all night. The stuck-sensor hole stays |
| — | R-c as "on a departure set *H* := now + D" | small | a false departure (7 in 6.5 days, §2.1) throws away the awake deadline. Rejected |
| — | A trigger on `state_reported` events for re-reports | edges and reports in one place | a run per re-report (every 5–35 s while anyone moves); `mode: queued` with `max: 100` would drop runs. The lazy read gives the same answer at the settle |

He talks about outcomes, not mechanisms, so the approach is the designer's call (A).

## 5. Behaviour (approach A)

### 5.1 Definitions

- **Living sensors**: the existing `motion_sensors` input (kitchen, living room). **Bedroom sensors**: the existing
  `resting_sensors` input.
- **On-edge / off-edge**: a state change `off → on` / `on → off` (unchanged trigger filter: both states known).
- **Tracked present** (D27, unchanged): a presence entity with state `home`, or with `zone.home` in its `in_zones`
  attribute. `unavailable`/`unknown` are not present (D16). **Someone present** = at least one presence entity is
  tracked present, or the presence list is empty (no trackers configured: the blueprint cannot tell, so it uses M as
  before).
- **The awake window *A*** = V once the departure is confirmed (below), M otherwise (D91). A GPS flip shorter than D
  never shortens it.
- **b** = 45 s, the separation between bedroom and living evidence (D73, D78).
- **t_B** = the latest bedroom on-edge, estimated per bedroom sensor: its `last_changed` when it reads `on`, and
  `last_changed − 60 s` when it reads `off` (the Heiman holds `on` at least 60 s after its last detection, S2).
  The bedroom's own idle therefore does not move t_B (review N1).
- **Load time** = the automation entity's `last_changed` (the existing `automation_age` basis; it moves on every
  `automation.reload`).
- **Living activity (D78).** A living sensor is **active** when it reads `on` and its `last_reported` is:
  - later than its own `last_changed`, i.e. a genuine re-report. A restored or freshly written state has
    `last_reported == last_changed`, and a fresh on-edge has already pushed *H* itself;
  - later than t_B + b (it saw motion after the last bedroom on-edge);
  - less than *A* ago.

  `activity_on` = some living sensor is active.
- ***t_d*** (the departure time): the latest `last_changed` of the presence entities, clamped to no earlier than load
  time + 120 s (D83). Any presence state change moves it, including absent → absent (`not_home` ↔ `unknown`, a drive
  through other zones). That defers R6 (m7), and it also keeps `departure_confirmed` false, so *A* stays M and D91's
  V bound does not apply until the churn stops for D (branch review m6; 6.5 days of data show two `unknown` blips).
  The hardening (leave `unknown`/`unavailable` persons out of the *t_d* max) was considered and **rejected** by the
  orchestrator: a flapping tracker while he sits still inside is exactly the lock-in case (direction b), and the
  churn only ever bounds the door by M instead of V.
- **Departure confirmed**: presence entities configured, nobody tracked present, now ≥ *t_d* + D, loaded ≥ 120 s.
- **c** = 120 s: the longest tail a sensor may show after its last detection (2× the bedroom's 60 s idle, S2; D81).
- **Motion since the departure** is one of:
  - some living or bedroom sensor reads `on` with `last_changed` > *t_d*;
  - some sensor reads `on`/`off` with `last_changed` > *t_d* + c;
  - a living sensor reads `on` with `last_reported` > *t_d* + c.

  A sensor reading `unavailable`/`unknown` gives no evidence either way (D81).
- **Co-revival**: the lock entity's `last_changed` lies within 5 s of the auto-lock switch's `last_changed`. All
  of a lock's entities change availability together in one coordinator update (W-3 §2 I1). A real unlock moves the
  lock and the trigger sensor, not the switch.
- **Unlock since the departure** (D82) is one of:
  - (a) the last-trigger sensor's value classifies as an unlock and its `last_changed` > *t_d*, and it is not
    within 5 s of the switch's `last_changed`;
  - (b) the lock entity reads `unlocked` with `last_changed` > *t_d*, and it is not a co-revival.

### 5.2 How *H* moves (amends base §4.3 R0/R1 and §4.4)

| Event | Change to *H* | Decision |
|---|---|---|
| living sensor on-edge | `H := max(H, now + A)` | D72, D91 |
| living sensor off-edge | `H := max(H, now + A)` **unless** a bedroom sensor reads `on` with `last_changed` > now − b (a bedroom on-edge within the last 45 s) | D73 |
| bedroom sensor on-edge | `H := min(H, now + R)`: it can only bring the settle earlier, never later; if *H* ≤ now + R, nothing | D74 |
| bedroom sensor off-edge | nothing | D74 |
| R1 unlock (trusted, fresh) | `H := max(H, now + U)` (was M) | D76 |
| presence arrival: known not-present → present, after an absence of at least D (`now − from_state.last_changed ≥ D`) | `H := max(H, now + P)` | D77 |
| presence departure, an on-site zone move, or a return within D (a GPS flip) | **nothing** | D77 |
| R2 explicit lock | `H := now` (unchanged, D25) | — |
| R6 departure lock | `H := now` if *H* > now | D84 |
| R6 departure confirmed but cancelled by motion or an unlock | `H := min(H, now + V)` | D91 |

"As long as I'm in the bedroom" (D75) is the time from his first bedroom motion until the next living motion:
a living on-edge, a living off-edge (D73), or a living report later than t_B + b (D78). Nothing else ends it: turning
over in bed (bedroom on-edges, min), the bedroom's own off-edges, GPS hops on the site and flips (D77), or the tail
of the living sensor he just left (D73's 45 s veto).

### 5.3 The settle (amends base §4.3 R3 and §4.4)

- `settle_due` = a settle trigger, the helper valid, **now ≥ *H***, **no living sensor active** (D78), and loaded
  ≥ 120 s. A living sensor that lost its idle blocks for at most *A* after its last report, the same as a received
  idle would have pushed. Real continuous motion keeps re-reporting, so it blocks for as long as people move (no M
  cap; review I1).
- **Classification (D86, my call):** `resting_recent` keeps today's window M: a bedroom sensor `on`, or changed
  less than M ago. Otherwise unchanged: resting when someone is tracked present or the bedroom is recent, else
  vacant. R (15 min) would flip the label to `vacant` 15 min after the last bedroom motion while someone untracked
  sleeps. The label drives the `on_<state>` hooks (heating, lights; D20). Resting is the cautious label, and the
  door is the same either way on Hytta.
- **Label (D87):** `vacant` while the departure is confirmed and clear (no motion and no unlock since, §5.4);
  otherwise `occupied` while now < *H* **or** a living sensor is active; otherwise the class. Without the activity
  clause the lazy activity would show `resting` while he is up. Without the departure clause, a report from before
  *t_d* or a recent bedroom change would show `occupied` or `resting` after he left, and the hooks would heat an empty
  cabin (review N2).
- The resting policy is unchanged: `resting_lock_bolt` (Hytta: true, Q3). Vacant locks, re-arms and clears.

### 5.4 R6: the departure rule (new; R-c)

| | |
|---|---|
| **Triggers** | (1) `departure`: a state trigger on `presence_entities` with `to: null` (state changes only) and `for: departure_delay` minutes (D = 0: `for` 0, so it fires at the change itself); (2) the existing 5-minute tick; (3) the existing `lock_available` trigger. No trigger at the departure itself when D > 0 |
| **When** | departure confirmed (§5.1) |
| **Lock** | if `departure_lock` is on, with no motion and no unlock since the departure: `H := now` if *H* > now, then apply the **vacant** policy through the existing apply step (bolt, re-arm if off, end the window, *W* := none; the same unreachable / retry / notify handling and event-marker guard), then refresh the label |
| **Cap** | otherwise (motion or an unlock since the departure, or `departure_lock` off): `H := min(H, now + V)` (D91). Someone untracked is inside, or the site does not want the lock; either way the vacancy rule of today applies |

R6 is idempotent and strengthen-only. Once the door is locked and no window is left, later ticks make no calls, and
the cap is a no-op once *H* ≤ now + V. A later failure of a condition never undoes what R6 did (D23).

### 5.5 Cases

| # | Case | Outcome | Decision |
|---|---|---|---|
| K1 | Up and about: kitchen at 10:38–10:39, sitting still in the living room afterwards (M = 120) | *H* = 12:39; no settle at 11:24; later kitchen motion pushes on | D72 |
| K2 | Bedtime: living off 22:00 (*H* 00:00); bedroom on-edge 22:10 | *H* = 22:25 → resting settle, bolt locked, window ended | D74 |
| K3 | Restless night: bedroom on-edges 22:10, 22:20, 22:24, 23:30 | *H* stays 22:25 | D74 |
| K4 | Kitchen → bedroom with the kitchen's tail: bedroom on 22:00:20, kitchen idle 22:00:52 | the idle is within 45 s of the bedroom on-edge: no push; *H* = 22:15:20. **Residual:** if the living sensor keeps seeing him for more than 13 s after the bedroom fired (the doorway, or an overlapping view, S7), its idle comes more than 45 s later and pushes *H* to idle + M. Bedtime is undone until the next bedroom on-edge, which pulls *H* back to edge + R (11-17 night: every 2–40 min), and at most for M while he is present. Data: 22 of 41 onsets had a living idle 46 s–8 min later (§2.2) | D73 |
| K5 | Bedroom → kitchen in the morning | kitchen on-edge, or re-reports of a stuck kitchen after t_B + b → "awake"; the bolt stays as it is (D12). The first trip out costs a credential if resting locked the bolt; that unlock opens the day window (R1) | D75, D78 |
| K6 | GPS hops between on-site zones at night, or a flip shorter than D | no push; the resting settle is not delayed | D77 |
| K7 | Last phone leaves, nothing moves | R6 locks D after *t_d* (the `departure` trigger), at the latest at the next tick | D79, D84 |
| K8 | GPS flip: `not_home` for 0–2.5 min while he sits inside | the `for` timer restarts on the return; present again, so R6 does nothing. A flip longer than D with no motion inside **locks** (locked early: the safe direction). **With D = 0 (Q4 option 3)** every flip locks: about once a day (§2.1) | D80 |
| K9 | He walks out through the kitchen; HA sees the departure 5–10 min later | the kitchen's tail ends long before *t_d* (§2.1); R6 locks at *t_d* + D | D81 |
| K10 | Departure while a living sensor is stuck `on` (11-16) | its `last_changed` and `last_reported` are before *t_d* + c: no evidence; R6 locks at *t_d* + D (11-16: about 10:54 instead of 23:59). A re-report from it after *t_d* + c (someone moving under a lost idle) cancels | D81 |
| K11 | Lukas (or a guest without a tracked phone) stays inside and moves | motion since the departure: no lock. At confirmation the **cap** sets *H* ≤ now + V, and from then on his motion pushes by V. When he leaves, untracked, the door settles V after his last motion, exactly as today | D79, D91 |
| K12 | Lukas stays inside, still or asleep | R6 locks D after Joachim left. He can always open from inside; coming back costs a code. With `resting_lock_bolt: true` the settle would lock a sleeping Lukas anyway | D79 |
| K13 | Someone unlocks after the departure (a guest, Lukas, W-3's revival arrival by webhook) | unlock since the departure: no lock; the cap applies; R1 runs as today | D82 |
| K14 | Joachim's tracker goes `unavailable` while he is inside, alone | nobody present; R6 locks after D unless motion. Locked early (safe direction). Not seen in the 6.5 days of data | D83 |
| K15 | HA restarts while nobody is present | the `for` timer is lost; *t_d* is clamped to load + 120 s, so restored states count for nothing; the first tick at or after load + 120 s + D locks unless motion or an unlock after that | D83 |
| K16 | Departure while the lock is `unavailable` (door unlocked with a live window, the 11-16 shape) | the existing "settle pending" path. When the lock revives `unlocked` together with its auto-lock switch, the revival is a co-revival and **no** unlock since the departure, so R6 still locks: by the `lock_available` run or the next tick. If the lock revives alone (the switch already available, or still `unavailable` when R6 evaluates), the revival counts as an unlock, R6 is cancelled, and the cap bounds the door to V (review N7) | D82, D91 |
| K17 | Explicit lock, night (R4), arrival (R1), R5, the 23:59 window end | unchanged; R6 only strengthens | D84 |
| K18 | A living sensor loses its idle while someone is home | it blocks the settle for at most *A* after its last report (the same as a received idle); a sensor that keeps re-reporting blocks while it reports | D78 |
| K19 | The bedroom sensor stuck `on` (11-17 from 09:37:57; S5: not him) | it shortens *H* once (its on-edge); living reports after it + b make him awake again (§2.4); it keeps the class resting | D74, D78 |
| K20 | A lost first motion after a pause (S6) | a lost living on-edge: the next re-report counts (D78) and later edges push. A lost bedroom onset (one report per episode, S2): no shortening until the next bedroom episode, bounded by *A* after the last living motion | D74 |
| K21 | A false bedroom onset (spill or overlap, S7) while he then sits still in the living room | a 15-min fuse (R); his living reports after the onset + b defuse it, but a still person reports nothing, so the door locks: early, the safe direction, but his complaint. **Gated before deploy** by V22's walk test (D93) | D74, D93 |
| K22 | A motion sensor's availability round-trip (a zwave-js reconnect, audit C3) during the D window | it comes back `on` or `off` with a fresh `last_changed`, which counts as motion since the departure: no lock, the cap applies. Counted in B26 (b) | D81 |
| K24 | An `automation.reload` (HA reloads every automation when any automation is saved in the UI) while he sits still under a stuck living sensor | its reports from before the reload still count (D78 reads no load time); the door stays free. R6's *t_d* clamp moves to the reload + 120 s, which defers a pending departure lock by at most 2 min | D78, D83 |
| K23 | `resting_lock_bolt: false` (other cabins) with a stuck bedroom sensor, a phone left at the cabin, or a dead phone reading `home` | the class stays resting and the door stays free; R6 does not help because the person counts as present. Documented in the README and the input description; Hytta locks while resting (Q3) | §6 |

## 6. Interface (amends amendment 2 §5)

| Input | Change | Range | Default | Hytta |
|---|---|---|---|---|
| `motion_delay` (M) | renamed in the UI to **"Awake delay (M)"**: minutes the door stays free after the last kitchen or living-room motion while someone tracked is present. **Adjustable in the blueprint and in the instance's settings** (Q2) | 1–720 | 45 | **120** |
| `vacancy_delay` (V) | **new**: minutes the door stays free after the last motion while **no tracked person is present** (today's value) | 1–720 | 45 | 45 |
| `unlock_delay` (U) | **new**: minutes an unlock keeps the door free when nothing moves after it | 1–720 | 45 | 45 |
| `resting_delay` (R) | **new**: minutes after the first bedroom motion before the door settles; bedroom motion can only bring the settle earlier. Adjustable (Q3) | 1–720 | **15** | **15** |
| `departure_lock` | **new** boolean: lock when no tracked person is on the site any more | — | true | true |
| `departure_delay` (D) | **new**: minutes nobody tracked must be present, with nothing moving or unlocking inside, before the departure lock; 0 = at once (Q4 option 3) | **0**–60 | 5 | **5** (Q4 pending) |
| `presence_delay` (P) | description: "minutes an arrival on the site keeps the door free"; departures, on-site moves and returns within D no longer push | unchanged | 20 | 20 |
| `resting_lock_bolt` | description gains: "Off: a phone left at the cabin, or a bedroom sensor stuck on, keeps the door free indefinitely" (K23) | — | unchanged | true |

The blueprint description and the README get a paragraph on rooms (awake, resting), the departure lock with its
cancel rule and the vacancy cap, the lazy activity of a stuck sensor, and that every delay can be changed in the
automation's settings.

**Implementation notes** (for the plan, not binding where the plan finds a simpler equivalent with the same tests):
- The bedroom on-edge needs a new trigger (`resting_motion`, `from: "off"`, `to: "on"`).
- `push_delay_minutes` and the max-only push become a `new_h` computation with three modes (max, min, none). Keep
  `push_ts > h_ts` for max, and use `push_ts < h_ts` for min.
- `activity_on` becomes the D78 template. It reads `s.last_reported`, which is verified to exist in templates
  (review, HA 2026.11.1 `helpers/template/states.py`).
- R6 becomes a top-level variable `departure_confirmed` plus `departure_clear` (no motion, no unlock). `policy` gains
  `departure_confirmed and departure_clear and departure_lock → vacant`, after the explicit lock and the night and
  before `settle_due`. The cap is a helper write next to the existing push.
- **Harness pin (D88, m5):** the plan bumps `homeassistant` in `uv.lock` from 2026.8.3 to the cabin's 2026.11.1
  (D14), and runs the existing suite on the bump before any new test.

## 7. Tests (amends amendment 2 §7)

Harness (D88). `tests/conftest.py` gains:
- `set_person(entity, state, in_zones=None)`;
- `report(sensor)`: a same-state `hass.states.async_set`, which updates `last_reported` only and fires no trigger
  (verified in the review);
- the default inputs `vacancy_delay: 45`, `unlock_delay: 45`, `resting_delay: 15`, `departure_lock: False`,
  `departure_delay: 5`.

The default `departure_lock: False` keeps the existing tests' expectations, and new tests set it to true. Existing
tests keep M = 45. With the persons in their default state (Joachim `home`), *A* = M, so the existing timing tests
stay valid. These existing tests and mutations are re-anchored to arrivals only, and the plan lists them by name:
- the tests behind D27's push rule (the on-site move and departure pushes);
- the mutations "push the timer on moves outside the site too" and "require the home state for a presence push".

Tests that relied on the unlock pushing M use U (same value by default).

**Values per row:** M = 120, R = 15, U = 45, V = 45, D = 5, Joachim `home` and Lukas `not_home`, unless the row
says otherwise. Every time is local, Wednesday. 5-minute ticks fall on :00, :05, ….

| # | Test |
|---|---|
| T80 | kitchen on 10:38:01, off 10:39:33 → no settle at 11:24:34; settle (resting, bolt, clear) at 12:39:33 |
| T81 | living off 22:00:00 (*H* 00:00:00); bedroom on-edge 22:10:00 → *H* = 22:25:00; the settle at 22:25 locks and clears |
| T82 | bedroom on-edges 22:10, 22:20, 22:24 → *H* stays 22:25 |
| T83 | *H* = 22:05 (unlock 21:20, nothing since); bedroom on-edge 22:00 → *H* unchanged (min) |
| T84 | kitchen on 22:00:00, bedroom on 22:00:20, kitchen off 22:00:52 → no push; *H* = 22:15:20 |
| T84b | bedroom on 22:00:00, kitchen on 22:05:00, bedroom off 22:06:00 → *H* = 00:05:00 (a bedroom off-edge does nothing) |
| T84c | kitchen stuck `on` since 18:00 with no reports; bedroom on 21:00:00, off 21:01:06; kitchen off 22:00:00 → *H* = 00:00:00 (an idle after silence is motion, S9) |
| T84d | bedroom on 07:00:00, off 07:01:06; kitchen on 07:01:10, off 07:01:42 → *H* = 09:01:42 (the veto needs a bedroom **on-edge** within b, not its idle) |
| T85 | bedroom on 22:00:00 and stays `on` (stuck); kitchen on 22:05:00, off 22:06:00 → *H* = 00:06:00 (the bedroom's on-edge is 6 min old, outside b) |
| T86 | living on 08:00 with no report after 08:00:10 (lost idle), off 11:00:00 → *H* = 13:00:00 |
| T87 | **11-17 morning (review C1):** living `on` since 02:21:46 with no reports; kitchen on 09:08:31 (*H* 11:08:31), kitchen report 09:36:52; bedroom on-edge 09:37:57 (*H* → 09:52:57); `report(living)` at 09:41:11; kitchen off 10:20:05 → no lock call through 12:20:04; *H* = 12:20:05; label `occupied` throughout |
| T87b | bedtime with a stuck living sensor: living `on` with its last report 21:59:50; bedroom on-edge 22:00:00 → the settle locks at 22:15:00 (a report before t_B + b is not activity) |
| T88 | continuous activity longer than M: kitchen on 08:00:00, `report` every 20 s until 11:00:00, then off 11:00:32 → no settle before 13:00:32; settle then (review I1: no M cap) |
| T88b | living stuck `on` since 06:00 (its on-edge pushed *H* to 08:00), `report(living)` at 09:01:00, nothing after; an unlock at 09:15 (*H* = 10:00) → no settle at 10:00, 10:05 … 11:00; settle at the 11:05 tick (*A* from the last report, not from the on-edge, not 90 s) |
| T87c | getting up under a stuck living sensor (review N1): living `on` since 05:00 with no reports; bedroom on-edge 07:00:00 (*H* → 07:15:00); `report(living)` at 07:00:20, 07:00:40, 07:01:00, 07:01:20, 07:01:30; bedroom off 07:01:06; nothing after → no lock call at 07:15 (t_B = 07:00:06, so the reports from 07:01:00 count); active until 09:01:30, so the settle comes at the 09:05 tick |
| T88c | restart: HA restarts at 10:00:00; the living sensor is restored `on` (`last_reported == last_changed`), *H* in the past, no reports → the first tick after the grace (10:05) settles |
| T88e | reload (review N6): living stuck `on`, `report(living)` at 09:58:00 after the last bedroom on-edge; *H* in the past; `automation.reload` at 10:00:00 → no settle at 10:05 … 11:55 (the report counts until 11:58:00); settle at the 12:00 tick |
| T88d | label: *H* past, a living sensor active (a report 2 min ago, after t_B + b) → label `occupied`; after *A* without reports → the class |
| T89 | unlock 14:00, nothing moves → settle at 14:45 (U, not M) |
| T90 | presence pushes: `home → Stabburet` (in_zones has zone.home) → *H* unchanged; `home → not_home` → unchanged; `not_home → home` after 30 min away → `max(H, now + P)`; `not_home → home` after 2 min away (a flip) → unchanged |
| T91 | R6: window live, door unlocked, living off since 13:50, Joachim `home → not_home` at 14:01:00 → at 14:06:00 (between ticks) `lock.lock` + clear; *H* = now; label `vacant` |
| T92 | flip: `not_home` 14:04:00, `home` 14:06:00 (the 14:05 tick inside) → no lock call through 14:30 |
| T93 | as T91, kitchen on 14:03:00, off 14:03:40 → no lock call; at 14:06 *H* := min(*H*, 14:51); then settle at 14:51 (vacant) |
| T93b | as T91, kitchen on at 14:01:30 (inside c), no report after it (lost idle), still `on` at 14:06 → no lock call |
| T93c | living stuck `on` since 09:00 (no reports), departure 14:01:00, `report(living)` at 14:04:00 → no lock call |
| T94 | tail: kitchen on 14:00:50, off 14:01:22; departure 14:01:00 → R6 locks at 14:06:00 |
| T95 | 11-16: living `on` since 09:00, kitchen `on` since 09:34, last reports 10:40 (after the last bedroom on-edge); a bedroom change at 09:00; departure 10:48:54 → R6 locks at 10:53:54, and the label reads `vacant` from 10:53:54 through 12:00 (review N2: not `occupied` from the 10:40 reports, not `resting` from the bedroom change) |
| T96 | webhook-only unlock: door already `unlocked`; departure 14:01; `unlocked_by("unlock by passcode")` at 14:03 (the lock entity does not change) → no lock call; the cap applies |
| T96b | poll-only unlock: door `locked` with a live window; departure 14:01; the lock entity `locked → unlocked` at 14:03 with no trigger-sensor change → no lock call |
| T97 | Lukas `home`, Joachim leaves → no R6 |
| T98 | Lukas `unavailable`, Joachim leaves → R6 locks |
| T99 | departure into `Work` (in_zones without zone.home) → R6 locks |
| T100 | `home → Stabburet` and nothing moves for 30 min → no R6 |
| T101 | restart: nobody present; the automation loads at 14:00; persons and sensors restored at 14:00:03 → no R6 before 14:07 (load + 120 s + D); R6 at the 14:10 tick; with a kitchen on-edge at 14:03 instead → no lock |
| T102 | `departure_lock: false`, T91's sequence → no lock call before the settle; *H* ≤ 14:51 from the cap; settle (vacant) at 14:51 |
| T103 | `presence_entities: []` → no R6 and no cap ever; living pushes use M |
| T104 | bedroom `on` since before the departure → R6 locks; a bedroom on-edge after the departure → no lock |
| T105 | R6 with the door already locked, no window, auto-lock on → no service call; label `vacant` |
| T106 | as T91, the lock entities go `unavailable` at 14:02 (lock, switch, passage sensor, trigger sensor together) and revive at 14:08 with the lock `unlocked` (co-revival) → `lock.lock` + clear by 14:10 at the latest |
| T107 | label window M: bedroom changed 20 min ago, nobody present, `departure_lock: false`, *H* past → label `resting` |
| T108 | GPS attribute updates every minute while away (state stays `not_home`) → exactly one `departure`-triggered run, and R6 at *t_d* + D |
| T109 | R6 then an arrival: Joachim back at 15:00 with an unlock → R1 opens the window as today |
| T110 | night 23:00, departure 22:58:00 → R4 at 23:00 and R6 at 23:03 are both idempotent; one bolt, one clear |
| T111 | untracked occupant: Joachim's kitchen on-edge 14:00:30 (*H* 16:00:30); he leaves 14:01:00; Lukas (untracked) kitchen on 14:03:00, off 14:03:32 (pushes by V: *H* stays 16:00:30); at 14:06:00 R6 is cancelled (motion) and the cap sets *H* = 14:51:00; Lukas's kitchen on 14:20:00, off 14:20:32 → *H* = 15:05:32; settle (vacant) at 15:05:32 |
| T112 | departure confirmed (Joachim left 13:00, Lukas untracked moved at 13:02 so R6 is cancelled): a living sensor stuck `on` with its last report 14:10:00 → active until 14:55:00 (V), not 16:10:00 |
| T114 | a flip with motion inside (review N3): Joachim `home → not_home` 14:04:00, kitchen on 14:04:30, off 14:05:02, `not_home → home` 14:06:00 → *H* = 16:05:02 (M; the departure was never confirmed), not 14:50:02 |
| T113 | D = 0: Joachim leaves 14:01:00 → R6 locks at 14:01:00 (the state trigger itself); a flip of 1 min also locks |
| T119 | D94: the arrival write raises a `HomeAssistantError` (not `RequestFailed`) → the run ends at the write with *W* recorded and the sensor `off`; the label is deferred to the next run; the tick repairs the window and raises the arrival-window notice (the T31 path) |
| T120 | D94: the clear raises a `HomeAssistantError` at the settle → the bolt is locked, the run ends at the clear with *W* kept; each tick retries the clear; after five minutes the stuck-clear notice "could not end the passage window" with one push; the clear that succeeds forgets *W* and dismisses it (the T32 path); the bolt is locked, so the notice does **not** carry "The door is also unlocked." |
| T121 | D94 edge case: the clear raises while the passage sensor already reads `off` → the run ends with *W* kept; the next tick ends the window and forgets *W* (no stuck-clear notice, since the window is off) |
| T123 | D94, the gateway offline (review I1): `lock.lock` and the clear both raise at the settle (×100 each) → at *H* the run ends at the clear with the door `unlocked`, *W* kept and no notice; at the first tick ≥ *H* + 5 min "could not end the passage window" with exactly one push, its message ending "The door is also unlocked."; once both calls succeed, the next tick locks, clears, forgets *W* and dismisses the notice |
| T124 | D91, U > V (Task 6 review I1): U = 60, V = 45; R6 locks at 14:06; Lukas (untracked) unlocks by passcode at 14:11 → *H* = 14:56:00 (min(U, V)), not 15:11; the door settles at 14:56 or the first tick after it |
| T125 | D95, home, late settle (branch review I1, probe a): Joachim home; living `on` 09:10 with no idle, re-reports to 10:30 (active to 12:30); the gateway offline from 12:00 (`lock.lock` and the clear raise) → the settle at 12:30 sets *H* := 12:30 and fails; through 13:30 "could not end the passage window" with **exactly one** push |
| T126 | D95, away, R6 with *H* long past (probe b): M = 60; living `on` 09:10 (*H* 10:10), re-reports to 10:40; gateway offline; Joachim `not_home` 10:45 → R6 at 10:50 cannot lock and leaves *H* at 10:10; the settle first applies at 11:25 when the activity ends and sets *H* := 11:25; through 12:30 the stuck-clear notice with **exactly one** push |
| T130 | D95: T126's setup, then a reload at 12:31 while away → R6 re-confirms after the reload; still **exactly one** push (Fix A review I1) |
| T131 | D95: a settle at *H* 11:11 with the gateway offline (one push at 11:20), then Joachim leaves 11:33 and a late R6 runs at 11:38 → no second push (Fix A review I2) |
| T125b | D95 (re-review n1): T125 with the late-settle tick running at T + 4 ms → *H* = T (a whole second) and the push at T + 5, not T + 10 |
| T130b | D95 residue with Hytta's values (re-review N1): T130's scene with M = 120 and a reload at 12:31 while away → **two** pushes through 13:30, *H* 12:40, the lock stays `unlocked` (no door effect) |
| T132 | D95 gap (a) (re-review N2): living stuck `on` since 19:00 (*H* 21:00), re-reports to 22:00; gateway offline; bedroom onset 22:00:30 → 0 pushes through 23:59, *H* stays 21:00 |
| T127 | D73, a living on-edge is never vetoed (review m7): bedroom on 22:00:00, kitchen on 22:00:20 → *H* = 00:00:20 (by M = 120) |
| T128 | D81, a bedroom sensor `on` at *t_d* that goes `off` after *t_d* + c is motion since the departure (review m8): R6 cancelled, the cap applies |
| T129 | D95: an on-time settle (at *H* or the first tick after it) leaves *H* unchanged; it guards against re-arming the push on every tick |
| T122 | D94 harness fact (replaces the D29 harness pin in `test_00_harness.py`): under HA ≥ 2026.10 a plain `Exception` from a service call ends the run when the step has no `continue_on_error`, and is continued past when it has one |

Mutations (each must turn at least one test red):

| Mutation | Killed by |
|---|---|
| living sensors push by R (or U) instead of *A* | T80 |
| the bedroom on-edge pushes with max instead of min | T82 |
| drop the bedroom shortening | T81 |
| the bedroom shortening also on off-edges | T84b |
| drop the off-edge veto | T84 |
| the veto counts any bedroom change (off-edges too) | T84d |
| veto window 0 s | T84 |
| veto window unbounded (any earlier bedroom on-edge) | T85 |
| the off-edge requires recent reports (the first draft's D73) | T86, T84c |
| drop the lazy activity (`activity_on` = edges only) | T87 |
| activity ignores t_B + b | T87b |
| activity measured from `last_changed` instead of `last_reported` | T88b |
| an M cap on activity (on for M stops blocking) | T88 |
| activity drops the `last_reported > last_changed` test (a restored `on` counts) | T88c |
| activity clamps reports to the automation's load time + 120 s (revision 2's rule) | T88e |
| t_B uses the bedroom's off-edge (its `last_changed` in either state) | T87c |
| the label ignores a confirmed, clear departure | T95 |
| *A* = V as soon as nobody is present (before confirmation) | T114 |
| the label ignores activity | T88d |
| the unlock pushes by M | T89 |
| on-site zone moves push P again | T90 |
| departures push P again | T90 |
| arrivals do not push | T90 |
| a return within D pushes | T90 |
| R6 ignores presence | T97 |
| R6 counts only the state `home` as present (ignores in_zones) | T100 |
| R6 ignores D | T92 |
| "motion since" drops the "`on` after *t_d*" clause | T93b |
| "motion since" drops the "`on`/`off` after *t_d* + c" clause | T93 |
| "motion since" drops c (any change after *t_d* cancels) | T94 |
| "motion since" counts any `on` sensor | T95 |
| "motion since" ignores re-reports | T93c |
| drop D82 clause (a), the trigger sensor | T96 |
| drop D82 clause (b), the lock entity | T96b |
| drop the co-revival exclusion | T106 |
| `unavailable` persons count as present | T98 |
| drop the load-time clamp of *t_d* | T101 |
| ignore `departure_lock` | T102 |
| R6 runs with no presence entities (empty list = nobody present) | T103 |
| R6 does not set *H* := now | T91 (label) |
| R6 only on the tick (no `departure` trigger) | T91 |
| the `departure` trigger without `to: null` | T108 (run count) |
| drop the cap | T111 |
| living pushes use M while nobody is tracked present | T111 |
| the activity window ignores presence (always M) | T112 |
| `departure_delay` 0 rejected or treated as 1 | T113 |
| `resting_recent` uses R | T107 |
| D91: an unlock after a confirmed departure pushes by U (ignores V) | T124 |
| the label's departure clause requires `departure_lock` (D87 says it does not) | T102 |
| D94: the clear keeps `continue_on_error` (a raising clear continues and forgets *W*) | T50b, T32 (stuck clear), T120, T121, T123 |
| D94: the arrival write keeps `continue_on_error` (a raising write continues to the label) | T31 (raising arrival write), T119 |
| D94: the stuck-clear message never names the open bolt | T123 |
| D94: the stuck-clear message names the bolt even when it is locked | T120 |
| D95: drop the late-apply *H* := now | T125, T126, T130 |
| D95: a late R6 also sets *H* := now (the dropped branch) | T130, T131 |
| D95: the look-back drops the bedroom gate (rep > t_bed + 45) | T132 |
| the D73 veto also applies to living on-edges | T127 |
| "motion since" clause 2 ignores the bedroom sensors | T128 |

## 8. Deployment and acceptance

Deploy as amendment 2 §8 steps 1–3:
1. Preflight, read-only.
2. Back up the remote blueprint and `automations.yaml`, install the blueprint, rewrite the instance input,
   `check_config`. On any error, restore both backups and stop **before** the reload.
3. `automation.reload`, verify, record.

The instance input changes are `motion_delay: 120`, `vacancy_delay: 45`, `unlock_delay: 45`,
`resting_delay: 15`, `departure_lock: true` and `departure_delay: 5` (Q4 pending).

**Dependency.** None of these checks needs the webhook (C1); R6 and the settle need only the recorder, the poll and
the lock calls.

**Gate before deploy (D93):**

| # | Check | Expected |
|---|---|---|
| B19 | **V22 walk test.** With zwave-js-ui's live view or the HA history open: (1) walk past the bedroom door along the usual path between the kitchen, living room and the front door, three times; (2) sit on the sofa and in the kitchen for 5 min each, moving normally | the bedroom sensor fires on none of them. If it does, fix its aim or placement (W-6, with Joachim) and repeat **before** the deploy |

Acceptance (temporary values are restored in B25):

| # | Check | Expected |
|---|---|---|
| B20 | **Awake.** M = 10, U = 2. Move in the kitchen, then sit still in the living room out of the sensor's view | no settle before last living transition + 10 min; the settle (resting, bolt, clear) at it |
| B21 | **Resting.** M = 30, R = 3. Kitchen, then into the bedroom and lie still; turn over after 2 min. Then the walk-past: from the living room, walk past the bedroom door and sit still on the sofa | lock at the first bedroom on-edge + 3 min, not later. The walk-past makes no bedroom on-edge (otherwise V22 failed) |
| B22 | **Departure.** D = 5. Door unlocked with a live window; leave the home zone by car; nobody inside | `lock.lock` + clear within D + 1 min of HA's departure record; label `vacant`; note the lag between the last living transition and the departure record |
| B23 | **Departure cancelled.** A second person without a tracked phone stays and moves in the kitchen after Joachim leaves | no R6 lock; *H* ≤ cap; the settle V after their last motion |
| B24 | **Stuck sensor.** Not provoked (a lost idle cannot be made on purpose); inspected in B26 (d) | — |
| B25 | Restore the values (M 120, V 45, U 45, R 15, D 5) | confirmed in a trace |
| B26 | **Field fortnight** (passive, from the day after B25), measured from the recorder with `scripts/cabin_field/` (extended in the plan to read `last_reported` where the recorder keeps it, else W-6's journal) | (a) settles while a person was present and a living transition or report happened less than M before (after the last bedroom change + b): **0**. (b) R6 locks and R6 cancellations, each with its cause (motion, unlock, a sensor's availability round-trip, K22); a lock followed by motion with no unlock in between is a candidate false departure lock. (c) time the door was `unlocked` or the window live while nobody was present: at most D + 5 min per departure, or V after the last motion when R6 was cancelled (11-16: 11.5 h). (d) settles a stale living sensor let through, with its last report. (e) bedroom shortenings, and how many were followed by living motion within R with no bedroom episode in between (spill candidates, K21). **More than 2 spill candidates in any week reopens the guard question (D74, D93) with Joachim.** B19 cannot reproduce S5-type onsets (incomplete broadcasts, non-human triggers), so this is the measure for them |

Report every number measured; anything not measured is reported as not verified.

## 9. Relation to amendment 3 (W-3)

The two amendments touch different parts. W-3 adds a revival arrival, a guard and a `lock_available` exception
(R1, R3). This one changes *H*'s updates, `activity_on`, the label and the class window, and adds R6. Where they meet:
- W-3's revival arrival pushes *H* through R1, which is U here (D76).
- A **webhook** revival unlock and a poll revival both look like a co-revival (W-3 §2 I1). D82 therefore does not
  count either as an unlock since the departure. A real unlock that revives the lock while R6 is pending, with its
  motion lost (S8), can be locked by R6 behind the person who just came in. That is locked early (safe direction)
  and needs three rare things at once; B26 (b) counts it.
- W-3 §9 reserves a slot for the resting policy (W-1 Q3), which this spec fills.

If the orchestrator merges them, this document becomes amendment 3's §9 with its numbers kept. Otherwise it ships
as its own amendment after amendment 3, and the plan rebases on whichever lands first.

## 10. Raised, not in scope

- **Wake-up window:** on a resting → awake change, write the day window **without** unlocking, so the next exit
  through the inside handle and the re-entry stay open. This reverses D42 ("motion never opens a window") and needs
  his decision; not asked yet.
- **Notify on a stuck sensor** (a living sensor `on` without reports for more than *A*), and audit F3 (sensors
  `unavailable`).
- **Lukas's tracker:** the companion app with GPS on his phone would make him visible to R6 and to *A*. It needs no
  blueprint change.
- **F5** (renew before 23:59) and **F1c** (a silent webhook): unchanged, separate.
- **The Z-Wave radio** (S6): lost notifications make "the last room" wrong now and then; W-6.

## 11. Decisions record (continues amendment 2 §9; D50–D62 are W-3's)

| # | Decision | Reason |
|---|---|---|
| D70 | **This is an amendment to amendment 2, independent of W-3's amendment 3, mergeable into its §9**; numbers start at D70/T80/B19/V20 | W-3 is paused on his Q2 and reserved a slot for the resting policy; independent numbering lets either land first |
| D71 | **Approach A: one deadline *H*, updated per room, plus a lazy activity read at the settle; no new helper** (§4) | Restart-proof through the existing helper; every new path reuses the settle and apply-policy code with its retries and notifications. B adds a required helper and still needs the lazy read for re-reports; C cannot meet R-b or R-c. A `state_reported` trigger would run every 5–35 s while anyone moves |
| D72 | **M is the awake delay: living motion pushes *H* by M while someone tracked is present. Hytta M = 120 min, day and night, adjustable in the blueprint and in the instance's settings** (Q2, card decision 3) | R-a. 11-17 11:24 was 45 min after the last kitchen motion and 9.5 min before the next. M = 120 is safe at night because D74 (bed) ends it early, and with nobody tracked present D91 replaces it with V |
| D73 | **Every living off-edge pushes *H* by *A*, unless a bedroom sensor reads `on` with its on-edge less than b = 45 s ago.** Replaces the first draft's "still reporting" and "bedroom changed since this sensor's on-edge" rules | S9: a received idle always follows a real detection about 32 s earlier, also after a lost report or a stuck span (10:38:20 after 3,429 s of silence, while he moved); the draft's rule dropped those, mostly the first movement after a quiet spell. The veto keeps the kitchen's tail from undoing bedtime. 45 s sits in the observed gap between pure tails (≤ 35 s after the onset, 13 cases) and continued living motion (≥ 46 s, 22 cases; §2.2). An on-edge, not any change, so the bedroom's own idle (≥ 60 s after its detection) does not veto the room he walked into in the morning (T84d). Residual: K4. The premise was rechecked against wake-ups and the 17 stale idles: no counter-example (V27) |
| D74 | **A bedroom on-edge sets `H := min(H, now + R)`; bedroom off-edges and later on-edges never extend *H*. Hytta R = 15 min, adjustable** (Q3, card decision 2). **No guard against a false onset; V22 is a deploy gate instead (D93)** | R-b. Min, not max, so a restless night (11-17: bedroom edges every few minutes from 02:31 to 09:08) cannot keep the door free. A guard ("an onset within b of a living report does not shorten") was considered (review I6) and rejected. It would also defer genuine bedtimes: walking from the kitchen into the bedroom puts a living report seconds before the onset. A deferred bedtime with him lying still leaves the door free for up to M at night, which is the unsafe direction. A false onset locks early (K21), and its cause is the sensor's view, which the walk test checks and placement fixes. A lost onset (S2) defers the shortening to the next bedroom episode (K20) |
| D75 | **"As long as I'm in the bedroom" = until the next living motion: an on-edge, an off-edge (D73), or a report later than t_B + b (D78). No door or occupancy sensor. The bolt while resting stays `resting_lock_bolt` (Hytta true; Q3: "bolt locked")** | Without a door sensor the only sign of leaving the bedroom is motion elsewhere. Re-reports count because a stuck living sensor produces no edges (review C1). Resting = bolt locked keeps the night safe |
| D76 | **An unlock pushes *H* by the new U (default and Hytta 45), not by M** | An unlock is not evidence that anyone stays (a drop-off, an app unlock for someone who never comes in). The living sensor fired at 3 of 4 known entries but HA lost 2 of those 3 (S8); someone who comes in and moves is seen within minutes (S1, D78) |
| D77 | **Only arrivals push *H* by P, and only after an absence of at least D. Departures, moves between on-site zones and GPS flips no longer push.** Amends D27's push rule (its presence definition stands) | Departures are R6's job. On-site hops: GPS jitter moves him between zones while in bed (11-17 04:32 → 05:56), and each hop pushed P, which would defeat D74. A flip's return (7 in 6.5 days, review m4) would delay a pending resting settle by up to P. D27's reason, walking between the cabins keeping the door free, is met by M after the last living motion. **This changes a choice he made in September**; it is listed for him in §13 **Build note (branch review m5):** the absence is measured from the person's last change, so an absence that ends through a zone outside the site (`not_home` → a shop for 3 min → `home`) reads as 3 min and gets no P push; that errs towards locked and an unlock still pushes U, so it is recorded, not changed |
| D78 | **Living activity is read lazily: a living sensor blocks the settle, ends resting and keeps the label `occupied` while it reads `on` with `last_reported` later than its own `last_changed` (a genuine re-report), later than t_B + b (t_B from bedroom on-edges), and less than *A* ago.** Replaces the first draft's s = 90 s staleness and its M cap (Q1, card decision 1: folded in) | A re-report fires no trigger (verified, review), so a stuck sensor's motion never moved *H* and could not defuse the bedroom fuse. The 11-17 morning locked at 09:52:57 under the draft (review C1). Reading `last_reported` at the settle counts each report as a push of *A*, which is exactly what a received idle would have given. Continuous activity keeps reporting, so it is never cut short (review I1). t_B + b makes "the last room" fall out of the timestamps. t_B comes from on-edges (an `off` bedroom sensor counts as `last_changed − 60 s`, the Heiman's minimum hold). Otherwise the bedroom's own idle, about 66 s after he got up, would discard his first 1–1.5 min of living reports and lock him at bedroom + R while he sits with his coffee (review N1, T87c). `last_reported > last_changed` keeps a restored `on` (both stamped at boot) from counting, without the revision-2 load clamp. That clamp also fired on every `automation.reload` and dropped real reports (review N6, T88e). A same-state write without motion after a start would count; the Shellys sleep and their wake-ups carry only illuminance (V28), so none is expected; B26 (d) watches. 11-16: the stuck sensors' last reports were before 10:48, so nothing blocks past their last report + V once he left, and R6 locks at 10:54 anyway. A Shelly wake-up does not touch the motion entity's `last_reported`; it carries only illuminance (V28) |
| D79 | **R6, the departure rule: once the departure is confirmed, lock (vacant) if `departure_lock` is on and nothing moved or unlocked since, else cap *H* (D91).** D pending Q4 (working value 5 min) | R-c. The cancel by motion or unlock keeps Lukas or a guest without a tracked phone from being locked out while active (Lukas's tracker never read present in 6.5 days, §2.1). Someone inside who is still or asleep is locked early (safe direction); they can open from inside |
| D80 | **D: 0–60 min, default 5; 0 = at once (Q4 option 3, `for` 0). The `for` timer restarts on every presence state change** | 7 false absences in 6.5 days, all ≤ 2.5 min (§2.1); 5 min is twice the longest. Real departures were recorded 5–10 min after the last motion inside, so the lock comes 10–15 min after he walks out (option 2: 20–25 min). With 0, every flip locks: about once a day (K8) |
| D81 | **"Motion since the departure" (§5.1), c = 120 s fixed; unavailable sensors give no evidence; a sensor's availability round-trip counts as motion (K22)** | With the idle at most c after the last detection (Shelly 32 s, Heiman ≥ 60 s), an off-edge later than *t_d* + c can only follow motion after *t_d*. An on-edge after *t_d* is always motion, and so is a Shelly report after *t_d* + c (S1, S4). A sensor stuck `on` since before *t_d* is no evidence (11-16). False evidence keeps the door free (unsafe), so the margin c stays even where a device would allow less. A round-trip (reconnect) cannot be told from motion by state; it cancels R6, and then the cap (D91) bounds the door to V. B26 (b) counts it |
| D82 | **An unlock since the departure cancels R6: (a) the trigger sensor holds an unlock value with `last_changed` > *t_d*, or (b) the lock reads `unlocked` with `last_changed` > *t_d*; neither counts when it is a co-revival (within 5 s of the auto-lock switch's `last_changed`)** | An unlock is the strongest sign that someone is there. Both sources, because the webhook is unreliable (C1) and a poll only moves the lock entity (T96b). A lock that comes back from `unavailable` gets a fresh `last_changed` on every entity at once (W-3 I1). Counting it would let any outage cancel R6 on the 11-16 shape (review I4). The switch changes only on a revival or a `configure_autolock`, never on an unlock |
| D83 | **`unavailable`/`unknown` persons are not present (D16). *t_d* = the latest `last_changed` of all presence entities, clamped to ≥ load + 120 s** | Fails towards locked. A tracker going unavailable at the cabin (K14) locks early, the safe direction; the companion-app tracker keeps its last state when the phone is off. The clamp makes a restart or reload safe: restored states and their fresh `last_changed` happen before load + 120 s |
| D84 | **R6 runs on its own `departure` trigger (`to: null`, `for: D`), the 5-minute tick and `lock_available`; needs the automation loaded ≥ 120 s; applies the vacant policy through the existing apply step and sets *H* := now** | The `for` trigger gives "D after", not "up to D + 5 min after". `to: null` makes attribute-only GPS updates neither fire nor restart anything. Without it, each attribute update would start an **extra** wait and an extra queued run, while the first timer still fires at *t_d* + D (corrected after review m1; T108 counts runs). The tick covers restarts (K15), and `lock_available` covers an unreachable lock (K16). Reusing the apply step keeps D10/D26. *H* := now, as D25, settles the label at once |
| D85 | **No presence entities: no R6, no cap, and *A* = M** | A blueprint without trackers has no notion of leaving; it behaves as before apart from the rooms |
| D86 | **The bedroom's "recent" window for the class stays M (my call; listed for his review)** | With R = 15, the label would flip to `vacant` 15 min after the last bedroom motion while someone untracked sleeps, and the `on_vacant` hooks (heating, lights; D20) would treat the cabin as empty. Resting is the cautious label; the door is the same on Hytta |
| D87 | **The label is `vacant` while the departure is confirmed and clear; otherwise `occupied` while now < *H* or a living sensor is active (D78); otherwise the class.** Amends D20's projection | The lazy activity is a push in all but name; without it the label would read `resting` while he is up. After a departure lock, a report from before *t_d* (less than V old) or a bedroom change less than M old would otherwise show `occupied` or `resting`, and the hooks would act on an empty cabin (review N2, T95). The departure clause does not depend on `departure_lock`: the label is a projection of what the trackers and sensors show |
| D88 | **Harness: persons with `in_zones`; `report()`; new default inputs with `departure_lock: false`; the HA pin bumped to the cabin's 2026.11.1** | Existing tests keep their meaning, and new tests opt in. R6 and D78 read `in_zones`, `last_changed` and `last_reported`. D14 requires the cabin's version, and the semantics relied on were verified in 2026.11.1's source (review m5) |
| D89 | **Acceptance B19–B26; B26's (a) and (c) are the success measures** | The complaint is a door that locks while he is up (a) and, newly found, a door free while nobody is there (c); only field counts show both are fixed |
| D90 | **Out of scope: the wake-up window, stuck-sensor notifications, Lukas's tracker, F5, F1c, the radio** (§10) | Each has its own cause or needs his decision |
| D91 | **Once a departure is confirmed (nobody tracked present for D), nothing keeps the door free longer than V (new input, default and Hytta 45 = today): living pushes and the activity window use *A* = V, and a confirmed departure that R6 does not lock caps `H := min(H, now + V)`** | §3's anti-goal (review I3): R6 sees only tracked phones, and Lukas's tracker never read present. Without this, someone untracked who stays after Joachim leaves and then leaves too would keep the door free until Joachim's last motion + 120. Both the cap and *A* = V wait for confirmation, so a GPS flip shorter than D never shortens his awake deadline. In 5 of 7 flips there was motion inside during or just after the absence (review N3, T114). Before confirmation, R6's lock or the cap at confirmation bounds *H* anyway. His Q2 answer sets the awake time while he is up, not for people the blueprint cannot see **Build note (2026-11-18, Task 6 review I1):** after a confirmed departure a trusted unlock pushes by min(U, V), not U; otherwise U > V would keep the door free past unlock + V until the next tick's cap (T124) |
| D92 | **Declared amendments of earlier decisions:** **D4** (settles M after the last living motion and P after a presence change; presence and the bedroom select the policy) is amended by D72–D74, D77, D79 and D91: the bedroom now moves the settle, presence changes do not push (arrivals aside), and presence also locks (R6) and selects the delay. **D7** (*H* as a monotonic max) is amended by D74 (min), R6 (*H* := now) and D91 (cap), beyond D25's explicit lock. **D21** (resting sensors never push the timer, and count as presence for M) is amended by D74 (the bedroom pulls *H*), D78 (bedroom changes gate living activity) and D86 (the class window stays M). **D27**'s push rule by D77. **D20**'s label by D87 | Review I5. Each earlier decision's reason is superseded by the requirement named in the amending decision (R-a, R-b, R-c, Q1) |
| D93 | **V22 is a gate before deploy (B19): the bedroom sensor must not fire on a walk past its door or on sitting in the living room; if it does, its aim or placement is fixed first** | With R = 15, a false bedroom onset is a 15-min fuse while he sits still (K21, review I6). The cause is the sensor's view, which a walk test shows and placement fixes; a logic guard would defer genuine bedtimes (D74). The walk test cannot reproduce S5-type onsets (incomplete broadcasts, non-human triggers), so B26 (e) measures them in the field, and more than 2 spill candidates in a week reopens the guard question (review N5) |
| D94 | **D29 restored under HA ≥ 2026.10 `continue_on_error` semantics: the two `ttlock.configure_passage_mode` calls (the arrival write and the settle's clear) carry no `continue_on_error`, so any exception from them ends the run before *W* is forgotten and before any later step (the notices, the label, `notify_actions`). The lock and arm calls keep it. The harness runs HA 2026.10.4 (plugin 0.13.375, no override), which shares the change with the cabin's 2026.11.1; D88's "the harness pins the cabin's version", and the base spec's **D14** ("tests run a real HA core pinned to the cabin's version", 2026-09-16 spec l.355) that it implements, are amended to "the newest version the test plugin runs that has the cabin's script semantics". The stuck-clear notice's message ends "The door is also unlocked." while the lock entity is not `locked` when it is raised (review I1, the controller's decision)** | HA 2026.10 wraps a plain `Exception` from a service call into `HomeAssistantError` when the step has `continue_on_error` (helpers/script.py 2026.10.4:1096–1101, 2026.11.1:1101–1106; 2026.8.3:633–635 re-raised it), so `RequestFailed` no longer ends the run. Amendment 1 rests on "a raising TTLock call ends the run" (D29, D37, D49; 2026-09-23 spec l.143–151); with the run continuing, the clear's failure forgot *W*, so no retry, the window stayed on until its written end (23:59 by day) and the stuck-clear notice was lost. Evidence (2026-11-18, scratch copies of 9baac05): 2026.8.3 → 393 passed; 2026.10.4 → 14 failed, 379 passed, 7 errors; 2026.10.4 with only script.py:1101 reverted → 393 passed; gating only the forget on `wait.completed` → 8 still fail (it also broke T32's silent-failure path); dropping the two `continue_on_error` → 392 passed, the one failure being the harness pin of the old HA fact (now T122). HA 2026.11.1 itself cannot run under the test plugin (0.13.375 imports `respx`/`httpx` before HA's `httpx2` alias, then `_clear_logger_overwrites` is gone); the independent D94 review (review/w5-d94 8d63e1a) diffed 2026.10.4 against 2026.11.1 and found nothing the blueprint relies on that differs. The message clause gives back what the gateway-offline case (T123) would otherwise hide: under D94 the run that fails to bolt ends at the clear before "could not be locked" |
| D95 | **When a settle *first* applies more than 5 min after *H*, *H* := now first.** "First" is judged at the run's minute (as D49): the lazy activity (D78) still blocked the settle 5 min earlier (the block re-computes `activity_on` as of that minute, with *A* = V if the departure was then confirmed). *H* only moves up to now, so no free time is added; an on-time settle (at *H* or the next tick) keeps *H* (T129). D95 does not apply to R6 (R6 still sets *H* := now only when *H* is in the future, D84): a late R6 is never the first push (a late R6 without an activity block means the settle already applied and pushed), and in the build it only caused second pushes, after a reload while away (T130) and after a departure that follows a failed settle at *H* (a late R6, T131) (Fix A review I1, I2). Build correction: the first wording (any application with *H* < now − 300 s) re-armed the push on every tick. Known gaps, each falling back to no push with no door effect: a bedroom on-edge in the last 5 min; a living sensor going `unavailable` before the settle (its reports are read now, not as of 5 min earlier); a restart with *H* long past while someone is home. Narrow residue (each re-arms once, with no new motion): with M > V, a reload while away whose last living report falls in [now − M, now − V]; with M < V, a departure confirmed within V of the last living report after a failed settle (*A* grows from M to V, so that report counts as activity again; Fix A re-review, probe f). The first **does** occur with Hytta's values (M 120 > V 45): a reload while away gives a second push, with no door effect (T130b, fix-wave re-review N1); the second needs M < V and does not occur at Hytta or with the defaults (M = V = 45). *H* is written as a whole second, so the push lands 5 min after the late settle even though a live tick runs a few ms past its minute (T125b, re-review n1) | The stuck-clear push gate (one push in [*H* + 5 min, *H* + 10 min), D49) assumes the settle happens at *H*. Under D78 a settle can come up to *A* after a living sensor's last re-report, and R6 can fire with *H* long past; with the gateway offline the notice then repeats every tick with **no** push, nobody home and the door free (branch review I1, probes a and b: 13–14 notices, 0 pushes). No narrower anchor exists: persistent notifications are not entities and *W* is the window's end, so *H* is the only memory of when the cabin settled |

### 11.1 D94 in detail: what changes per call, and the other `continue_on_error` sites

**What D94 changes for a `HomeAssistantError`** (a `ServiceValidationError`, an integration error raised as `HomeAssistantError`, …; HA skips an unavailable entity of an entity service silently, helpers/service.py 2026.10.4:726, and the settle-pending branch takes unavailability before any call). On 2026.8.3
`continue_on_error` let a `HomeAssistantError` continue and ended the run on anything else; on 2026.10+ it continues on
both. Under D94 the two passage writes end the run on both. Traced against the old continuing run (checked in a
scratch copy by making the fake raise `HomeAssistantError`: the old blueprint fails the same 7 window tests as with
`RequestFailed`, D94's passes all 61), what the continuing run did after each call and what happens now:

- **Arrival write** (R1 or the tick, after *W* is recorded). The continuing run waited 10 s for the sensor, chose no
  door action (an arrival does not lock), wrote the label (`occupied`, firing `on_occupied`) and ran the arrival-notice
  dismiss. Now the run ends at the write: the label and `on_occupied` come with the next run (the next event, at the
  latest the 5-minute tick). The arrival-window notice is a projection evaluated *before* the attempt (D37, D49), so it
  comes from the next run in both cases. **Nothing he would see is lost; the label and `on_occupied` can come up to
  5 min later while the gateway fails** (as for `RequestFailed` since amendment 1, T31).
- **The settle's clear** (after the bolt and the arm). The continuing run waited 10 s, **forgot *W*** (the D29 bug: no
  retry, the window stays on until its written end), raised "could not secure the door … cleared of its passage
  window" with `notify_actions` on every run, and wrote the label. Now the run ends at the clear with the bolt already
  locked and *W* kept; every tick retries the clear; after five minutes "could not end the passage window" is raised
  with one push (D37, D49, T32, T55); a successful clear forgets *W* and dismisses it. **Nothing he would see is lost:
  the immediate "could not secure the door" notice for this case becomes the stuck-clear notice at the first tick
  after five minutes, with one push instead of one per run; the `vacant`/`resting` label waits for the next run.**
  That holds **when the bolt succeeded**. When the gateway is offline, `lock.lock` (continued past, waited on, retried)
  and the clear both raise: the run ends at the clear before "could not be locked", every tick repeats the attempt
  silently, and from the first tick ≥ *H* + 5 min the stuck-clear notice comes with one push (amendment 1's design;
  today's 2026.11.1 instead forgets *W* and pushes "could not be locked" every 5 min). So that the open bolt is not
  hidden, the stuck-clear message ends "The door is also unlocked." while the lock is not `locked` (T123; T120 pins its
  absence with the bolt locked).

**The other `continue_on_error` sites under HA ≥ 2026.10** (D94 does not change them; no test raises there):
- `lock.lock` and its retry, `ttlock.configure_autolock` and its retry (the settle, after the policy): on 2026.8.3 a
  raising call ended the run (door left as it was until the next tick); on 2026.10+ the run continues to the 10 s
  wait, the 10 s pause and the in-run retry they were written for, then to the clear and the "could not secure the
  door" check. **This is a live change on 2026.11.1, in the safe direction:** checked in a scratch copy, a `lock.lock`
  that raises once at the 15:03 settle is retried in the same run and the door is locked with the window ended, where
  2026.8.3 left it unlocked with the window on until the next tick. The notice side changed too: a persistently
  raising `lock.lock`, when no clear is due or the clear succeeds, reaches `secure_failed` and pushes "could not be
  locked" **on every tick** (`notify_actions` there has no once-gate), where 2026.8.3 gave no notice at all. That is the
  safe direction and the cadence a silent lock failure already has; a 5-minute push series during an outage is
  expected, not a bug. Not changed by W-5.
- R5's `lock.unlock` (the stale-countdown undo): continuing only lets the run reach the label; R5 runs once per event
  either way (T11, T34 pass unmodified on 2026.10.4 under D94).
- `notify_actions` sequences and the label's `input_select.select_option`: the 2026.10 wrap is in the service-call
  step only. A `HomeAssistantError` from them is continued past, as written; a plain `Exception` raised inside
  `notify_actions` reaches the outer `sequence` step, which re-raises non-HA errors (script.py 2026.10.4:636–638), so
  that run still ends, on both versions. Unchanged by D94; no door state follows them.

## 12. To verify

| # | Question | Status | Bears on |
|---|---|---|---|
| V20 | Clear and re-trigger time of each sensor | answered by W-6 (S1, S2) | c (D81), b (D73) |
| V21 | Are the long `on` episodes stuck sensors or real? | answered for the Shellys (S3); the bedroom's long spans unresolved (S5) | D78 |
| V22 | Does the bedroom sensor see the hallway, the kitchen or the living room? | **gate**: B19 walk test before deploy (D93); also asked of Joachim (W-6 Q1) | D74 |
| V23 | Does every entry trip the kitchen or living-room sensor? | partly: 3 of 4 fired, 2 of 3 lost before HA (S8) | D76 |
| V24 | Where was Joachim 09:38–10:38 on 11-17? | asked as W-6 Q1; no longer decisive (D78 keeps the door free on his reports, §2.4) | — |
| V25 | Lag between walking out and HA's departure record (5–10 min in 4 cases) | B22 | D80 |
| V26 | Does `from_state` carry the latest `last_reported`? | answered: yes (review); no longer needed (D73 does not read it) | — |
| V27 | Can a received Shelly idle come without a detection, e.g. at a wake-up? (the 17 idles after a lost report) | **answered, no counter-example** (W-6, zwave-js-ui journal 11-11 → 11-17, nodes 2 and 3). None of the 17 lies near a wake-up (the nearest was 75 min to 27 h away), and 0 of 681 idles fall within 5 s of one. 9 of 17 had a lux-only broadcast 36–49 s before (the lost-notification signature). In 5 the lux-only came 60–867 s before (a lost motion, then a lost re-report). In 3 there was no transmission before (the whole motion broadcast lost, which also happened to 17 kitchen and 7 living-room motion+idle pairs). The 48 h driver log (from 2026-11-17 12:14 UTC) may still add a frame-level reason; W-6 will report any contradiction | D73, D81 |
| V28 | Does a Shelly wake-up refresh `last_reported` without motion? | **answered, no** (W-6). In 20 wake-ups a wake-up carried illuminance (once also battery, once the wake-up settings) and never a Notification CC report. In HA it updates `sensor.*_illuminance`, not the motion binary sensor. Illuminance must therefore never be read as a motion heartbeat (about 2 lux-only wake-ups a day per node) | D78, D81 |

## 13. Joachim's answers and what is open

| Card | Question | Answer | Decisions |
|---|---|---|---|
| W-5 Q1 (decision 1) | The stuck-sensor fix | folded into this spec | D78 |
| W-5 Q2 (decision 3) | The awake time | adjustable in the blueprint and the instance; Hytta starts at 120 min, day and night | D72 |
| W-5 Q3 (decision 2) | The bedroom as the last room | 15 min, adjustable, bolt locked | D74, D75 |
| W-5 Q4 | When the last tracked phone leaves: 5 min, 15 min, or at once (cancelled by motion or an unlock inside) | **open**; working value 5 min; all three are expressible (D = 5, 15, 0) | D79, D80 |
| W-6 Q1 | Where he lay; the bedroom sensor's aim | open; V22 is a deploy gate either way | D93 |

**Calls for his review** (made by the designer, not asked):
- D77 drops the 20-min push for moves between the site's cabins, which he chose in September (D27).
- D86 keeps the label's bedroom window at M.
- D91 adds V (45 min, today's value) for when nobody tracked is present.
- D73's 45 s veto window.
- D74 has no logic guard against a false bedroom onset; the walk test gates the deploy instead (D93).

## 14. Spec review, 2026-11-17 (slot 2, d9f4278, verdict revise): finding → change

| Finding | Verdict | Change |
|---|---|---|
| **C1** re-reports of a stuck living sensor fire no trigger; the bedroom fuse locks him while up (09:52:57) | accepted; the reviewer's settle-time rule adopted with two additions: the load clamp, and the label (D87) | D78 rewritten (lazy activity: `last_reported` after t_B + b, within *A*, after load + 120 s); D75 widened; §2.4 replays redone (no lock while he is up); T87 (the 11-17 sequence), T87b, T88b, T88c, T88d; mutations "drop the lazy activity", "ignores t_B + b", "from `last_changed`", "drop the restart clamp", "label ignores activity" |
| **I1** the M cap locks continuous activity | accepted; the cap is removed (C1's rule never times out while reports arrive). The reviewer's alternative, a cap only while nobody is present, is covered by D91's *A* = V | D78; T88 re-pinned (activity longer than M: no lock); mutation "an M cap on activity" |
| **I2** D73's veto drops real off-edges; the fix needs three changes | accepted, all three. (1) the premise was rechecked on the 17 idles and the wake-ups: V27, answered by W-6 from the journal, no counter-example; (2) the veto uses a bedroom **on-edge** within b; (3) 45 s justified from the onset/idle gap data and the residual declared (K4) | D73 rewritten; §2.2 gap data; K4 residual; T84 (re-pinned), T84c, T84d, T86 inverted, T86b dropped; mutations "veto counts any bedroom change", "window 0", "window unbounded", "requires recent reports"; V26 answered and no longer needed |
| **I3** M = 120 for people the blueprint cannot see | accepted; bounded, not relaxed | D91 (new input V; *A* = V while nobody is tracked present; the cap on a confirmed departure that R6 does not lock); §3 anti-goal made exact; K11; T111, T112, T102 re-pinned; mutations "drop the cap", "pushes use M while nobody present", "window ignores presence" |
| **I4** K16/T106 contradict D82; T96 tests only the webhook half | accepted | D82: co-revival exclusion on both clauses; K16 and T106 rewritten to "locks after the revival"; T96 kept as the webhook half, T96b added (poll only); mutations per clause and "drop the co-revival exclusion"; the W-3 interplay declared in §9 |
| **I5** undeclared amendments of D4, D7, D21 | accepted | D92 names D4, D7, D21 (and D20, D27) as amended, with the amending decisions |
| **I6** with R = 15, a false bedroom onset is a 15-min fuse | gate adopted; the guard rejected with reasons | D93 and B19 (walk test before deploy); B21's walk-past; B26 (e); K21; D74's reason states why the guard was rejected (it defers genuine bedtimes, which is the unsafe direction at night) |
| **I7** Q4 option 3 is not expressible | accepted | D80: range 0–60, 0 = `for` 0; K8's cost under 0; §6; T113; mutation "0 rejected or treated as 1"; §13 |
| **m1** D84's reason for `to: null` is wrong; its mutation survives T108 | accepted | D84's reason corrected; T108 counts the `departure` runs |
| **m2** test times collide with the tick | accepted | T91's departure at 14:01:00 (R6 at 14:06, off-tick); T92's flip spans the 14:05 tick; T93b has no report after 14:01:30 |
| **m3** missing mutations | accepted | D81's off clause (T93), D85's empty presence (T103), one per D82 clause (T96, T96b) |
| **m4** GPS-flip returns push P | accepted | D77: an arrival pushes only after an absence ≥ D; T90; mutation "a return within D pushes" |
| **m5** harness pin drift | accepted | D88 and §6: the plan bumps the pin to 2026.11.1 first |
| **m6** wake-ups and `last_reported` | checked | V28, answered by W-6: a wake-up carries only illuminance and does not bump the motion entity |
| **m7** *t_d* moves on any presence change | accepted | §5.1 (*t_d*) states it; only defers R6 |
| **m8** a sensor's availability round-trip cancels R6 | accepted (declared, bounded) | D81, K22; the cap bounds the door to V; B26 (b) counts cancellations by cause |
| **m9** test rows omit M and R | accepted | §7 states the per-row values; T81–T85 re-pinned to R = 15 |
| **m10** `resting_lock_bolt: false` on other cabins | accepted | §6 input description and README; K23 |
| Settled answers Q1–Q3, D86 call | — | D72, D74, D75, D78, D86; §6 Hytta values; §13 |

**Scoped re-review of revision 2, 2026-11-17 (slot 2, 64c9b9b, verdict approve with changes): N-finding → change.**

| Finding | Verdict | Change |
|---|---|---|
| **N1** t_B counts the bedroom's own idle, so it discards his first 1–1.5 min of living reports after he gets up | accepted | §5.1 t_B from on-edges (an `off` bedroom sensor counts as `last_changed − 60 s`); D78's reason; T87c; mutation "t_B uses the off-edge" |
| **N2** the label reads `occupied` or `resting` after a departure lock | accepted | D87 and §5.3: `vacant` while the departure is confirmed and clear, independent of `departure_lock`; T95 asserts the label; mutation "the label ignores a confirmed, clear departure" |
| **N3** *A* = V applies from the first moment nobody is present, so a flip with motion shortens his awake deadline | accepted | §5.1 *A* and D91: V only once the departure is confirmed; T114; mutation "*A* = V before confirmation"; T111's outcome unchanged (its 14:03 push now uses M, the 14:06 cap still sets 14:51) |
| **N4** §2.4: the Stabburet return is no arrival; the 11:55–12:03 absence is missing | accepted, checked | §2.4: 09:01:10 is an on-site move (no push). 11:55–12:03 was **on-site**: `in_zones` at 11:55:02 included `zone.home` (accuracy 34 m), so no R6. What R6 would have done off-site (lock about 12:00, a code at 12:03) is stated |
| **N5** B19 cannot reproduce S5-type onsets | accepted | B26 (e) threshold: more than 2 spill candidates in a week reopens the guard question with Joachim; D93 |
| **N6** the load clamp fires on every `automation.reload`; a late zwave_js load makes a restored `on` count | accepted | D78 and §5.1: `last_reported > last_changed` replaces the load clamp; K24; T88c re-pinned, T88e added; mutations "drop `last_reported > last_changed`" and "load-time clamp" (revision 2's rule) |
| **N7** the co-revival test needs the switch to revive in the same update | accepted | K16: a lock that revives alone counts as an unlock; R6 is cancelled and the cap bounds the door to V |
