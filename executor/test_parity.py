#!/usr/bin/env python3
"""The helper and the server must know the same commands."""

import re
import unittest
from pathlib import Path

from commands import ACTIONS

SERVER = Path(__file__).parent.parent / "server" / "src"
BUILT_IN = {"OPEN_CALENDAR", "OPEN_NOTES", "OPEN_APP", "SET_REMINDER", "SET_CALENDAR_EVENT", "DELETE_CALENDAR_EVENT"}


class ParityTests(unittest.TestCase):
    def test_server_and_helper_register_the_same_commands(self):
        source = (SERVER / "executor.actions.ts").read_text()
        server_names = set(re.findall(r"^ACTIONS\.([A-Z_]+) =", source, flags=re.M))
        self.assertEqual(server_names, set(ACTIONS))

    def test_eve_is_told_about_every_command(self):
        source = (SERVER / "mac-help.ts").read_text()
        for name in set(ACTIONS) | BUILT_IN:
            with self.subTest(name=name):
                self.assertRegex(source, rf'"{name}[ "]')

    def test_the_command_reference_lists_every_command(self):
        text = (Path(__file__).parent / "commands.md").read_text()
        for name in set(ACTIONS) | BUILT_IN:
            with self.subTest(name=name):
                self.assertIn(f"`{name}", text)


if __name__ == "__main__":
    unittest.main()
