# Cabin auto-lock policy — room- and presence-aware occupancy (W-5)

**Status:** draft, 2026-11-17, for an independent spec review and then Joachim's approval. **Open:** four questions
are waiting for Joachim on the W-5 card (§13). This draft is written with the recommended option of each, and every
decision that depends on an answer says so. W-6's sensor facts are folded in (§2.2); one sensor question (V22,
the bedroom sensor's view) is still open (§12).
**Amends** `docs/superpowers/specs/2026-10-15-cabin-auto-lock-day-window-design.md` (*amendment 2*). Amendment 2
amends amendment 1 (`2026-09-23-…-passage-window-design.md`), which amends the base spec
(`2026-09-16-cabin-auto-lock-design.md`). Where this document is silent, the earlier ones stand. It does not depend
on the amendment 3 draft (W-3, branch `feat/cabin-lock-amendment-3`, D50–D62) and can merge with it (§9).
Decisions start at D70, tests at T80, acceptance at B20, and checks at V20, so none collide with W-3.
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
lock's own 23:59 window end, because the kitchen and living-room sensors read `on` for 16 h and 14 h. This is
W-5 Q1 on the card. The fix (D78) may be split into its own wish (§13).

## 2. Evidence (read-only, 2026-11-17)

**Sources.** The HA recorder over the REST API at `https://lav918-1.kgv14.dev`
(`/api/history/period`, `significant_changes_only=0`), 11-10 23:43 → 11-17 12:13 UTC+1, for:
- `person.lav918` and `person.lukas_alexander`, with attributes;
- the three motion sensors;
- the lock, the passage sensor, both helpers and the label.

The token was read from `~/.config/hass-lav918-token` and never printed. Nothing was written to HA or the lock.
The lock's own TTLock records were **not** read for this spec. HA saw the lock through polls only from 11-13 on,
because the webhook is down (audit C1).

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

The minimum on-durations suggest a clear time of about 30 s for the kitchen and living room and about 60 s for the
bedroom. Several long `on` episodes fall while Joachim was away (11-14 13:32 → 14:48; 11-16 10:48 → 22:21) and
overnight.

**W-6's findings** (`docs/superpowers/investigations/2026-11-17-motion-sensors.md`, branch
`audit/w6-motion-sensors`, b0f7693, §2, §4, §6, §11; relayed 2026-11-17):

| # | Fact |
|---|---|
| S1 | Kitchen and living room are Shelly Wave Motion (blind time 5 s, clear time 30 s, defaults). While motion continues they **re-report every 5–35 s** (median 7–8 s; 97 % ≤ 35 s). The idle arrives 32 s after the last motion report (min 15, median 32, p90 33 s) |
| S2 | The bedroom is a Heiman HS1MS-Z with no parameters: **one report per episode**, idle ≥ 60 s after the last detection (median 66 s), and re-triggers are silent (10 re-reports in 162 episodes) |
| S3 | The long Shelly `on` episodes are **lost idles**, not activity. On 11-16 10:48–22:21 neither Shelly transmitted anything for 11.5 h while HA held both `on`. At least 6.4 % (kitchen) and 10 % (living room) of episodes lost their idle |
| S4 | HA updates `last_reported` on every Shelly re-report even while the state stays `on` (living room at about 12:18: `last_changed` 12:12:54, `last_reported` 12:18:41). **A Shelly `on` whose `last_reported` is more than 60–90 s old has lost its idle.** The Heiman never re-reports, so this test does not apply to it |
| S5 | The bedroom's 3 h span from 11-17 09:37:57 (no transmission after 09:43) covers times he was in other rooms and away: **the span is not him** (a lost idle or a non-human trigger) |
| S6 | 4–5 % of Shelly motion notifications are lost inside a burst, and **16–20 % of the first motion after a pause**, which is the room-change event (S2 frame drops, a −73 dBm noise floor at the controller). "The last room" is therefore wrong now and then until the radio is fixed |
| S7 | Whether the bedroom sensor sees other rooms: not decidable from data (42 of 162 bedroom onsets fall within ±20 s of a kitchen or living-room transmission, which fits walking between adjacent rooms as well as an overlapping view). W-6 has asked the orchestrator to put aim and placement to Joachim |
| S8 | At 3 of 4 known entries the living-room sensor fired 5–17 s after the unlock, but on 2 of those 3 the notification was lost before HA. The fourth (11-17 09:12:57) had nothing within 3 min (possibly an exit) |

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

### 2.4 Replays of 11-17 (from the recorder, against §5 with M = 120, R = 45, U = 45)

- **Night 00:00 → 08:00:**
  - The day window had ended at 23:59. Under §5 the stuck living-room sensor's `off` at 00:50:32 pushes nothing
    (on for 14 h). *H* stays in the past, so the 00:55 renewal does not happen, and the door stays locked with no
    window.
  - Kitchen visits at 02:20, 03:32 and 04:21 push *H* by 2 h each.
  - The bedroom motion that follows each visit (02:31, 03:41 and 04:27) pulls *H* back to entry + 45 min.
  - The living room is stuck `on` again from 02:21:46 to 10:38:20 (a lost idle, S3). Under D78 it stops blocking
    90 s after its last report (the recorder copy used here has no `last_reported`), and in any case by 04:21:46.
  - The settle comes at 05:12:12 (resting, already locked). Today the label went resting at 05:12:49.
- **Morning:**
  - A kitchen visit at 09:08:31 pushes *H* to 11:08:31.
  - **The bedroom turns `on` at 09:37:57 and stays on.** That pulls *H* to 10:22:57.
  - The kitchen `off` at 10:20:05 does not push, because its on-edge (09:08:31) is older than the bedroom change (D73).
  - **The door would lock at 10:22:57**, an hour earlier than today's 11:24:34, if he was in the bedroom from 09:38.
    If he was elsewhere and the bedroom sensor is wrong, R-b locks him early. W-6 found the 3 h span after 09:37:57
    is not him (S5), though its onset may have been. V24 asks where he was. The next kitchen motion (10:38:01) makes
    him "awake" again but never unlocks (D12).
  - Without the 09:37:57 bedroom edge, *H* would be 12:39:33 from the kitchen at 10:39:33, and the 11:33:59 kitchen
    motion pushes it to 13:35. No lock while he is up.

## 3. Goals, non-goals, anti-goals

- **Goals:**
  - R-a: kitchen or living-room motion keeps the door free for the awake delay M (longer than 45 min; W-5 Q2).
  - R-b: bedroom motion that comes after the kitchen or living room ends that early. The door then settles R after
    he went to the bedroom, and restless sleep never delays it.
  - R-c: when no tracked person is left on the site, the door locks D after the last one left, unless something
    moves or unlocks inside.
  - A stuck sensor no longer keeps the door free indefinitely.
- **Non-goals:**
  - the motion sensors themselves (why they miss a still person, why they stick `on`; W-6);
  - the dead webhook (C1);
  - arrivals that revive an `unavailable` lock (C4, W-3);
  - the 23:59 window end on an occupied cabin (F5);
  - Lukas's tracker;
  - a door sensor.
- **Anti-goals (the safe direction is binding):**
  - A door wrongly kept free is worse than one locked early. No new rule may keep the door free longer than today
    when it cannot see anyone. Every new delay is bounded.
  - HA still never unlocks except R5 (D12), and policies still only strengthen (D23).
  - Motion still never opens a window (D42).
  - A rule that misreads presence or a sensor fails towards locked.

## 4. Approaches

| | Approach | For | Against |
|---|---|---|---|
| **A** (chosen, D71) | **One deadline *H*, updated per room.** Kitchen and living-room motion pushes *H* by M (max). The first bedroom motion pulls *H* to now + R (min, never later). An unlock pushes by U, an arrival by P. R-c is a state-derived rule (R6) judged D after the last presence change and on every tick. A stuck sensor stops blocking after M | no new helper; restart-proof through the existing *H* helper and recorder states; every new path reuses the existing settle and apply-policy code; *H* already moves backwards on an explicit lock (D25) | "the last room" is not stored. It is encoded in *H*, and the off-edge rule (D73) reads `from_state.last_changed` to tell a sensor's tail from new motion |
| B | A third `input_datetime` (or `input_text`) helper holding the last room and the departure time; the settle computes the deadline from it | explicit, easy to read in a trace | a new **required** helper and input (interface change, deploy step, restore and boot cases like D29/D36); more writes; the rules would read a helper that is not the lock, against the spirit of D3/D20 |
| C | Instance settings only: raise M (F2c), set `resting_lock_bolt: false` (F2a), shorten P | no code | R-b cannot shorten anything and R-c cannot lock early. F2a leaves the door free all night. The stuck-sensor hole stays |
| — | R-c as "on a departure set *H* := now + D" | small | a false departure (7 in 6.5 days, §2.1) throws away the awake deadline. After the return *H* is only now + P, so he is locked after 20 min of sitting still. Rejected |
| — | R-c "the moment the phone leaves", no wait | literal | would have locked on him about once a day (§2.1). Offered to him as W-5 Q4 option 3, not recommended |

He talks about outcomes, not mechanisms, so the approach is the designer's call (A). The reviewer may challenge it.

## 5. Behaviour (approach A)

### 5.1 Definitions

- **Living sensors**: the existing `motion_sensors` input (kitchen, living room). **Bedroom sensors**: the existing
  `resting_sensors` input.
- **On-edge / off-edge**: a state change `off → on` / `on → off` (unchanged trigger filter: both states known).
- **Reporting**: a living sensor reads `on` and its `last_reported` is less than s = 90 s old. A living sensor
  `on` without a report for s has lost its idle (S1, S4) and counts as **stale**. The bedroom sensor never
  re-reports (S2), so staleness is not judged for it.
- **Off-edge after reporting**: an off-edge whose `trigger.from_state.last_reported` lies less than s before the
  off-edge. The sensor was reporting motion until its idle, so motion really just ended. After a lost idle, an
  off-edge comes only after new reports (motion again) and an idle, so it also counts as reporting.
- **Present** (D27, unchanged): state `home`, or `zone.home` in the `in_zones` attribute. `unavailable`/`unknown`
  are not present (D16).
- **Arrival**: a presence entity changes from a known not-present state to a present state.
- ***t_d*** (the departure time): the latest `last_changed` of the presence entities, clamped to no earlier than the
  automation's load time + 120 s (D83).
- **c** = 120 s: the longest tail a sensor may show after the last motion (about twice the bedroom's clear time,
  §2.2; D81).
- **Motion since the departure**: some living or bedroom sensor either reads `on` with `last_changed` > *t_d*, or
  reads `on`/`off` with `last_changed` > *t_d* + c, **or** (living sensors) reads `on` with `last_reported` >
  *t_d* + c. The last clause is a re-report, which is motion, on a sensor whose state stayed `on` (S4). A sensor
  reading `unavailable`/`unknown` gives no evidence either way (D81).
- **Unlock since the departure**: the lock entity reads `unlocked` with `last_changed` > *t_d*, or the last-trigger
  sensor's value classifies as an unlock and its `last_changed` > *t_d* (D82).

### 5.2 How *H* moves (amends base §4.3 R0/R1 and §4.4)

| Event | Change to *H* | Decision |
|---|---|---|
| living sensor on-edge | `H := max(H, now + M)` (unchanged; M is now the **awake delay**) | D72 |
| living sensor off-edge | `H := max(H, now + M)` **only if** it is an off-edge after reporting **and** no bedroom sensor's `last_changed` is later than this sensor's on-edge (`from_state.last_changed`); otherwise nothing | D73 |
| bedroom sensor on-edge | **`H := min(H, now + R)`**: it can only bring the settle earlier, never later; if *H* ≤ now + R, nothing | D74 |
| bedroom sensor off-edge | nothing | D74 |
| R1 unlock (trusted, fresh) | `H := max(H, now + U)` (was M) | D76 |
| presence arrival | `H := max(H, now + P)` (unchanged) | D77 |
| presence departure, or a move between on-site zones | **nothing** (was `+ P`) | D77 |
| R2 explicit lock | `H := now` (unchanged, D25) | — |
| R6 departure lock | `H := now` if *H* > now | D84 |

"As long as I'm in the bedroom" is the time from his first bedroom motion until the next living-sensor on-edge or
unlock (D75). Nothing else moves *H* later in between: turning over in bed (bedroom on-edges, min), the bedroom's
own off-edges, GPS hops on the site (D77), and the tail of the living sensor he just left (D73). The door locks
R after he went to the bedroom, or earlier if the awake deadline was already closer.

### 5.3 The settle (amends base §4.3 R3 and §4.4)

- **Stuck sensors (D78).** `activity_on` counts only living sensors that are reporting (`on`, `last_reported` <
  s ago) **and** turned on less than M ago. A sensor that lost its idle stops blocking the settle s after its last
  report (S3, S4). The M cap bounds a sensor that keeps re-reporting without a person: a heat source, a curtain, a
  device fault. Real continuous motion keeps the Shelly re-reporting every 5–35 s and its on-edge pushed *H* to
  on-edge + M, so neither rule can bring a settle earlier than M after a real on-edge. A real report gap longer than
  s (two consecutive lost reports, S6) at the moment *H* passes would let the settle through: locked early, the
  safe direction.
- **Classification (D86).** `resting_recent` uses R instead of M: a bedroom sensor `on`, or changed less than R ago.
  Otherwise unchanged: resting when someone is present or the bedroom is recent, else vacant.
- The resting policy is unchanged: `resting_lock_bolt` (Hytta: true; W-5 Q3 may change it, D75). Vacant locks,
  re-arms and clears. The settle runs at *H* as before (`vacancy_time`, `lock_available`, the tick, the 2-minute
  grace).

### 5.4 R6: the departure lock (new; R-c)

| | |
|---|---|
| **Triggers** | (1) `departure`: a state trigger on `presence_entities` with `to: null` (state changes only, never attribute-only GPS updates) and `for: departure_delay` minutes; (2) the existing 5-minute tick. There is no trigger at the departure itself (D84) |
| **Conditions** | `departure_lock` on; `presence_entities` not empty; **nobody present**; now ≥ *t_d* + D; no motion since the departure; no unlock since the departure; the automation has been loaded for at least 120 s; the vacancy helper is valid |
| **Actions** | `H := now` if *H* > now; apply the **vacant** policy through the existing apply step (bolt, re-arm if off, end the window, *W* := none; the same unreachable / retry / notify handling and the same event-marker guard); refresh the label (vacant) |

R6 is idempotent and strengthen-only. Once the door is locked and no window is left, later ticks while the
conditions hold make no calls. When a condition fails (motion or an unlock after the departure, someone present
again, a presence change less than D ago), R6 does nothing and the ordinary settle at *H* decides, as today. A
later failure never undoes what R6 did (D23).

### 5.5 Cases

| # | Case | Outcome | Decision |
|---|---|---|---|
| K1 | Up and about: kitchen at 10:38–10:39, sitting still in the living room afterwards | *H* = 12:39 (M = 120). No settle at 11:24. The 11:33 kitchen motion pushes on. The door stays free | D72 |
| K2 | Bedtime: living room off 22:00 (*H* 00:00); bedroom on-edge 22:10 | *H* = 22:55 → resting settle, bolt locked, window ended | D74 |
| K3 | Restless night: bedroom on-edges 22:10, 22:40, 22:54, 23:30 | *H* stays 22:55; a late bedroom edge never extends it | D74 |
| K4 | Kitchen → bedroom with the kitchen's tail: kitchen on 22:00:00, bedroom on 22:00:40, kitchen off 22:00:50 | the kitchen's off-edge does not push (the bedroom changed after the kitchen's on-edge); *H* = 22:45:40 | D73 |
| K5 | Bedroom → kitchen in the morning | kitchen on-edge → *H* = now + M → "awake"; the bolt stays as it is (HA never unlocks on motion, D12). The first trip out costs a credential if resting locked the bolt; that unlock opens the day window (R1) | D75 |
| K6 | GPS hops between on-site zones at night | no push; the resting settle is not delayed | D77 |
| K7 | Last phone leaves, nothing moves | R6 locks D after *t_d* (the `departure` trigger), at the latest at the next tick | D79, D84 |
| K8 | GPS flip: `not_home` for 0–2.5 min while he sits inside | the `for` timer restarts on the return; present again, so R6 does nothing. A flip longer than D with no motion inside **locks** (locked early: the safe direction) | D80 |
| K9 | He walks out through the kitchen; HA sees the departure 5–10 min later | the kitchen's tail ends long before *t_d* (§2.1); R6 locks at *t_d* + D | D81 |
| K10 | Departure while a living sensor is stuck `on` (11-16) | the stuck sensor's `last_changed` and `last_reported` are before *t_d*, so it is no evidence; R6 locks at *t_d* + D. 11-16: about 10:54 instead of 23:59. A re-report from it after *t_d* + c (someone moving under a lost idle) cancels | D81 |
| K11 | Lukas (or a guest without a tracked phone) stays inside and moves | motion since the departure: no R6. The ordinary settle decides (vacant or resting; both lock on Hytta at *H*) | D79 |
| K12 | Lukas stays inside, still or asleep | R6 locks D after Joachim left. He can always open from inside; coming back costs a code. With `resting_lock_bolt: true` the settle would have locked a sleeping Lukas anyway, so only the time changes | D79, W-5 Q4 |
| K13 | Someone unlocks after the departure (a guest, Lukas, W-3's revival arrival) | unlock since the departure: no R6. R1 runs as today | D82 |
| K14 | Joachim's tracker goes `unavailable` while he is inside, alone | nobody present, *t_d* = that change; R6 locks after D unless motion. Locked early (safe direction). Not seen in the 6.5 days of data | D83 |
| K15 | HA restarts while nobody is present | the `for` timer is lost; *t_d* is clamped to load + 120 s, so restored sensor states count for nothing; the first tick at or after load + 120 s + D locks unless motion or an unlock after that | D83 |
| K16 | Departure while the lock is `unavailable` | the existing "settle pending" path; it locks when the lock comes back or at a later tick (conditions still hold) | D84 |
| K17 | Explicit lock, night (R4), arrival (R1), R5, the 23:59 window end | unchanged; R6 only strengthens | D84 |
| K18 | A living sensor loses its idle while someone is home | it stops blocking the settle s after its last report; the settle at *H* proceeds. A sensor that keeps re-reporting blocks for at most M | D78 |
| K19 | The bedroom sensor stuck `on` (11-17 from 09:37:57; S5: not him) | it never produces another on-edge, so it shortens *H* at most once; it keeps the class resting (both lock on Hytta). Whether its first edge was real decides K2-type shortenings: V22, V24 | D74 |
| K20 | A lost first motion after a pause (S6) | a lost living on-edge: the next re-report (5–35 s later) makes the on-edge, so it is late, not lost, unless the visit was that short; the room stays "bedroom" and the door locks earlier (safe). A lost bedroom onset (one report per episode, S2): no shortening until the next bedroom episode (11-17 night: every 2–40 min), so the door stays free up to that episode + R longer, bounded by M | D74 |

## 6. Interface (amends amendment 2 §5)

| Input | Change | Default | Hytta |
|---|---|---|---|
| `motion_delay` (M) | renamed in the UI to **"Awake delay (M)"**: minutes after the last kitchen or living-room motion before the door settles. Its role for unlocks and the bedroom window moves to U and R | 45 | **120** (W-5 Q2 option 1) |
| `unlock_delay` (U) | **new**, 1–720 min: minutes an unlock keeps the door free when nothing moves after it | 45 | 45 |
| `resting_delay` (R) | **new**, 1–720 min: minutes after the first bedroom motion before the door settles; bedroom motion can only bring the settle earlier. Also the bedroom's "recent" window for the class | 45 | **45** (W-5 Q3 option 1) |
| `departure_lock` | **new** boolean: lock when no tracked person is on the site any more | true | true |
| `departure_delay` (D) | **new**, 1–60 min: how long nobody must be present, with nothing moving or unlocking inside, before the departure lock | 5 | **5** (W-5 Q4 option 1) |
| `presence_delay` (P) | description: "minutes an arrival on the site keeps the door free"; departures and moves between on-site zones no longer push | 20 | 20 |
| everything else | unchanged | | |

The blueprint description and the README get one paragraph on rooms (awake and resting), the departure lock with
its cancel rule, and the stuck cap.

**Implementation notes** (for the plan, not binding where the plan finds a simpler equivalent with the same tests):
- The bedroom on-edge needs a new trigger (`resting_motion`, `from: "off"`, `to: "on"`). Today the resting
  sensors are not triggers.
- `push_delay_minutes` and the max-only push block become a `new_h` computation with three modes: max, min, none.
  Keep the `push_ts > h_ts` guard for max and add `push_ts < h_ts` for min.
- `activity_on` gains `(now() - s.last_reported).total_seconds() < 90 and (now() - s.last_changed).total_seconds() <
  motion_delay * 60`. The off-edge rule reads `trigger.from_state.last_reported`. The harness runs a real HA core, so
  the first tests show whether a `state_changed` event's `from_state` carries the latest `last_reported` (HA
  updates it in place on a same-state write). If it does not, the plan falls back to the on-duration < M rule of
  the first draft and says so.
- R6's conditions become one top-level variable `departure_due`. `policy` gains a branch `departure_due → vacant`,
  placed after the explicit lock and the night and before `settle_due`.

## 7. Tests (amends amendment 2 §7)

Harness (D88). `tests/conftest.py` gains:
- `set_person(entity, state, in_zones=None)`, which writes the state together with an `in_zones` attribute (e.g.
  `["zone.home", "zone.stabburet"]` for an on-site zone, `[]` for `not_home`);
- the default inputs `unlock_delay: 45`, `resting_delay: 45`, `departure_lock: False`, `departure_delay: 5`.

The default `departure_lock: False` keeps every existing test's expectations. New tests set it to true. With M = 45
by default, the existing timing tests stay valid. Tests that need the Hytta values set M = 120.

The suite-wide teardown assertions stay (`live_writes == 0`, never disarmed). Existing tests whose expectations
change: the tests behind D27's push rule, i.e. the on-site move and the departure pushes, and the two mutations
"push the timer on moves outside the site too" and "require the home state for a presence push", are re-anchored
to arrivals only. The plan lists them by name. Any test that relied on the unlock pushing M uses U (same value by
default). The fake re-reports a sensor with a same-state `async_set`, which updates `last_reported` only.

| # | Test |
|---|---|
| T80 | M = 120: kitchen on 10:38:01, off 10:39:33, then nothing → no settle at 11:24:34; settle (resting, bolt) at 12:39:33 |
| T81 | living off 22:00 with M = 120 (*H* 00:00); bedroom on-edge 22:10 → *H* = 22:55; settle at 22:55 locks and clears |
| T82 | bedroom on-edges 22:10, 22:40, 22:54 → *H* stays 22:55 (never extended) |
| T83 | bedroom on-edge when *H* < now + R → *H* unchanged |
| T84 | kitchen on 22:00:00, bedroom on 22:00:40, kitchen off 22:00:50 → *H* = 22:45:40 (the tail does not push) |
| T84b | bedroom on 22:00, kitchen on 22:05, bedroom off 22:06 → *H* = 00:05 (a bedroom off-edge does nothing) |
| T85 | bedroom on 22:00, kitchen on 22:05, kitchen off 22:06 → *H* = 00:06 (an off-edge after a later on-edge pushes) |
| T86 | living on 08:00 with no report after 08:00:10, off 11:00 (a late idle with no reports) → no push from the off-edge |
| T86b | living on 08:00 (lost idle), re-reports from 21:00 to 21:30:00, off 21:30:32 → the off-edge pushes *H* to 21:30:32 + M |
| T87 | stale: living on since 09:50, last report 09:51, *H* = 10:00 → the settle at 10:00 locks although the sensor reads `on` |
| T87b | M cap: living on since 07:50 and re-reporting every 20 s, *H* = 10:00 (M = 120) → the settle locks by the 10:00 tick |
| T88 | living on since 09:30 and re-reporting every 20 s, *H* = 10:00 → no settle at 10:00 or 10:05; the settle follows once the reports stop for s or it goes off |
| T89 | U: M = 120, U = 45, unlock 14:00, nothing moves → settle at 14:45 |
| T90 | presence pushes: `home → Stabburet` (in_zones has zone.home) → *H* unchanged; `home → not_home` → unchanged; `not_home → home` → `max(H, now + P)` |
| T91 | R6: window live, door unlocked, living off since 13:50, Joachim `home → not_home` at 14:00:00, Lukas `not_home` → at 14:05:00 exactly (the `departure` trigger) `lock.lock` + clear; *H* = now; label `vacant` |
| T92 | GPS flip: `not_home` 14:00, `home` 14:02 → no lock call through 14:30 |
| T93 | motion cancels: as T91, kitchen on 14:03, off 14:04 → no R6; the ordinary settle at 14:03 + M |
| T93b | kitchen on at 14:00:30 (inside c) and still on at 14:05 → no R6 (on with `last_changed` > *t_d*) |
| T93c | living stuck `on` since 09:00 (no reports), departure 14:00, a re-report at 14:03 (state unchanged) → no R6 |
| T94 | tail: kitchen on 13:59:50, off 14:00:30, departure 14:00:00 → R6 locks at 14:05 (an off-edge within c is no evidence) |
| T95 | 11-16 replay: living on since 09:00 (stuck), kitchen on since 09:34, departure 10:48:54 → R6 locks at 10:53:54 |
| T96 | unlock cancels: as T91, `unlocked_by("unlock by passcode")` at 14:03 → no R6; R1 pushes *H* by U |
| T97 | someone still present: Lukas `home`, Joachim leaves → no R6 |
| T98 | Lukas `unavailable`, Joachim leaves → R6 locks (unavailable is not present) |
| T99 | departure into another zone (`Work`, in_zones without zone.home) → R6 locks |
| T100 | `home → Stabburet` (on-site) and nothing moves for 30 min → no R6 |
| T101 | restart: nobody present, the automation loads at 14:00; sensors restored at 14:00:03 (after the persons) → no R6 before 14:07 (load + 120 s + D), R6 at the first tick at or after it (14:10); a kitchen on-edge at 14:03 instead → no R6 |
| T102 | `departure_lock: false` → T91's sequence makes no lock call before *H* |
| T103 | `presence_entities: []` → no R6 ever |
| T104 | bedroom `on` since before the departure → R6 locks; a bedroom on-edge after the departure → no R6 |
| T105 | R6 with the door already locked, no window, auto-lock on → no service call; label vacant |
| T106 | R6 while the lock is `unavailable` → "settle pending" notification, no call; the lock comes back → locked and cleared |
| T107 | class: bedroom changed 50 min ago, R = 45, nobody present → vacant (with M = 120 it would read resting) |
| T108 | GPS attribute updates every minute while away (state stays `not_home`) → R6 still at *t_d* + D, before the next tick |
| T109 | R6 then an arrival: Joachim back at 15:00 with an unlock → R1 opens the window as today |
| T110 | night and R6 together: night 23:00, departure 22:58 → R4 at 23:00 and R6 at 23:03 are both idempotent; one bolt, one clear |

Mutations (each must turn at least one test red):

| Mutation | Killed by |
|---|---|
| living sensors push by R (or U) instead of M | T80 |
| the bedroom on-edge pushes with max instead of min | T82 |
| drop the bedroom shortening | T81 |
| the bedroom shortening also on off-edges | T84b |
| the living off-edge ignores the "bedroom changed after" check | T84 |
| the living off-edge ignores `from_state.last_reported` | T86 |
| the living off-edge requires an on-duration < M (the first draft's rule) | T86b |
| drop the staleness test in `activity_on` | T87 |
| drop the M cap in `activity_on` | T87b |
| staleness judged on `last_changed` instead of `last_reported` | T88 |
| "motion since" ignores re-reports | T93c |
| the unlock pushes by M | T89 |
| on-site zone moves push P again | T90 |
| departures push P again | T90 |
| arrivals do not push | T90 |
| R6 ignores presence | T97 |
| R6 counts only the state `home` as present (ignores in_zones) | T100 |
| R6 ignores D (locks on the departure) | T92 |
| "motion since" drops the "`on` after *t_d*" clause | T93b |
| "motion since" drops c (any change after *t_d* cancels) | T94 |
| "motion since" counts any `on` sensor | T95 |
| drop the unlock cancel | T96 |
| `unavailable` persons count as present | T98 |
| drop the load-time clamp of *t_d* | T101 |
| ignore `departure_lock` | T102 |
| R6 does not set *H* := now | T91 (label) |
| R6 only on the tick (no `departure` trigger) | T91, T108 |
| the `departure` trigger fires on attribute changes (no `to: null`) | T108 |
| `resting_recent` keeps M | T107 |

## 8. Deployment and acceptance

Deploy as amendment 2 §8 steps 1–3:
1. Preflight, read-only.
2. Back up the remote blueprint and `automations.yaml`, install the blueprint, rewrite the instance input,
   `check_config`. On any error, restore both backups and stop **before** the reload.
3. `automation.reload`, verify, record.

The instance input changes are `motion_delay: 120` and the new `unlock_delay`, `resting_delay`, `departure_lock` and
`departure_delay`, all per his answers.

**Dependency.** None of these checks needs the webhook (C1). R6 and the settle need only the recorder, the poll
and the lock calls. The arrival steps cost one more credential while C1 is open.

Acceptance (temporary values are restored in B25):

| # | Check | Expected |
|---|---|---|
| B20 | **Awake.** M = 10, U = 2. Move in the kitchen, then sit still in the living room out of the sensor's view | no settle before last living transition + 10 min; the settle (resting, bolt, clear) at it |
| B21 | **Resting.** M = 30, R = 3. Kitchen, then into the bedroom and lie still; turn over after 2 min | lock at the first bedroom on-edge + 3 min, not later |
| B22 | **Departure.** D = 5. Door unlocked with a live window; leave the home zone by car; no one inside | `lock.lock` + clear within D + 1 min of HA's departure record; label vacant; note the lag between the last living transition and the departure record |
| B23 | **Departure cancelled.** A second person without a tracked phone stays and moves in the kitchen after Joachim leaves | no R6; the ordinary settle later |
| B24 | **Stuck cap.** Not provoked (no way to make a sensor stick); inspected in B26 | — |
| B25 | Restore the values (M 120, U 45, R 45, D 5) | confirmed in a trace |
| B26 | **Field fortnight** (passive, from the day after B25), measured from the recorder with `scripts/cabin_field/` (extended in the plan) | (a) settles while a person was present and a living transition happened less than M before: **0**. (b) R6 locks, each checked for motion or presence within 30 min after it; one followed by motion with no unlock in between is a candidate false departure lock. (c) time the door was `unlocked` or the window live while nobody was present: at most D + 5 min per departure (11-16: 11.5 h). (d) settles let through by D78 (a stale or capped sensor), with the sensor's on-duration and last report. (e) bedroom shortenings, each checked against his own account where possible |

Report every number measured; anything not measured is reported as not verified.

## 9. Relation to amendment 3 (W-3)

The two amendments touch different parts. W-3 adds a revival arrival, a guard and a `lock_available` exception
(R1, R3); this one changes *H*'s updates, `activity_on`, the class window, and adds R6. Where they meet:
- W-3's revival arrival pushes *H* through R1, which is U here (D76).
- A revival unlock counts as an unlock since the departure (D82), because the lock entity reads `unlocked` with a
  fresh `last_changed`.
- W-3 §9 reserves a slot for the resting policy (W-1 Q3), which this spec fills.

If the orchestrator merges them, this document becomes amendment 3's §9 with its numbers kept (D70–D9x, T80–T110,
B20–B26, V20–V25). Otherwise it ships as its own amendment after amendment 3, and the plan rebases on whichever
lands first.

## 10. Raised, not in scope

- **Wake-up window:** on a resting → awake change (a living on-edge while the bolt is locked by resting and someone
  is present), write the day window **without** unlocking. The next exit through the inside handle and the
  re-entry would then stay open (a window on a locked door does not open it, amendment 2 §2). This reverses D42
  ("motion never opens a window") and needs his decision; it would make K5's morning free.
- **The label disagrees with the door** while a settle is blocked (11-16: `vacant` for 12.5 h with the door free).
  D78 bounds this to M; a label that waits for the settle is a small follow-up.
- **Notify on a stuck sensor** (`on` for more than M while the cabin is occupied), and audit F3 (sensors
  `unavailable`).
- **Lukas's tracker:** the companion app with GPS on his phone would make him visible to R6. It needs no blueprint
  change.
- **F5** (renew before 23:59) and **F1c** (a silent webhook): unchanged, separate.
- **The 13–23 min absences at accuracy 200 m on 11-11:** cannot be classified (sensors `unavailable`). If they were
  false, D = 5 would not have stopped them; B26 (b) watches for this.

## 11. Decisions record (continues amendment 2 §9; D50–D62 are W-3's)

| # | Decision | Reason |
|---|---|---|
| D70 | **This is an amendment to amendment 2, independent of W-3's amendment 3, mergeable into its §9**; numbers start at D70/T80/B20/V20 | W-3 is paused on his Q2 and reserved a slot for the resting policy; independent numbering lets either land first |
| D71 | **Approach A: one deadline *H*, updated per room; no new helper** (§4) | Restart-proof through the existing helper; every new path reuses the settle and apply-policy code, its retries and notifications; the last room is fully expressed by which update set *H* last. B adds a required helper for no behavioural gain; C cannot meet R-b or R-c |
| D72 | **M becomes the awake delay: living-sensor motion pushes *H* by M; Hytta M = 120 min, day and night.** *Pending W-5 Q2* (option 2 would add a night value and a day window) | R-a: "it should keep the lock unlocked for longer". 11-17 11:24 was 45 min after the last kitchen motion and 9.5 min before the next. A long M is safe at night only because D74 (bed) and D79 (leaving) end it early; otherwise a 2 h free door after the last kitchen visit would be the unsafe direction |
| D73 | **A living off-edge pushes only if it follows reports (`from_state.last_reported` < s before it) and no bedroom sensor changed after that sensor's on-edge** | The off-edge is the sensor's tail (idle 32 s after the last report, S1). Without the bedroom check, walking from the kitchen into the bedroom would undo D74 by the kitchen's tail, a 2 h free door at bedtime. A late idle with no reports before it is not motion. An idle that ends a long lost-idle span after new reports is motion (S3: the living room's 849 min span ended at 00:50 after he came home at 22:21). The on-edge still pushes, so real motion is never lost |
| D74 | **A bedroom on-edge sets `H := min(H, now + R)`; bedroom off-edges and later on-edges never extend *H*.** *R pending W-5 Q3* (recommended 45 min); the reliability of the first edge pending W-6 (V22, V24) | R-b: the last motion in the bedroom means resting. Min, not max, so a restless night (11-17: bedroom edges every few minutes from 02:31 to 09:08) can never keep the door free; that would be the unsafe direction. A false first edge (a bedroom sensor that sees him elsewhere, S7) locks early, the safe direction, but would repeat today's complaint. The 11-17 replay (§2.4) shows it moves today's lock from 11:24 to 10:23 **if** he was in the bedroom from 09:38. The Heiman sends one report per episode (S2): a lost onset delays the shortening to the next episode, so the door can stay free longer, up to that episode + R and never past M after the last living motion (K20) |
| D75 | **"As long as I'm in the bedroom" = until the next living on-edge or unlock. No door or occupancy sensor. The bolt while resting stays `resting_lock_bolt` (Hytta true).** *Pending W-5 Q3* (option 3 = false) | With no door sensor the only signal of leaving the bedroom is motion elsewhere. The resting class persists while anyone is present or the bedroom changed within R (D86), as today. Resting = bolt locked is today's behaviour and keeps the night safe; option 3 would leave the door free all night |
| D76 | **An unlock pushes *H* by the new U (default and Hytta 45), not by M** | An unlock is not evidence that anyone stays: a drop-off or an app unlock for someone who never comes in would otherwise leave the door free for M = 2 h. The living-room sensor fired at 3 of 4 known entries, but HA lost 2 of those 3 notifications (S8). Someone who comes in and moves about is still seen within minutes (re-reports, S1), so U = 45 costs only the case of someone who comes in and sits still at once, and that case locks early, the safe direction |
| D77 | **Only arrivals push *H* by P. Departures and moves between on-site zones no longer push.** Amends D27's push rule (its presence definition stands) | Departures are R6's job (pushing P on a departure would only delay the vacant settle). On-site hops: GPS jitter moves him between zones while in bed (11-17 04:32 → 05:56), and each hop pushed P, which would defeat D74. D27's reason, walking between the cabins keeping the door free, is now met by M = 2 h after the last living motion, since he passes the kitchen or living room on the way out. **This changes a choice he made in September**; it is listed for him in §13 |
| D78 | **Stuck sensors: a living sensor blocks the settle only while it is reporting (`last_reported` < s = 90 s ago) and has been `on` for less than M.** *Pending W-5 Q1* (it may be shipped separately and urgently) | 11-16: two sensors `on` for 16 h and 14 h kept the door free 12.5 h past *H*, 11.5 h with nobody tracked on the site (§2.3); W-6 showed these are lost idles with no transmissions (S3). Staleness ends the block within 90 s of the last report; s is above the Shelly's 35 s re-report bound (97 %) and its 32 s idle (S1), the top of W-6's 60–90 s range. The M cap bounds a sensor that keeps re-reporting without a person. Real motion cannot be cut short: its on-edge set *H* ≥ on-edge + M. Fails towards locked. Bedroom sensors never block the settle (unchanged), so the Heiman's lack of re-reports does not matter here |
| D79 | **R6, the departure lock: nobody present, D after the last presence change, with no motion and no unlock since, applies the vacant policy.** *D pending W-5 Q4* (recommended 5 min) | R-c. The cancel by motion or unlock is what keeps Lukas or a guest without a tracked phone from being locked out while active (Lukas's tracker never read present in 6.5 days, §2.1). Someone inside who is still or asleep is locked early, which is the safe direction; they can open from inside. A sleeping person would be locked by the resting settle anyway |
| D80 | **D defaults to 5 min, and the `for` timer restarts on every presence state change** | 7 false absences in 6.5 days, all ≤ 2.5 min (§2.1); 5 min is twice the longest. Real departures were recorded 5–10 min after the last motion inside, so the lock comes 10–15 min after he walks out instead of today's P/M (and instead of 23:59 with a stuck sensor) |
| D81 | **"Motion since the departure" = some sensor `on` with `last_changed` > *t_d*, or any `on`/`off` with `last_changed` > *t_d* + c, or a living sensor `on` with `last_reported` > *t_d* + c; c = 120 s fixed; unavailable sensors give no evidence** | From states alone, an off-edge after *t_d* is either the tail of motion before *t_d* or new motion. With the idle at most c after the last detection (Shelly 32 s, Heiman ≥ 60 s, median 66 s; S1, S2), an off-edge later than *t_d* + c can only follow motion after *t_d*, and an on-edge after *t_d* is always motion. A Shelly re-reports only on motion (S1, S4), so a report after *t_d* + c under a lost idle is motion too. A sensor stuck `on` since before *t_d* is correctly no evidence (the 11-16 case). A fixed c avoids a fragile input. False evidence keeps the door free, the unsafe direction, so the margin c is kept even where the device would allow less. A sensor returning from `unavailable` to `off` after *t_d* + c cancels R6 (rare; the ordinary settle then decides) |
| D82 | **An unlock since the departure cancels R6**: the lock reads `unlocked` with `last_changed` > *t_d*, or the trigger sensor holds an unlock value with `last_changed` > *t_d* | An unlock is the strongest sign that someone is there. Both sources, because the webhook is unreliable (C1) and a poll only moves the lock entity |
| D83 | **`unavailable`/`unknown` persons are not present (D16). *t_d* = the latest `last_changed` of all presence entities, clamped to ≥ load + 120 s** | Fails towards locked. A tracker going unavailable at the cabin (K14) is locked early, the safe direction; the companion-app tracker keeps its last state when the phone is off, so this is rare. The clamp makes a restart or reload safe: restored states and their fresh `last_changed` happen before load + 120 s, so they neither cancel R6 nor date the departure |
| D84 | **R6 runs on its own `for` trigger (state changes only, `to: null`) and the 5-minute tick, needs the automation loaded ≥ 120 s, applies the vacant policy through the existing apply step and sets *H* := now** | The `for` trigger gives "D after", not "up to D + 5 min after". `to: null` because GPS attribute updates would otherwise restart the timer forever. The tick covers restarts (K15) and an unreachable lock (K16). Reusing the apply step keeps the retry, notification and event-marker guard (D10, D26). *H* := now, as D25, settles the label at once. R2, R4, R5 and R1 are unchanged; R6 only strengthens |
| D85 | **R6 is off when `departure_lock` is off or there are no presence entities** | A blueprint without trackers has no notion of leaving; a site that does not trust its trackers can switch it off |
| D86 | **The bedroom's "recent" window for the class is R, not M** | With M = 2 h the bedroom would count as recent for 2 h. The window is a bedroom concept, and R keeps today's 45 min |
| D87 | **The label is unchanged** (`occupied` while now < *H*, else the class) | Out of scope (§10); D78 bounds the mismatch |
| D88 | **Harness: persons with `in_zones`, new default inputs, `departure_lock: false` by default in tests** | Existing tests keep their meaning; new tests opt in. R6's conditions read `in_zones` and `last_changed`, so the fake must set both |
| D89 | **Acceptance B20–B26; B26's (a) and (c) are the success measures** | The complaint is a door that locks while he is up (a) and, newly found, a door free while nobody is there (c); only field counts show both are fixed |
| D90 | **Out of scope: the wake-up window, the label, stuck-sensor notifications, Lukas's tracker, F5, F1c** (§10) | Each has its own cause or needs his decision; bundling would hide which change fixed what |

## 12. To verify (W-6, the device, or Joachim)

| # | Question | Who | Bears on |
|---|---|---|---|
| V20 | Clear and re-trigger time of each sensor | **answered** by W-6 (S1, S2) | c (D81), s (D78), D73 |
| V21 | Are the long `on` episodes stuck sensors (missed idle) or real? | **answered** for the Shellys (lost idles, S3); the bedroom's long spans unresolved (S5) | D78 |
| V22 | Can the bedroom sensor see the hallway, the kitchen or the living room (a false "last room = bedroom")? | open: Joachim or a walk test (S7); W-6 asked the orchestrator | D74 |
| V23 | Does every entry through the front door trip the kitchen or living-room sensor? | partly: 3 of 4 fired, 2 of 3 lost before HA (S8); B20 | D76 |
| V26 | Does a `state_changed` event's `from_state` carry the latest `last_reported` in the pinned HA core? | the plan's first test | D73 |
| V24 | Where was Joachim from 09:38 to 10:38 on 11-17 (bedroom `on` from 09:37:57)? | Joachim | D74 (§2.4) |
| V25 | Lag between walking out and HA's departure record (5–10 min in 4 cases) | B22 | D80 |

## 13. Open — waiting for Joachim (W-5 card) and W-6

| Card | Question | Recommended (this draft) | Decisions it can change |
|---|---|---|---|
| W-5 Q1 | The stuck-sensor fix: urgent separate fix, folded into W-5, or a stopgap | (orchestrator's question) | D78 moves to its own item or stays |
| W-5 Q2 | How long the awake time keeps the door free, day and night or by day | 2 h, day and night | D72, §6 |
| W-5 Q3 | When the bedroom is the last room: when the door locks, or whether it locks at all | 45 min after going to bed, bolt locked | D74, D75 |
| W-5 Q4 | When the last tracked phone leaves: 5 min, 15 min, or at once (cancelled by motion or an unlock inside) | 5 min | D79, D80 |
| (for his review) | D77 drops the 20-min push for moves between the site's cabins, which he chose in September (D27) | drop it | D77 |
| W-6 | V20, V21 answered (folded into D73, D78, D81); V22 open, with Joachim (aim and placement) | — | D74 |
| radio | W-6: lost notifications (S6) make "the last room" wrong now and then until the Z-Wave radio is fixed; that is not in this design | — | K20 |
