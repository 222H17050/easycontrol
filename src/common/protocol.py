# SPDX-License-Identifier: MIT
"""Wire protocol shared by the PC receiver and the Android touchpad.

One JSON object per line over a TLS socket. The phone only sends the event
types the NectarLink touchpad screen needs: move, button, scroll, text, key
and gesture.
"""

from __future__ import annotations

import json
import math
from typing import Any

PORT = 8765

GESTURES = (
    "search",
    "notifications",
    "task_view",
    "show_desktop",
    "switcher_next",
    "switcher_previous",
    "switcher_done",
    "desktop_next",
    "desktop_previous",
    "zoom_in",
    "zoom_out",
)

BUTTONS = ("left", "middle", "right")
ACTIONS = ("down", "up", "click")
MODS = ("ctrl", "alt", "shift", "win")


def encode(message: dict[str, Any]) -> bytes:
    """Serialize one message as a single newline-terminated JSON line."""
    return (json.dumps(message, separators=(",", ":"), ensure_ascii=False) + "\n").encode("utf-8")


def decode(line: bytes | str) -> dict[str, Any]:
    """Parse one message; invalid payloads raise ValueError."""
    if isinstance(line, bytes):
        line = line.decode("utf-8")
    message = json.loads(line)
    if not isinstance(message, dict) or not isinstance(message.get("t"), str):
        raise ValueError("message must be an object with a string 't'")
    return message


def _number(value: Any, limit: float) -> float:
    number = float(value)
    if not math.isfinite(number) or abs(number) > limit:
        raise ValueError("number out of range")
    return number


def move(dx: float, dy: float) -> dict[str, Any]:
    return {"t": "move", "dx": _number(dx, 4096), "dy": _number(dy, 4096)}


def button(which: str, action: str) -> dict[str, Any]:
    if which not in BUTTONS or action not in ACTIONS:
        raise ValueError("invalid button or action")
    return {"t": "button", "button": which, "action": action}


def scroll(dx: float, dy: float) -> dict[str, Any]:
    return {"t": "scroll", "dx": _number(dx, 64), "dy": _number(dy, 64)}


def text(value: str) -> dict[str, Any]:
    if not isinstance(value, str) or not value or len(value) > 4096:
        raise ValueError("invalid text")
    return {"t": "text", "text": value}


def key(name: str, mods: list[str] | None = None) -> dict[str, Any]:
    if not isinstance(name, str) or not name or len(name) > 64:
        raise ValueError("invalid key")
    selected = list(mods or [])
    if any(mod not in MODS for mod in selected) or len(set(selected)) != len(selected):
        raise ValueError("invalid modifiers")
    return {"t": "key", "key": name, "mods": selected}


def gesture(name: str) -> dict[str, Any]:
    if name not in GESTURES:
        raise ValueError("invalid gesture")
    return {"t": "gesture", "gesture": name}


def pair(pin: str) -> dict[str, Any]:
    return {"t": "pair", "pin": str(pin)}


def pair_qr(secret: str) -> dict[str, Any]:
    """Emparejamiento autorizado por el servidor mediante QR de un solo uso."""
    return {"t": "pair_qr", "secret": str(secret)}


def token(value: str) -> dict[str, Any]:
    return {"t": "token", "token": str(value)}


def auth(ok: bool, message: str = "", token_value: str = "", mac: str = "") -> dict[str, Any]:
    result: dict[str, Any] = {"t": "auth", "ok": bool(ok), "message": message}
    if token_value:
        result["token"] = token_value
    if mac:
        result["mac"] = mac
    return result


def status(message: str) -> dict[str, Any]:
    return {"t": "status", "message": message}


def is_input(message: dict[str, Any]) -> bool:
    return message.get("t") in {"move", "button", "scroll", "text", "key", "gesture"}
