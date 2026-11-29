# SPDX-License-Identifier: MIT
"""Servicio en segundo plano del PC y canal de control local (`easycontrol connect`)."""

from __future__ import annotations

import json
import os
import pwd
import socket
import subprocess
import sys
import time
from pathlib import Path

from common import protocol
from server import config

PID_PATH = config.CONFIG_DIR / "server.pid"
LOG_PATH = config.CONFIG_DIR / "server.log"
SOCKET_PATH = config.CONFIG_DIR / "control.sock"


def original_identity() -> tuple[int, int]:
    """UID/GID del usuario que llamó, aunque el servicio corra con pkexec/sudo."""
    uid = int(os.environ.get("PKEXEC_UID") or os.environ.get("SUDO_UID") or os.getuid())
    gid_text = os.environ.get("SUDO_GID")
    if gid_text:
        gid = int(gid_text)
    elif uid == os.getuid():
        gid = os.getgid()
    else:
        try:
            gid = pwd.getpwuid(uid).pw_gid
        except KeyError:
            gid = os.getgid()
    return uid, gid


def own(path: Path) -> None:
    """Los archivos de control deben seguir siendo del usuario, no de root."""
    uid, gid = original_identity()
    try:
        os.chown(path, uid, gid)
    except OSError:
        pass


def read_pid() -> int | None:
    try:
        return int(PID_PATH.read_text().strip())
    except (OSError, ValueError):
        return None


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def running_pid() -> int | None:
    pid = read_pid()
    return pid if pid is not None and alive(pid) else None


def write_pid() -> None:
    PID_PATH.parent.mkdir(parents=True, exist_ok=True)
    PID_PATH.write_text(f"{os.getpid()}\n")
    own(PID_PATH)


def remove_pid() -> None:
    if read_pid() == os.getpid():
        try:
            PID_PATH.unlink()
        except OSError:
            pass


def request(command: dict, timeout: float = 3.0) -> dict:
    """Envía una orden al servicio por el socket Unix y devuelve su respuesta."""
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(timeout)
        sock.connect(str(SOCKET_PATH))
        sock.sendall((json.dumps(command, separators=(",", ":")) + "\n").encode())
        data = b""
        while b"\n" not in data and len(data) < 8192:
            chunk = sock.recv(4096)
            if not chunk:
                break
            data += chunk
    if b"\n" not in data:
        raise OSError("El servicio no respondió")
    answer = json.loads(data.split(b"\n", 1)[0].decode())
    if not isinstance(answer, dict):
        raise ValueError("Respuesta inesperada del servicio")
    return answer


def handle_command(server, state: dict, command: dict) -> dict:
    """Orden aceptada por el canal de control local."""
    cmd = command.get("cmd")
    if cmd == "status":
        token = server.token
        masked = f"{token[:8]}…{token[-4:]}" if len(token) > 12 else "sin token"
        return {
            "ok": True,
            "pid": os.getpid(),
            "connected": bool(server.connected),
            "pin": server.pin,
            "token": masked,
            "port": protocol.PORT,
            "ips": config.local_ips(),
            "injection": state.get("method"),
            "qr": server.qr_payload,
            "qr_remaining": int(server.qr_remaining()),
        }
    if cmd == "qr":
        return {
            "ok": True,
            "qr": server.qr_payload,
            "remaining": int(server.qr_remaining()),
        }
    if cmd == "pin":
        value = str(command.get("value", ""))
        if len(value) != 6 or not value.isdigit():
            return {"ok": False, "message": "El PIN debe tener 6 dígitos"}
        server.pin = value
        return {"ok": True, "message": f"PIN cambiado a {value}"}
    if cmd == "token":
        return {"ok": True, "token": server.rotate_token()}
    if cmd == "quit":
        state["stop"].set()
        return {"ok": True, "message": "Servidor detenido"}
    return {"ok": False, "message": f"Orden desconocida: {cmd}"}


def serve_control(server, state: dict) -> None:
    """Atiende una orden por conexión mientras el servicio esté vivo."""
    if SOCKET_PATH.exists():
        try:
            request({"cmd": "status"}, timeout=0.4)
            return  # ya hay otro servicio escuchando
        except (OSError, ValueError):
            try:
                SOCKET_PATH.unlink()
            except OSError:
                pass
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    listener.bind(str(SOCKET_PATH))
    own(SOCKET_PATH)
    os.chmod(SOCKET_PATH, 0o600)
    listener.listen(8)
    listener.settimeout(0.5)
    try:
        while not state["stop"].is_set():
            try:
                raw, _ = listener.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            with raw:
                raw.settimeout(3.0)
                data = b""
                while b"\n" not in data and len(data) < 8192:
                    chunk = raw.recv(4096)
                    if not chunk:
                        break
                    data += chunk
                if not data:
                    continue
                try:
                    command = json.loads(data.split(b"\n", 1)[0].decode())
                    answer = handle_command(server, state, command)
                except Exception as exc:
                    answer = {"ok": False, "message": str(exc)}
                raw.sendall((json.dumps(answer, separators=(",", ":")) + "\n").encode())
    finally:
        listener.close()
        try:
            SOCKET_PATH.unlink()
        except OSError:
            pass


def spawn(argv: list[str]) -> int:
    """Lanza el servicio en su propia sesión para poder cerrar la terminal."""
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    LOG_PATH.touch()
    own(LOG_PATH)
    with open(os.devnull, "r") as devnull, open(LOG_PATH, "a", buffering=1) as log:
        subprocess.Popen(
            argv,
            stdin=devnull,
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
            close_fds=True,
        )

    deadline = time.monotonic() + 10.0
    while time.monotonic() < deadline:
        try:
            status = request({"cmd": "status"}, timeout=0.4)
        except (OSError, ValueError, json.JSONDecodeError):
            time.sleep(0.1)
            continue
        if status.get("ok"):
            print(
                f"EasyControl en segundo plano (PID {status['pid']}). "
                "Puedes cerrar esta terminal; usa 'easycontrol connect' para ver el QR.",
                flush=True,
            )
            return 0
    print(f"No se pudo iniciar el servicio; revisa {LOG_PATH}", file=sys.stderr, flush=True)
    return 1
