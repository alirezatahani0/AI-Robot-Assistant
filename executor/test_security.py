#!/usr/bin/env python3
"""Security checks for the Mac executor command bridge."""

import unittest
from unittest.mock import Mock

from commands import CommandError, execute_command, parse_command


INJECTIONS = (
    "OPEN_APP Safari; rm -rf /",
    "OPEN_APP Safari && open Calculator",
    "OPEN_APP Safari | id",
    "OPEN_APP $(whoami)",
    "OPEN_APP `whoami`",
    "OPEN_APP ../Terminal",
    "OPEN_APP /Applications/Terminal.app",
    "OPEN_APP Safari\nOPEN_NOTES",
    "SET_REMINDER buy tea; rm -rf /",
    "SET_REMINDER $(whoami)",
    "SET_REMINDER `id`",
    "SET_REMINDER tea && open Calculator",
    "SET_REMINDER tea | cat /etc/passwd",
    "SET_CALENDAR_EVENT Lunch; rm -rf / | 2026-12-16T12:00:00 | 2026-12-16T13:00:00 | 30",
    "SET_CALENDAR_EVENT Lunch $(whoami) | 2026-12-16T12:00:00 | 2026-12-16T13:00:00 | 30",
    "SET_CALENDAR_EVENT Lunch | 2026-12-16T12:00:00 | 2026-12-16T13:00:00 | 30 | id",
    "DELETE_CALENDAR_EVENT Lunch; rm -rf / | 2026-12-16T12:00:00",
    "DELETE_CALENDAR_EVENT Lunch $(whoami) | 2026-12-16T12:00:00",
    "DELETE_CALENDAR_EVENT Lunch | 2026-12-16T12:00:00 | id",
    "OPEN_URL https://example.com;id",
    "OPEN_APP https://example.com/../../etc/passwd",
)


class ExecutorSecurityTests(unittest.TestCase):
    def test_rejects_injection_and_path_payloads(self):
        for line in INJECTIONS:
            with self.subTest(line=line):
                with self.assertRaises(CommandError):
                    parse_command(line)
                result = execute_command(line, run=Mock())
                self.assertFalse(result["ok"])

    def test_rejects_oversized_parameters(self):
        with self.assertRaises(CommandError):
            parse_command("OPEN_APP " + ("A" * 65))
        with self.assertRaises(CommandError):
            parse_command("SET_REMINDER " + ("tea " * 80))

    def test_rejects_unknown_commands(self):
        for line in ("OPEN_URL https://example.com", "LOCK_SCREEN", "open_calendar", "SHELL id"):
            with self.subTest(line=line):
                with self.assertRaises(CommandError):
                    parse_command(line)

    def test_open_app_uses_argv(self):
        run = Mock(return_value=Mock(returncode=0))
        result = execute_command("OPEN_APP Safari", run=run)
        self.assertTrue(result["ok"])
        args, kwargs = run.call_args
        self.assertEqual(args[0], ["open", "-a", "Safari"])
        self.assertNotIn("shell", kwargs)
        self.assertFalse(kwargs.get("shell", False))

    def test_reminder_uses_osascript_argv(self):
        run = Mock(return_value=Mock(returncode=0))
        result = execute_command("SET_REMINDER Buy tea", run=run)
        self.assertTrue(result["ok"])
        argv = run.call_args[0][0]
        self.assertEqual(argv[0], "osascript")
        self.assertIn("Buy tea", argv)
        self.assertNotIn("Buy tea", " ".join(argv[:-1]))
        self.assertFalse(run.call_args.kwargs.get("shell", False))

    def test_calendar_and_notes_use_osascript_argv(self):
        run = Mock(return_value=Mock(returncode=0))
        execute_command("OPEN_CALENDAR", run=run)
        self.assertEqual(run.call_args[0][0][0], "osascript")
        self.assertFalse(run.call_args.kwargs.get("shell", False))
        execute_command("OPEN_NOTES", run=run)
        self.assertEqual(run.call_args[0][0][0], "osascript")
        self.assertFalse(run.call_args.kwargs.get("shell", False))


if __name__ == "__main__":
    unittest.main()
