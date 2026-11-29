# SPDX-License-Identifier: MIT
"""Pruebas del servicio en segundo plano y de su canal de control local."""

import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from server import daemon
from server.main import parse_args


class FakeServer:
    def __init__(self) -> None:
        self.pin = "123456"
        self.token = "a" * 64
        self.connected = False
        self.qr_payload = '{"h":"192.168.1.45"}'

    def qr_remaining(self) -> float:
        return 123.0

    def rotate_token(self) -> str:
        self.token = "b" * 64
        return self.token


class DaemonTests(unittest.TestCase):
    def test_cli_commands(self):
        self.assertEqual(parse_args(["connect"]).command, "connect")
        self.assertEqual(parse_args(["start", "--pin", "123456"]).command, "start")
        self.assertIsNone(parse_args(["--pin", "123456"]).command)
        self.assertFalse(parse_args(["start"])._daemon_child)
        self.assertTrue(parse_args(["--_daemon-child"])._daemon_child)

    def test_control_channel(self):
        original = daemon.SOCKET_PATH
        with tempfile.TemporaryDirectory() as tmp:
            daemon.SOCKET_PATH = Path(tmp) / "control.sock"
            server = FakeServer()
            state = {"stop": threading.Event(), "method": None}
            thread = threading.Thread(target=daemon.serve_control, args=(server, state), daemon=True)
            thread.start()
            try:
                deadline = time.monotonic() + 3
                while not daemon.SOCKET_PATH.exists() and time.monotonic() < deadline:
                    time.sleep(0.01)
                self.assertTrue(daemon.SOCKET_PATH.exists())

                status = daemon.request({"cmd": "status"})
                self.assertTrue(status["ok"])
                self.assertEqual(status["pin"], "123456")
                self.assertEqual(status["qr"], server.qr_payload)
                self.assertEqual(status["qr_remaining"], 123)

                qr = daemon.request({"cmd": "qr"})
                self.assertEqual(qr["qr"], server.qr_payload)
                self.assertEqual(qr["remaining"], 123)

                self.assertTrue(daemon.request({"cmd": "pin", "value": "654321"})["ok"])
                self.assertEqual(server.pin, "654321")
                self.assertFalse(daemon.request({"cmd": "pin", "value": "xx"})["ok"])
                self.assertEqual(daemon.request({"cmd": "token"})["token"], "b" * 64)
                self.assertEqual(daemon.request({"cmd": "nada"})["ok"], False)

                self.assertTrue(daemon.request({"cmd": "quit"})["ok"])
                self.assertTrue(state["stop"].is_set())
            finally:
                state["stop"].set()
                thread.join(timeout=2)
                daemon.SOCKET_PATH = original


if __name__ == "__main__":
    unittest.main()
