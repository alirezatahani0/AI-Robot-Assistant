#!/usr/bin/env python3
import plistlib
import unittest
from pathlib import Path

import autostart


class AutostartTests(unittest.TestCase):
    def setUp(self):
        self.specs = autostart.agent_specs(
            Path("/Users/me/Robot"), "/usr/local/bin/node", "/opt/homebrew/bin/python3.14", Path("/tmp/logs"), "/usr/bin"
        )

    def test_both_agents_are_defined_and_valid_plists(self):
        self.assertEqual(set(self.specs), {"com.eve.server", "com.eve.executor"})
        for label, data in self.specs.items():
            plist = plistlib.loads(data)
            self.assertEqual(plist["Label"], label)

    def test_they_start_at_login_and_come_back_after_a_crash(self):
        for data in self.specs.values():
            plist = plistlib.loads(data)
            self.assertTrue(plist["RunAtLoad"])
            self.assertTrue(plist["KeepAlive"])
            self.assertGreaterEqual(plist["ThrottleInterval"], 5)

    def test_the_server_runs_from_its_own_folder(self):
        plist = plistlib.loads(self.specs["com.eve.server"])
        self.assertEqual(plist["WorkingDirectory"], "/Users/me/Robot/server")
        self.assertEqual(plist["ProgramArguments"][-1], "src/main.ts")

    def test_the_executor_has_no_window(self):
        plist = plistlib.loads(self.specs["com.eve.executor"])
        self.assertIn("--no-gui", plist["ProgramArguments"])
        self.assertEqual(plist["WorkingDirectory"], "/Users/me/Robot/executor")

    def test_no_secret_is_written_into_the_plists(self):
        for data in self.specs.values():
            text = data.decode("utf8", "ignore").lower()
            self.assertNotIn("token", text)
            self.assertNotIn("api_key", text)


if __name__ == "__main__":
    unittest.main()
