# Block network devices while others are present — design

**Status:** design approved by Joachim on W-12 (Q3, 2026-12-05); this document writes it down. Class: bounded.
**Repo:** `jmgiaever/home-assistant-blueprints` → `automation/network_block_while_present.yaml` (new)
**First instance:** Hytta (HA 2026.11.1), the Ring doorbell

## 1. Intent

His words: «I want a blueprint that blocks one or more devices on the network, depending on states of other
sensors. For example: Block the Ring doorbell when certain people are registered as present on the cabins.»

Why (Q1, in short; the full answer is on the W-12 card): the doorbell belongs to one member of the family who
shares the cabins (here: the owner). The others do not want the owner able to look in while the owner is away and
the cabins are occupied by any of them. When the cabins are empty the doorbell comes back, so the owner keeps it for
security. Q2 adds an optional "owner present" input: while the owner is there, the doorbell is let back on. That
sensor does not exist yet; the input stays empty at Hytta for now.

Blocking cuts the doorbell off completely: while it is blocked nobody gets rings, live view or recordings, the
people at the cabin included. Joachim was told this before approving (Q3).

## 2. Verified context (read-only, Hytta, 2026-12-05 ~20:45 UTC)

| Item | Fact |
|---|---|
| Integration | HA core **UniFi Network** (`unifi`, `unifi.switch` loaded; `/api/config`). No Ring integration in HA |
| Block switch | `switch.ring_ac9fc3076d5e_blocked`, friendly name "Ring-AC9fC3076D5E Blocked". It is core UniFi's per-client **block_client** switch: translation name "Blocked" (`components/unifi/strings.json:176-178`), unique id `block-<mac>`, `is_on_fn = not client.blocked` (`components/unifi/switch.py:272-285`, HA 2026.10.4). **On = allowed, off = blocked**, despite the name. Turning it on/off sends `ClientBlockRequest(mac, block = not target)` to the controller (`switch.py:127-131`); the block is controller-side, applies on every AP, and the switch follows the controller's `CLIENT_BLOCKED`/`CLIENT_UNBLOCKED` events, so a change made in the UniFi app reaches HA without polling |
| Polarity, field evidence | Recorder and logbook 2026-12-03 … 05: Joachim turned the switch **off** at 17:38:16, the doorbell's tracker went `not_home` at 17:43:16 (the integration's 300 s detection time, `const.py:55`); he turned it **on** at 20:18:56, the tracker went `home` at 20:26:23, with an address and the cabin SSID. Earlier, 01:10:11 `on` → tracker `home` 01:12:13. So the doorbell reconnects 2–8 min after an unblock |
| Doorbell on the network now? | **Yes**, since 20:26:23: switch `on`, tracker `home`. The `not_home` seen in the brainstorm was the block Joachim himself set at 17:38 (the tracker reads `not_home` while the client is blocked and off the network) |
| Changes from the UniFi side | Two changes to `on` arrived with no HA user or context (2026-12-04 17:38:51 and 2026-12-05 01:10:11): made in the UniFi app or by the controller. Someone with UniFi rights can undo a block; HA sees it at once |
| Controller unreachable | Every UniFi entity's `available` is the hub's websocket state (`entity.py:116`, `hub/hub.py:55-57`); on a lost connection it retries every 15 s (`hub/websocket.py:15, 84-86`). An unavailable entity is skipped by a service call without error (`helpers/service.py:390-391`). A request the controller rejects raises `HomeAssistantError` `action_request_failed` (`switch.py:452-473`). Recorded: 10 unavailable spells 2026-11-30 … 12-03, 16 s to 65 min each; none since |
| People | `person.lav918` (Joachim, 8 trackers, `home`), `person.lukas_alexander` (Lukas, one phone, `not_home`). The rest of the family, the owner included, is not tracked |
| Zones | `zone.home` "Giæverhytta", radius 54 m, the whole site. Inside it: `zone.hovedhytta`, `stabburet`, `garasjen` and the personal cabin zones (`joachim`, `kristina`, `ola_magnus`, `johanne`), 4–12 m. A person on the site reads the smallest zone (`Hovedhytta`, …) and lists `zone.home` in `in_zones` (cabin auto-lock spec §2, D27) |
| GPS | Joachim's phone: median accuracy 13 m, p90 58 m; 184 zone changes in two days on the site (cabin auto-lock acceptance 2026-09-17) |
| Test HA | `pytest-homeassistant-custom-component` 0.13.375 = HA 2026.10.4 (the repo pin). The entity selector checks only the domain, not `filter: integration` (`helpers/selector.py:1131-1152`), so a fake switch can stand in for UniFi's |

## 3. Goals, non-goals, anti-goals

Goals
- G1 While any chosen person or sensor is present and no owner is present, every chosen block switch is blocked.
- G2 When nobody chosen is present (or an owner is present), the switches are allowed again.
- G3 A block undone by hand (UniFi app, HA dashboard) while they are present is put back.
- G4 Reusable: no entity ids, names or zones in the blueprint; works for any UniFi client with a block switch.

Non-goals
- Knowing who is at the cabin beyond what HA tracks (other family members count only once their phones are in HA).
- Partial blocking (only the Ring cloud, only video): UniFi's block is all or nothing per client.
- Notifications, a dashboard, a manual override input. Disabling the automation is the override.
- Other network gear (WLAN, PoE, firewall policy switches): only client block switches.

Anti-goals (what it must never do)
- A1 Block while the cabins are empty: the owner's security camera must be up whenever nobody is there.
- A2 Flap on GPS jitter: a phone hopping between the cabin zones or briefly losing its fix must not let the doorbell
  back on for a moment.
- A3 Act on an unknown state: an `unknown`/`unavailable` presence entity neither blocks nor allows.
- A4 Fight the controller in a loop: no service call when a switch is already in the wanted state.

## 4. Approaches

| | Approach | Verdict |
|---|---|---|
| **A** | **One automation blueprint** that computes the wanted state on every relevant change and drives the switches | **Chosen by Joachim (Q3).** Reusable for any device, as he asked; one place for the rules |
| B | A hand-made template binary sensor "others present" plus an automation per device | Works, but each new device needs its own YAML; the logic would live outside the repo's tests |
| C | UniFi's own schedules or traffic rules | UniFi cannot see HA presence; a time schedule blocks empty cabins too (A1) |

## 5. Behaviour

### 5.1 The wanted state

Evaluated over the entities' current states, in this order:

```
present(e)  = e is 'on' (binary_sensor, input_boolean), or 'home', or in_zones holds one of the chosen zones
unknown(e)  = e is 'unknown', 'unavailable' or missing

1. any owner present                     → ALLOW, at once
2. any owner unknown and someone present → BLOCK  (D8: an unknown owner counts as away)
3. anyone present                        → BLOCK, at once
4. anyone unknown                        → leave the switches as they are
5. nobody present, nothing unknown       → ALLOW once nobody has been present for the release delay
```

"Leave as they are" means no service call at all. BLOCK = `switch.turn_off` on the chosen switches that are `on`;
ALLOW = `switch.turn_on` on those that are `off`. Switches that are `unavailable` are left out (HA skips them anyway).

### 5.2 Triggers and mode

| Trigger | Why |
|---|---|
| a presence or owner entity's state changes, or its `in_zones` attribute (two state triggers: `to: null`, and `attribute: in_zones`) | the rule's inputs; other attribute updates such as GPS coordinates do not run it |
| a chosen switch changes state | a hand unblock is put back at once (G3); a switch coming back from `unavailable` is driven at once |
| `homeassistant` `start`, event `automation_reloaded` | restart and reload (§6) |
| `time_pattern` every 15 min | safety net for anything missed; approved in Q3 |

`mode: restart`. The only wait is the release delay in rule 5: the run waits the remaining time, then evaluates
again. Any trigger during that wait restarts the run, which evaluates afresh, so a return during the wait keeps the
block and no stale release fires.

With several switches the run's own writes restart it too: its `turn_off` on one chosen switch changes that
switch's state, which is a trigger (D10), so `mode: restart` cancels the run before it drives the next switch. The
new run evaluates again, finds the first switch already in the wanted state (no call, A4) and drives the next one.
Each restart leaves one more switch in the wanted state, so the chain ends after at most one run per switch (T14).

The release delay counts from the latest `last_changed` among the presence entities. A change between two absent
states (`not_home` → `Work`) restarts it: a longer wait, never a shorter one.

### 5.3 Errors

Each switch is driven separately with `continue_on_error: true`: a rejected request on one switch does not stop the
others. The next trigger (at the latest the next quarter hour) tries again.

## 6. Restart and reload

- The block lives in the UniFi controller, not in HA: it holds while HA is down or restarting.
- At `start` and `automation_reloaded` the run evaluates as in §5.1. If someone is present, the switches are blocked
  at once. If nobody is, the release waits for the release delay counted from the presence entities' `last_changed`;
  where HA's start resets `last_changed`, the doorbell comes back up to one release delay later than without the
  restart: it errs toward privacy.
- If UniFi is not ready at `start`, its switches are `unavailable` and skipped; when they turn available, the switch
  trigger evaluates again.
- While HA is down nothing is released: a doorbell blocked when HA stops stays blocked until HA is back, even if
  everyone has left (limitation L2).

## 7. Inputs

| Input | Selector | Default | Notes |
|---|---|---|---|
| `block_switches` | entity, domain `switch`, `filter: integration: unifi`, multiple | required | UniFi client **block** switches ("… Blocked"); on = allowed. Other UniFi switches (WLAN, PoE) are not supported |
| `presence_entities` | entity, domains `person`, `device_tracker`, `binary_sensor`, `input_boolean`, multiple | required | who counts as "others present" |
| `presence_zones` | entity, domain `zone`, multiple | `[zone.home]` | a person or tracker is present when `home` or when `in_zones` holds one of these |
| `owner_entities` | as `presence_entities` | `[]` | "owner present": while any is present, the switches are allowed |
| `release_delay` | number 0–120 min, step 1 | 10 | nobody present for this long before the switches are allowed |

Single picks arriving as a string are normalised to a list (the motion-lights F3 lesson).

At Hytta: `block_switches: [switch.ring_ac9fc3076d5e_blocked]`, `presence_entities: [person.lav918,
person.lukas_alexander]`, `presence_zones` default, `owner_entities` empty, `release_delay` default.

## 8. Decisions record

His decisions are marked **(J)**, with the card's question; the rest are this spec's own calls **(own)**.

| # | Decision | Reason |
|---|---|---|
| D1 | **(J, Q3)** One automation blueprint, "Block network devices while others are present", driving UniFi client block switches | Reusable for more devices, as he asked; UniFi is already set up at Hytta, so no new integration |
| D2 | **(J, Q3)** Present = a person or tracker at `home` or in a chosen zone; an on/off sensor that is `on` | His design; the zone input covers sites whose buildings are zones (Hytta) |
| D3 | **(J, Q2/Q3)** Optional owner entities; while any is present the switches are allowed, at once | While the doorbell's owner is there the privacy reason does not apply |
| D4 | **(J, Q3)** An unknown state changes nothing (rule 4) | His rule; an unknown phone must neither expose the cabin nor kill the camera on a guess |
| D5 | **(J, Q3)** Re-check on every change, at start-up and every 15 min | So a block undone by hand is put back while they are there |
| D6 | **(own)** On = allowed, off = blocked; the blueprint turns the switch **off** to block | §2: core UniFi's `is_on_fn = not client.blocked`, confirmed by the 17:38/20:18 field record. The entity's name "Blocked" reads the other way, so the input's description says it |
| D7 | **(own)** Block at once; allow only after nobody has been present for `release_delay` (default 10 min) | A2: a phone losing its fix for a moment must not open the doorbell. Blocking late would expose the cabin, releasing late only delays the camera. 10 min ≈ two UniFi detection periods; the doorbell needs 2–8 min more to reconnect |
| D8 | **(J, Q4)** An owner entity that is unknown counts as away while someone else is present (rule 2): the switches stay blocked | His answer to Q4 ("Treat him as away; stays blocked"): a phone that is off must not reopen the doorbell. It narrows D4's "unknown changes nothing" for owner entities only. The owner input is empty at Hytta, so nothing changes there until the owner sensor exists |
| D9 | **(own)** The blueprint drives both directions every time it evaluates: a hand block while the cabins are empty is also undone | One rule, idempotent, easy to test; A1 says the camera is up while empty. The override is disabling the automation |
| D10 | **(own)** The switch itself is a trigger | A hand unblock in the UniFi app reaches HA at once (§2), so it is put back in seconds instead of up to 15 min; a switch returning from `unavailable` is driven at once |
| D11 | **(own)** No service call when a switch already has the wanted state; unavailable switches are skipped; `continue_on_error: true` per switch | A4; one failing controller request must not stop the other switches; the next check retries |
| D12 | **(own)** `mode: restart`, the release delay is a wait inside the run counted from the presence entities' `last_changed` | Restart-proof without a helper: after a restart or reload the remaining wait is computed again from recorded state; any newer trigger supersedes a pending release |
| D13 | **(own)** `automation_reloaded` is a trigger | V3 of the motion-lights spec showed a reloaded automation receives it; saving the automation in the UI then applies at once |
| D14 | **(own)** Tests in `tests/network_block/` with their own conftest and a fake block switch; a mutation script beside the others; the suite on the pin (2026.10.4) and once on 2026.11.1 before deploy | Same split as motion lights; Hytta runs 2026.11.1 |

## 9. Open questions

None. Q4 (an unknown owner while others are present) was answered on the card on 2026-12-05: treat the owner as
away, the switches stay blocked (D8).

## 10. Tests

Real HA core through `pytest-homeassistant-custom-component`; a fake switch entity with UniFi's polarity that
records calls, can go `unavailable` and can raise `HomeAssistantError`; persons and trackers set as states with
`in_zones`; a frozen clock. Each test names the mutations it must kill (run by `scripts/mutation_check_network_block.py`).

| # | Case | Mutations it must catch |
|---|---|---|
| T1 | Joachim `home`, switch `on` → `turn_off` once | polarity swapped (turn_on to block) |
| T2 | A person reads `Hovedhytta` with `zone.home` in `in_zones` → blocked | `in_zones` ignored (only `home` counts) |
| T3 | A person in a zone not chosen (`in_zones: [zone.work]`) → not present | any zone counts |
| T4 | A `binary_sensor`/`input_boolean` `on` → present; `off` → not | on/off sensors ignored |
| T5 | Everyone leaves → no call before `release_delay`, `turn_on` at it; `release_delay: 0` → at once | release at once; release never; delay counted from trigger time instead of `last_changed` (with a restart in between) |
| T6 | Someone returns during the release wait → stays blocked, no `turn_on` later | `mode: single`/`queued` (the stale release fires) |
| T7 | Only presence entity `unknown`, then `unavailable`, switch either way → no call | unknown counts as absent; unknown counts as present |
| T8 | One person `unknown`, another `home` → blocked | unknown blocks the whole rule (rule 4 before rule 3) |
| T9 | Owner present, others present → allowed at once; owner input empty → no effect | owner ignored; owner delayed by `release_delay` |
| T10 | Owner `unknown` (then `unavailable`), someone present, switch `on` → `turn_off`; switch `off` → no call | rule 2 dropped (unknown owner changes nothing); unknown owner counts as present |
| T11 | Switch turned `on` by hand while present → `turn_off` within the same second | switch trigger dropped |
| T12 | Same with the switch trigger removed by the test: back within 15 min | 15-min trigger dropped |
| T13 | HA `start` with someone present and the switch `on` → blocked; `automation_reloaded` likewise | start trigger dropped; reload trigger dropped |
| T14 | Two switches both `on`, someone present → both end `off`, one `turn_off` each (the restart chain of §5.2 converges); one already `off`, one `on` → one call; an `unavailable` one → no call and no error; one raising → the other still driven | state filter dropped (A4: the chain would call the first switch again on every restart); `continue_on_error` dropped |
| T15 | Switch goes `unavailable` → `on` while present → blocked at once | — (covered by T11's mutation) |
| T16 | The 15-min check in the wanted state → no call | state filter dropped |
| T17 | A single entity given as a string for each list input | normalisation dropped |
| T18 | Hand block while nobody is present → allowed again after the release delay (D9) | allow side not enforced |

## 11. Deploy and acceptance (Hytta)

Deploy needs Joachim's own go to the session doing it, after the branch is merged. Hytta's config is reached with
`sudo docker exec homeassistant` (snap docker volume).

1. Nothing to back up: the blueprint is new. Copy it to `blueprints/automation/jmgiaever/network_block_while_present.yaml`.
2. Create the automation "Hytta: Block Ring doorbell while others are present" with the §7 inputs, through the
   UI or the config API, and reload automations. **If Joachim is at the cabin, this blocks the doorbell at once.**
3. Check the trace of the first run and the switch's logbook entry (context = the automation).

Acceptance steps, proposed for the card:

- S1 Agent: the automation loads without errors on 2026.11.1; its first trace shows the wanted state from §5.1 for
  the presence at the time.
- S2 Agent: with Joachim or Lukas on the site, the switch goes `off` within seconds of the automation running, and
  the doorbell's tracker reads `not_home` within about 5 min (recorder evidence).
- S3 Him: while blocked, the Ring app (or a press of the doorbell) shows the doorbell offline: his eyes.
- S4 Agent: with someone present, the switch turned `on` (allowed) by hand, with his go, is back `off` within
  seconds (logbook, context = the automation).
- S5 Agent: after the last of them leaves the site, the switch goes `on` after the release delay and the tracker
  reads `home` within about 10 min more (recorder evidence from a real departure).
- S6 Agent: over the first week, no allow while someone was present, and no block while nobody was (history of the
  switch against the two persons); in particular no switch `off` while both persons were away, which would show a
  presence entity stuck `unknown`/`unavailable` holding a block over an empty site (L7).

## 12. Limitations and risks

- L1 Only tracked people count: with only untracked family members at the cabin, the doorbell stays up.
- L2 While HA is down, a block stays and a release does not happen; while the controller is unreachable, nothing is
  driven until it returns.
- L3 Someone with UniFi admin rights can unblock; HA puts it back within seconds (D10) while HA and the controller
  are both up.
- L4 Every unblock costs the doorbell 2–8 min to reconnect; release flaps would cost camera time (D7 limits them).
- L5 If the doorbell runs on battery, retrying Wi-Fi while blocked may drain it faster. Not verified; worth a look
  in the Ring app after the first long block.
- L6 The owner presence lifts the block at once and is not debounced: an owner phone flapping in and out would flap
  the doorbell. Revisit when the owner sensor exists.
- L7 A presence entity stuck `unknown`/`unavailable` (a companion app logged out, a phone removed from HA) keeps the
  switches as they are while nobody else is present (rule 4, his D4). A block set during a stay then outlasts it,
  against A1. The rule stays; the remedy is to fix the tracker or take the entity out of `presence_entities`. S6
  looks for it.
- L8 The release delay counts from `last_changed`, which only a state change moves. An exit that changes only
  `in_zones` (a zone straddling the chosen zone's edge, the state unchanged) releases at once instead of after the
  delay. Not possible at Hytta: the building zones (radius 4–12 m) have their centres within 31 m of the home zone's
  centre and their outer edges within 39 m (computed from the zone coordinates, 2026-12-05), inside its 54 m
  radius, so no zone straddles the home zone's edge and leaving it always changes the state. `last_updated` is not the fix: GPS coordinate updates
  would keep pushing the release while someone drives away.
