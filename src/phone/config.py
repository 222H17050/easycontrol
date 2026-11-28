# SPDX-License-Identifier: MIT
"""Token y MAC guardados del PC emparejado."""

from __future__ import annotations

from pathlib import Path

CONFIG_DIR = Path.home() / ".config" / "easycontrol"
TOKEN_PATH = CONFIG_DIR / "phone-token"
MAC_PATH = CONFIG_DIR / "phone-mac"


def get_token() -> str:
    return TOKEN_PATH.read_text().strip() if TOKEN_PATH.exists() else ""


def set_token(value: str) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    TOKEN_PATH.write_text(value.strip() + "\n")


def get_mac() -> str:
    return MAC_PATH.read_text().strip() if MAC_PATH.exists() else ""


def set_mac(value: str) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    MAC_PATH.write_text(value.strip() + "\n")
