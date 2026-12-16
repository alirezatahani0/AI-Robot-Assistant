#!/usr/bin/env python3
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from unittest.mock import Mock

import act_misc
from commands import execute_command


def runner(stdout="", code=0):
    return Mock(return_value=Mock(returncode=code, stdout=stdout, stderr=""))


class ReminderExtrasTests(unittest.TestCase):
    def test_complete_reminder(self):
        run = runner("done\n")
        self.assertEqual(
            execute_command("COMPLETE_REMINDER Buy tea", run=run),
            {"ok": True, "status": "reminder Buy tea marked done"},
        )
        argv = run.call_args.args[0]
        self.assertEqual(argv[argv.index("--") + 1 :], ["Buy tea"])

    def test_complete_missing(self):
        self.assertEqual(
            execute_command("COMPLETE_REMINDER Ghost", run=runner("missing\n")),
            {"ok": False, "status": "no open reminder named Ghost"},
        )

    def test_reminder_with_a_due_time(self):
        run = runner("saved\n")
        result = execute_command("SET_REMINDER_DUE Call the bank | 2026-12-17T09:30:00", run=run)
        self.assertEqual(result, {"ok": True, "status": "reminder Call the bank saved for 2026-12-17 09:30"})
        argv = run.call_args.args[0]
        self.assertEqual(argv[argv.index("--") + 1 :], ["Call the bank", "2026-12-17T09:30:00"])

    def test_due_time_must_be_real(self):
        run = Mock()
        for line in ("SET_REMINDER_DUE Call | tomorrow", "SET_REMINDER_DUE Call | 2026-02-30T09:00:00"):
            self.assertFalse(execute_command(line, run=run)["ok"])
        run.assert_not_called()


class AppTests(unittest.TestCase):
    def test_quit_and_hide_pass_the_name_as_argv(self):
        run = runner()
        self.assertEqual(execute_command("QUIT_APP Safari", run=run)["status"], "quit Safari")
        argv = run.call_args.args[0]
        self.assertEqual(argv[argv.index("--") + 1 :], ["Safari"])
        self.assertEqual(execute_command("HIDE_APP Safari", run=run)["status"], "hid Safari")

    def test_failure(self):
        self.assertFalse(execute_command("QUIT_APP Ghost", run=runner(code=1))["ok"])

    def test_rejects_odd_names(self):
        run = Mock()
        for line in ("QUIT_APP ../x", "QUIT_APP Safari; id", "HIDE_APP"):
            self.assertFalse(execute_command(line, run=run)["ok"])
        run.assert_not_called()


class ClipboardTests(unittest.TestCase):
    def test_reads_a_short_flattened_excerpt(self):
        result = execute_command("GET_CLIPBOARD", run=runner("hello\n  there\n"))
        self.assertEqual(result, {"ok": True, "status": "clipboard: hello there"})

    def test_long_clipboard_is_cut(self):
        result = execute_command("GET_CLIPBOARD", run=runner("x" * 2000))
        self.assertLessEqual(len(result["status"]), len("clipboard: ") + act_misc.MAX_CLIPBOARD)

    def test_empty_clipboard(self):
        self.assertEqual(execute_command("GET_CLIPBOARD", run=runner("")), {"ok": True, "status": "the clipboard is empty"})

    def test_writes_through_stdin_not_argv(self):
        run = runner()
        result = execute_command("SET_CLIPBOARD Hello world", run=run)
        self.assertEqual(result, {"ok": True, "status": "copied to the clipboard"})
        self.assertEqual(run.call_args.args[0], ["pbcopy"])
        self.assertEqual(run.call_args.kwargs["input"], "Hello world")


class FolderTests(unittest.TestCase):
    def test_open_known_folder(self):
        run = runner()
        with mock.patch.object(act_misc, "_home", return_value=Path("/Users/test")):
            result = execute_command("OPEN_FOLDER downloads", run=run)
        self.assertEqual(result, {"ok": True, "status": "opened downloads"})
        self.assertEqual(run.call_args.args[0], ["open", "/Users/test/Downloads"])

    def test_only_named_folders(self):
        run = Mock()
        for line in ("OPEN_FOLDER /etc", "OPEN_FOLDER ../..", "OPEN_FOLDER Desktop", "OPEN_FOLDER library"):
            self.assertFalse(execute_command(line, run=run)["ok"])
        run.assert_not_called()

    def test_recent_files_newest_first_and_skips_hidden(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            desk = home / "Desktop"
            desk.mkdir()
            import os

            for index, name in enumerate(["old.txt", "mid.txt", "new.txt", ".hidden"]):
                path = desk / name
                path.write_text("x")
                os.utime(path, (1000 + index, 1000 + index))
            (desk / "folder").mkdir()
            with mock.patch.object(act_misc, "_home", return_value=home):
                result = execute_command("LIST_RECENT_FILES desktop", run=Mock())
        self.assertEqual(result, {"ok": True, "status": "recent in desktop: new.txt; mid.txt; old.txt"})

    def test_empty_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(act_misc, "_home", return_value=Path(tmp)):
                result = execute_command("LIST_RECENT_FILES desktop", run=Mock())
        self.assertEqual(result, {"ok": True, "status": "no recent files in desktop"})

    def test_disk(self):
        usage = Mock(free=250e9, total=500e9)
        with mock.patch.object(act_misc.shutil, "disk_usage", return_value=usage):
            result = execute_command("GET_DISK", run=Mock())
        self.assertEqual(result, {"ok": True, "status": "250 GB free of 500 GB"})


if __name__ == "__main__":
    unittest.main()
