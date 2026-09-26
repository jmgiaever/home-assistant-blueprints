#!/usr/bin/env python3
"""Mutation check for automation/cabin_auto_lock.yaml (spec §7).

Each mutation is a (name, anchor, replacement). The anchor must occur at least once in the blueprint;
every occurrence is replaced. The mutated blueprint is written to a temp copy of the repo and the test
suite must go RED.
"""

from __future__ import annotations

import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
BLUEPRINT = REPO / "automation" / "cabin_auto_lock.yaml"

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
    ("write the window on every push",
     "extend: \"{{ h_now > w_ts and end_ts > w_ts }}\"",
     "extend: \"{{ end_ts > w_ts }}\""),
    ("let R0 open a window after a settle",
     "{%- elif trigger.id in ['activity_motion', 'activity_presence'] -%}{{ not w_none and not night_ended_window and extend }}",
     "{%- elif trigger.id in ['activity_motion', 'activity_presence'] -%}{{ w_none or extend }}"),
    ("let R0 extend a window the night rule ended",
     "{{ not w_none and not night_ended_window and extend }}",
     "{{ not w_none and extend }}"),
    ("let the tick extend a window the night rule ended",
     "and not w_none and not night_ended_window and (extend or repair) }}",
     "and not w_none and (extend or repair) }}"),
    ("drop the 23:59 clamp",
     "{%- set e = [end_raw_ts, day_end_ts] | min -%}",
     "{%- set e = end_raw_ts -%}"),
    ("drop the night clamp",
     "{{ ([e, night_ts] | min) if (night_enabled and night_ts > exec_ts) else e }}",
     "{{ e }}"),
    ("repair while the passage sensor is unavailable",
     "repair: \"{{ not w_none and is_state(passage_mode_sensor, 'off') and exec_ts < w_ts }}\"",
     "repair: \"{{ not w_none and not live and exec_ts < w_ts }}\""),
    ("forget W before the clear call (D29)",
     "              - action: ttlock.configure_passage_mode\n"
     "                target:\n"
     "                  entity_id: \"{{ lock_entity }}\"\n"
     "                data:\n"
     "                  enabled: false\n"
     "                continue_on_error: true\n"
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
     "                continue_on_error: true\n"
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
     "        continue_on_error: true\n"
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
     "        continue_on_error: true\n"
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
     "clear_failed: \"{{ helper_ok and not activity_on and not w_none and live and exec_ts >= h_now + 300 and automation_age >= 420 and not is_state(lock_entity, 'unavailable') and not is_state(auto_lock_switch, 'unavailable') }}\"",
     "clear_failed: \"{{ false }}\""),
    ("report a stuck clear while the settle is merely blocked",
     "clear_failed: \"{{ helper_ok and not activity_on and not w_none",
     "clear_failed: \"{{ not w_none"),
    ("report a stuck clear on a restart or an unreachable lock",
     "clear_failed: \"{{ helper_ok and not activity_on and not w_none and live and exec_ts >= h_now + 300 and automation_age >= 420 and not is_state(lock_entity, 'unavailable') and not is_state(auto_lock_switch, 'unavailable') }}\"",
     "clear_failed: \"{{ helper_ok and not activity_on and not w_none and live and exec_ts >= h_now + 300 and automation_age >= 120 }}\""),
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
    original = BLUEPRINT.read_text()
    problems: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        copy = pathlib.Path(tmp) / "repo"
        shutil.copytree(REPO, copy, ignore=shutil.ignore_patterns(".git", ".venv", ".pytest_cache", "__pycache__"))
        target = copy / "automation" / "cabin_auto_lock.yaml"
        for name, anchor, replacement in MUTATIONS:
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
    print(f"all {len(MUTATIONS)} mutations killed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
