#!/usr/bin/env python3
import unittest
from datetime import datetime
from unittest import mock
from unittest.mock import Mock

import act_calendar
from commands import execute_command

LISTING = (
    "2026-12-17T15:00:00|2026-12-17T16:00:00|Dentist\n"
    "2026-12-17T09:30:00|2026-12-17T10:00:00|Standup\n"
)


def runner(stdout="", code=0):
    return Mock(return_value=Mock(returncode=code, stdout=stdout, stderr=""))


class ListCalendarTests(unittest.TestCase):
    def test_lists_events_in_time_order(self):
        run = runner(LISTING)
        result = execute_command(
            "LIST_CALENDAR_EVENTS 2026-12-17T00:00:00 | 2026-12-18T00:00:00", run=run
        )
        self.assertTrue(result["ok"])
        self.assertEqual(
            result["status"],
            "2 events: Standup on 2026-12-17 09:30-10:00; Dentist on 2026-12-17 15:00-16:00",
        )

    def test_passes_the_window_as_argv(self):
        run = runner(LISTING)
        execute_command("LIST_CALENDAR_EVENTS 2026-12-17T00:00:00 | 2026-12-18T00:00:00", run=run)
        argv = run.call_args.args[0]
        self.assertEqual(argv[0], "osascript")
        self.assertEqual(
            argv[argv.index("--") + 1 :], ["2026-12-17T00:00:00", "2026-12-18T00:00:00"]
        )
        self.assertFalse(run.call_args.kwargs.get("shell", False))

    def test_empty_day(self):
        result = execute_command(
            "LIST_CALENDAR_EVENTS 2026-12-17T00:00:00 | 2026-12-18T00:00:00", run=runner("")
        )
        self.assertEqual(result, {"ok": True, "status": "no events in that time"})

    def test_many_events_are_capped_with_a_count(self):
        rows = "".join(
            f"2026-12-17T{h:02d}:00:00|2026-12-17T{h:02d}:30:00|Item {h}\n" for h in range(8, 22)
        )
        result = execute_command(
            "LIST_CALENDAR_EVENTS 2026-12-17T00:00:00 | 2026-12-18T00:00:00", run=runner(rows)
        )
        self.assertTrue(result["status"].startswith("14 events:"))
        self.assertIn("and 2 more", result["status"])
        self.assertLessEqual(len(result["status"]), 700)

    def test_calendar_failure_is_reported(self):
        result = execute_command(
            "LIST_CALENDAR_EVENTS 2026-12-17T00:00:00 | 2026-12-18T00:00:00",
            run=runner("", code=1),
        )
        self.assertEqual(result, {"ok": False, "status": "could not read the calendar"})

    def test_ignores_garbled_lines(self):
        events = act_calendar.parse_events("garbage\n2026-12-17T09:00:00|2026-12-17T10:00:00|Real\n||\n")
        self.assertEqual(len(events), 1)


class NextEventTests(unittest.TestCase):
    def test_reports_the_first_upcoming_event(self):
        run = runner(LISTING)
        with mock.patch.object(act_calendar, "_now", return_value=datetime(2026, 12, 17, 8, 0, 0)):
            result = execute_command("NEXT_CALENDAR_EVENT", run=run)
        self.assertEqual(result, {"ok": True, "status": "next event: Standup on 2026-12-17 09:30-10:00"})
        argv = run.call_args.args[0]
        self.assertEqual(argv[argv.index("--") + 1], "2026-12-17T08:00:00")
        self.assertEqual(argv[-1], "2027-01-16T08:00:00")

    def test_none_coming_up(self):
        with mock.patch.object(act_calendar, "_now", return_value=datetime(2026, 12, 17, 8, 0, 0)):
            result = execute_command("NEXT_CALENDAR_EVENT", run=runner(""))
        self.assertEqual(result, {"ok": True, "status": "no upcoming events in the next 30 days"})

    def test_takes_no_parameters(self):
        result = execute_command("NEXT_CALENDAR_EVENT today", run=runner(""))
        self.assertFalse(result["ok"])


class FailureHandlingTests(unittest.TestCase):
    def test_a_timeout_does_not_crash_the_executor(self):
        import subprocess

        run = Mock(side_effect=subprocess.TimeoutExpired(cmd="osascript", timeout=25))
        result = execute_command("NEXT_CALENDAR_EVENT", run=run)
        self.assertEqual(result, {"ok": False, "status": "NEXT_CALENDAR_EVENT took too long"})


if __name__ == "__main__":
    unittest.main()
