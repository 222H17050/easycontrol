# SPDX-License-Identifier: MIT
"""TLS client used by the Android touchpad; also works from the desktop."""

from __future__ import annotations

import socket
import ssl
import threading

try:  # En Android buildozer copia protocol.py al root del APK.
    from common import protocol
except ImportError:
    import protocol

try:  # Android packages only src/phone, so `phone` is not importable there.
    from phone import config as phone_config
except ImportError:
    import config as phone_config


class RemoteClient:
    def __init__(self, on_status) -> None:
        self.on_status = on_status
        self.socket: ssl.SSLSocket | None = None
        self.token = phone_config.get_token()
        self.mac = phone_config.get_mac()
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.connected = False

    def connect(self, host: str, pin: str) -> None:
        self.disconnect()
        self._stop.clear()
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        raw = socket.create_connection((host.strip(), protocol.PORT), timeout=5)
        sock = context.wrap_socket(raw, server_hostname=host.strip())
        def read_answer() -> dict:
            line = b""
            while b"\n" not in line:
                chunk = sock.recv(1024)
                if not chunk:
                    raise ConnectionError("El PC cerró la conexión")
                line += chunk
            return protocol.decode(line.split(b"\n", 1)[0])

        used_token = bool(self.token)
        sock.sendall(protocol.encode(protocol.token(self.token) if used_token else protocol.pair(pin)))
        answer = read_answer()
        if not answer.get("ok") and used_token and pin:
            # The saved token belongs to another PC: fall back to the code.
            sock.sendall(protocol.encode(protocol.pair(pin)))
            answer = read_answer()
        if not answer.get("ok"):
            sock.close()
            raise ValueError(str(answer.get("message", "No se pudo emparejar")))
        if answer.get("token"):
            self.token = str(answer["token"])
            phone_config.set_token(self.token)
        if answer.get("mac"):
            self.mac = str(answer["mac"])
            phone_config.set_mac(self.mac)
        self.socket = sock
        self.connected = True
        self.on_status("Conectado")
        self._thread = threading.Thread(target=self._listen, daemon=True)
        self._thread.start()

    def _listen(self) -> None:
        buffer = b""
        try:
            while not self._stop.is_set() and self.socket:
                chunk = self.socket.recv(4096)
                if not chunk:
                    break
                buffer += chunk
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    try:
                        message = protocol.decode(line)
                    except ValueError:
                        continue
                    if message.get("t") == "status":
                        self.on_status(str(message.get("message", "")))
        except OSError:
            pass
        finally:
            self.connected = False
            self.on_status("Desconectado del PC")

    def send(self, message: dict) -> None:
        if not self.connected or not self.socket:
            return
        try:
            with self._lock:
                self.socket.sendall(protocol.encode(message))
        except OSError:
            self.connected = False
            self.on_status("Desconectado del PC")

    def wake(self) -> bool:
        """Envía el magic packet de Wake-on-LAN aunque el PC esté dormido."""
        if not self.mac:
            return False
        try:
            payload = bytes.fromhex(self.mac.replace(":", "").replace("-", ""))
            if len(payload) != 6:
                return False
            magic = b"\xff" * 6 + payload * 16
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                sock.sendto(magic, ("255.255.255.255", 9))
            return True
        except (ValueError, OSError):
            return False

    def disconnect(self) -> None:
        self._stop.set()
        sock, self.socket = self.socket, None
        self.connected = False
        if sock:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            sock.close()
