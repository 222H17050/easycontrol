# SPDX-License-Identifier: MIT
"""EasyControl headless receiver: terminal CLI, TLS pairing and XTest input."""

from __future__ import annotations

import argparse
import signal
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common import protocol
from server import config
from server.server import ControlServer


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="easycontrol-server",
        description="Controla un PC Linux (X11) desde el móvil en la red local.",
    )
    parser.add_argument("--pin", help="PIN de 6 dígitos fijo (por defecto, aleatorio por sesión)")
    parser.add_argument("--no-input", action="store_true", help="emparejar sin inyectar en X11")
    parser.add_argument("--debug", action="store_true", help="imprimir cada evento recibido")
    args = parser.parse_args(argv)
    if args.pin is not None and (len(args.pin) != 6 or not args.pin.isdigit()):
        parser.error("--pin debe tener 6 dígitos")
    return args


def log(message: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {message}", flush=True)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    pin = args.pin or config.new_pin()

    injector = None
    if not args.no_input:
        try:
            from server.input_linux import InputInjector

            injector = InputInjector()
        except Exception as exc:  # sin DISPLAY o sin python-xlib
            log(f"Aviso: inyección X11 desactivada ({exc})")

    def dispatch(message: dict) -> None:
        if args.debug:
            log(f"evento: {protocol.encode(message).decode().rstrip()}")
        if injector is not None:
            try:
                injector.handle(message)
            except Exception as exc:
                log(f"Error de entrada: {exc}")

    server = ControlServer(pin, dispatch, log)
    server.start()

    print("\nEasyControl — servidor en terminal", flush=True)
    print(f"  PIN:     {pin}", flush=True)
    print(f"  IP:      {', '.join(config.local_ips())}", flush=True)
    print(f"  Puerto:  {protocol.PORT}", flush=True)
    print("  Ctrl+C para salir\n", flush=True)

    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    try:
        stop.wait()
    except KeyboardInterrupt:
        pass
    server.stop()
    log("Servidor detenido")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
