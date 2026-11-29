# SPDX-License-Identifier: MIT
"""TLS server on the PC: six-digit pairing, saved token, event dispatch."""

from __future__ import annotations

import errno
import hmac
import json
import secrets
import socket
import ssl
import threading
import time

from common import protocol
from server import config

MAX_AUTH_ATTEMPTS = 5
AUTH_WINDOW_SECONDS = 60.0
QR_TTL_SECONDS = 300.0


class AddressInUseError(RuntimeError):
    """Ya hay otra instancia de EasyControl escuchando en el puerto."""

    def __init__(self, port: int = protocol.PORT) -> None:
        super().__init__(f"ya hay otra instancia usando el puerto {port}")
        self.port = port


class ControlServer:
    """Accepts one phone, authenticates it, then forwards touchpad events."""

    def __init__(
        self,
        pin: str,
        dispatch: callable,
        on_status: callable | None = None,
        on_qr: callable | None = None,
    ) -> None:
        self.pin = pin
        self.token = config.get_token()
        self.dispatch = dispatch
        self.on_status = on_status or (lambda _message: None)
        self.on_qr = on_qr or (lambda _payload: None)
        self._qr_lock = threading.Lock()
        self.qr_secret = ""
        self.qr_payload = ""
        self.qr_expires = 0.0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._client: socket.socket | None = None
        self._listener: socket.socket | None = None
        self.connected = False
        self._auth_lock = threading.Lock()
        self._failures: list[float] = []

    def _new_qr(self, announce: bool = True) -> None:
        """Secreto de un solo uso con la IP y la huella del certificado."""
        secret = secrets.token_urlsafe(18)
        payload = json.dumps(
            {
                "h": (config.local_ips() or ["127.0.0.1"])[0],
                "p": protocol.PORT,
                "s": secret,
                "f": config.certificate_fingerprint(),
            },
            separators=(",", ":"),
        )
        with self._qr_lock:
            self.qr_secret = secret
            self.qr_payload = payload
            self.qr_expires = time.monotonic() + QR_TTL_SECONDS
        if announce:
            self.on_qr(payload)

    def show_qr(self) -> None:
        """Vuelve a imprimir el QR vigente en la terminal."""
        self.on_qr(self.qr_payload)

    def new_qr(self) -> None:
        """Genera y muestra un QR nuevo, invalidando el anterior."""
        self._new_qr()

    def rotate_token(self) -> str:
        """Cambia el token: obliga a emparejar de nuevo con PIN o QR."""
        value = secrets.token_hex(32)
        config.set_token(value)
        self.token = value
        with self._auth_lock:
            self._failures.clear()
        return value

    def disconnect(self) -> bool:
        """Cierra la sesión del móvil; el hilo del cliente avisará al terminar."""
        client = self._client
        if client is None:
            return False
        try:
            client.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            client.close()
        except OSError:
            pass
        return True

    def qr_remaining(self) -> float:
        """Segundos que aún vale el QR mostrado."""
        with self._qr_lock:
            return max(0.0, self.qr_expires - time.monotonic())

    def failed_attempts(self) -> int:
        """Intentos fallidos recientes, dentro de la ventana de bloqueo."""
        now = time.monotonic()
        with self._auth_lock:
            self._failures = [moment for moment in self._failures if now - moment < AUTH_WINDOW_SECONDS]
            return len(self._failures)

    def _use_qr(self, received: str) -> bool:
        with self._qr_lock:
            if not self.qr_secret or time.monotonic() >= self.qr_expires:
                return False
            if not hmac.compare_digest(received.encode("utf-8"), self.qr_secret.encode("utf-8")):
                return False
            self.qr_secret = ""
            self.qr_expires = time.monotonic()  # se renueva en el siguiente ciclo
            return True

    def start(self) -> None:
        """Enlaza el puerto antes de lanzar el hilo: una segunda instancia falla aquí."""
        config.ensure_certificate()
        self._new_qr(announce=False)
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            listener.bind(("0.0.0.0", protocol.PORT))
            listener.listen(5)
        except OSError as exc:
            listener.close()
            if exc.errno == errno.EADDRINUSE:
                raise AddressInUseError(protocol.PORT) from exc
            raise
        listener.settimeout(1.0)
        self._listener = listener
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
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self._thread = None
        listener, self._listener = self._listener, None
        if listener is not None:
            try:
                listener.close()
            except OSError:
                pass

    def _context(self) -> ssl.SSLContext:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(str(config.CERT_PATH), str(config.KEY_PATH))
        return context

    def _serve(self) -> None:
        listener = self._listener
        if listener is None:
            return
        try:
            context = self._context()
            self.on_status(f"Escuchando en 0.0.0.0:{protocol.PORT}")
            while not self._stop.is_set():
                with self._qr_lock:
                    expired = bool(self.qr_expires) and time.monotonic() >= self.qr_expires
                if expired:
                    self._new_qr()
                try:
                    raw, _ = listener.accept()
                except socket.timeout:
                    continue
                except OSError:
                    break
                threading.Thread(target=self._client_loop, args=(raw, context), daemon=True).start()
        finally:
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
                            self.on_status("Teléfono conectado")
                        continue
                    if not protocol.is_input(message):
                        continue
                    self.dispatch(message)
            if self._client is sock:
                self._client = None
                self.connected = False
                self.on_status("Teléfono desconectado")

    def _limited(self) -> bool:
        """Ventana deslizante de intentos fallidos, compartida por todas las conexiones."""
        now = time.monotonic()
        with self._auth_lock:
            self._failures = [moment for moment in self._failures if now - moment < AUTH_WINDOW_SECONDS]
            return len(self._failures) >= MAX_AUTH_ATTEMPTS

    def _authenticate(self, sock: socket.socket, message: dict) -> bool:
        if self._limited():
            self._send(sock, protocol.auth(False, "Demasiados intentos; espera un minuto"))
            self.on_status("Bloqueo temporal por intentos fallidos")
            return False
        kind = message.get("t")
        if kind in ("pair", "token"):
            field = "pin" if kind == "pair" else "token"
            expected = self.pin if kind == "pair" else self.token
            received = str(message.get(field, ""))
            ok = hmac.compare_digest(received.encode("utf-8"), expected.encode("utf-8"))
        elif kind == "pair_qr":
            ok = self._use_qr(str(message.get("secret", "")))
        else:
            ok = False
        if ok:
            with self._auth_lock:
                self._failures.clear()
            self._send(sock, protocol.auth(True, "OK", self.token, config.default_mac()))
        else:
            with self._auth_lock:
                self._failures.append(time.monotonic())
            self._send(sock, protocol.auth(False, "Código incorrecto"))
        return ok
