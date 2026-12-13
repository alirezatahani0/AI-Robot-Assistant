#!/usr/bin/env python3
"""GUI helpers keep the shared token masked."""

import unittest

from runtime import mask_token


class ExecutorGuiTests(unittest.TestCase):
    def test_masks_all_but_the_last_four_characters(self):
        self.assertEqual(mask_token("local-executor-token"), "••••••••••••••••oken")
        self.assertEqual(mask_token("abcd"), "••••")
        self.assertEqual(mask_token(""), "(no token)")

    def test_gui_module_loads_with_tk(self):
        import gui

        self.assertTrue(hasattr(gui, "run_gui"))
        self.assertTrue((gui.HERE / "assets" / "icon.gif").exists())
        self.assertTrue((gui.HERE / "assets" / "EveExecutor.icns").exists())


if __name__ == "__main__":
    unittest.main()
