# SPDX-License-Identifier: MIT
"""Gesture engine checks without a phone or Kivy."""

import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "phone"))

from gestures import TouchpadGestures


def collect(actions=None):
    sent = []
    engine = TouchpadGestures(sent.append, on_touch=lambda _p: None, on_drag=lambda _a: None)
    if actions:
        actions(engine)
    return sent, engine


class GestureTests(unittest.TestCase):
    def assert_has(self, sent, kind, **fields):
        expected = {"t": kind, **fields}
        self.assertIn(expected, sent)

    def test_single_finger_click(self):
        sent, engine = collect()
        engine.down(1, 10, 10)
        engine.up(1, 10, 10)
        self.assertEqual(sent, [{"t": "button", "button": "left", "action": "click"}])

    def test_one_finger_moves_pointer(self):
        sent, engine = collect()
        engine.down(1, 10, 10)
        engine.move(1, 30, 20)
        engine.up(1, 30, 20)
        self.assertTrue(any(m["t"] == "move" and m["dx"] > 0 and m["dy"] > 0 for m in sent))

    def test_two_finger_tap_is_right_click(self):
        def actions(e):
            e.down(1, 10, 10)
            e.down(2, 20, 20)
            e.up(1, 10, 10)
            e.up(2, 20, 20)
        sent, _ = collect(actions)
        self.assertEqual(sent, [{"t": "button", "button": "right", "action": "click"}])

    def test_two_finger_scroll(self):
        def actions(e):
            e.down(1, 10, 10)
            e.down(2, 20, 20)
            e.move(1, 10, 60)
            e.move(2, 20, 70)
            e.up(1, 10, 60)
            e.up(2, 20, 70)
        sent, _ = collect(actions)
        self.assertTrue(any(m["t"] == "scroll" and m["dy"] < 0 for m in sent))

    def test_three_finger_tap_is_search(self):
        def actions(e):
            for uid, x in enumerate((10, 20, 30), start=1):
                e.down(uid, x, 10)
            for uid, x in enumerate((10, 20, 30), start=1):
                e.up(uid, x, 10)
        sent, _ = collect(actions)
        self.assert_has(sent, "gesture", gesture="search")

    def test_four_finger_tap_is_notifications(self):
        def actions(e):
            for uid, x in enumerate((10, 20, 30, 40), start=1):
                e.down(uid, x, 10)
            for uid, x in enumerate((10, 20, 30, 40), start=1):
                e.up(uid, x, 10)
        sent, _ = collect(actions)
        self.assert_has(sent, "gesture", gesture="notifications")

    def test_three_finger_swipe_up_is_task_view(self):
        def actions(e):
            for uid, x in enumerate((10, 20, 30), start=1):
                e.down(uid, x, 100)
            for uid, x in enumerate((10, 20, 30), start=1):
                e.move(uid, x, 20)
            for uid, x in enumerate((10, 20, 30), start=1):
                e.up(uid, x, 20)
        sent, _ = collect(actions)
        self.assert_has(sent, "gesture", gesture="task_view")

    def test_three_finger_swipe_down_is_show_desktop(self):
        def actions(e):
            for uid, x in enumerate((10, 20, 30), start=1):
                e.down(uid, x, 20)
            for uid, x in enumerate((10, 20, 30), start=1):
                e.move(uid, x, 100)
            for uid, x in enumerate((10, 20, 30), start=1):
                e.up(uid, x, 100)
        sent, _ = collect(actions)
        self.assert_has(sent, "gesture", gesture="show_desktop")

    def test_two_finger_pinch_zooms_in(self):
        def actions(e):
            e.down(1, 20, 100)
            e.down(2, 40, 100)
            e.move(1, 0, 100)
            e.move(2, 100, 100)
            e.up(1, 0, 100)
            e.up(2, 100, 100)
        sent, _ = collect(actions)
        self.assert_has(sent, "gesture", gesture="zoom_in")

    def test_three_finger_horizontal_opens_app_switcher(self):
        def actions(e):
            for uid, x in enumerate((100, 110, 120), start=1):
                e.down(uid, x, 10)
            for uid, x in enumerate((100, 110, 120), start=1):
                e.move(uid, x + 40, 10)
            for uid, x in enumerate((100, 110, 120), start=1):
                e.up(uid, x + 40, 10)
        sent, _ = collect(actions)
        self.assert_has(sent, "gesture", gesture="switcher_next")
        self.assert_has(sent, "gesture", gesture="switcher_done")

    def test_four_finger_horizontal_changes_virtual_desktop(self):
        def actions(e):
            for uid, x in enumerate((100, 110, 120, 130), start=1):
                e.down(uid, x, 10)
            for uid, x in enumerate((100, 110, 120, 130), start=1):
                e.move(uid, x - 40, 10)
            for uid, x in enumerate((100, 110, 120, 130), start=1):
                e.up(uid, x - 40, 10)
        sent, _ = collect(actions)
        # Igual que NectarLink: los escritorios siguen a los dedos (izquierda = siguiente).
        self.assert_has(sent, "gesture", gesture="desktop_next")

    def test_double_tap_and_hold_drags(self):
        sent, engine = collect()
        engine.last_tap_time = time.monotonic()
        engine.down(1, 10, 10)
        engine.move(1, 40, 10)
        self.assert_has(sent, "button", button="left", action="down")
        engine.up(1, 40, 10)
        self.assert_has(sent, "button", button="left", action="up")


if __name__ == "__main__":
    unittest.main()
