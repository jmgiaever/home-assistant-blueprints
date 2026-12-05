# W-12 spec review — block network devices while others are present

Reviewed: `docs/superpowers/specs/2026-12-05-network-block-while-present-design.md` on `spec/w12-network-block`
@ 20df48b07d930cc304d0a5df4dc361404cc4b5d4. Reviewer: the W-12 controller, which did not write the spec (the slot 1
worker did). Checked against the card's Q1–Q3 answers, the Hytta state read over REST at 20:51Z, and master's
cabin auto-lock specs (D27, `in_zones`).

**Verdict: approve_with_changes.** The design is the one he approved in Q3, the polarity is proven both from HA source
and from the 17:38/20:18 field record (I re-read the logbook at 20:51Z: `turn_on` at 20:18:56Z by his user, the switch
`on` since), and every test names the mutant it must kill. Three minors and one pending answer; none changes the
design.

## Minors

- **m1 — a presence entity stuck unknown holds a block over an empty site.** Rule 4 (his D4) leaves the switches as
  they are while any presence entity is `unknown`/`unavailable` and nobody is present. A person whose only tracker
  goes `unavailable` (an app logged out, a phone removed from HA) reads `unknown` until fixed, so a block set during a
  stay outlasts it, against A1. Keep the rule (it is his), but name it in §12 with the remedy (fix the tracker or take
  the entity out of the input), and let S6 look for it (switch `off` while both persons are away).
- **m2 — `mode: restart` with several switches restarts on its own writes.** D10 makes each chosen switch a trigger,
  so the run's own `turn_off` on the first switch restarts the run before the next switch is driven; the new run
  drives the rest. It converges, but §5.2 should say so, and T14 should start with two switches `on` and assert both
  end `off` (the case that shows the restart chain converges).
- **m3 — `last_changed` misses an attribute-only exit.** A person in a zone that straddles the chosen zone's edge can
  leave the chosen zone with `in_zones` changing and the state not, so `last_changed` stays old and the release comes
  at once instead of after the delay. Not possible at Hytta (building zones of 4–12 m whose centres lie at most 30 m
  inside the 54 m home zone); a line in §12 is enough. `last_updated` is not the fix: GPS coordinate updates would
  keep pushing the release while someone drives away.

## Pending

- **Q4** (D8, rule 2, T10) waits on his answer; the spec follows it. With option 2, rule 2 goes and T10 asserts no
  call.

## Checked, no finding

- Approaches table matches the brainstorm (A chosen by him in Q3; B and C rejected for the reasons he heard).
- G1–G4, A1–A4 against §5.1's rule order: rule 1 before 2 before 3 before 4 gives owner-present → allow,
  someone-present → block even with another entity unknown (T8), unknown only matters when nobody is present.
- §6 restart: the block lives in the controller; the release after a start waits the delay from the restored
  `last_changed` — later, never earlier.
- §7 inputs: no entity ids in the blueprint; the Hytta values are in the spec only. The zone ids with family first
  names are already public on master (cabin auto-lock spec §2), so nothing new is exposed; the family background
  stays on the card.
- §11 deploy says the doorbell is blocked at once if he is at the cabin — the deploy go must carry that.

## Scoped re-review of ce23f84 (the fix wave)

Diff 20df48b..ce23f84, one file, +24/−9. **Verdict: approve.**

- Q4: D8 is now his (J, Q4, option 1); rule 2 and §9 say so; T10 asserts `turn_off` with the switch `on` and no call
  with it `off`, and names both mutants (rule 2 dropped; unknown owner counted as present, which rule 1 would allow).
- m1: L7 added with the remedy; S6 looks for a switch `off` while both persons are away.
- m2: §5.2 explains the restart chain and why it ends (one more switch in the wanted state per run); T14 starts with
  two switches `on`, and its A4 mutant now names the failure it would show.
- m3: L8 added, with Hytta's zone geometry computed from the zone coordinates; `last_updated` ruled out.
- Nothing else changed.
