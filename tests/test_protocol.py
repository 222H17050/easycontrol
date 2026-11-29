# SPDX-License-Identifier: MIT
"""Protocolo compartido: round-trip y vectores usados también por Kotlin."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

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

    def test_shared_vectors_are_canonical(self):
        lines = (ROOT / "src" / "common" / "protocol_vectors.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 11)
        for line in lines:
            message = protocol.decode(line)
            self.assertEqual(protocol.encode(message).decode("utf-8").rstrip("\n"), line)


if __name__ == "__main__":
    unittest.main()
