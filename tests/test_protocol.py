# SPDX-License-Identifier: MIT
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from common import protocol


class ProtocolTests(unittest.TestCase):
    def test_round_trip(self):
        for message in (
            protocol.move(3.5, -2),
            protocol.button("left", "click"),
            protocol.scroll(0, -1.5),
            protocol.text("hola ñ"),
            protocol.key("c", ["ctrl"]),
            protocol.gesture("zoom_in"),
        ):
            self.assertEqual(protocol.decode(protocol.encode(message)), message)

    def test_gesture_names_match_nectarlink(self):
        self.assertEqual(protocol.GESTURES, (
            "search", "notifications", "task_view", "show_desktop",
            "switcher_next", "switcher_previous", "switcher_done",
            "desktop_next", "desktop_previous", "zoom_in", "zoom_out",
        ))

    def test_invalid_values(self):
        for call in (
            lambda: protocol.button("x", "click"),
            lambda: protocol.gesture("nope"),
            lambda: protocol.key("a", ["ctrl", "ctrl"]),
        ):
            with self.assertRaises(ValueError):
                call()


if __name__ == "__main__":
    unittest.main()
