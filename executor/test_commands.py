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


if __name__ == "__main__":
    unittest.main()
