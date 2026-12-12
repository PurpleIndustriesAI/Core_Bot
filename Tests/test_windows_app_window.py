import json
from contextlib import nullcontext
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Native"))
import Prepare
import Windows_App_Window as window


APP_ID = "a" * 32
REGISTERED_ID = "Brave._crx_" + "a" * 26
BRAVE = Path("brave.exe")


class WindowsAppWindowTests(unittest.TestCase):
    def test_focuses_the_registered_window_without_starting_brave_again(self):
        launch = Mock()
        with (
            patch.object(window, "_activation_lock", return_value=nullcontext(True)),
            patch.object(window, "workspace_windows", return_value=[41, 42]),
            patch.object(window, "_focus") as focus,
        ):
            self.assertEqual(window.open_or_reuse(BRAVE, APP_ID, REGISTERED_ID, launch), "reused existing window")
        focus.assert_called_once_with(41)
        launch.assert_not_called()

    def test_starts_registered_app_without_the_generic_app_switch(self):
        launch = Mock()
        with (
            patch.object(window, "_activation_lock", return_value=nullcontext(True)),
            patch.object(window, "workspace_windows", side_effect=[[], [41]]),
        ):
            self.assertEqual(window.open_or_reuse(BRAVE, APP_ID, REGISTERED_ID, launch), "opened workspace window")
        launch.assert_called_once_with(["--profile-directory=Default", f"--app-id={APP_ID}"])

    def test_leaves_launch_to_the_current_owner_when_the_gate_is_busy(self):
        launch = Mock()
        with (
            patch.object(window, "_activation_lock", return_value=nullcontext(False)),
            patch.object(window, "workspace_windows") as windows,
        ):
            self.assertEqual(window.open_or_reuse(BRAVE, APP_ID, REGISTERED_ID, launch), "launch in progress")
        windows.assert_not_called()
        launch.assert_not_called()

    def test_matches_the_brave_executable_and_the_full_registered_app_identity(self):
        self.assertTrue(window._matches_app(str(BRAVE), REGISTERED_ID, BRAVE, REGISTERED_ID))
        self.assertFalse(window._matches_app("other.exe", REGISTERED_ID, BRAVE, REGISTERED_ID))
        self.assertFalse(window._matches_app(str(BRAVE), "Brave.127.0.0.1_/", BRAVE, REGISTERED_ID))
        self.assertFalse(window._matches_app(str(BRAVE), REGISTERED_ID + "suffix", BRAVE, REGISTERED_ID))

    def test_installed_web_app_asks_brave_to_focus_existing_window(self):
        upstream = '''{
          "id": "/",
          "name": "OpenMausBot",
          "short_name": "OpenMausBot",
          "display": "standalone",
          "start_url": "/"
        }'''
        branded = json.loads(Prepare.transform(Prepare.WEB_MANIFEST, upstream))
        self.assertEqual(branded["launch_handler"], {"client_mode": "focus-existing"})
        self.assertEqual(branded["id"], "/")
        self.assertEqual(branded["start_url"], "/")


if __name__ == "__main__":
    unittest.main()
