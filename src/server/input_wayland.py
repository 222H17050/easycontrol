# SPDX-License-Identifier: MIT
"""Wayland-native input injection through uinput (kernel events, no X11)."""

from __future__ import annotations

import subprocess
import threading
import time

from evdev import UInput, ecodes as ev

from common import protocol

NAMED_KEYS = {
    "enter": "KEY_ENTER",
    "backspace": "KEY_BACKSPACE",
    "tab": "KEY_TAB",
    "escape": "KEY_ESC",
    "space": "KEY_SPACE",
    "left": "KEY_LEFT",
    "right": "KEY_RIGHT",
    "up": "KEY_UP",
    "down": "KEY_DOWN",
    "home": "KEY_HOME",
    "end": "KEY_END",
    "page_up": "KEY_PAGEUP",
    "page_down": "KEY_PAGEDOWN",
    "delete": "KEY_DELETE",
    "win": "KEY_LEFTMETA",
    **{f"f{i}": f"KEY_F{i}" for i in range(1, 13)},
}

MOD_KEYS = {
    "ctrl": "KEY_LEFTCTRL",
    "alt": "KEY_LEFTALT",
    "shift": "KEY_LEFTSHIFT",
    "win": "KEY_LEFTMETA",
}

MOUSE_BUTTONS = {"left": "BTN_LEFT", "middle": "BTN_MIDDLE", "right": "BTN_RIGHT"}

SHORTCUTS = {
    "copy": (["ctrl"], "c"),
    "paste": (["ctrl"], "v"),
    "cut": (["ctrl"], "x"),
    "undo": (["ctrl"], "z"),
    "select_all": (["ctrl"], "a"),
    "task_view": (["win"], None),
    "lock": (["win"], "l"),
}

# ASCII en layout US/QWERTY. Para cualquier otro carácter se usa wl-copy.
CHAR_KEYS: dict[str, tuple[str, bool]] = {}
for _char in "abcdefghijklmnopqrstuvwxyz":
    CHAR_KEYS[_char] = (f"KEY_{_char.upper()}", False)
for _index, _char in enumerate("0123456789"):
    CHAR_KEYS[_char] = (f"KEY_{_index}", False)
CHAR_KEYS.update({
    " ": ("KEY_SPACE", False),
    "!": ("KEY_1", True), '"': ("KEY_APOSTROPHE", True), "#": ("KEY_3", True),
    "$": ("KEY_4", True), "%": ("KEY_5", True), "&": ("KEY_7", True),
    "'": ("KEY_APOSTROPHE", False), "(": ("KEY_9", True), ")": ("KEY_0", True),
    "*": ("KEY_8", True), "+": ("KEY_EQUAL", True), ",": ("KEY_COMMA", False),
    "-": ("KEY_MINUS", False), ".": ("KEY_DOT", False), "/": ("KEY_SLASH", False),
    ":": ("KEY_SEMICOLON", True), ";": ("KEY_SEMICOLON", False),
    "<": ("KEY_COMMA", True), "=": ("KEY_EQUAL", False), ">": ("KEY_DOT", True),
    "?": ("KEY_SLASH", True), "@": ("KEY_2", True), "[": ("KEY_LEFTBRACE", False),
    "\\": ("KEY_BACKSLASH", False), "]": ("KEY_RIGHTBRACE", False),
    "^": ("KEY_6", True), "_": ("KEY_MINUS", True), "`": ("KEY_GRAVE", False),
    "{": ("KEY_LEFTBRACE", True), "|": ("KEY_BACKSLASH", True),
    "}": ("KEY_RIGHTBRACE", True), "~": ("KEY_GRAVE", True),
})

_KEY_NAMES = (
    set(NAMED_KEYS.values())
    | set(MOD_KEYS.values())
    | set(MOUSE_BUTTONS.values())
    | {name for name, _shift in CHAR_KEYS.values()}
)
_KEY_CODES = {getattr(ev, name) for name in _KEY_NAMES if hasattr(ev, name)}

CAPABILITIES = {
    ev.EV_KEY: sorted(_KEY_CODES),
    ev.EV_REL: [ev.REL_X, ev.REL_Y, ev.REL_WHEEL, ev.REL_HWHEEL],
}


class InputInjector:
    """Teclado y ratón virtuales: Wayland los ve como dispositivos reales."""

    def __init__(self, uinput_factory=UInput) -> None:
        self.ui = uinput_factory(
            CAPABILITIES,
            name="EasyControl",
            vendor=0x1209,
            product=0xEC01,
            version=1,
        )
        self.lock = threading.Lock()
        self.switcher_open = False
        self._switcher_timer: threading.Timer | None = None
        self._last_switcher = 0.0

    def close(self) -> None:
        self.ui.close()

    # -- bajo nivel --------------------------------------------------------
    def _code(self, name: str) -> int:
        return getattr(ev, name)

    def _tap_code(self, code: int) -> None:
        self.ui.write(ev.EV_KEY, code, 1)
        self.ui.syn()
        self.ui.write(ev.EV_KEY, code, 0)
        self.ui.syn()

    def _tap_char(self, char: str, shift_held: bool = False) -> None:
        name, needs_shift = CHAR_KEYS[char.lower()]
        code = self._code(name)
        uppercase = char.isupper()
        if (needs_shift or uppercase) and not shift_held:
            self.ui.write(ev.EV_KEY, ev.KEY_LEFTSHIFT, 1)
            self.ui.syn()
        self._tap_code(code)
        if (needs_shift or uppercase) and not shift_held:
            self.ui.write(ev.EV_KEY, ev.KEY_LEFTSHIFT, 0)
            self.ui.syn()

    def _chord(self, mods: list[str], key: str | None) -> None:
        codes = [self._code(MOD_KEYS[m]) for m in mods if m in MOD_KEYS]
        for code in codes:
            self.ui.write(ev.EV_KEY, code, 1)
        self.ui.syn()
        if key:
            if len(key) == 1 and key in CHAR_KEYS:
                self._tap_char(key, shift_held="shift" in mods)
            else:
                name = NAMED_KEYS.get(key, key)
                if hasattr(ev, name):
                    self._tap_code(self._code(name))
        for code in reversed(codes):
            self.ui.write(ev.EV_KEY, code, 0)
        self.ui.syn()

    # -- eventos del protocolo ---------------------------------------------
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
        # El protocolo envía desplazamientos; REL_X/REL_Y ya son relativos.
        x, y = int(round(dx)), int(round(dy))
        if x:
            self.ui.write(ev.EV_REL, ev.REL_X, x)
        if y:
            self.ui.write(ev.EV_REL, ev.REL_Y, y)
        if x or y:
            self.ui.syn()

    def click_button(self, button: str, action: str) -> None:
        name = MOUSE_BUTTONS.get(button)
        if not name:
            return
        code = self._code(name)
        if action == "click":
            self._tap_code(code)
        elif action == "down":
            self.ui.write(ev.EV_KEY, code, 1)
            self.ui.syn()
        elif action == "up":
            self.ui.write(ev.EV_KEY, code, 0)
            self.ui.syn()

    def scroll(self, dx: float, dy: float) -> None:
        horizontal = int(round(dx))
        vertical = int(round(dy))
        for _ in range(min(abs(horizontal), 32)):
            self.ui.write(ev.EV_REL, ev.REL_HWHEEL, 1 if horizontal > 0 else -1)
            self.ui.syn()
        for _ in range(min(abs(vertical), 32)):
            # dy>0 significa bajar: REL_WHEEL negativo.
            self.ui.write(ev.EV_REL, ev.REL_WHEEL, -1 if vertical > 0 else 1)
            self.ui.syn()

    def press_key(self, name: str, mods: list[str]) -> None:
        if name in SHORTCUTS:
            default_mods, actual = SHORTCUTS[name]
            self._chord(list(mods) or default_mods, actual)
            return
        self._chord(list(mods), name)

    def _paste(self, value: str) -> None:
        """Portapapeles Wayland para caracteres que no están en el teclado."""
        try:
            subprocess.run(
                ["wl-copy"], input=value.encode("utf-8"), check=True, timeout=2
            )
            self._chord(["ctrl"], "v")
        except (FileNotFoundError, subprocess.SubprocessError):
            pass

    def type_text(self, value: str) -> None:
        # El móvil envía un carácter por evento: ASCII con uinput, el resto
        # con wl-copy para no depender del layout del teclado.
        for char in value:
            if char in CHAR_KEYS:
                self._tap_char(char)
            elif char == "\n":
                self._tap_code(self._code("KEY_ENTER"))
            else:
                self._paste(char)

    # -- gestos ------------------------------------------------------------
    def _close_switcher(self) -> None:
        if self.switcher_open:
            self.ui.write(ev.EV_KEY, ev.KEY_LEFTALT, 0)
            self.ui.syn()
            self.switcher_open = False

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
            pass  # Plasma ya muestra las notificaciones con Super+V; no duplicar.
        elif name == "task_view":
            self._chord(["win"], "w")
        elif name == "show_desktop":
            self._chord(["win"], "d")
        elif name == "desktop_next":
            self._chord(["win", "ctrl"], "Right")
        elif name == "desktop_previous":
            self._chord(["win", "ctrl"], "Left")
        elif name == "zoom_in":
            self.ui.write(ev.EV_KEY, ev.KEY_LEFTCTRL, 1)
            self.ui.syn()
            self.scroll(0, -1)
            self.ui.write(ev.EV_KEY, ev.KEY_LEFTCTRL, 0)
            self.ui.syn()
        elif name == "zoom_out":
            self.ui.write(ev.EV_KEY, ev.KEY_LEFTCTRL, 1)
            self.ui.syn()
            self.scroll(0, 1)
            self.ui.write(ev.EV_KEY, ev.KEY_LEFTCTRL, 0)
            self.ui.syn()
        elif name in ("switcher_next", "switcher_previous"):
            self._switcher_tick()
            if not self.switcher_open:
                self.ui.write(ev.EV_KEY, ev.KEY_LEFTALT, 1)
                self.ui.syn()
                self.switcher_open = True
            self._chord(["shift"] if name == "switcher_previous" else [], "Tab")
        elif name == "switcher_done":
            if self._switcher_timer:
                self._switcher_timer.cancel()
            self._close_switcher()
