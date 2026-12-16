#!/usr/bin/env python3
import unittest
from unittest.mock import Mock

import act_calendar
import act_reminders  # noqa: F401
from commands import execute_command

LINE = (
    "UPDATE_CALENDAR_EVENT Lunch | 2026-12-17T12:00:00 | Lunch with Sam | "
    "2026-12-17T13:00:00 | 2026-12-17T14:00:00"
)


def runner(stdout="", code=0):
    return Mock(return_value=Mock(returncode=code, stdout=stdout, stderr=""))


class UpdateTests(unittest.TestCase):
    def test_update_passes_every_field_as_argv(self):
        run = runner("updated\n")
        result = execute_command(LINE, run=run)
        self.assertEqual(result, {"ok": True, "status": "calendar event updated"})
        argv = run.call_args.args[0]
        self.assertEqual(
            argv[argv.index("--") + 1 :],
            ["Lunch", "2026-12-17T12:00:00", "Lunch with Sam", "2026-12-17T13:00:00", "2026-12-17T14:00:00"],
        )

    def test_update_missing_event(self):
        result = execute_command(LINE, run=runner("missing\n"))
        self.assertEqual(result, {"ok": False, "status": "calendar event was not found"})

    def test_update_script_failure(self):
        result = execute_command(LINE, run=runner("", code=1))
        self.assertEqual(result, {"ok": False, "status": "calendar event was not changed"})

    def test_update_rejects_backwards_times(self):
        bad = LINE.replace("2026-12-17T14:00:00", "2026-12-17T12:30:00")
        self.assertFalse(execute_command(bad, run=Mock())["ok"])


class FreeTimeTests(unittest.TestCase):
    EVENTS = [
        ("2026-12-17T10:00:00", "2026-12-17T11:00:00", "A"),
        ("2026-12-17T10:30:00", "2026-12-17T12:00:00", "B overlaps A"),
        ("2026-12-17T14:00:00", "2026-12-17T15:00:00", "C"),
    ]

    def test_gaps_skip_overlaps_and_short_gaps(self):
        slots = act_calendar.free_slots(self.EVENTS, "2026-12-17T09:00:00", "2026-12-17T17:00:00", 60)
        self.assertEqual(
            slots,
            [
                ("2026-12-17T09:00:00", "2026-12-17T10:00:00"),
                ("2026-12-17T12:00:00", "2026-12-17T14:00:00"),
                ("2026-12-17T15:00:00", "2026-12-17T17:00:00"),
            ],
        )

    def test_a_long_meeting_leaves_nothing(self):
        events = [("2026-12-17T08:00:00", "2026-12-17T18:00:00", "All day")]
        self.assertEqual(
            act_calendar.free_slots(events, "2026-12-17T09:00:00", "2026-12-17T17:00:00", 30), []
        )

    def test_event_starting_before_the_window_is_respected(self):
        events = [("2026-12-17T08:00:00", "2026-12-17T10:00:00", "Early")]
        slots = act_calendar.free_slots(events, "2026-12-17T09:00:00", "2026-12-17T12:00:00", 30)
        self.assertEqual(slots, [("2026-12-17T10:00:00", "2026-12-17T12:00:00")])

    def test_command_reports_free_slots(self):
        listing = "2026-12-17T10:00:00|2026-12-17T11:00:00|A\n"
        result = execute_command(
            "FIND_FREE_TIME 2026-12-17T09:00:00 | 2026-12-17T12:00:00 | 45", run=runner(listing)
        )
        self.assertEqual(result, {"ok": True, "status": "free: 2026-12-17 09:00-10:00; 2026-12-17 11:00-12:00"})

    def test_command_reports_none(self):
        listing = "2026-12-17T09:00:00|2026-12-17T12:00:00|Busy\n"
        result = execute_command(
            "FIND_FREE_TIME 2026-12-17T09:00:00 | 2026-12-17T12:00:00 | 45", run=runner(listing)
        )
        self.assertTrue(result["ok"])
        self.assertIn("no free slot", result["status"])


class ReminderListTests(unittest.TestCase):
    def test_lists_open_reminders(self):
        result = execute_command("LIST_REMINDERS", run=runner("Buy tea\nCall Sam\n"))
        self.assertEqual(result, {"ok": True, "status": "2 open reminders: Buy tea; Call Sam"})

    def test_none_open(self):
        self.assertEqual(
            execute_command("LIST_REMINDERS", run=runner("")),
            {"ok": True, "status": "no open reminders"},
        )

    def test_caps_a_long_list(self):
        names = "".join(f"Task {n}\n" for n in range(20))
        result = execute_command("LIST_REMINDERS", run=runner(names))
        self.assertIn("and 5 more", result["status"])

    def test_failure(self):
        self.assertEqual(
            execute_command("LIST_REMINDERS", run=runner("", code=1)),
            {"ok": False, "status": "could not read reminders"},
        )


if __name__ == "__main__":
    unittest.main()
