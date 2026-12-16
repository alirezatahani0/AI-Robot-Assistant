#!/usr/bin/env python3
import unittest
from unittest.mock import Mock

from commands import execute_command


def runner(stdout="", code=0):
    return Mock(return_value=Mock(returncode=code, stdout=stdout, stderr=""))


class NotesTests(unittest.TestCase):
    def test_create_passes_title_and_text_as_argv(self):
        run = runner("created\n")
        result = execute_command("CREATE_NOTE Shopping | Milk and eggs", run=run)
        self.assertEqual(result, {"ok": True, "status": "note Shopping saved"})
        argv = run.call_args.args[0]
        self.assertEqual(argv[argv.index("--") + 1 :], ["Shopping", "Milk and eggs"])
        self.assertFalse(run.call_args.kwargs.get("shell", False))

    def test_create_failure(self):
        self.assertEqual(
            execute_command("CREATE_NOTE A | b", run=runner("", code=1)),
            {"ok": False, "status": "note was not saved"},
        )

    def test_append_success_and_missing(self):
        self.assertEqual(
            execute_command("APPEND_NOTE Shopping | Add tea", run=runner("appended\n")),
            {"ok": True, "status": "added to note Shopping"},
        )
        self.assertEqual(
            execute_command("APPEND_NOTE Shopping | Add tea", run=runner("missing\n")),
            {"ok": False, "status": "no note named Shopping"},
        )

    def test_read_returns_a_flattened_excerpt(self):
        result = execute_command("READ_NOTE Shopping", run=runner("Shopping\nMilk\n\nEggs\n"))
        self.assertEqual(result, {"ok": True, "status": "note Shopping: Shopping Milk Eggs"})

    def test_read_is_capped(self):
        result = execute_command("READ_NOTE Long", run=runner("word " * 400))
        self.assertTrue(result["ok"])
        self.assertLessEqual(len(result["status"]), 700)

    def test_read_missing(self):
        self.assertEqual(
            execute_command("READ_NOTE Ghost", run=runner("missing\n")),
            {"ok": False, "status": "no note named Ghost"},
        )

    def test_search(self):
        self.assertEqual(
            execute_command("SEARCH_NOTES milk", run=runner("Milk list\nMilk run\n")),
            {"ok": True, "status": "2 notes: Milk list; Milk run"},
        )
        self.assertEqual(
            execute_command("SEARCH_NOTES zzz", run=runner("")),
            {"ok": True, "status": "no notes match"},
        )

    def test_html_and_paths_never_reach_notes(self):
        run = Mock()
        for line in ("CREATE_NOTE A | <b>x</b>", "CREATE_NOTE A/B | x", "READ_NOTE ../x"):
            with self.subTest(line=line):
                self.assertFalse(execute_command(line, run=run)["ok"])
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
