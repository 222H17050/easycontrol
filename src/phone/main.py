# SPDX-License-Identifier: MIT
"""EasyControl Android touchpad — the NectarLink Touchpad screen in Python."""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kivy.app import App
from kivy.core.window import Window
from kivy.lang import Builder
from kivy.properties import ListProperty, ObjectProperty
from kivy.uix.widget import Widget
from kivy.utils import platform

try:  # Android packages only src/phone; desktop runs from the repo root.
    from android_bridge import Dictate
    from gestures import TouchpadGestures
    from net import RemoteClient
    from phone import config as phone_config
    try:
        from common import protocol
    except ImportError:
        import protocol
except ImportError:
    from android_bridge import Dictate
    from gestures import TouchpadGestures
    from net import RemoteClient
    import config as phone_config
    try:
        from common import protocol
    except ImportError:
        import protocol

KV = str(Path(__file__).with_name("easycontrol.kv"))


class PadArea(Widget):
    """The touchpad surface, with a small circle under the finger."""

    point = ListProperty([0, 0])
    engine = ObjectProperty(None)

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.dot = Widget(size=(28, 28))
        with self.dot.canvas:
            from kivy.graphics import Color, Ellipse

            Color(0.25, 0.55, 0.95, 0.45)
            Ellipse(size=self.dot.size)
            Color(0.25, 0.55, 0.95, 0.9)
            Ellipse(size=(8, 8), pos=(10, 10))
        self.add_widget(self.dot)

    def on_point(self, _widget, value) -> None:
        if value is None:
            self.dot.opacity = 0
        else:
            self.dot.opacity = 1
            self.dot.center = value

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            touch.grab(self)
            self.engine.down(touch.uid, *touch.pos)
            return True
        return super().on_touch_down(touch)

    def on_touch_move(self, touch):
        if touch.grab_current is self:
            self.engine.move(touch.uid, *touch.pos)
            return True
        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        if touch.grab_current is self:
            self.engine.up(touch.uid, *touch.pos)
            touch.ungrab(self)
            return True
        return super().on_touch_up(touch)


class EasyControlApp(App):
    client = ObjectProperty(None)
    mods = ListProperty([])

    def build(self):
        Window.softinput_mode = "below_target" if platform == "android" else ""
        self.client = RemoteClient(self.on_status)
        self.dictation = Dictate()
        self.previous_text = ""
        self.show_keyboard = False
        self.only_pad = False
        root = Builder.load_file(KV)
        pad = root.get_screen("pad")
        for name in ("pad", "strip"):
            area = pad.ids[name]
            area.engine = TouchpadGestures(
                self.send,
                on_touch=lambda pos, widget=area: setattr(widget, "point", pos or [-100, -100]),
            )
        return root

    def on_start(self) -> None:
        self.apply_layout()

    def on_status(self, message: str) -> None:
        def update(_dt):
            if self.root and self.root.current == "pad":
                self.root.get_screen("pad").ids.status.text = message
            if self.root and self.root.current == "connect":
                self.root.get_screen("connect").ids.status.text = message
        from kivy.clock import Clock

        Clock.schedule_once(update, 0)

    def connect(self) -> None:
        screen = self.root.get_screen("connect")
        host = screen.ids.host.text.strip()
        pin = screen.ids.pin.text.strip()
        if not host:
            screen.ids.status.text = "Escribe la IP del PC"
            return
        try:
            self.client.connect(host, pin)
            self.root.current = "pad"
            self.root.get_screen("pad").ids.status.text = "Conectado"
            engine = self.root.get_screen("pad").ids.pad.engine
            engine.sensitivity = float(screen.ids.speed.value)
            self.root.get_screen("pad").ids.strip.engine.sensitivity = engine.sensitivity
        except Exception as exc:
            screen.ids.status.text = f"No se pudo conectar: {exc}"

    def forget_token(self) -> None:
        phone_config.set_token("")
        phone_config.set_mac("")
        self.client.token = ""
        self.client.mac = ""
        self.root.get_screen("connect").ids.status.text = "Emparejamiento borrado"

    def wake(self) -> None:
        if self.client.wake():
            self.root.get_screen("connect").ids.status.text = "Magic packet enviado al PC"
        else:
            self.root.get_screen("connect").ids.status.text = (
                "El PC no dio su MAC; conéctate una vez para habilitar Wake"
            )

    def disconnect(self) -> None:
        self.client.disconnect()
        self.root.current = "connect"

    def send(self, message: dict) -> None:
        self.client.send(message)

    # -- touchpad ---------------------------------------------------------
    def toggle_mod(self, name: str, active: bool) -> None:
        if active and name not in self.mods:
            self.mods.append(name)
        elif not active and name in self.mods:
            self.mods.remove(name)

    def press_key(self, name: str) -> None:
        self.send(protocol.key(name, list(self.mods)))
        self.mods = []
        self._clear_mod_buttons()

    def _clear_mod_buttons(self) -> None:
        screen = self.root.get_screen("pad")
        for button in (screen.ids.ctrl, screen.ids.alt, screen.ids.shift, screen.ids.win):
            button.state = "normal"

    def apply_layout(self) -> None:
        screen = self.root.get_screen("pad")
        rows = ["actions", "dictate_row", "mods", "keys", "extra", "field", "strip"]
        heights = {"actions": 46, "dictate_row": 40, "mods": 36, "keys": 36, "extra": 36, "field": 90, "strip": 96}
        for name in rows:
            visible = not self.only_pad and (
                name in ("extra", "field", "strip") and self.show_keyboard
                or name not in ("extra", "field", "strip")
            )
            widget = screen.ids[name]
            widget.opacity = 1 if visible else 0
            widget.height = heights[name] if visible else 0

    def toggle_only(self, state: str) -> None:
        self.only_pad = state == "down"
        self.apply_layout()

    def toggle_keyboard(self) -> None:
        self.show_keyboard = not self.show_keyboard
        self.apply_layout()
        field = self.root.get_screen("pad").ids.field
        field.focus = self.show_keyboard

    def on_text(self, value: str) -> None:
        previous = self.previous_text
        common = 0
        while common < min(len(previous), len(value)) and previous[common] == value[common]:
            common += 1
        backspaces = len(previous) - common
        added = value[common:]
        if self.mods and backspaces == 0 and len(added) == 1 and added.isalnum():
            self.send(protocol.key(added.lower(), list(self.mods)))
            self.mods = []
            self._clear_mod_buttons()
        else:
            for index in range(backspaces):
                self.send(protocol.key("backspace", list(self.mods) if index == 0 else []))
            if added:
                self.send(protocol.text(added))
            if backspaces or added:
                self.mods = []
                self._clear_mod_buttons()
        self.previous_text = value

    def dictate(self) -> None:
        screen = self.root.get_screen("pad")
        if self.dictation.available:
            self.dictation.start(self.on_dictated, lambda text: setattr(screen.ids.dictate_status, "text", text))
        else:
            self.toggle_keyboard()
            screen.ids.dictate_status.text = "Dictado requiere Android; se abrió el teclado"

    def on_dictated(self, value: str) -> None:
        screen = self.root.get_screen("pad")
        screen.ids.field.text += value + " "
        screen.ids.dictate_status.text = ""


if __name__ == "__main__":
    EasyControlApp().run()
