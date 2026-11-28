#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Copia el protocolo compartido al root del APK y compila el debug con buildozer.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"
cp ../common/protocol.py ./protocol.py
trap 'rm -f protocol.py' EXIT

# Cache global de buildozer montada desde el host: SDK, NDK y python-for-android.
CACHE="$PWD/.buildozer-global"
mkdir -p "$CACHE"
SDK="$CACHE/android/platform/android-sdk"

# Una cache a medias hace que buildozer crea que el SDK ya está instalado y salte
# la descarga; se descarta para que la primera pasada lo instale completa.
if [ -d "$SDK" ] && [ ! -x "$SDK/tools/bin/sdkmanager" ]; then
  rm -rf "$SDK"
fi

run_buildozer() {
  docker run --rm --workdir /home/user/hostcwd \
    -v "$PWD":/home/user/hostcwd \
    -v "$CACHE":/home/user/.buildozer \
    kivy/buildozer android debug
}

# Primera pasada: descarga SDK/NDK. Se detiene en las licencias; se ignora.
run_buildozer || true

# Aceptar licencias del SDK para que sdkmanager instale platform-tools y
# build-tools en la segunda pasada.
if [ -x "$SDK/tools/bin/sdkmanager" ]; then
  mkdir -p "$SDK/licenses"
  cat > "$SDK/licenses/android-sdk-license" <<'EOF'

8933bad161af4178b1185d1a37fbf41ea5269c55
d56f5187479451eabf01fb78af6dfcb131a6481e
24333f8a63b6825ea9c5514f83c2829b004d1fee
EOF
  cat > "$SDK/licenses/android-sdk-preview-license" <<'EOF'

84831b9409646a918e30573bab4c9c91346d8abd
EOF
else
  echo "Aviso: sdkmanager no apareció en la primera pasada; se reintentará." >&2
fi

# Segunda pasada: compila ya con las licencias aceptadas.
run_buildozer
