#!/usr/bin/env python3
"""The Mac executor accepts only the four exact commands."""

import unittest

from commands import CommandError, parse_command


class ParseCommandTests(unittest.TestCase):
    def test_open_calendar(self):
        self.assertEqual(parse_command("OPEN_CALENDAR"), ("OPEN_CALENDAR", None))

    def test_open_notes(self):
        self.assertEqual(parse_command("OPEN_NOTES"), ("OPEN_NOTES", None))

    def test_open_app_keeps_the_app_name(self):
        self.assertEqual(parse_command("OPEN_APP Safari"), ("OPEN_APP", "Safari"))
        self.assertEqual(parse_command("OPEN_APP Google Chrome"), ("OPEN_APP", "Google Chrome"))

    def test_set_reminder_keeps_the_text(self):
        self.assertEqual(parse_command("SET_REMINDER Buy tea"), ("SET_REMINDER", "Buy tea"))

    def test_rejects_lowercase_and_unknown_commands(self):
        for line in ("open_calendar", "OPEN_URL https://example.com", "OPEN_CALENDAR now", ""):
            with self.assertRaises(CommandError):
                parse_command(line)

    def test_rejects_missing_parameters(self):
        for line in ("OPEN_APP", "OPEN_APP ", "SET_REMINDER", "SET_REMINDER "):
            with self.assertRaises(CommandError):
                parse_command(line)

    def test_set_calendar_event_keeps_the_fields(self):
        line = (
            "SET_CALENDAR_EVENT Lunch with Sam | 2026-12-16T12:00:00 | "
            "2026-12-16T13:00:00 | 30"
        )
        self.assertEqual(
            parse_command(line),
            (
                "SET_CALENDAR_EVENT",
                "Lunch with Sam | 2026-12-16T12:00:00 | 2026-12-16T13:00:00 | 30",
            ),
        )

    def test_set_calendar_event_rejects_bad_fields(self):
        bad = [
            "SET_CALENDAR_EVENT Lunch | Sam | 2026-12-16T12:00:00 | 2026-12-16T13:00:00 | 30",
            "SET_CALENDAR_EVENT Lunch with Sam | 2026-12-16T13:00:00 | 2026-12-16T12:00:00 | 30",
            "SET_CALENDAR_EVENT Lunch with Sam | 2026-12-16T12:00:00 | 2026-12-16T12:00:00 | 30",
            "SET_CALENDAR_EVENT Lunch with Sam | 2026-12-16T12:00:00 | 2026-12-16T13:00:00 | 1441",
        ]
        for line in bad:
            with self.subTest(line=line):
                with self.assertRaises(CommandError):
                    parse_command(line)

    def test_set_calendar_event_uses_osascript_argv(self):
        from unittest.mock import Mock

        from commands import execute_command

        run = Mock(return_value=Mock(returncode=0, stdout="", stderr=""))
        line = (
            "SET_CALENDAR_EVENT Lunch with Sam | 2026-12-16T12:00:00 | "
            "2026-12-16T13:00:00 | 30"
        )
        result = execute_command(line, run=run)
        self.assertTrue(result["ok"])
        self.assertEqual(result["status"], "calendar event saved")
        args = run.call_args.args[0]
        self.assertEqual(args[0], "osascript")
        self.assertIn("--", args)
        self.assertEqual(
            args[args.index("--") + 1 :],
            ["Lunch with Sam", "2026-12-16T12:00:00", "2026-12-16T13:00:00", "30"],
        )

    def test_delete_calendar_event_keeps_the_fields(self):
        line = "DELETE_CALENDAR_EVENT Lunch with Sam | 2026-12-16T12:00:00"
        self.assertEqual(
            parse_command(line),
            ("DELETE_CALENDAR_EVENT", "Lunch with Sam | 2026-12-16T12:00:00"),
        )

    def test_delete_calendar_event_rejects_bad_fields(self):
        bad = [
            "DELETE_CALENDAR_EVENT Lunch | Sam | 2026-12-16T12:00:00",
            "DELETE_CALENDAR_EVENT Lunch with Sam | 2026-12-16 12:00:00",
            "DELETE_CALENDAR_EVENT Lunch $(whoami) | 2026-12-16T12:00:00",
            "DELETE_CALENDAR_EVENT | 2026-12-16T12:00:00",
        ]
        for line in bad:
            with self.subTest(line=line):
                with self.assertRaises(CommandError):
                    parse_command(line)

    def test_delete_calendar_event_uses_osascript_argv(self):
        from unittest.mock import Mock

        from commands import execute_command

        run = Mock(return_value=Mock(returncode=0, stdout="deleted\n", stderr=""))
        line = "DELETE_CALENDAR_EVENT Lunch with Sam | 2026-12-16T12:00:00"
        result = execute_command(line, run=run)
        self.assertTrue(result["ok"])
        self.assertEqual(result["status"], "calendar event deleted")
        args = run.call_args.args[0]
        self.assertEqual(args[0], "osascript")
        self.assertEqual(
            args[args.index("--") + 1 :],
            ["Lunch with Sam", "2026-12-16T12:00:00"],
        )

    def test_delete_calendar_event_reports_missing(self):
        from unittest.mock import Mock

        from commands import execute_command

        run = Mock(return_value=Mock(returncode=0, stdout="missing\n", stderr=""))
        result = execute_command(
            "DELETE_CALENDAR_EVENT Lunch with Sam | 2026-12-16T12:00:00",
            run=run,
        )
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "calendar event was not found")


if __name__ == "__main__":
    unittest.main()
