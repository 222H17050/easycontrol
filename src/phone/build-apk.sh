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

# Aceptar licencias del SDK para que sdkmanager instale build-tools sin preguntar.
LICENSES="$CACHE/android/platform/android-sdk/licenses"
mkdir -p "$LICENSES"
cat > "$LICENSES/android-sdk-license" <<'EOF'

8933bad161af4178b1185d1a37fbf41ea5269c55
d56f5187479451eabf01fb78af6dfcb131a6481e
24333f8a63b6825ea9c5514f83c2829b004d1fee
EOF
cat > "$LICENSES/android-sdk-preview-license" <<'EOF'

84831b9409646a918e30573bab4c9c91346d8abd
EOF

docker run --rm --workdir /home/user/hostcwd \
  -v "$PWD":/home/user/hostcwd \
  -v "$CACHE":/home/user/.buildozer \
  kivy/buildozer android debug
