#!/usr/bin/env python3
import unittest
from unittest.mock import Mock

from commands import CommandError, execute_command, parse_command


def runner(stdout="", code=0):
    return Mock(return_value=Mock(returncode=code, stdout=stdout, stderr=""))


class WebTests(unittest.TestCase):
    def test_open_url_uses_open_with_argv(self):
        run = runner()
        result = execute_command("OPEN_URL https://example.com/page?x=1", run=run)
        self.assertEqual(result, {"ok": True, "status": "opened example.com"})
        self.assertEqual(run.call_args.args[0], ["open", "https://example.com/page?x=1"])
        self.assertFalse(run.call_args.kwargs.get("shell", False))

    def test_only_plain_https_is_allowed(self):
        run = Mock()
        for line in (
            "OPEN_URL http://example.com",
            "OPEN_URL file:///etc/passwd",
            "OPEN_URL javascript:alert(1)",
            "OPEN_URL https://user:pw@example.com",
            "OPEN_URL https://example.com;id",
            "OPEN_URL https://example.com/a b",
            "OPEN_URL https://example.com/../x",
        ):
            with self.subTest(line=line):
                self.assertFalse(execute_command(line, run=run)["ok"])
        run.assert_not_called()

    def test_search_encodes_the_query(self):
        run = runner()
        result = execute_command("SEARCH_WEB desk robot", run=run)
        self.assertTrue(result["ok"])
        self.assertEqual(run.call_args.args[0], ["open", "https://www.google.com/search?q=desk+robot"])

    def test_search_rejects_odd_characters(self):
        with self.assertRaises(CommandError):
            parse_command("SEARCH_WEB a & b")

    def test_known_sites(self):
        run = runner()
        self.assertEqual(execute_command("OPEN_SITE maps", run=run)["status"], "opened maps")
        self.assertEqual(run.call_args.args[0], ["open", "https://maps.apple.com"])
        self.assertFalse(execute_command("OPEN_SITE bank", run=Mock())["ok"])

    def test_open_failure(self):
        self.assertFalse(execute_command("OPEN_SITE news", run=runner(code=1))["ok"])

    def test_front_tab(self):
        result = execute_command("GET_TAB", run=runner("Robots | https://example.com/robots\n"))
        self.assertEqual(result, {"ok": True, "status": "current tab: Robots | https://example.com/robots"})
        self.assertEqual(
            execute_command("GET_TAB", run=runner("none\n")), {"ok": True, "status": "no browser tab is open"}
        )


class MediaTests(unittest.TestCase):
    def test_controls_send_the_right_word(self):
        for line, word in (
            ("PLAY_MEDIA", "play"),
            ("PAUSE_MEDIA", "pause"),
            ("NEXT_TRACK", "next"),
            ("PREVIOUS_TRACK", "previous"),
        ):
            with self.subTest(line=line):
                run = runner("done\n")
                self.assertTrue(execute_command(line, run=run)["ok"])
                argv = run.call_args.args[0]
                self.assertEqual(argv[argv.index("--") + 1 :], [word])

    def test_playlist_name_is_argv(self):
        run = runner("done\n")
        result = execute_command("PLAY_PLAYLIST Chill Mix", run=run)
        self.assertEqual(result, {"ok": True, "status": "playing Chill Mix"})
        argv = run.call_args.args[0]
        self.assertEqual(argv[argv.index("--") + 1 :], ["Chill Mix"])

    def test_playlist_failure(self):
        self.assertEqual(
            execute_command("PLAY_PLAYLIST Nope", run=runner(code=1)),
            {"ok": False, "status": "could not play Nope"},
        )

    def test_now_playing(self):
        self.assertEqual(
            execute_command("GET_NOW_PLAYING", run=runner("Song X | Artist Y\n")),
            {"ok": True, "status": "now playing Song X by Artist Y"},
        )
        self.assertEqual(
            execute_command("GET_NOW_PLAYING", run=runner("none\n")),
            {"ok": True, "status": "nothing is playing"},
        )

    def test_player_failure(self):
        self.assertFalse(execute_command("PLAY_MEDIA", run=runner(code=1))["ok"])


if __name__ == "__main__":
    unittest.main()
