#!/usr/bin/env python3
"""Mutation check for automation/cabin_auto_lock.yaml (spec §7).

Each mutation is a (name, anchor, replacement) or a (name, anchor, replacement, killers). The anchor must occur
at least once in the blueprint; every occurrence is replaced. The mutated blueprint is written to a temp copy of the
repo. With named killers (pytest node ids) only those run, and only a FAILED named test is a kill; without, the whole
suite runs with -x and its first FAILED test is the kill. An ERROR (fixture, teardown) is no kill, except the `policy`
fixture's two teardown guards (D32, D43/D46), which assert on what the automation did (review n1). Both runs are
preceded by a baseline on the real blueprint that must be green (review n2).
"""

from __future__ import annotations

import argparse
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
BLUEPRINT = REPO / "automation" / "cabin_auto_lock.yaml"
# the comment that stands where the two passage writes had continue_on_error (spec D94)
D94_NOTE = "# no continue_on_error: a raising write must end the run (D29, D94)"

MUTATIONS: list[tuple[str, str, str] | tuple[str, str, str, tuple[str, ...]]] = [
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
     "{%- for s in expand(motion_sensors) -%}\n      {%- set rep",
     "{%- for s in expand(motion_sensors + resting_sensors) -%}\n      {%- set rep",
     ("tests/test_15_activity.py::test_t87d_a_bedroom_re_report_is_not_activity",)),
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
     "{{ on_site.after and not on_site.before and on_site.away_s >= departure_delay * 60 }}",
     "{{ trigger.id == 'activity_presence' and on_site.away_s >= departure_delay * 60 }}",
     ("tests/test_02_timer.py::test_t5_moves_entirely_outside_the_site_never_push",)),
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
     "                  enabled: false\n                continue_on_error: true\n              - wait_template: \"{{ is_state(passage_mode_sensor, 'off') }}\"",
     ("tests/test_11_day_window.py::test_t50b_a_settled_cabin_whose_clear_raised_gets_no_renewal",
      "tests/test_12_window_failures.py::test_t32_a_persistently_raising_clear_is_reported_after_five_minutes",
      "tests/test_12_window_failures.py::test_t120_a_home_assistant_error_at_the_clear_keeps_w_and_is_retried",
      "tests/test_12_window_failures.py::test_t121_a_clear_that_raises_while_the_window_is_already_off",
      "tests/test_12_window_failures.py::test_t123_gateway_offline_the_bolt_and_the_clear_both_raise")),
    ("D94: the arrival write keeps continue_on_error",
     "            - \"{{ today_key }}\"\n        " + D94_NOTE + "\n      - wait_template: \"{{ is_state(passage_mode_sensor, 'on') }}\"",
     "            - \"{{ today_key }}\"\n        continue_on_error: true\n      - wait_template: \"{{ is_state(passage_mode_sensor, 'on') }}\"",
     ("tests/test_12_window_failures.py::test_t31_a_raising_arrival_write_is_repaired_by_the_tick_with_a_notification",
      "tests/test_12_window_failures.py::test_t119_a_home_assistant_error_at_the_arrival_write_ends_the_run")),
    ("D94: the stuck-clear message never names the open bolt",
     "{{ ' The door is also unlocked.' if not is_state(lock_entity, 'locked') else '' }}",
     "",
     ("tests/test_12_window_failures.py::test_t123_gateway_offline_the_bolt_and_the_clear_both_raise",)),
    ("D94: the stuck-clear message names the bolt even when it is locked",
     "' The door is also unlocked.' if not is_state(lock_entity, 'locked')",
     "' The door is also unlocked.' if true",
     ("tests/test_12_window_failures.py::test_t120_a_home_assistant_error_at_the_clear_keeps_w_and_is_retried",)),
    # ---- W-5 rooms and departures (2026-11-17 spec §7); the fourth field names the test(s) that must fail ----
    ("living sensors push by R instead of A",
     "bed_veto) -%}{{ awake_minutes }}",
     "bed_veto) -%}{{ resting_delay }}",
     ("tests/test_14_rooms.py::test_t80_awake_after_kitchen_motion_keeps_the_door_free_for_m",)),
    ("the bedroom on-edge pushes with max instead of min",
     "pull_ts < (state_attr(vacancy_helper, 'timestamp') | float(0))",
     "pull_ts > (state_attr(vacancy_helper, 'timestamp') | float(0))",
     ("tests/test_14_rooms.py::test_t82_a_restless_night_never_extends_h", "tests/test_14_rooms.py::test_t83_the_bedroom_never_moves_an_earlier_h_later",)),
    ("drop the bedroom shortening",
     "\"{{ trigger.id == 'resting_motion' and event_is_fresh",
     "\"{{ false and trigger.id == 'resting_motion' and event_is_fresh",
     ("tests/test_14_rooms.py::test_t81_the_first_bedroom_motion_brings_the_settle_to_now_plus_r",)),
    ("the bedroom shortening also on off-edges",
     "    entity_id: !input resting_sensors\n    from: \"off\"\n    to: \"on\"\n",
     "    entity_id: !input resting_sensors\n    from: [\"on\", \"off\"]\n    to: [\"on\", \"off\"]\n",
     ("tests/test_14_rooms.py::test_t84b_a_bedroom_off_edge_does_nothing",)),
    ("drop the off-edge veto",
     "'activity_motion' and not (trigger.to_state.state == 'off' and bed_veto) -%}",
     "'activity_motion' -%}",
     ("tests/test_14_rooms.py::test_t84_the_kitchen_tail_after_the_bedroom_onset_is_vetoed",)),
    ("the veto counts any bedroom change",
     "{%- if s.state == 'on' and now_ts - as_timestamp(s.last_changed) < 45 -%}",
     "{%- if now_ts - as_timestamp(s.last_changed) < 45 -%}",
     ("tests/test_14_rooms.py::test_t84d_the_veto_needs_a_bedroom_on_edge_not_its_idle",)),
    ("veto window 0 s",
     "as_timestamp(s.last_changed) < 45 -%}",
     "as_timestamp(s.last_changed) < 0 -%}",
     ("tests/test_14_rooms.py::test_t84_the_kitchen_tail_after_the_bedroom_onset_is_vetoed",)),
    ("veto window unbounded",
     "and now_ts - as_timestamp(s.last_changed) < 45 -%}",
     " -%}",
     ("tests/test_14_rooms.py::test_t85_an_old_bedroom_on_edge_does_not_veto",)),
    ("the off-edge requires recent reports (the first draft's D73)",
     "not (trigger.to_state.state == 'off' and bed_veto)",
     "not (trigger.to_state.state == 'off' and (now_ts - as_timestamp(trigger.from_state.last_reported)) > 35)",
     ("tests/test_14_rooms.py::test_t86_an_off_edge_after_a_lost_idle_pushes", "tests/test_14_rooms.py::test_t84c_an_idle_after_a_long_silence_is_motion",)),
    ("drop the lazy activity",
     "{%- set ns.on = true -%}",
     "{%- set ns.on = false -%}",
     ("tests/test_15_activity.py::test_t87_the_11_17_morning_no_lock_while_he_is_up",)),
    ("activity ignores t_B + b",
     " and rep > t_bed + 45",
     "",
     ("tests/test_15_activity.py::test_t87b_a_report_before_bedtime_is_not_activity",)),
    ("activity measured from last_changed",
     "now_ts - rep < awake_minutes * 60",
     "now_ts - as_timestamp(s.last_changed) < awake_minutes * 60",
     ("tests/test_15_activity.py::test_t88b_activity_runs_a_from_the_last_report",)),
    ("an M cap on activity",
     "now_ts - rep < awake_minutes * 60 -%}",
     "now_ts - rep < awake_minutes * 60 and now_ts - as_timestamp(s.last_changed) < motion_delay * 60 -%}",
     ("tests/test_15_activity.py::test_t88_continuous_activity_longer_than_m_never_settles",)),
    ("activity drops the re-report test (a restored on counts)",
     "rep - as_timestamp(s.last_changed) >= 5 and ",
     "",
     ("tests/test_15_activity.py::test_t88c_a_restored_on_is_not_activity",)),
    ("activity counts a re-report within 5 s (P2)",
     "rep - as_timestamp(s.last_changed) >= 5",
     "rep - as_timestamp(s.last_changed) > 0",
     ("tests/test_15_activity.py::test_t88f_a_start_up_double_write_within_5_s_is_not_activity",)),
    ("activity clamps reports to the load time + 120 s (revision 2)",
     " and rep > t_bed + 45",
     " and rep > t_bed + 45 and rep > load_ts + 120",
     ("tests/test_15_activity.py::test_t88e_a_reload_keeps_earlier_reports",)),
    ("t_B uses the bedroom's off-edge",
     "as_timestamp(s.last_changed) - 60] | max -%}",
     "as_timestamp(s.last_changed)] | max -%}",
     ("tests/test_15_activity.py::test_t87c_getting_up_under_a_stuck_living_sensor",)),
    ("t_B ignores an unavailable bedroom sensor",
     "      {%- else -%}\n        {%- set ns.t = [ns.t, as_timestamp(s.last_changed)] | max -%}",
     "      {%- elif s.state == 'on' -%}\n        {%- set ns.t = [ns.t, as_timestamp(s.last_changed)] | max -%}",
     ("tests/test_15_activity.py::test_rf1_an_unavailable_bedroom_sensor_still_marks_bedtime",)),
    ("the label ignores a confirmed, clear departure",
     "{%- if departure_confirmed and departure_clear -%}vacant",
     "{%- if false -%}vacant",
     ("tests/test_17_departure_bound.py::test_t95_label_vacant_after_the_departure_lock",)),
    ("A = V as soon as nobody is present",
     "awake_minutes: \"{{ vacancy_delay if departure_confirmed else motion_delay }}\"",
     "awake_minutes: \"{{ vacancy_delay if not persons_present else motion_delay }}\"",
     ("tests/test_17_departure_bound.py::test_t114_a_flip_with_motion_inside_keeps_m",)),
    ("the label ignores activity",
     "{%- elif now().timestamp() < h or activity_on -%}occupied",
     "{%- elif now().timestamp() < h -%}occupied",
     ("tests/test_15_activity.py::test_t88d_the_label_reads_occupied_while_a_living_sensor_is_active",)),
    # re-anchored (Task 8): D91 (Task 6) made the push min(U, V) after a confirmed departure; the plan's
    # `{{ unlock_delay }}` is now the `else` branch, which is the push T89 checks (no departure)
    ("the unlock pushes by M",
     "{%- elif occupy_requested and operator_trusted -%}{{ ([unlock_delay, vacancy_delay] | min) if departure_confirmed else unlock_delay }}",
     "{%- elif occupy_requested and operator_trusted -%}{{ ([unlock_delay, vacancy_delay] | min) if departure_confirmed else motion_delay }}",
     ("tests/test_14_rooms.py::test_t89_an_unlock_pushes_by_u",)),
    ("on-site zone moves push P again",
     "{{ on_site.after and not on_site.before and on_site.away_s",
     "{{ on_site.after and on_site.away_s",
     ("tests/test_14_rooms.py::test_t90a_an_on_site_move_does_not_push",)),
    ("departures push P again",
     "{{ on_site.after and not on_site.before and on_site.away_s",
     "{{ on_site.after != on_site.before and on_site.away_s",
     ("tests/test_14_rooms.py::test_t90b_a_departure_does_not_push",)),
    ("arrivals do not push",
     "{{ on_site.after and not on_site.before and on_site.away_s >= departure_delay * 60 }}",
     "{{ false }}",
     ("tests/test_14_rooms.py::test_t90c_an_arrival_after_30_min_pushes_by_p",)),
    ("a return within D pushes",
     " and on_site.away_s >= departure_delay * 60 }}",
     " }}",
     ("tests/test_14_rooms.py::test_t90d_a_return_within_d_does_not_push",)),
    ("R6 ignores presence",
     "presence_entities | count > 0 and not persons_present and",
     "presence_entities | count > 0 and",
     ("tests/test_16_departure.py::test_t97_someone_else_tracked_present_means_no_r6", "tests/test_16_departure.py::test_rf5_a_tracked_arrival_inside_d_cancels_r6",)),
    ("R6 ignores D",
     "and now_ts + 1 >= t_depart + departure_delay * 60",
     "",
     ("tests/test_16_departure.py::test_t92_a_flip_shorter_than_d_never_locks",)),
    ("motion since drops the on-after-t_d clause",
     "{%- if s.state == 'on' and lc > t_depart -%}{%- set ns.hit = true -%}{%- endif -%}",
     "",
     ("tests/test_16_departure.py::test_t93b_a_sensor_turning_on_after_the_departure_cancels",)),
    ("motion since drops the on/off-after-t_d+c clause",
     "{%- if s.state in ['on', 'off'] and lc > t_depart + 120 -%}{%- set ns.hit = true -%}{%- endif -%}",
     "",
     ("tests/test_17_departure_bound.py::test_t93_motion_since_the_departure_cancels_and_caps_h_at_now_plus_v",)),
    ("motion since drops c",
     "and lc > t_depart + 120 -%}",
     "and lc > t_depart -%}",
     ("tests/test_16_departure.py::test_t94_the_tail_of_his_way_out_does_not_cancel",)),
    ("motion since counts any on sensor",
     "{%- if s.state == 'on' and lc > t_depart -%}",
     "{%- if s.state == 'on' -%}",
     ("tests/test_16_departure.py::test_t95_stuck_sensors_from_before_the_departure_do_not_cancel",)),
    ("motion since ignores re-reports",
     "{%- if s.state == 'on' and as_timestamp(s.last_reported) > t_depart + 120 -%}",
     "{%- if false -%}",
     ("tests/test_16_departure.py::test_t93c_a_re_report_after_t_d_plus_c_cancels",)),
    ("drop D82 clause (a), the trigger sensor",
     "{%- if 'unlock' in v and",
     "{%- if false and 'unlock' in v and",
     ("tests/test_16_departure.py::test_t96_a_webhook_only_unlock_cancels",)),
    ("drop D82 clause (b), the lock entity",
     "{%- if s.state == 'unlocked' and t > t_depart",
     "{%- if false and s.state == 'unlocked' and t > t_depart",
     ("tests/test_16_departure.py::test_t96b_a_poll_only_unlock_cancels",)),
    # carries ruling H1: T106's revival at 14:08 cannot kill this; T106b's at 14:04 does
    ("drop the co-revival exclusion",
     " and (t - switch_changed_ts) | abs > 5 -%}",
     " -%}",
     ("tests/test_16_departure.py::test_t106b_a_co_revival_before_t_d_plus_d_is_not_an_unlock",)),
    ("unavailable persons count as present",
     "{%- if s.state == 'home' or 'zone.home' in (s.attributes.in_zones | default([])) -%}",
     "{%- if s.state in ['home', 'unavailable', 'unknown'] or 'zone.home' in (s.attributes.in_zones | default([])) -%}",
     ("tests/test_16_departure.py::test_t98_an_unavailable_person_is_not_present",)),
    ("drop the load-time clamp of t_d",
     "namespace(t=load_ts + 120)",
     "namespace(t=0)",
     ("tests/test_17_departure_bound.py::test_t116_a_reload_judges_a_cancelled_departure_afresh", "tests/test_16_departure.py::test_t101_after_a_restart_r6_waits_for_load_plus_120_s_plus_d", "tests/test_16_departure.py::test_t115_a_reload_defers_a_pending_departure_lock",)),
    ("ignore departure_lock",
     "r6_lock: \"{{ r6_trigger and departure_confirmed and departure_clear and departure_lock }}\"",
     "r6_lock: \"{{ r6_trigger and departure_confirmed and departure_clear }}\"",
     ("tests/test_17_departure_bound.py::test_t102_departure_lock_off_still_caps",)),
    ("R6 runs with no presence entities",
     "{{ presence_entities | count > 0 and not persons_present",
     "{{ not persons_present",
     ("tests/test_16_departure.py::test_t103_no_presence_entities_no_r6",)),
    ("R6 does not set H := now",
     "value_template: \"{{ helper_ok and r6_lock and h_exec > now_ts }}\"",
     "value_template: \"{{ false }}\"",
     ("tests/test_16_departure.py::test_t91_the_last_phone_leaves_and_r6_locks_d_later",)),
    ("R6 only on the tick",
     "trigger.id in ['departure', 'safety_net', 'lock_available']",
     "trigger.id in ['safety_net', 'lock_available']",
     ("tests/test_16_departure.py::test_t91_the_last_phone_leaves_and_r6_locks_d_later",)),
    ("the departure trigger without to: null",
     "    to: null\n",
     "",
     ("tests/test_16_departure.py::test_t108_gps_attribute_updates_neither_fire_nor_restart_the_departure",)),
    ("drop the cap",
     "value_template: \"{{ helper_ok and r6_cap and h_exec > cap_ts }}\"",
     "value_template: \"{{ false }}\"",
     ("tests/test_17_departure_bound.py::test_t111_an_untracked_occupant_after_the_departure", "tests/test_17_departure_bound.py::test_t93_motion_since_the_departure_cancels_and_caps_h_at_now_plus_v", "tests/test_17_departure_bound.py::test_t102_departure_lock_off_still_caps", "tests/test_17_departure_bound.py::test_t96c_a_cancelling_unlock_still_caps_h",)),
    ("living pushes use M while nobody is tracked present",
     "awake_minutes: \"{{ vacancy_delay if departure_confirmed else motion_delay }}\"",
     "awake_minutes: \"{{ motion_delay }}\"",
     ("tests/test_17_departure_bound.py::test_t111_an_untracked_occupant_after_the_departure",)),
    ("the activity window ignores presence (always M)",
     "now_ts - rep < awake_minutes * 60",
     "now_ts - rep < motion_delay * 60",
     ("tests/test_17_departure_bound.py::test_t112_after_a_confirmed_departure_activity_lasts_v",)),
    ("departure_delay 0 rejected by the selector",
     "              min: 0\n              max: 60\n",
     "              min: 1\n              max: 60\n",
     ("tests/test_18_room_interface.py::test_t117_delays_have_the_spec_ranges_and_defaults",)),
    ("resting_recent uses R",
     "(now() - s.last_changed).total_seconds() < motion_delay * 60) -%}",
     "(now() - s.last_changed).total_seconds() < resting_delay * 60) -%}",
     ("tests/test_17_departure_bound.py::test_t107_the_label_keeps_the_bedroom_window_m",)),
    ("departure_delay treated as at least 1 (behavioural)",
     "now_ts + 1 >= t_depart + departure_delay * 60",
     "now_ts + 1 >= t_depart + ([departure_delay, 1] | max) * 60",
     ("tests/test_16_departure.py::test_t113_d_0_locks_at_the_change_itself", "tests/test_16_departure.py::test_t113b_d_0_a_one_minute_flip_also_locks",)),
    ("drop the 1 s tolerance (plan call 2)",
     "now_ts + 1 >= t_depart",
     "now_ts >= t_depart",
     ("tests/test_16_departure.py::test_t91b_a_departure_timer_that_fires_early_still_locks",)),
    # ---- four more W-5 mutants found in the task reviews (Task 8 carries §2) ----
    ("D78: the bedroom gate drops b (rep > t_bed + 0)",
     "rep > t_bed + 45",
     "rep > t_bed + 0",
     ("tests/test_15_activity.py::test_d78_a_living_report_within_b_of_bedtime_does_not_count",)),
    ("D78: t_B holds an idle bedroom 600 s, not 60 s",
     "as_timestamp(s.last_changed) - 60] | max -%}",
     "as_timestamp(s.last_changed) - 600] | max -%}",
     ("tests/test_15_activity.py::test_d78_an_idle_bedroom_marks_bedtime_60_s_before_its_off",)),
    ("D91: an unlock after a confirmed departure pushes by U",
     "{{ ([unlock_delay, vacancy_delay] | min) if departure_confirmed else unlock_delay }}",
     "{{ unlock_delay }}",
     ("tests/test_17_departure_bound.py::test_d91_an_unlock_after_a_confirmed_departure_is_bounded_by_v",)),
    ("D87: the label's departure clause requires departure_lock",
     "{%- if departure_confirmed and departure_clear -%}vacant",
     "{%- if departure_confirmed and departure_clear and departure_lock -%}vacant",
     ("tests/test_17_departure_bound.py::test_t102_departure_lock_off_still_caps",)),
    ("D95: drop the late-apply H := now",
     "and settle_due and ns.active }}",
     "and false }}",
     ("tests/test_12_window_failures.py::test_t125_a_late_settle_with_the_gateway_offline_pushes_once",
      "tests/test_12_window_failures.py::test_t126_r6_with_h_long_past_and_the_gateway_offline_pushes_once",
      "tests/test_12_window_failures.py::test_t130_a_reload_while_away_does_not_re_arm_the_push")),
    ("D95: a late R6 also sets H := now (the dropped branch)",
     "and settle_due and ns.active }}",
     "and ((r6_lock and not conf_prev) or (settle_due and ns.active)) }}",
     ("tests/test_12_window_failures.py::test_t130_a_reload_while_away_does_not_re_arm_the_push",
      "tests/test_12_window_failures.py::test_t131_a_departure_after_a_late_settle_does_not_push_again")),
    ("D95: the look-back drops the bedroom gate (rep > t_bed + 45)",
     "rep > t_bed + 45 and prev - rep",
     "prev - rep",
     ("tests/test_12_window_failures.py::test_t132_a_bedtime_onset_ends_the_lazy_activity_without_a_push",)),
    ("the D73 veto also applies to living on-edges",
     "not (trigger.to_state.state == 'off' and bed_veto)",
     "not bed_veto",
     ("tests/test_14_rooms.py::test_t127_a_living_on_edge_is_never_vetoed",)),
    ('"motion since" clause 2 ignores the bedroom sensors',
     "{%- if s.state in ['on', 'off'] and lc > t_depart + 120 -%}",
     "{%- if s.state in ['on', 'off'] and lc > t_depart + 120 and s.entity_id in motion_sensors -%}",
     ("tests/test_16_departure.py::test_t128_a_bedroom_sensor_on_at_t_d_going_off_after_c_cancels_r6",)),
]



SUMMARY = re.compile(r"^(FAILED|ERROR) (\S+)", re.M)
SUMMARY_START = re.compile(r"^=+ short test summary info =+$", re.M)
# the `policy` fixture's teardown asserts (tests/conftest.py): they check what the automation did, so they are kills
GUARD_MESSAGES = ("the automation disabled auto-lock (D32 forbids it)",
                  "the automation wrote onto a live window (D43/D46 forbid it)")
# every block of the ERRORS section, one per -rfE ERROR row and in the same order (pytest writes both from one list)
ERROR_BLOCK = re.compile(r"^_+ ERROR (at setup of|at teardown of|collecting) (.+?) _+$", re.M)
# a section header has a word after its underscores; pytest's frame separators (`_ _ _ … _`) never do
SECTION_END = re.compile(r"^(=+ .* =+|_+ [^\W_].* _+)$", re.M)


def outcome(output: str) -> tuple[list[str], list[str]]:
    """The node ids pytest's short summary (-rfE) lists as FAILED and as ERROR; lines above the summary never count."""
    start = SUMMARY_START.search(output)
    rows = SUMMARY.findall(output, start.end()) if start else []
    return [t for kind, t in rows if kind == "FAILED"], [t for kind, t in rows if kind == "ERROR"]


def guard_errors(output: str) -> list[str]:
    """The ERROR node ids whose teardown failed on one of the policy fixture's guards (review n1).

    The -rfE row is cut to the terminal width, so the message is read from the `E   AssertionError:` line of the
    test's block in the ERRORS section. A block's header names only the test function, so the k-th block is paired
    with the k-th ERROR row, which gives its full node id; the pairing must agree on the name, or nothing counts."""
    errored = outcome(output)[1]
    summary = SUMMARY_START.search(output)
    blocks = list(ERROR_BLOCK.finditer(output, 0, summary.start() if summary else len(output)))
    if len(blocks) != len(errored):
        return []
    hits = []
    for header, node in zip(blocks, errored):
        if header.group(1) != "at teardown of" or node.split("::", 1)[-1].replace("::", ".") != header.group(2):
            continue
        end = SECTION_END.search(output, header.end())
        block = output[header.end():end.start() if end else len(output)]
        if any(re.search(r"^E\s+AssertionError: " + re.escape(m) + "$", block, re.M) for m in GUARD_MESSAGES):
            hits.append(node)
    return hits


def run_tests(repo_copy: pathlib.Path, killers: list[str]) -> tuple[int | None, str]:
    """pytest on the named killers, or on the whole suite with -x when none is named; None after 30 minutes."""
    args = [sys.executable, "-m", "pytest", "-q", "-rfE", "-p", "no:cacheprovider", *(killers or ["-x", "tests"])]
    try:
        done = subprocess.run(args, cwd=repo_copy, capture_output=True, text=True, timeout=1800)
    except subprocess.TimeoutExpired:
        return None, ""
    return done.returncode, done.stdout + done.stderr


def named(test: str, killers: list[str]) -> bool:
    return not killers or any(test == k or test.startswith(k + "[") for k in killers)


def judge(name: str, killers: list[str], rc: int | None, output: str) -> tuple[str, bool]:
    """The printed verdict, and whether it is a kill: only a FAILED test counts, and with named killers only a named one.

    For a whole-suite entry (no killers), a teardown ERROR on one of the policy fixture's guards counts as a FAILED
    test (review n1); a named entry is killed by a FAILED named test only."""
    if rc is None:
        return f"TIMEOUT   {name}", False
    failed, errored = outcome(output)
    hits = [t for t in failed if named(t, killers)]
    if hits:
        return f"killed    {name} by {', '.join(hits if killers else hits[:1])}", True
    guarded = [] if killers else guard_errors(output)
    if guarded:
        return f"killed    {name} by {guarded[0]} (teardown guard)", True
    if rc == 0:
        return f"SURVIVED  {name}" + (f" (named: {', '.join(killers)})" if killers else ""), False
    return f"ERRORED   {name}: {', '.join(errored) or f'no FAILED test (exit {rc})'}", False


def baseline(copy: pathlib.Path, killers: list[str], what: str) -> bool:
    """Run the killers (or with none, the whole suite) on the real blueprint; a red baseline makes every kill
    meaningless (reviews I2, n2)."""
    rc, out = run_tests(copy, killers)
    if rc == 0:
        print(f"baseline  {what}: green", flush=True)
        return True
    print(f"BASELINE RED ({what}, exit {rc})")
    print("\n".join(out.splitlines()[-40:]))
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Mutation check for automation/cabin_auto_lock.yaml")
    parser.add_argument("--only", action="append", metavar="NAME",
                        help="run only the mutation with this exact name (repeatable)")
    args = parser.parse_args()
    mutations = MUTATIONS
    if args.only:
        known = {m[0] for m in MUTATIONS}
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
        all_killers = list(dict.fromkeys(k for m in mutations if len(m) > 3 for k in m[3]))
        if all_killers and not baseline(copy, all_killers, f"{len(all_killers)} named killers"):
            return 1
        if any(len(m) == 3 for m in mutations) and not baseline(copy, [], "the whole suite"):
            return 1
        for name, anchor, replacement, *rest in mutations:
            killers = list(rest[0]) if rest else []
            if original.count(anchor) == 0:
                line = f"ANCHOR    {name}: not found in the blueprint (list drifted)"
                print(line, flush=True)
                problems.append(line)
                continue
            target.write_text(original.replace(anchor, replacement))   # replaces every occurrence (the retry guard appears three times)
            try:
                rc, out = run_tests(copy, killers)
            finally:
                target.write_text(original)
            verdict, kill = judge(name, killers, rc, out)
            print(verdict, flush=True)
            if not kill:
                problems.append(verdict)
    if problems:
        print("\n".join(problems))
        return 1
    print(f"all {len(mutations)} mutations killed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
