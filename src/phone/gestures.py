# SPDX-License-Identifier: MIT
"""The exact touchpad gesture set of NectarLink, implemented for Kivy touches."""

from __future__ import annotations

import math
import time

try:  # En Android buildozer copia protocol.py al root del APK.
    from common import protocol
except ImportError:
    import protocol

try:
    from kivy.metrics import Metrics

    DENSITY = max(float(Metrics.density or 1.0), 1.0)
except Exception:  # desktop tests without Kivy
    DENSITY = 1.0

REFERENCE_DENSITY = 2.625
TO_REFERENCE = REFERENCE_DENSITY / DENSITY
SLOP = 12.0
SWIPE_PX = 60.0
SWITCHER_STEP_PX = 90.0
ZOOM_STEP_PX = 40.0
TAP_TIMEOUT = 0.24
DOUBLE_TAP_WINDOW = 0.26


class TouchpadGestures:
    """One finger moves, two scroll/zoom, three/four do desktop gestures."""

    def __init__(self, send, on_touch=None, on_drag=None) -> None:
        self.send = send
        self.on_touch = on_touch or (lambda position: None)
        self.on_drag = on_drag or (lambda active: None)
        self.touches: dict[int, tuple[float, float]] = {}
        self._previous: dict[int, tuple[float, float]] = {}
        self.sensitivity = 1.0
        self._reset()

    def _reset(self) -> None:
        self.down_time = 0.0
        self.max_pointers = 0
        self.total_moved = 0.0
        self.scroll_x = 0.0
        self.scroll_y = 0.0
        self.drag = False
        self.drag_hold = False
        self.pinching = False
        self.two_decided = False
        self.spread_start = -1.0
        self.last_spread = -1.0
        self.zoom_acc = 0.0
        self.two_moved = 0.0
        self.multi_dx = 0.0
        self.multi_dy = 0.0
        self.swiped = False
        self.switcher_open = False
        self.switcher_acc = 0.0
        self.last_tap_time = 0.0

    def _fire(self, message: dict) -> None:
        self.send(message)

    def down(self, uid: int, x: float, y: float) -> None:
        if not self.touches:
            previous_tap = self.last_tap_time
            self._reset()
            now = time.monotonic()
            self.down_time = now
            self.drag_hold = (now - previous_tap) <= DOUBLE_TAP_WINDOW
        self.touches[uid] = (x, y)
        self.max_pointers = max(self.max_pointers, len(self.touches))
        if self.max_pointers > 1:
            if self.drag:
                self._fire(protocol.button("left", "up"))
                self.drag = False
                self.on_drag(False)
            self.drag_hold = False
        self.on_touch((x, y))

    def move(self, uid: int, x: float, y: float) -> None:
        if uid not in self.touches:
            return
        old_x, old_y = self.touches[uid]
        dx, dy = x - old_x, y - old_y
        self.touches[uid] = (x, y)
        count = len(self.touches)
        if count > self.max_pointers:
            self.max_pointers = count
            if self.drag:
                self._fire(protocol.button("left", "up"))
                self.drag = False
                self.on_drag(False)
            self.drag_hold = False

        if count == 1 and self.max_pointers == 1:
            dist = math.hypot(dx, dy)
            self.total_moved += dist
            if self.drag_hold and not self.drag and self.total_moved > SLOP * 0.6:
                self.drag = True
                self.on_drag(True)
                self._fire(protocol.button("left", "down"))
            if dist > 0:
                gain = 1.0 + min(dist / 40.0, 2.0)
                self._fire(
                    protocol.move(
                        dx * TO_REFERENCE * gain * self.sensitivity,
                        dy * TO_REFERENCE * gain * self.sensitivity,
                    )
                )
            self.on_touch((x, y))
            return

        if count < 2:
            return
        avg_dx = 0.0
        avg_dy = 0.0
        cx = cy = 0.0
        for touch_uid, (px, py) in self.touches.items():
            ox, oy = self._previous.get(touch_uid, (px, py))
            avg_dx += px - ox
            avg_dy += py - oy
            cx += px
            cy += py
        self._previous = dict(self.touches)
        avg_dx /= count
        avg_dy /= count
        cx /= count
        cy /= count
        self.total_moved += math.hypot(avg_dx, avg_dy)

        if self.max_pointers >= 3:
            self.multi_dx += avg_dx * TO_REFERENCE
            self.multi_dy += avg_dy * TO_REFERENCE
            if self.switcher_open:
                self.switcher_acc += avg_dx * TO_REFERENCE
                while self.switcher_acc >= SWITCHER_STEP_PX:
                    self._fire(protocol.gesture("switcher_next"))
                    self.switcher_acc -= SWITCHER_STEP_PX
                while self.switcher_acc <= -SWITCHER_STEP_PX:
                    self._fire(protocol.gesture("switcher_previous"))
                    self.switcher_acc += SWITCHER_STEP_PX
            elif not self.swiped:
                if abs(self.multi_dy) >= SWIPE_PX and abs(self.multi_dy) > abs(self.multi_dx):
                    self._fire(protocol.gesture("task_view" if self.multi_dy < 0 else "show_desktop"))
                    self.swiped = True
                elif abs(self.multi_dx) >= SWIPE_PX:
                    if self.max_pointers >= 4:
                        self._fire(protocol.gesture("desktop_next" if self.multi_dx < 0 else "desktop_previous"))
                        self.swiped = True
                    else:
                        self._fire(protocol.gesture("switcher_next" if self.multi_dx > 0 else "switcher_previous"))
                        self.switcher_open = True
                        self.switcher_acc = 0.0
            self.on_touch((cx, cy))
            return

        if count == 2:
            spread = sum(math.hypot(px - cx, py - cy) for px, py in self.touches.values()) / 2 * TO_REFERENCE
            if self.spread_start < 0:
                self.spread_start = spread
                self.last_spread = spread
            self.two_moved += math.hypot(avg_dx, avg_dy) * TO_REFERENCE
            if not self.two_decided:
                if abs(spread - self.spread_start) > SLOP * TO_REFERENCE * 1.5:
                    self.pinching = True
                    self.two_decided = True
                elif self.two_moved > SLOP * TO_REFERENCE:
                    self.two_decided = True
            if self.pinching:
                self.zoom_acc += spread - self.last_spread
                self.last_spread = spread
                while self.zoom_acc >= ZOOM_STEP_PX:
                    self._fire(protocol.gesture("zoom_in"))
                    self.zoom_acc -= ZOOM_STEP_PX
                while self.zoom_acc <= -ZOOM_STEP_PX:
                    self._fire(protocol.gesture("zoom_out"))
                    self.zoom_acc += ZOOM_STEP_PX
                self.on_touch((cx, cy))
                return
            self.last_spread = spread
            if not self.two_decided:
                self.on_touch((cx, cy))
                return

        self.scroll_x += avg_dx * TO_REFERENCE
        self.scroll_y += avg_dy * TO_REFERENCE
        if abs(self.scroll_x) >= 18 or abs(self.scroll_y) >= 18:
            self._fire(protocol.scroll(-(self.scroll_x / 48.0), -(self.scroll_y / 36.0)))
            self.scroll_x = self.scroll_y = 0.0
        self.on_touch((cx, cy))

    def up(self, uid: int, x: float, y: float) -> None:
        self.touches.pop(uid, None)
        self._previous.pop(uid, None)
        self.on_touch(None if not self.touches else list(self.touches.values())[0])
        if self.touches:
            return
        if self.switcher_open:
            self._fire(protocol.gesture("switcher_done"))
        elapsed = time.monotonic() - self.down_time
        if self.drag:
            self._fire(protocol.button("left", "up"))
            self.drag = False
            self.on_drag(False)
            self.last_tap_time = 0.0
        elif elapsed <= TAP_TIMEOUT and self.total_moved <= SLOP * 1.5:
            if self.max_pointers == 1:
                self.last_tap_time = time.monotonic()
                self._fire(protocol.button("left", "click"))
            elif self.max_pointers == 2:
                self.last_tap_time = 0.0
                self._fire(protocol.button("right", "click"))
            elif self.max_pointers == 3:
                self.last_tap_time = 0.0
                self._fire(protocol.gesture("search"))
            elif self.max_pointers >= 4:
                self.last_tap_time = 0.0
                self._fire(protocol.gesture("notifications"))
        else:
            self.last_tap_time = 0.0
