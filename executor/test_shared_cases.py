#!/usr/bin/env python3
"""Every line in command_cases.json is judged the same way here and on the server."""

import json
import unittest
from pathlib import Path

from commands import CommandError, parse_command

CASES = json.loads((Path(__file__).parent / "command_cases.json").read_text())


def normalize(line: str) -> str:
    verb, arg = parse_command(line)
    return verb if arg is None else f"{verb} {arg}"


class SharedCaseTests(unittest.TestCase):
    def test_valid_lines_normalize_the_expected_way(self):
        for line, expected in CASES["valid"]:
            with self.subTest(line=line):
                self.assertEqual(normalize(line), expected)

    def test_invalid_lines_are_rejected(self):
        for line in CASES["invalid"]:
            with self.subTest(line=line):
                with self.assertRaises(CommandError):
                    parse_command(line)


if __name__ == "__main__":
    unittest.main()
