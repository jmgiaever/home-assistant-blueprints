# Cabin auto-lock — passage-window deploy and acceptance, Hytta

Blueprint `automation/cabin_auto_lock.yaml`, sha256 67ae29104f0b87e46efd… (master 53a6793: 188 tests, ruff clean,
34/34 mutations killed; whole-branch review + scoped re-review + three fix rounds).
Design: `docs/superpowers/specs/2026-09-23-cabin-auto-lock-passage-window-design.md` (amendment 1, D28–D40),
amending `docs/superpowers/specs/2026-09-16-cabin-auto-lock-design.md`.
HA 2026.8.3, hass-ttlock v0.15.0, Pi 5 at 192.168.254.254. Times are CEST.

## Deploy, 2026-09-23 21:50–21:55

| Step | Result |
|---|---|
| Preflight | Cabin **in use**: `unlock by passcode` (Lukas) 20:26:26 → the *old* blueprint had disarmed auto-lock (switch `off`, `seconds` −1), door `unlocked`, kitchen motion 21:43:15, H = 22:28:16, `person.lav918` home since 21:26. Gateway `on`. The live instance carried no `notify_actions` / `on_*` hooks, so the rewrite dropped nothing |
| Helper | `input_datetime.hytta_passage_until` created through the WebSocket API and set to the sentinel `2000-01-01 00:00:00` (21:51:12) |
| Blueprint | installed at `blueprints/automation/jmgiaever/cabin_auto_lock.yaml`; remote sha256 = local (67ae2910…) |
| `automations.yaml` | backed up (`automations.yaml.bak-20260923-*`), rewritten: the instance now passes `passage_mode_sensor`, `passage_helper`, `passage_slack: 15`, `resting_lock_bolt: true` and no longer `resting_arm_auto_lock` / `resting_armed_seconds`; the spike probe automation `spike_ttlock_idle_write_probe` removed. Only "Hytta auto-lock policy" remains |
| `check_config` | clean |
| Reload | `automation.reload` 21:51:55 → automation `on`, `mode: queued`, `max: 100`. **No lock call at the reload**, as designed: door `unlocked`, switch `off`, passage sensor `off`, both helpers intact. A reload fires no `homeassistant start`, so no boot mark and no boot clear |
| Registry | orphans removed: `automation.spike_ttlock_idle_write_probe…` and the older `automation.turn_back_on_auto_lock`; only `automation.hytta_auto_lock_policy` remains |
| Log | no blueprint/automation errors after the reload |

**Transition from the old model.** At the reload the lock holds no window and auto-lock is off (the old blueprint's
arrival disarm). The new blueprint never opens a window from motion (only an unlock does), so the stay continues
exactly as before until the timer settles; at that settle the door locks, **auto-lock is re-armed** (the I1 path of
the final review, which this deploy exercises for real) and there is nothing to clear. The next entry costs one
credential and switches the cabin to the new model.

## Acceptance battery B1–B8

Not yet run (needs the user at the door with M = 2, P = 1, slack = 5). See the plan's Task 7.
