#!/usr/bin/env bash
# Verificación completa en local: protocolo Python + gestos/protocolo Kotlin.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PYTHON=python3
if [ -x .venv/bin/python ]; then
  PYTHON=.venv/bin/python
fi
PYTHONPATH=src "$PYTHON" -m unittest discover -s tests -t . -p 'test_*.py' -v

SDK="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-$HOME/Android/Sdk}}"
if [ -d "$SDK" ]; then
  printf 'sdk.dir=%s\n' "$SDK" > "$ROOT/src/android/local.properties"
fi
cd "$ROOT/src/android"
./gradlew test
