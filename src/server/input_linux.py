# SPDX-License-Identifier: MIT
"""Inject mouse, keyboard and touchpad gestures into an X11 session."""

from __future__ import annotations

import os
import subprocess
import threading
import time

from Xlib import X, XK, display
from Xlib.ext import xtest

from common import protocol

NAMED_KEYS = {
    "enter": "Return",
    "backspace": "BackSpace",
    "tab": "Tab",
    "escape": "Escape",
    "space": "space",
    "left": "Left",
    "right": "Right",
    "up": "Up",
    "down": "Down",
    "home": "Home",
    "end": "End",
    "page_up": "Prior",
    "page_down": "Next",
    "delete": "Delete",
    "win": "Super_L",
    **{f"f{i}": f"F{i}" for i in range(1, 13)},
}

SHORTCUTS = {
    "copy": (["ctrl"], "c"),
    "paste": (["ctrl"], "v"),
    "cut": (["ctrl"], "x"),
    "undo": (["ctrl"], "z"),
    "select_all": (["ctrl"], "a"),
    "task_view": (["win"], None),
    "lock": (["win"], "l"),
}

MOD_KEYS = {
    "ctrl": "Control_L",
    "alt": "Alt_L",
    "shift": "Shift_L",
    "win": "Super_L",
}

MOUSE_BUTTONS = {"left": 1, "middle": 2, "right": 3}
WHEEL = {"left": 6, "right": 7, "up": 4, "down": 5}


class InputInjector:
    """Small XTest wrapper with the exact actions of the NectarLink touchpad."""

    def __init__(self) -> None:
        self.display = display.Display()
        self.lock = threading.Lock()
        self.switcher_open = False
        self._switcher_timer: threading.Timer | None = None
        self._last_switcher = 0.0
        self.kde = "kde" in os.environ.get("XDG_CURRENT_DESKTOP", "").lower()

    # -- low level ---------------------------------------------------------
    def _keysym(self, name: str) -> int:
        name = NAMED_KEYS.get(name, name)
        value = XK.string_to_keysym(name)
        if value:
            return value
        if len(name) == 1:
            return 0x01000000 + ord(name)
        raise ValueError(f"unknown key: {name}")

    def _keycode(self, keysym: int) -> int:
        return self.display.keysym_to_keycode(keysym)

    def _tap_keysym(self, keysym: int) -> None:
        code = self._keycode(keysym)
        if not code:
            return
        shift = self.display.keycode_to_keysym(code, 1) == keysym and self.display.keycode_to_keysym(code, 0) != keysym
        if shift:
            xtest.fake_input(self.display, X.KeyPress, self._keycode(XK.string_to_keysym("Shift_L")))
        xtest.fake_input(self.display, X.KeyPress, code)
        xtest.fake_input(self.display, X.KeyRelease, code)
        if shift:
            xtest.fake_input(self.display, X.KeyRelease, self._keycode(XK.string_to_keysym("Shift_L")))

    def _chord(self, mods: list[str], key: str | None) -> None:
        mod_codes = [self._keycode(XK.string_to_keysym(MOD_KEYS[m])) for m in mods if m in MOD_KEYS]
        mod_codes = [code for code in mod_codes if code]
        for code in mod_codes:
            xtest.fake_input(self.display, X.KeyPress, code)
        if key:
            self._tap_keysym(self._keysym(key))
        for code in reversed(mod_codes):
            xtest.fake_input(self.display, X.KeyRelease, code)
        self.display.sync()

    # -- public event handlers --------------------------------------------
    def handle(self, message: dict) -> None:
        with self.lock:
            kind = message.get("t")
            if kind == "move":
                self.move(float(message["dx"]), float(message["dy"]))
            elif kind == "button":
                self.click_button(message["button"], message["action"])
            elif kind == "scroll":
                self.scroll(float(message.get("dx", 0)), float(message.get("dy", 0)))
            elif kind == "text":
                self.type_text(message["text"])
            elif kind == "key":
                self.press_key(message["key"], message.get("mods", []))
            elif kind == "gesture":
                self.gesture(message["gesture"])

    def move(self, dx: float, dy: float) -> None:
        # XTest MotionNotify usa coordenadas ABSOLUTAS; el protocolo envía
        # desplazamientos. Sin esto el cursor saltaba al origen en cada evento.
        pointer = self.display.screen().root.query_pointer()._data
        current_x, current_y = pointer["root_x"], pointer["root_y"]
        screen = self.display.screen()
        x = max(0, min(screen.width_in_pixels - 1, current_x + int(round(dx))))
        y = max(0, min(screen.height_in_pixels - 1, current_y + int(round(dy))))
        if x != current_x or y != current_y:
            xtest.fake_input(self.display, X.MotionNotify, x=x, y=y)
            self.display.sync()

    def click_button(self, button: str, action: str) -> None:
        code = MOUSE_BUTTONS.get(button)
        if not code:
            return
        if action == "click":
            xtest.fake_input(self.display, X.ButtonPress, code)
            xtest.fake_input(self.display, X.ButtonRelease, code)
        elif action == "down":
            xtest.fake_input(self.display, X.ButtonPress, code)
        elif action == "up":
            xtest.fake_input(self.display, X.ButtonRelease, code)
        self.display.sync()

    def scroll(self, dx: float, dy: float) -> None:
        for button, amount in ((WHEEL["right"] if dx > 0 else WHEEL["left"], abs(dx)),
                               (WHEEL["down"] if dy > 0 else WHEEL["up"], abs(dy))):
            for _ in range(min(int(round(amount)), 32)):
                xtest.fake_input(self.display, X.ButtonPress, button)
                xtest.fake_input(self.display, X.ButtonRelease, button)
        self.display.sync()

    def press_key(self, name: str, mods: list[str]) -> None:
        if name in SHORTCUTS:
            default_mods, actual = SHORTCUTS[name]
            self._chord(list(mods) or default_mods, actual)
            return
        self._chord(list(mods), name)

    def type_text(self, value: str) -> None:
        for char in value:
            if char == "\n":
                self._tap_keysym(self._keysym("Return"))
                continue
            keysym = 0x01000000 + ord(char) if ord(char) > 127 else self._keysym(char)
            if not self._keycode(keysym):
                try:
                    subprocess.run(["xdotool", "type", "--clearmodifiers", char], check=False, timeout=2)
                except (FileNotFoundError, subprocess.SubprocessError):
                    pass
                continue
            self._tap_keysym(keysym)
        self.display.sync()

    # -- gestures ----------------------------------------------------------
    def _close_switcher(self) -> None:
        if self.switcher_open:
            code = self._keycode(XK.string_to_keysym("Alt_L"))
            if code:
                xtest.fake_input(self.display, X.KeyRelease, code)
            self.switcher_open = False
            self.display.sync()

    def _switcher_tick(self) -> None:
        self._last_switcher = time.monotonic()
        if self._switcher_timer:
            self._switcher_timer.cancel()
        self._switcher_timer = threading.Timer(6.0, self._close_switcher)
        self._switcher_timer.daemon = True
        self._switcher_timer.start()

    def gesture(self, name: str) -> None:
        if name == protocol.GESTURES[0]:  # search
            self._chord([], "win")
        elif name == "notifications":
            if not self.kde:
                self._chord(["win"], "v")
        elif name == "task_view":
            self._chord(["win"], "w" if self.kde else None)
        elif name == "show_desktop":
            self._chord(["win"], "d")
        elif name == "desktop_next":
            self._chord(["win", "ctrl"] if self.kde else ["ctrl", "alt"], "Right")
        elif name == "desktop_previous":
            self._chord(["win", "ctrl"] if self.kde else ["ctrl", "alt"], "Left")
        elif name == "zoom_in":
            code = self._keycode(XK.string_to_keysym("Control_L"))
            xtest.fake_input(self.display, X.KeyPress, code)
            self.scroll(0, -1)
            xtest.fake_input(self.display, X.KeyRelease, code)
        elif name == "zoom_out":
            code = self._keycode(XK.string_to_keysym("Control_L"))
            xtest.fake_input(self.display, X.KeyPress, code)
            self.scroll(0, 1)
            xtest.fake_input(self.display, X.KeyRelease, code)
        elif name in ("switcher_next", "switcher_previous"):
            self._switcher_tick()
            if not self.switcher_open:
                alt = self._keycode(XK.string_to_keysym("Alt_L"))
                xtest.fake_input(self.display, X.KeyPress, alt)
                self.switcher_open = True
            mods = ["shift"] if name == "switcher_previous" else []
            self._chord(mods, "Tab")
        elif name == "switcher_done":
            if self._switcher_timer:
                self._switcher_timer.cancel()
            self._close_switcher()
        self.display.sync()
