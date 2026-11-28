# SPDX-License-Identifier: MIT
"""EasyControl PC receiver: shows the pairing code and injects touchpad input."""

from __future__ import annotations

import os
import queue
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from common import protocol
from pc import config
from pc.server import ControlServer


def make_injector():
    try:
        from pc.input_linux import InputInjector

        return InputInjector(), ""
    except Exception as exc:  # no X11 display or python-xlib missing
        return None, f"Input no disponible: {exc}"


class Window(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("EasyControl — PC")
        self.resize(480, 380)
        self.pin = config.new_pin()
        self.events: queue.Queue = queue.Queue()
        self.status: queue.Queue = queue.Queue()
        self.injector, error = make_injector()

        layout = QVBoxLayout(self)
        title = QLabel("EasyControl")
        title.setStyleSheet("font-size: 22px; font-weight: bold;")
        layout.addWidget(title)

        layout.addWidget(QLabel("Code para emparejar el teléfono:"))
        self.pin_label = QLabel(self.pin)
        self.pin_label.setStyleSheet("font-size: 48px; font-weight: bold; letter-spacing: 6px;")
        layout.addWidget(self.pin_label)

        ips = ", ".join(config.local_ips())
        layout.addWidget(QLabel(f"Dirección IP del PC: {ips}"))
        layout.addWidget(QLabel(f"Puerto: {protocol.PORT}"))

        self.consent = QCheckBox("Permitir control remoto del touchpad")
        self.consent.setChecked(True)
        layout.addWidget(self.consent)

        self.status_label = QLabel("Esperando al teléfono…")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

        if error:
            warning = QLabel(error)
            warning.setStyleSheet("color: #b00020;")
            warning.setWordWrap(True)
            layout.addWidget(warning)

        row = QHBoxLayout()
        button = QPushButton("Nuevo código")
        button.clicked.connect(self.new_code)
        row.addWidget(button)
        quit_button = QPushButton("Salir")
        quit_button.clicked.connect(self.close)
        row.addWidget(quit_button)
        layout.addLayout(row)

        self.server = ControlServer(self.pin, self.events, self.status, lambda: self.consent.isChecked())
        self.server.start()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.pump)
        self.timer.start(16)

    def new_code(self) -> None:
        self.pin = config.new_pin()
        self.pin_label.setText(self.pin)
        self.server.pin = self.pin
        self.status_label.setText("Nuevo código generado")

    def pump(self) -> None:
        while not self.status.empty():
            self.status_label.setText(self.status.get())
        while not self.events.empty():
            message = self.events.get()
            if self.injector:
                try:
                    self.injector.handle(message)
                except Exception as exc:
                    self.status_label.setText(f"Error de entrada: {exc}")

    def closeEvent(self, event) -> None:  # noqa: N802
        self.server.stop()
        super().closeEvent(event)


def main() -> None:
    app = QApplication(sys.argv)
    window = Window()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
