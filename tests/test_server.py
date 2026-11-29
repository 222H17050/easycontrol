# SPDX-License-Identifier: MIT
"""Integración del servidor TLS: emparejamiento, token y despacho de eventos."""

import json
import queue
import socket
import ssl
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from common import protocol
from server import config
from server.server import AddressInUseError, ControlServer


class ServerTests(unittest.TestCase):
    def setUp(self):
        # Cada prueba usa un puerto libre: así nunca choca con una instancia
        # real ni con el TIME_WAIT de la prueba anterior (también en CI).
        self._port_before = protocol.PORT
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            protocol.PORT = probe.getsockname()[1]

    def tearDown(self):
        protocol.PORT = self._port_before

    def test_pair_and_dispatch(self):
        originals = (config.CERT_PATH, config.KEY_PATH, config.TOKEN_PATH)
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            config.CERT_PATH = directory / "cert.pem"
            config.KEY_PATH = directory / "key.pem"
            config.TOKEN_PATH = directory / "token"
            try:
                events: list[dict] = []
                statuses: queue.Queue = queue.Queue()
                server = ControlServer("123456", events.append, statuses.put)
                server.start()
                try:
                    self.assertEqual(statuses.get(timeout=3), f"Escuchando en 0.0.0.0:{protocol.PORT}")
                    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
                    context.check_hostname = False
                    context.verify_mode = ssl.CERT_NONE
                    with socket.create_connection(("127.0.0.1", protocol.PORT), timeout=3) as raw:
                        with context.wrap_socket(raw, server_hostname="localhost") as sock:
                            sock.sendall(protocol.encode(protocol.pair("123456")))
                            answer = protocol.decode(sock.recv(4096).split(b"\n", 1)[0])
                            self.assertTrue(answer["ok"])
                            self.assertEqual(answer["token"], config.get_token())
                            self.assertIn("mac", answer)
                            time.sleep(0.05)
                            sock.sendall(protocol.encode(protocol.move(1.5, -2.0)))
                            deadline = time.monotonic() + 3
                            while not events and time.monotonic() < deadline:
                                time.sleep(0.01)
                            self.assertEqual(events, [protocol.move(1.5, -2.0)])
                finally:
                    server.stop()
            finally:
                config.CERT_PATH, config.KEY_PATH, config.TOKEN_PATH = originals

    def test_qr_pairing_is_single_use(self):
        originals = (config.CERT_PATH, config.KEY_PATH, config.TOKEN_PATH)
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            config.CERT_PATH = directory / "cert.pem"
            config.KEY_PATH = directory / "key.pem"
            config.TOKEN_PATH = directory / "token"
            try:
                statuses: queue.Queue = queue.Queue()
                qr_payloads: list[str] = []
                server = ControlServer("123456", lambda _message: None, statuses.put, qr_payloads.append)
                server.start()
                try:
                    statuses.get(timeout=3)
                    server.show_qr()  # la CLI lo imprime al arrancar
                    self.assertTrue(qr_payloads)
                    qr = json.loads(qr_payloads[0])
                    self.assertEqual(qr["p"], protocol.PORT)
                    self.assertEqual(len(qr["f"]), 64)
                    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
                    context.check_hostname = False
                    context.verify_mode = ssl.CERT_NONE

                    def pair(secret: str) -> dict:
                        with socket.create_connection(("127.0.0.1", protocol.PORT), timeout=3) as raw:
                            with context.wrap_socket(raw, server_hostname="localhost") as sock:
                                sock.sendall(protocol.encode(protocol.pair_qr(secret)))
                                return protocol.decode(sock.recv(4096).split(b"\n", 1)[0])

                    answer = pair(qr["s"])
                    self.assertTrue(answer["ok"])
                    self.assertEqual(answer["token"], config.get_token())
                    self.assertFalse(pair(qr["s"])["ok"])
                finally:
                    server.stop()
            finally:
                config.CERT_PATH, config.KEY_PATH, config.TOKEN_PATH = originals

    def test_second_instance_is_rejected(self):
        """No se pueden abrir dos easycontrol en el mismo puerto."""
        originals = (config.CERT_PATH, config.KEY_PATH, config.TOKEN_PATH, protocol.PORT)
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            config.CERT_PATH = directory / "cert.pem"
            config.KEY_PATH = directory / "key.pem"
            config.TOKEN_PATH = directory / "token"
            with socket.socket() as probe:
                probe.bind(("127.0.0.1", 0))
                protocol.PORT = probe.getsockname()[1]
            try:
                first = ControlServer("123456", lambda _message: None)
                first.start()
                try:
                    second = ControlServer("654321", lambda _message: None)
                    with self.assertRaises(AddressInUseError) as caught:
                        second.start()
                    self.assertEqual(caught.exception.port, protocol.PORT)
                finally:
                    first.stop()
            finally:
                (
                    config.CERT_PATH,
                    config.KEY_PATH,
                    config.TOKEN_PATH,
                    protocol.PORT,
                ) = originals

    def test_menu_actions(self):
        """Acciones que expone el menú de terminal: QR nuevo y token rotado."""
        originals = (config.CERT_PATH, config.KEY_PATH, config.TOKEN_PATH)
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            config.CERT_PATH = directory / "cert.pem"
            config.KEY_PATH = directory / "key.pem"
            config.TOKEN_PATH = directory / "token"
            try:
                statuses: queue.Queue = queue.Queue()
                qr_payloads: list[str] = []
                server = ControlServer("123456", lambda _message: None, statuses.put, qr_payloads.append)
                server.start()
                try:
                    statuses.get(timeout=3)
                    server.show_qr()
                    first = json.loads(qr_payloads[-1])["s"]
                    server.new_qr()
                    second = json.loads(qr_payloads[-1])["s"]
                    self.assertNotEqual(first, second)
                    self.assertGreater(server.qr_remaining(), 0)
                    old_token = server.token
                    new_token = server.rotate_token()
                    self.assertNotEqual(old_token, new_token)
                    self.assertEqual(config.get_token(), new_token)
                    self.assertEqual(server.failed_attempts(), 0)
                finally:
                    server.stop()
            finally:
                config.CERT_PATH, config.KEY_PATH, config.TOKEN_PATH = originals

    def test_pin_attempt_limit(self):
        originals = (config.CERT_PATH, config.KEY_PATH, config.TOKEN_PATH)
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            config.CERT_PATH = directory / "cert.pem"
            config.KEY_PATH = directory / "key.pem"
            config.TOKEN_PATH = directory / "token"
            try:
                statuses: queue.Queue = queue.Queue()
                server = ControlServer("123456", lambda _message: None, statuses.put)
                server.start()
                try:
                    statuses.get(timeout=3)
                    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
                    context.check_hostname = False
                    context.verify_mode = ssl.CERT_NONE
                    with socket.create_connection(("127.0.0.1", protocol.PORT), timeout=3) as raw:
                        with context.wrap_socket(raw, server_hostname="localhost") as sock:
                            def answer() -> dict:
                                return protocol.decode(sock.recv(4096).split(b"\n", 1)[0])

                            for _ in range(5):
                                sock.sendall(protocol.encode(protocol.pair("000000")))
                                self.assertFalse(answer()["ok"])
                            # Ni el PIN correcto pasa mientras dure el bloqueo.
                            sock.sendall(protocol.encode(protocol.pair("123456")))
                            blocked = answer()
                            self.assertFalse(blocked["ok"])
                            self.assertIn("Demasiados intentos", blocked["message"])
                finally:
                    server.stop()
            finally:
                config.CERT_PATH, config.KEY_PATH, config.TOKEN_PATH = originals


if __name__ == "__main__":
    unittest.main()
