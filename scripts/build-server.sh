#!/usr/bin/env bash
# Binario Python del servidor (sin GUI) en dist/easycontrol.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PYTHON=python3
if [ -x .venv/bin/python ]; then
  PYTHON=.venv/bin/python
fi

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

"$PYTHON" -m PyInstaller --noconfirm --clean --onefile \
  --name easycontrol --paths src \
  --hidden-import evdev --hidden-import evdev.uinput \
  --hidden-import Xlib --hidden-import Xlib.ext.xtest \
  --hidden-import cryptography --hidden-import segno \
  --specpath "$TMP" src/server/main.py

echo "Binario: $ROOT/dist/easycontrol"
