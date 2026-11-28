# SPDX-License-Identifier: MIT
"""TLS server on the PC: six-digit pairing, saved token, event dispatch."""

from __future__ import annotations

import queue
import socket
import ssl
import threading

from common import protocol
from pc import config


class ControlServer:
    """Accepts one phone, authenticates it, then forwards touchpad events."""

    def __init__(
        self,
        pin: str,
        events: queue.Queue,
        status: queue.Queue,
        consent: callable,
    ) -> None:
        self.pin = pin
        self.token = config.get_token()
        self.events = events
        self.status = status
        self.consent = consent
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._client: socket.socket | None = None
        self.connected = False

    def start(self) -> None:
        config.ensure_certificate()
        self._thread = threading.Thread(target=self._serve, daemon=True, name="easycontrol-server")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._client:
            try:
                self._client.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            self._client.close()

    def _context(self) -> ssl.SSLContext:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(str(config.CERT_PATH), str(config.KEY_PATH))
        return context

    def _serve(self) -> None:
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(("0.0.0.0", protocol.PORT))
        listener.listen(5)
        listener.settimeout(1.0)
        context = self._context()
        while not self._stop.is_set():
            try:
                raw, _ = listener.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            threading.Thread(target=self._client_loop, args=(raw, context), daemon=True).start()
        listener.close()

    def _send(self, sock: socket.socket, message: dict) -> None:
        sock.sendall(protocol.encode(message))

    def _client_loop(self, raw: socket.socket, context: ssl.SSLContext) -> None:
        try:
            sock = context.wrap_socket(raw, server_side=True)
        except (ssl.SSLError, OSError):
            raw.close()
            return
        with sock:
            sock.settimeout(1.0)
            buffer = b""
            authenticated = False
            while not self._stop.is_set():
                try:
                    chunk = sock.recv(4096)
                except socket.timeout:
                    continue
                except OSError:
                    break
                if not chunk:
                    break
                buffer += chunk
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    if not line.strip():
                        continue
                    try:
                        message = protocol.decode(line)
                    except (ValueError, UnicodeDecodeError):
                        continue
                    if not authenticated:
                        authenticated = self._authenticate(sock, message)
                        if authenticated:
                            self._client = sock
                            self.connected = True
                            self.status.put("Teléfono conectado")
                        continue
                    if not protocol.is_input(message):
                        continue
                    if not self.consent():
                        self.status.put("Control remoto desactivado en el PC")
                        continue
                    self.events.put(message)
            if self._client is sock:
                self._client = None
                self.connected = False
                self.status.put("Teléfono desconectado")

    def _authenticate(self, sock: socket.socket, message: dict) -> bool:
        kind = message.get("t")
        ok = False
        if kind == "pair" and str(message.get("pin", "")) == self.pin:
            ok = True
        elif kind == "token" and str(message.get("token", "")) == self.token:
            ok = True
        if ok:
            self._send(sock, protocol.auth(True, "OK", self.token, config.default_mac()))
        else:
            self._send(sock, protocol.auth(False, "Código incorrecto"))
        return ok
