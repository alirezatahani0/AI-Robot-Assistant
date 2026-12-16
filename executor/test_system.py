#!/usr/bin/env python3
import unittest
from datetime import datetime
from unittest import mock
from unittest.mock import Mock

import act_system
from commands import execute_command


def runner(stdout="", code=0):
    return Mock(return_value=Mock(returncode=code, stdout=stdout, stderr=""))


class VolumeTests(unittest.TestCase):
    def test_volume_goes_through_argv(self):
        run = runner()
        self.assertEqual(execute_command("SET_VOLUME 40", run=run), {"ok": True, "status": "volume set to 40"})
        argv = run.call_args.args[0]
        self.assertEqual(argv[0], "osascript")
        self.assertEqual(argv[argv.index("--") + 1 :], ["40"])

    def test_volume_bounds(self):
        run = Mock()
        for line in ("SET_VOLUME 101", "SET_VOLUME -1", "SET_VOLUME x", "SET_VOLUME"):
            self.assertFalse(execute_command(line, run=run)["ok"])
        run.assert_not_called()

    def test_mute(self):
        run = runner()
        self.assertEqual(execute_command("MUTE on", run=run)["status"], "Mac is muted")
        self.assertEqual(execute_command("MUTE off", run=run)["status"], "Mac is unmuted")

    def test_volume_failure(self):
        self.assertFalse(execute_command("SET_VOLUME 10", run=runner(code=1))["ok"])


class AppearanceAndLockTests(unittest.TestCase):
    def test_dark_mode_on_off(self):
        run = runner()
        self.assertEqual(execute_command("SET_DARKMODE on", run=run)["status"], "dark mode on")
        self.assertEqual(execute_command("SET_DARKMODE off", run=run)["status"], "dark mode off")

    def test_toggle_reports_the_new_state(self):
        self.assertEqual(execute_command("TOGGLE_DARKMODE", run=runner("true\n"))["status"], "dark mode on")
        self.assertEqual(execute_command("TOGGLE_DARKMODE", run=runner("false\n"))["status"], "dark mode off")

    def test_permission_failure_explains_what_to_allow(self):
        result = execute_command("SET_DARKMODE on", run=runner(code=1))
        self.assertFalse(result["ok"])
        self.assertIn("Privacy", result["status"])

    def test_lock_and_sleep_display(self):
        run = runner()
        self.assertEqual(execute_command("LOCK_SCREEN", run=run)["status"], "screen locked")
        self.assertEqual(execute_command("SLEEP_DISPLAY", run=run)["status"], "display asleep")
        self.assertEqual(run.call_args.args[0], ["pmset", "displaysleepnow"])

    def test_lock_failure_is_not_reported_as_locked(self):
        self.assertFalse(execute_command("LOCK_SCREEN", run=runner(code=1))["ok"])


class ScreenshotTests(unittest.TestCase):
    def test_saves_a_png_on_the_desktop(self):
        run = runner()
        with mock.patch.object(act_system, "_now", return_value=datetime(2026, 12, 16, 20, 5, 9)):
            result = execute_command("TAKE_SCREENSHOT", run=run)
        self.assertTrue(result["ok"])
        argv = run.call_args.args[0]
        self.assertEqual(argv[:2], ["screencapture", "-x"])
        self.assertTrue(argv[2].endswith("Desktop/Eve screenshot 2026-12-16 20.05.09.png"))

    def test_failure_mentions_the_permission(self):
        result = execute_command("TAKE_SCREENSHOT", run=runner(code=1))
        self.assertFalse(result["ok"])
        self.assertIn("Screen Recording", result["status"])


class StatusTests(unittest.TestCase):
    def test_battery_discharging(self):
        text = "Now drawing from 'Battery Power'\n -InternalBattery-0 (id=1)\t83%; discharging; 4:10 remaining present: true\n"
        self.assertEqual(
            execute_command("GET_BATTERY", run=runner(text))["status"],
            "battery 83 percent, discharging, 4:10 remaining",
        )

    def test_battery_charging_without_estimate(self):
        text = " -InternalBattery-0 (id=1)\t55%; charging; (no estimate) present: true\n"
        self.assertEqual(
            execute_command("GET_BATTERY", run=runner(text))["status"], "battery 55 percent, charging"
        )

    def test_desktop_mac_has_no_battery(self):
        text = "Now drawing from 'AC Power'\n"
        self.assertEqual(execute_command("GET_BATTERY", run=runner(text))["status"], "this Mac has no battery")

    def test_wifi_states(self):
        on = Mock(returncode=0, stdout="Wi-Fi Power (en0): On\n", stderr="")
        off = Mock(returncode=0, stdout="Wi-Fi Power (en0): Off\n", stderr="")
        addr = Mock(returncode=0, stdout="192.168.0.5\n", stderr="")
        noaddr = Mock(returncode=1, stdout="", stderr="")
        self.assertEqual(execute_command("GET_WIFI", run=Mock(side_effect=[on, addr]))["status"], "Wi-Fi is on and connected")
        self.assertEqual(execute_command("GET_WIFI", run=Mock(side_effect=[on, noaddr]))["status"], "Wi-Fi is on but not connected")
        self.assertEqual(execute_command("GET_WIFI", run=Mock(side_effect=[off]))["status"], "Wi-Fi is off")

    def test_time(self):
        with mock.patch.object(act_system, "_now", return_value=datetime(2026, 12, 16, 20, 5, 0)):
            result = execute_command("GET_TIME", run=Mock())
        self.assertEqual(result, {"ok": True, "status": "it is 20:05 on Wednesday, 16 December 2026"})

    def test_weather(self):
        with mock.patch.object(act_system, "_fetch_text", return_value="Berlin: Cloudy, +3°C, wind →5km/h\n"):
            result = execute_command("GET_WEATHER", run=Mock())
        self.assertEqual(result, {"ok": True, "status": "weather Berlin: Cloudy, +3°C, wind →5km/h"})

    def test_weather_failure_and_junk(self):
        with mock.patch.object(act_system, "_fetch_text", side_effect=OSError("offline")):
            self.assertFalse(execute_command("GET_WEATHER", run=Mock())["ok"])
        with mock.patch.object(act_system, "_fetch_text", return_value="<html>oops</html>"):
            self.assertFalse(execute_command("GET_WEATHER", run=Mock())["ok"])


if __name__ == "__main__":
    unittest.main()
