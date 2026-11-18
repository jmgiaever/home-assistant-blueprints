#!/usr/bin/env python3
"""Mutation check for automation/cabin_auto_lock.yaml (spec §7).

Each mutation is a (name, anchor, replacement). The anchor must occur at least once in the blueprint;
every occurrence is replaced. The mutated blueprint is written to a temp copy of the repo and the test
suite must go RED.
"""

from __future__ import annotations

import argparse
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
BLUEPRINT = REPO / "automation" / "cabin_auto_lock.yaml"
# the comment that stands where the two passage writes had continue_on_error (spec D94)
D94_NOTE = "# no continue_on_error: a raising write must end the run (D29, D94)"

MUTATIONS: list[tuple[str, str, str]] = [
    ("drop the now >= H check",
     "settle_trigger and helper_ok and now_ts >= h_ts and",
     "settle_trigger and helper_ok and"),
    ("treat Auto Lock as an explicit lock",
     "is_explicit_lock: \"{{ (event_value is match('^(lock by|lock with|locked via)')) and 'fail' not in event_value }}\"",
     "is_explicit_lock: \"{{ (event_value is match('^(lock by|lock with|locked via|auto lock)')) and 'fail' not in event_value }}\""),
    ("replace max with assignment in R0",
     "and event_is_fresh and push_ts > h_ts }}",
     "and event_is_fresh }}"),
    ("remove the lock-entity trigger from R1",
     "or trigger.id == 'unlock_state' }}",
     "or false }}"),
    ("remove the retry guard",
     "| first | default('')) == event_marker }}",
     "| first | default('')) == event_marker or true }}"),
    ("swap the resting/vacant classification",
     "classification: \"{{ 'resting' if (persons_present or resting_recent) else 'vacant' }}\"",
     "classification: \"{{ 'vacant' if (persons_present or resting_recent) else 'resting' }}\""),
    ("count resting sensors as activity",
     "activity_on: \"{{ expand(motion_sensors) |",
     "activity_on: \"{{ expand(motion_sensors + resting_sensors) |"),
    ("make a door rule depend on the state helper",
     "need_lock: \"{{ want_lock and not is_state(lock_entity, 'locked') }}\"",
     "need_lock: \"{{ want_lock and not is_state(lock_entity, 'locked') and is_state(state_select, 'vacant') }}\""),
    ("ignore resting_lock_bolt",
     "want_lock: \"{{ policy == 'vacant' or resting_lock_bolt }}\"",
     "want_lock: \"{{ true }}\""),
    ("drop H := now in R2",
     "is_explicit_lock and event_is_fresh and h_ts > now_ts }}",
     "is_explicit_lock and event_is_fresh and false }}"),
    ("count only the home state as present",
     "{%- if s.state == 'home' or 'zone.home' in (s.attributes.in_zones | default([])) -%}",
     "{%- if s.state == 'home' -%}"),
    ("push the timer on moves outside the site too",
     "{{ on_site.before or on_site.after }}",
     "{{ trigger.id == 'activity_presence' }}"),
    ("require the home state for a presence push (ignore nested zones)",
     "'zone.home' in (trigger.",
     "'zone.nowhere' in (trigger."),
    # ---- passage-window occupancy (amendment 1) ----
    ("arm even when auto-lock is already armed",
     "need_arm: \"{{ is_state(auto_lock_switch, 'off') }}\"",
     "need_arm: \"{{ true }}\""),
    ("drop the night clamp",
     "{{ ([day_end_ts, night_ts] | min) if (night_enabled and night_raw_ts > exec_ts) else day_end_ts }}",
     "{{ day_end_ts }}"),
    ("repair while the passage sensor is unavailable",
     "repair: \"{{ not w_none and sensor_off and exec_ts < w_ts }}\"",
     "repair: \"{{ not w_none and not live and exec_ts < w_ts }}\""),
    ("forget W before the clear call (D29)",
     "              - action: ttlock.configure_passage_mode\n"
     "                target:\n"
     "                  entity_id: \"{{ lock_entity }}\"\n"
     "                data:\n"
     "                  enabled: false\n"
     "                " + D94_NOTE + "\n"
     "              - wait_template: \"{{ is_state(passage_mode_sensor, 'off') }}\"\n"
     "                timeout: \"00:00:10\"\n"
     "                continue_on_timeout: true\n"
     "              - action: input_datetime.set_datetime\n"
     "                target:\n"
     "                  entity_id: \"{{ passage_helper }}\"\n"
     "                data:\n"
     "                  datetime: \"2000-01-01 00:00:00\"\n",
     "              - action: input_datetime.set_datetime\n"
     "                target:\n"
     "                  entity_id: \"{{ passage_helper }}\"\n"
     "                data:\n"
     "                  datetime: \"2000-01-01 00:00:00\"\n"
     "              - action: ttlock.configure_passage_mode\n"
     "                target:\n"
     "                  entity_id: \"{{ lock_entity }}\"\n"
     "                data:\n"
     "                  enabled: false\n"
     "                " + D94_NOTE + "\n"
     "              - wait_template: \"{{ is_state(passage_mode_sensor, 'off') }}\"\n"
     "                timeout: \"00:00:10\"\n"
     "                continue_on_timeout: true\n"),
    ("skip ending the window at a settle",
     "clear_due: \"{{ not w_none or live or boot_pending }}\"",
     "clear_due: \"{{ false }}\""),
    ("let R5 ignore the passage sensor",
     "and is_state(passage_mode_sensor, 'on') and previous_was_unlock",
     "and previous_was_unlock"),
    ("disarm auto-lock on arrival (D32)",
     "      - action: ttlock.configure_passage_mode\n"
     "        target:\n"
     "          entity_id: \"{{ lock_entity }}\"\n"
     "        data:\n"
     "          enabled: true\n",
     "      - action: ttlock.configure_autolock\n"
     "        target:\n"
     "          entity_id: \"{{ lock_entity }}\"\n"
     "        data:\n"
     "          enabled: false\n"
     "        continue_on_error: true\n"
     "      - action: ttlock.configure_passage_mode\n"
     "        target:\n"
     "          entity_id: \"{{ lock_entity }}\"\n"
     "        data:\n"
     "          enabled: true\n"),
    ("drop the boot clear",
     "boot_pending: \"{{ w_ts > 950000000 and w_ts < 978307200 }}\"",
     "boot_pending: \"{{ false }}\""),
    ("dismiss the window notification on every settle or tick",
     "          {{ window_stale\n             and (is_state(passage_mode_sensor, 'on')",
     "          {{ (window_due or policy != 'none' or trigger.id == 'safety_net')\n             and (is_state(passage_mode_sensor, 'on')"),
    ("notify at once instead of after 30 s",
     "and (exec_ts - w_changed_ts) >= 30 and automation_age >= 120 }}",
     "and automation_age >= 120 }}"),
    ("write a window that ends before it starts",
     "value_template: \"{{ window_due and end_ts > start_ts }}\"",
     "value_template: \"{{ window_due }}\""),
    ("record W after the opening write (D29)",
     "      - action: input_datetime.set_datetime\n"
     "        target:\n"
     "          entity_id: \"{{ passage_helper }}\"\n"
     "        data:\n"
     "          timestamp: \"{{ end_ts }}\"\n"
     "      - action: ttlock.configure_passage_mode\n"
     "        target:\n"
     "          entity_id: \"{{ lock_entity }}\"\n"
     "        data:\n"
     "          enabled: true\n"
     "          auto_unlock: false\n"
     "          all_day: false\n"
     "          start_time: \"{{ start_hhmm }}\"\n"
     "          end_time: \"{{ end_hhmm }}\"\n"
     "          days:\n"
     "            - \"{{ today_key }}\"\n"
     "        " + D94_NOTE + "\n"
     "      - wait_template: \"{{ is_state(passage_mode_sensor, 'on') }}\"\n"
     "        timeout: \"00:00:10\"\n"
     "        continue_on_timeout: true\n",
     "      - action: ttlock.configure_passage_mode\n"
     "        target:\n"
     "          entity_id: \"{{ lock_entity }}\"\n"
     "        data:\n"
     "          enabled: true\n"
     "          auto_unlock: false\n"
     "          all_day: false\n"
     "          start_time: \"{{ start_hhmm }}\"\n"
     "          end_time: \"{{ end_hhmm }}\"\n"
     "          days:\n"
     "            - \"{{ today_key }}\"\n"
     "        " + D94_NOTE + "\n"
     "      - wait_template: \"{{ is_state(passage_mode_sensor, 'on') }}\"\n"
     "        timeout: \"00:00:10\"\n"
     "        continue_on_timeout: true\n"
     "      - action: input_datetime.set_datetime\n"
     "        target:\n"
     "          entity_id: \"{{ passage_helper }}\"\n"
     "        data:\n"
     "          timestamp: \"{{ end_ts }}\"\n"),
    ("let R5 loop past the arrival",
     "             and (now() - (expand(passage_mode_sensor) | map(attribute='last_changed') | first | default(now()))).total_seconds() < stale_countdown_window }}",
     "             and true }}"),
    ("never report a stuck clear",
     "clear_failed: \"{{ helper_ok and not activity_on and (not w_none or boot_pending) and live and start_ts >= h_now + 300 and automation_age >= 420 and not is_state(lock_entity, 'unavailable') and not is_state(auto_lock_switch, 'unavailable') }}\"",
     "clear_failed: \"{{ false }}\""),
    ("report a stuck clear while the settle is merely blocked",
     "clear_failed: \"{{ helper_ok and not activity_on and (not w_none or boot_pending)",
     "clear_failed: \"{{ (not w_none or boot_pending)"),
    ("report a stuck clear on a restart or an unreachable lock",
     "clear_failed: \"{{ helper_ok and not activity_on and (not w_none or boot_pending) and live and start_ts >= h_now + 300 and automation_age >= 420 and not is_state(lock_entity, 'unavailable') and not is_state(auto_lock_switch, 'unavailable') }}\"",
     "clear_failed: \"{{ helper_ok and not activity_on and (not w_none or boot_pending) and live and start_ts >= h_now + 300 and automation_age >= 120 }}\""),
    # ---- one day window per arrival (amendment 2) ----
    ("let R0 open a window when W is none",
     "        {%- elif trigger.id == 'safety_net' -%}",
     "        {%- elif trigger.id in ['activity_motion', 'activity_presence'] -%}{{ w_none and end_ts > start_ts }}\n"
     "        {%- elif trigger.id == 'safety_net' -%}"),
    ("let R0 write when H passes W",
     "        {%- elif trigger.id == 'safety_net' -%}",
     "        {%- elif trigger.id in ['activity_motion', 'activity_presence'] -%}{{ not w_none and h_now > w_ts and end_ts > start_ts }}\n"
     "        {%- elif trigger.id == 'safety_net' -%}"),
    ("make the window end track H again",
     "end_ts: \"{{ ([day_end_ts, night_ts] | min) if (night_enabled and night_raw_ts > exec_ts) else day_end_ts }}\"",
     "end_ts: \"{{ ([(((h_now + 900) / 60) | round(0, 'ceil') * 60) | int, day_end_ts] | min) }}\""),
    ("keep the night time's seconds",
     "night_ts: \"{{ (night_raw_ts // 60 * 60) | int }}\"",
     "night_ts: \"{{ night_raw_ts | int }}\""),
    ("judge 'still ahead' on the rounded night time",
     "if (night_enabled and night_raw_ts > exec_ts) else day_end_ts",
     "if (night_enabled and night_ts > exec_ts) else day_end_ts"),
    ("repair while the window is live",
     "repair: \"{{ not w_none and sensor_off and exec_ts < w_ts }}\"",
     "repair: \"{{ not w_none and exec_ts < w_ts }}\""),
    ("never renew at midnight",
     "renew: \"{{ not w_none and (w_ts | int) == prev_day_end_ts and sensor_off and not (night_enabled and night_raw_ts <= exec_ts) }}\"",
     "renew: \"{{ false }}\""),
    ("renew while the sensor reads on",
     "renew: \"{{ not w_none and (w_ts | int) == prev_day_end_ts and sensor_off and not (night_enabled and night_raw_ts <= exec_ts) }}\"",
     "renew: \"{{ not w_none and (w_ts | int) == prev_day_end_ts and not (night_enabled and night_raw_ts <= exec_ts) }}\""),
    ("renew any earlier day end",
     "renew: \"{{ not w_none and (w_ts | int) == prev_day_end_ts and sensor_off and not (night_enabled and night_raw_ts <= exec_ts) }}\"",
     "renew: \"{{ not w_none and (w_ts | timestamp_custom('%H:%M', true)) == '23:59' and exec_ts >= w_ts and sensor_off and not (night_enabled and night_raw_ts <= exec_ts) }}\""),
    ("renew after today's night time",
     "renew: \"{{ not w_none and (w_ts | int) == prev_day_end_ts and sensor_off and not (night_enabled and night_raw_ts <= exec_ts) }}\"",
     "renew: \"{{ not w_none and (w_ts | int) == prev_day_end_ts and sensor_off }}\""),
    ("let R1 rewrite a live window HA lost track of",
     "{{ (w_none and not live) or (not w_none and sensor_off) }}",
     "{{ w_none or (not w_none and sensor_off) }}"),
    ("let R1 write whenever W is recorded",
     "{{ (w_none and not live) or (not w_none and sensor_off) }}",
     "{{ (w_none and not live) or not w_none }}"),
    ("let R1 ignore a passed window",
     "{{ (w_none and not live) or (not w_none and sensor_off) }}",
     "{{ (w_none and not live) or repair }}"),
    ("let R1 write on every fresh unlock",
     "{{ (w_none and not live) or (not w_none and sensor_off) }}",
     "{{ true }}"),
    ("report an arrival failure after the settle",
     "not w_none and exec_ts < w_ts and exec_ts < h_now and not live",
     "not w_none and exec_ts < w_ts and not live"),
    ("push a stuck clear on every tick",
     "value_template: \"{{ trigger.id == 'safety_net' and start_ts < h_now + 600 }}\"",
     "value_template: \"{{ trigger.id == 'safety_net' }}\""),
    ("time the stuck-clear push on the run's clock",
     "value_template: \"{{ trigger.id == 'safety_net' and start_ts < h_now + 600 }}\"",
     "value_template: \"{{ trigger.id == 'safety_net' and exec_ts < h_now + 600 }}\""),
    ("never report a stuck boot clear",
     "clear_failed: \"{{ helper_ok and not activity_on and (not w_none or boot_pending) and live",
     "clear_failed: \"{{ helper_ok and not activity_on and not w_none and live"),
    ("judge the stuck-clear start on the run's clock",
     "and live and start_ts >= h_now + 300 and",
     "and live and exec_ts >= h_now + 300 and"),
    ("find yesterday's day end 24 h back",
     "prev_day_end_ts: \"{{ (today_at('23:59:00') - timedelta(days=1)).timestamp() | int }}\"",
     "prev_day_end_ts: \"{{ day_end_ts - 86400 }}\""),
    ("renew while the sensor is unavailable",
     "renew: \"{{ not w_none and (w_ts | int) == prev_day_end_ts and sensor_off and",
     "renew: \"{{ not w_none and (w_ts | int) == prev_day_end_ts and not live and"),
    ("write the boot mark on every start",
     "value_template: \"{{ trigger.id == 'ha_start' and w_none }}\"",
     "value_template: \"{{ trigger.id == 'ha_start' }}\""),
    ("let R1 open only when the sensor reads off",
     "{{ (w_none and not live) or (not w_none and sensor_off) }}",
     "{{ (w_none and sensor_off) or (not w_none and sensor_off) }}"),
    ("renew or repair after the cabin settled",
     "{{ automation_age >= 120 and exec_ts < h_now and (repair or renew) }}",
     "{{ automation_age >= 120 and (repair or renew) }}"),
    # whole-branch review (M5): the repair's bound before W replaced amendment 1's night guard for the tick
    ("repair a window that has already ended",
     "{{ not w_none and sensor_off and exec_ts < w_ts }}",
     "{{ not w_none and sensor_off }}"),
    # ---- D94: a raising passage write ends the run (2026-11-17 spec D94) ----
    ("D94: the clear keeps continue_on_error",
     "                  enabled: false\n                " + D94_NOTE + "\n              - wait_template: \"{{ is_state(passage_mode_sensor, 'off') }}\"",
     "                  enabled: false\n                continue_on_error: true\n              - wait_template: \"{{ is_state(passage_mode_sensor, 'off') }}\""),
    ("D94: the arrival write keeps continue_on_error",
     "            - \"{{ today_key }}\"\n        " + D94_NOTE + "\n      - wait_template: \"{{ is_state(passage_mode_sensor, 'on') }}\"",
     "            - \"{{ today_key }}\"\n        continue_on_error: true\n      - wait_template: \"{{ is_state(passage_mode_sensor, 'on') }}\""),
    ("D94: the stuck-clear message never names the open bolt",
     "{{ ' The door is also unlocked.' if not is_state(lock_entity, 'locked') else '' }}",
     ""),
    ("D94: the stuck-clear message names the bolt even when it is locked",
     "' The door is also unlocked.' if not is_state(lock_entity, 'locked')",
     "' The door is also unlocked.' if true"),
]


def run_suite(repo_copy: pathlib.Path) -> int | None:
    """Exit code of the suite on the mutated copy, or None when it did not finish within 30 minutes."""
    try:
        return subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "tests"],
            cwd=repo_copy, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=1800,
        ).returncode
    except subprocess.TimeoutExpired:
        return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Mutation check for automation/cabin_auto_lock.yaml")
    parser.add_argument("--only", action="append", metavar="NAME",
                        help="run only the mutation with this exact name (repeatable)")
    args = parser.parse_args()
    mutations = MUTATIONS
    if args.only:
        known = {name for name, _, _ in MUTATIONS}
        unknown = [n for n in args.only if n not in known]
        if unknown:
            print("no such mutation: " + "; ".join(repr(n) for n in unknown), file=sys.stderr)
            return 2
        mutations = [m for m in MUTATIONS if m[0] in args.only]
    original = BLUEPRINT.read_text()
    problems: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        copy = pathlib.Path(tmp) / "repo"
        shutil.copytree(REPO, copy, ignore=shutil.ignore_patterns(".git", ".venv", ".pytest_cache", "__pycache__"))
        target = copy / "automation" / "cabin_auto_lock.yaml"
        for name, anchor, replacement in mutations:
            count = original.count(anchor)
            if count == 0:
                problems.append(f"ANCHOR  {name}: not found in the blueprint (list drifted)")
                continue
            target.write_text(original.replace(anchor, replacement))   # replaces every occurrence (the retry guard appears twice)
            rc = run_suite(copy)
            status = "TIMEOUT" if rc is None else ("killed" if rc != 0 else "SURVIVED")
            print(f"{status:9s} {name}")
            if rc == 0:
                problems.append(f"SURVIVED {name}")
        target.write_text(original)
    if problems:
        print("\n".join(problems))
        return 1
    print(f"all {len(mutations)} mutations killed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
