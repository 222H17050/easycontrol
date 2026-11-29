# SPDX-License-Identifier: MIT
"""El inyector Wayland envía eventos relativos de kernel, no coordenadas X."""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from common import protocol
from evdev import ecodes as ev
from server import input_wayland as iw


class FakeUInput:
    def __init__(self, capabilities, **kwargs):
        self.capabilities = capabilities
        self.events = []
        self.closed = False

    def write(self, kind, code, value):
        self.events.append((kind, code, value))

    def syn(self):
        self.events.append(("SYN", None, None))

    def close(self):
        self.closed = True


class WaylandInputTests(unittest.TestCase):
    def setUp(self):
        self.injector = iw.InputInjector(uinput_factory=FakeUInput)

    def tearDown(self):
        self.injector.close()

    def test_capabilities(self):
        caps = self.injector.ui.capabilities
        self.assertIn(ev.REL_X, caps[ev.EV_REL])
        self.assertIn(ev.REL_Y, caps[ev.EV_REL])
        self.assertIn(ev.REL_WHEEL, caps[ev.EV_REL])
        self.assertIn(ev.KEY_A, caps[ev.EV_KEY])
        self.assertIn(ev.BTN_LEFT, caps[ev.EV_KEY])
        self.injector.close()
        self.assertTrue(self.injector.ui.closed)

    def test_move_is_relative(self):
        self.injector.handle(protocol.move(12, -7))
        events = self.injector.ui.events
        self.assertIn((ev.EV_REL, ev.REL_X, 12), events)
        self.assertIn((ev.EV_REL, ev.REL_Y, -7), events)
        self.assertIn(("SYN", None, None), events)

    def test_scroll_direction(self):
        self.injector.handle(protocol.scroll(0, -2))
        self.assertEqual(
            [value for kind, code, value in self.injector.ui.events if code == ev.REL_WHEEL],
            [1, 1],
        )
        self.injector.handle(protocol.scroll(2, 0))
        self.assertEqual(
            [value for kind, code, value in self.injector.ui.events if code == ev.REL_HWHEEL],
            [1, 1],
        )

    def test_button_click(self):
        self.injector.handle(protocol.button("left", "click"))
        self.assertEqual(
            [value for kind, code, value in self.injector.ui.events if code == ev.BTN_LEFT],
            [1, 0],
        )

    def test_shortcut_copy(self):
        self.injector.handle(protocol.key("c", ["ctrl"]))
        events = self.injector.ui.events
        self.assertIn((ev.EV_KEY, ev.KEY_LEFTCTRL, 1), events)
        self.assertIn((ev.EV_KEY, ev.KEY_C, 1), events)
        self.assertIn((ev.EV_KEY, ev.KEY_C, 0), events)
        self.assertIn((ev.EV_KEY, ev.KEY_LEFTCTRL, 0), events)

    def test_text_uses_wayland_clipboard(self):
        calls = []

        def fake_run(command, **kwargs):
            calls.append((command, kwargs))

        with patch.object(iw.subprocess, "run", fake_run):
            self.injector.handle(protocol.text("hola ñ"))
        self.assertEqual(calls[0][0], ["wl-copy"])
        self.assertEqual(calls[0][1]["input"], "ñ".encode("utf-8"))
        self.assertIn((ev.EV_KEY, ev.KEY_H, 1), self.injector.ui.events)
        self.assertIn((ev.EV_KEY, ev.KEY_LEFTCTRL, 1), self.injector.ui.events)
        self.assertIn((ev.EV_KEY, ev.KEY_V, 1), self.injector.ui.events)


if __name__ == "__main__":
    unittest.main()
