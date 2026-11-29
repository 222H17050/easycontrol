# SPDX-License-Identifier: MIT
"""Servidor headless de EasyControl con menú interactivo en la terminal."""

from __future__ import annotations

import argparse
import os
import queue
import signal
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common import protocol
from server import config
from server.server import AddressInUseError, ControlServer

Event = tuple[str, str]


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="easycontrol-server",
        description="Controla un PC Linux (Wayland/X11) desde el móvil en la red local.",
    )
    parser.add_argument("--pin", help="PIN de 6 dígitos fijo (por defecto, aleatorio por sesión)")
    parser.add_argument("--no-input", action="store_true", help="emparejar sin inyectar eventos")
    parser.add_argument(
        "--input",
        choices=("auto", "wayland", "x11", "none"),
        default="auto",
        help="método de inyección (auto detecta la sesión; por defecto)",
    )
    parser.add_argument("--debug", action="store_true", help="imprimir cada evento recibido")
    parser.add_argument("--no-menu", action="store_true", help="no abrir el menú interactivo")
    args = parser.parse_args(argv)
    if args.pin is not None and (len(args.pin) != 6 or not args.pin.isdigit()):
        parser.error("--pin debe tener 6 dígitos")
    return args


def log(message: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {message}", flush=True)


def show_qr(payload: str) -> None:
    """Dibuja el QR en la terminal para escanearlo con la app."""
    print("\n  Escanea este QR en el móvil (botón «Escanear»):", flush=True)
    try:
        import segno

        segno.make(payload, error="m").terminal(compact=True)
    except Exception:  # terminal sin Unicode o segno no instalado
        print(f"  {payload}", flush=True)
    print(f"  Datos: {payload}", flush=True)
    print("  Válido 5 minutos y un solo uso.\n", flush=True)


def make_injector(mode: str):
    """Wayland por defecto en sesión Wayland; XTest sólo como fallback X11."""
    if mode == "none":
        return None, None
    session = os.environ.get("XDG_SESSION_TYPE", "").lower()
    selected = mode if mode != "auto" else ("wayland" if session == "wayland" else "x11")
    if selected == "wayland":
        from server.input_wayland import InputInjector

        return InputInjector(), "Wayland (uinput)"
    from server.input_linux import InputInjector

    return InputInjector(), "X11 (XTest)"


def print_banner(pin: str, method: str | None) -> None:
    print("\nEasyControl — servidor en terminal", flush=True)
    print(f"  PIN: {pin} · IP: {', '.join(config.local_ips())} · Puerto: {protocol.PORT}", flush=True)
    print(f"  Inyección: {method or 'desactivada'}", flush=True)


def draw_menu(server: ControlServer, method: str | None, debug: bool) -> None:
    """Menú compacto: lo justo para operar el emparejamiento y la sesión."""
    state = "Móvil conectado" if server.connected else "Esperando móvil"
    print("\n=== EasyControl ===", flush=True)
    print(
        f"  {state} · PIN {server.pin} · QR {int(server.qr_remaining())}s · "
        f"eventos {'ON' if debug else 'OFF'} · {method or 'sin inyección'}",
        flush=True,
    )
    print("  1) Estado      2) Mostrar QR   3) Nuevo QR", flush=True)
    print("  4) Cambiar PIN 5) Rotar token  6) Eventos ON/OFF", flush=True)
    print("  7) Desconectar 8) Salir", flush=True)


def print_status(server: ControlServer, method: str | None, debug: bool) -> None:
    print("\n--- Estado ---", flush=True)
    print(f"  Móvil:      {'conectado' if server.connected else 'desconectado'}", flush=True)
    print(f"  PIN:        {server.pin}", flush=True)
    print(f"  Token:      {server.token[:8]}…{server.token[-4:]}  (~/.config/easycontrol/token)", flush=True)
    print(f"  Huella TLS: {config.certificate_fingerprint()}", flush=True)
    print(f"  Red:        {', '.join(config.local_ips())}:{protocol.PORT}", flush=True)
    print(f"  Inyección:  {method or 'desactivada'}", flush=True)
    print(f"  Eventos:    {'ON' if debug else 'OFF'}", flush=True)
    print(f"  QR:         {int(server.qr_remaining())} s restantes", flush=True)
    print(f"  Intentos:   {server.failed_attempts()} recientes", flush=True)


def read_stdin(events: queue.Queue[Event]) -> None:
    """Un único lector: el bucle principal es el único que imprime."""
    while True:
        line = sys.stdin.readline()
        if not line:
            events.put(("eof", ""))
            return
        events.put(("input", line.rstrip("\r\n")))


def menu_loop(
    events: queue.Queue[Event],
    server: ControlServer,
    method: str | None,
    state: dict[str, bool],
    stop: threading.Event,
) -> None:
    pending = ""
    draw_menu(server, method, state["debug"])
    while not stop.is_set():
        prompt = "Nuevo PIN (6 dígitos): " if pending == "pin" else "Opción [1-8]: "
        print(prompt, end="", flush=True)
        kind, value = events.get()
        print(flush=True)  # separa lo que el terminal ya ecoó del resultado
        if kind in ("quit", "eof"):
            break
        if kind == "log":
            log(value)
            continue
        if kind == "qr":
            show_qr(value)
            continue
        if kind != "input":
            continue

        text = value.strip()
        if pending == "pin":
            pending = ""
            if len(text) == 6 and text.isdigit():
                server.pin = text
                log(f"PIN cambiado a {text}")
            else:
                log("El PIN debe tener 6 dígitos; se mantuvo el anterior")
        elif text == "1":
            print_status(server, method, state["debug"])
        elif text == "2":
            server.show_qr()
        elif text == "3":
            server.new_qr()
        elif text == "4":
            pending = "pin"
            print("  Escribe el nuevo PIN de 6 dígitos:", flush=True)
        elif text == "5":
            token = server.rotate_token()
            log("Token rotado: los móviles emparejados deberán usar PIN o QR")
            print(f"  Nuevo token: {token}", flush=True)
        elif text == "6":
            state["debug"] = not state["debug"]
            log(f"Impresión de eventos: {'activada' if state['debug'] else 'desactivada'}")
        elif text == "7":
            log("Móvil desconectado" if server.disconnect() else "No hay ningún móvil conectado")
        elif text in ("8", "q", "salir", "exit"):
            break
        elif text:
            log("Opción no reconocida; pulsa 1 para ver el estado")
        if not pending:
            draw_menu(server, method, state["debug"])


def passive_loop(events: queue.Queue[Event], stop: threading.Event) -> None:
    """Sin TTY (servicio o redirección): sólo informa de lo que ocurre."""
    while not stop.is_set():
        kind, value = events.get()
        if kind in ("quit", "eof"):
            break
        if kind == "log":
            log(value)
        elif kind == "qr":
            show_qr(value)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    pin = args.pin or config.new_pin()

    injector = None
    method = None
    events: queue.Queue[Event] = queue.Queue()
    stop = threading.Event()
    state = {"debug": args.debug}

    def on_signal(*_arguments) -> None:
        stop.set()
        events.put(("quit", ""))

    signal.signal(signal.SIGTERM, on_signal)

    def dispatch(message: dict) -> None:
        if state["debug"]:
            log(f"evento: {protocol.encode(message).decode().rstrip()}")
        if injector is not None:
            try:
                injector.handle(message)
            except Exception as exc:
                log(f"Error de entrada: {exc}")

    server = ControlServer(
        pin,
        dispatch,
        lambda message: events.put(("log", message)),
        lambda payload: events.put(("qr", payload)),
    )
    try:
        server.start()
    except AddressInUseError as exc:
        print(f"EasyControl: no se puede iniciar: {exc}.", file=sys.stderr, flush=True)
        print(
            "  Cierra la otra instancia (opción 8 «Salir» en su menú) y vuelve a intentarlo.",
            file=sys.stderr,
            flush=True,
        )
        return 1

    # El puerto ya está reservado: ahora sí se puede tomar /dev/uinput.
    if not args.no_input and args.input != "none":
        try:
            injector, method = make_injector(args.input)
        except Exception as exc:  # sin evdev/uinput o sin DISPLAY/python-xlib
            log(f"Aviso: inyección desactivada ({exc})")

    print_banner(pin, method)
    if method:
        log(f"Inyección: {method}")
    server.show_qr()

    try:
        if sys.stdin.isatty() and not args.no_menu:
            threading.Thread(target=read_stdin, args=(events,), daemon=True).start()
            menu_loop(events, server, method, state, stop)
        else:
            passive_loop(events, stop)
    except KeyboardInterrupt:
        pass
    stop.set()
    server.stop()
    if injector is not None:
        injector.close()
    log("Servidor detenido")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
