#!/usr/bin/env python3
import os
import tempfile
import unittest
from unittest.mock import Mock

os.environ["EVE_EXECUTOR_STATE"] = os.path.join(tempfile.mkdtemp(), "state.json")

import act_admin  # noqa: E402
import commands  # noqa: E402
import state  # noqa: E402
from commands import execute_command, supported_commands  # noqa: E402


def runner(stdout="", code=0):
    return Mock(return_value=Mock(returncode=code, stdout=stdout, stderr=""))


class DefaultCalendarTests(unittest.TestCase):
    def tearDown(self):
        state.put("default_calendar", None)

    def test_lists_calendars(self):
        result = execute_command("LIST_CALENDARS", run=runner("Home\nWork\n"))
        self.assertEqual(result, {"ok": True, "status": "2 calendars: Home, Work"})

    def test_sets_a_known_calendar_and_remembers_it(self):
        result = execute_command("SET_DEFAULT_CALENDAR Work", run=runner("yes\n"))
        self.assertEqual(result, {"ok": True, "status": "new events will go to Work"})
        self.assertEqual(state.get("default_calendar"), "Work")

    def test_unknown_calendar_is_not_saved(self):
        result = execute_command("SET_DEFAULT_CALENDAR Nope", run=runner("no\n"))
        self.assertEqual(result, {"ok": False, "status": "no calendar named Nope"})
        self.assertIsNone(state.get("default_calendar"))

    def test_new_events_use_the_default_calendar(self):
        state.put("default_calendar", "Work")
        run = runner()
        execute_command(
            "SET_CALENDAR_EVENT Lunch | 2026-12-17T12:00:00 | 2026-12-17T13:00:00 | 30", run=run
        )
        argv = run.call_args.args[0]
        self.assertEqual(argv[-1], "Work")

    def test_without_a_default_the_old_arguments_are_unchanged(self):
        run = runner()
        execute_command(
            "SET_CALENDAR_EVENT Lunch | 2026-12-17T12:00:00 | 2026-12-17T13:00:00 | 30", run=run
        )
        argv = run.call_args.args[0]
        self.assertEqual(argv[argv.index("--") + 1 :], ["Lunch", "2026-12-17T12:00:00", "2026-12-17T13:00:00", "30"])

    def test_clearing_the_default(self):
        state.put("default_calendar", "Work")
        execute_command("CLEAR_DEFAULT_CALENDAR", run=Mock())
        self.assertIsNone(state.get("default_calendar"))


class EventExtrasTests(unittest.TestCase):
    def test_all_day(self):
        run = runner("saved\n")
        result = execute_command("SET_ALLDAY_EVENT Holiday | 2026-12-24", run=run)
        self.assertEqual(result, {"ok": True, "status": "all-day event Holiday saved for 2026-12-24"})
        argv = run.call_args.args[0]
        self.assertEqual(argv[argv.index("--") + 1 :][:2], ["Holiday", "2026-12-24"])

    def test_all_day_needs_a_plain_date(self):
        for line in ("SET_ALLDAY_EVENT Holiday | 2026-12-24T10:00:00", "SET_ALLDAY_EVENT Holiday | 2026-02-30"):
            self.assertFalse(execute_command(line, run=Mock())["ok"])

    def test_repeating_uses_a_calendar_rule(self):
        run = runner("saved\n")
        line = "SET_REPEATING_EVENT Standup | 2026-12-17T09:30:00 | 2026-12-17T09:45:00 | 10 | weekly"
        result = execute_command(line, run=run)
        self.assertEqual(result, {"ok": True, "status": "weekly event Standup saved"})
        self.assertIn("FREQ=WEEKLY;INTERVAL=1", run.call_args.args[0])

    def test_repeating_rejects_odd_frequencies(self):
        line = "SET_REPEATING_EVENT Standup | 2026-12-17T09:30:00 | 2026-12-17T09:45:00 | 10 | hourly"
        self.assertFalse(execute_command(line, run=Mock())["ok"])

    def test_location(self):
        run = runner("updated\n")
        result = execute_command("SET_EVENT_LOCATION Lunch | 2026-12-17T12:00:00 | Cafe Roma", run=run)
        self.assertEqual(result, {"ok": True, "status": "location of Lunch set to Cafe Roma"})
        self.assertEqual(
            execute_command("SET_EVENT_LOCATION Lunch | 2026-12-17T12:00:00 | Cafe", run=runner("missing\n")),
            {"ok": False, "status": "calendar event was not found"},
        )

    def test_delete_reminder(self):
        self.assertEqual(
            execute_command("DELETE_REMINDER Buy tea", run=runner("deleted\n")),
            {"ok": True, "status": "reminder Buy tea deleted"},
        )
        self.assertEqual(
            execute_command("DELETE_REMINDER Ghost", run=runner("missing\n")),
            {"ok": False, "status": "no reminder named Ghost"},
        )


class PermissionsTests(unittest.TestCase):
    def test_all_granted(self):
        result = execute_command("CHECK_PERMISSIONS", run=runner("3\n"))
        self.assertTrue(result["ok"])
        self.assertIn("Calendar", result["status"])

    def test_blocked_apps_are_named_with_where_to_fix_them(self):
        answers = [
            Mock(returncode=0, stdout="3\n"),
            Mock(returncode=1, stdout=""),
            Mock(returncode=0, stdout="3\n"),
            Mock(returncode=1, stdout=""),
            Mock(returncode=0, stdout="9\n"),
            Mock(returncode=0, stdout="false\n"),
        ]
        result = execute_command("CHECK_PERMISSIONS", run=Mock(side_effect=answers))
        self.assertFalse(result["ok"])
        self.assertIn("Reminders (Automation)", result["status"])
        self.assertIn("Contacts (Automation)", result["status"])
        self.assertIn("Accessibility (Accessibility)", result["status"])
        self.assertIn("Allowed: Calendar, Notes, System Events", result["status"])

    def test_every_probe_is_read_only(self):
        for name, script, _where in act_admin.PROBES:
            self.assertNotRegex(script.lower(), r"\b(make|delete|set|send|quit)\b", name)


class CapabilityTests(unittest.TestCase):
    def test_the_helper_lists_everything_it_can_run(self):
        names = supported_commands()
        for expected in ("OPEN_CALENDAR", "DELETE_CALENDAR_EVENT", "LIST_CALENDAR_EVENTS", "CHECK_PERMISSIONS"):
            self.assertIn(expected, names)
        self.assertEqual(names, sorted(set(names)))
        self.assertGreater(len(names), 60)

    def test_runtime_sends_the_list_after_login(self):
        import inspect

        import runtime

        source = inspect.getsource(runtime.ExecutorRuntime._serve)
        self.assertIn('"type": "hello"', source)
        self.assertIn("supported_commands()", source)


if __name__ == "__main__":
    unittest.main()
