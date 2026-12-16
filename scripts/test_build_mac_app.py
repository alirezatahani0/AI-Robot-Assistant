import os
import plistlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_mac_app  # noqa: E402


class BuildMacAppTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        cls.app = build_mac_app.build(Path(cls.dir.name))

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def test_has_the_pieces_a_mac_app_needs(self):
        info = plistlib.loads((self.app / "Contents" / "Info.plist").read_bytes())
        self.assertEqual(info["CFBundleExecutable"], "eve-executor")
        self.assertEqual(info["CFBundlePackageType"], "APPL")
        launcher = self.app / "Contents" / "MacOS" / "eve-executor"
        self.assertTrue(os.access(launcher, os.X_OK))
        self.assertTrue((self.app / "Contents" / "Resources" / "EveExecutor.icns").exists())
        self.assertIn("NSAppleEventsUsageDescription", info)

    def test_contains_the_helper_and_its_certificate(self):
        root = self.app / "Contents" / "Resources" / "executor"
        for name in ("eve_executor.py", "runtime.py", "commands.py", "gui.py", "ws_client.py", "assets/icon.gif", "certs/cert.pem"):
            self.assertTrue((root / name).exists(), name)

    def test_never_ships_secrets_tests_or_caches(self):
        files = [p.relative_to(self.app).as_posix() for p in self.app.rglob("*") if p.is_file()]
        for bad in ("config.json", "state.json", "key.pem", ".md", ".pyc", "__pycache__", "/test_"):
            self.assertFalse([f for f in files if bad in f], f"{bad} found in {files}")

    def test_settings_live_in_application_support_not_in_the_app(self):
        text = (self.app / "Contents" / "MacOS" / "eve-executor").read_text()
        self.assertIn("Library/Application Support/Eve Executor", text)
        self.assertIn("EVE_EXECUTOR_CONFIG", text)
        self.assertIn("EVE_EXECUTOR_STATE", text)
        self.assertIn("PYTHONDONTWRITEBYTECODE", text)

    def test_launcher_is_valid_shell(self):
        launcher = self.app / "Contents" / "MacOS" / "eve-executor"
        result = subprocess.run(["bash", "-n", str(launcher)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_should_copy_rules(self):
        self.assertFalse(build_mac_app.should_copy(Path("config.json")))
        self.assertFalse(build_mac_app.should_copy(Path("certs/key.pem")))
        self.assertFalse(build_mac_app.should_copy(Path("test_commands.py")))
        self.assertTrue(build_mac_app.should_copy(Path("certs/cert.pem")))
        self.assertTrue(build_mac_app.should_copy(Path("act_calendar.py")))


class ConfigPathTests(unittest.TestCase):
    def test_config_can_live_outside_the_code(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "executor"))
        import eve_executor

        with tempfile.TemporaryDirectory() as tmp:
            os.environ["EVE_EXECUTOR_CONFIG"] = str(Path(tmp) / "nested" / "config.json")
            try:
                eve_executor.save_config("wss://example.test/executor", "secret-token")
                self.assertEqual(eve_executor.load_config(), ("wss://example.test/executor", "secret-token"))
                self.assertTrue((Path(tmp) / "nested" / "config.json").exists())
            finally:
                del os.environ["EVE_EXECUTOR_CONFIG"]


if __name__ == "__main__":
    unittest.main()
