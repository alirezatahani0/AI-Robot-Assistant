#!/usr/bin/env python3
import unittest
from unittest import mock
from unittest.mock import Mock

import act_timers
from commands import execute_command


def runner(stdout="", code=0):
    return Mock(return_value=Mock(returncode=code, stdout=stdout, stderr=""))


class ShortcutTests(unittest.TestCase):
    def test_runs_a_named_shortcut_with_argv(self):
        run = runner("")
        result = execute_command("RUN_SHORTCUT Track water", run=run)
        self.assertEqual(result, {"ok": True, "status": "shortcut Track water ran"})
        self.assertEqual(run.call_args.args[0], ["shortcuts", "run", "Track water"])
        self.assertFalse(run.call_args.kwargs.get("shell", False))

    def test_returns_what_the_shortcut_printed(self):
        result = execute_command("RUN_SHORTCUT Track water", run=runner("3 glasses\n"))
        self.assertEqual(result["status"], "shortcut Track water ran: 3 glasses")

    def test_reports_a_failed_shortcut(self):
        result = execute_command("RUN_SHORTCUT Nope", run=runner("", code=1))
        self.assertEqual(result, {"ok": False, "status": "shortcut Nope did not run"})

    def test_lists_shortcuts(self):
        result = execute_command("LIST_SHORTCUTS", run=runner("A\nB\n\n"))
        self.assertEqual(result, {"ok": True, "status": "2 shortcuts: A, B"})

    def test_focus_runs_the_matching_shortcut(self):
        run = runner("")
        self.assertTrue(execute_command("SET_FOCUS on", run=run)["ok"])
        self.assertEqual(run.call_args.args[0], ["shortcuts", "run", "Eve Focus On"])
        execute_command("SET_FOCUS off", run=run)
        self.assertEqual(run.call_args.args[0], ["shortcuts", "run", "Eve Focus Off"])

    def test_focus_explains_the_missing_shortcut(self):
        result = execute_command("SET_FOCUS on", run=runner("", code=1))
        self.assertFalse(result["ok"])
        self.assertIn("Eve Focus On", result["status"])


class TimerTests(unittest.TestCase):
    def setUp(self):
        act_timers.reset_for_tests()
        self.scheduled = []

        def fake_schedule(delay, callback):
            timer = Mock()
            self.scheduled.append((delay, callback, timer))
            return timer

        patcher = mock.patch.object(act_timers, "_schedule", fake_schedule)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(act_timers.reset_for_tests)

    def test_starts_a_timer(self):
        result = execute_command("START_TIMER 600 | Tea", run=Mock())
        self.assertEqual(result, {"ok": True, "status": "timer Tea set for 10 minutes"})
        self.assertEqual(self.scheduled[0][0], 600)

    def test_same_label_replaces_the_old_timer(self):
        execute_command("START_TIMER 600 | Tea", run=Mock())
        execute_command("START_TIMER 300 | Tea", run=Mock())
        self.assertTrue(self.scheduled[0][2].cancel.called)
        self.assertEqual(execute_command("LIST_TIMERS", run=Mock())["status"], "1 timers running: Tea")

    def test_cancel(self):
        execute_command("START_TIMER 600 | Tea", run=Mock())
        result = execute_command("CANCEL_TIMER Tea", run=Mock())
        self.assertEqual(result, {"ok": True, "status": "timer Tea cancelled"})
        self.assertTrue(self.scheduled[0][2].cancel.called)
        self.assertEqual(execute_command("LIST_TIMERS", run=Mock())["status"], "no timers are running")

    def test_cancel_unknown_timer(self):
        result = execute_command("CANCEL_TIMER Ghost", run=Mock())
        self.assertEqual(result, {"ok": False, "status": "no timer named Ghost"})

    def test_limits_the_number_of_timers(self):
        for number in range(act_timers.MAX_TIMERS):
            self.assertTrue(execute_command(f"START_TIMER 60 | T{number}", run=Mock())["ok"])
        result = execute_command("START_TIMER 60 | One more", run=Mock())
        self.assertEqual(result, {"ok": False, "status": "too many timers are running"})

    def test_rejects_bad_durations(self):
        for line in ("START_TIMER 2 | Tea", "START_TIMER 99999 | Tea", "START_TIMER soon | Tea"):
            with self.subTest(line=line):
                self.assertFalse(execute_command(line, run=Mock())["ok"])
        self.assertEqual(self.scheduled, [])

    def test_ringing_notifies_plays_a_sound_and_forgets_the_timer(self):
        execute_command("START_TIMER 60 | Tea", run=Mock())
        run = Mock()
        act_timers._ring("Tea", run=run)
        commands = [call.args[0][0] for call in run.call_args_list]
        self.assertEqual(commands, ["osascript", "afplay", "say"])
        self.assertEqual(execute_command("LIST_TIMERS", run=Mock())["status"], "no timers are running")


if __name__ == "__main__":
    unittest.main()
