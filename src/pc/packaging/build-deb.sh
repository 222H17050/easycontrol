#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Builds dist/easycontrol_<version>_<arch>.deb for Linux (X11).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")"/../../.. && pwd)"
VERSION="${VERSION:-0.1.0}"
ARCH="${ARCH:-$(dpkg --print-architecture 2>/dev/null || echo amd64)}"
DIST="${DIST:-${ROOT}/dist}"
BUILD="$(mktemp -d)"
trap 'rm -rf "${BUILD}"' EXIT

echo "Building EasyControl ${VERSION} (${ARCH})..."
cd "${ROOT}"
python3 -m PyInstaller --noconfirm --clean --onefile \
  --name easycontrol \
  --paths src \
  --hidden-import PySide6 \
  --hidden-import Xlib \
  --hidden-import Xlib.ext.xtest \
  --hidden-import cryptography \
  src/pc/main.py

STAGE="${BUILD}/easycontrol_${VERSION}_${ARCH}"
mkdir -p "${STAGE}/DEBIAN" "${STAGE}/usr/lib/easycontrol" \
  "${STAGE}/usr/bin" "${STAGE}/usr/share/applications" \
  "${STAGE}/usr/share/metainfo" "${STAGE}/usr/share/icons/hicolor/scalable/apps"
install -m 0755 dist/easycontrol "${STAGE}/usr/lib/easycontrol/easycontrol"

cat > "${STAGE}/usr/bin/easycontrol" <<'EOF'
#!/bin/sh
exec /usr/lib/easycontrol/easycontrol "$@"
EOF
chmod 0755 "${STAGE}/usr/bin/easycontrol"

install -m 0644 "$(dirname "${BASH_SOURCE[0]}")/easycontrol.desktop" \
  "${STAGE}/usr/share/applications/easycontrol.desktop"
install -m 0644 "$(dirname "${BASH_SOURCE[0]}")/org.easycontrol.metainfo.xml" \
  "${STAGE}/usr/share/metainfo/org.easycontrol.metainfo.xml"
cat > "${STAGE}/usr/share/icons/hicolor/scalable/apps/easycontrol.svg" <<'EOF'
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <rect x="6" y="6" width="52" height="52" rx="14" fill="#2b6cb0"/>
  <rect x="20" y="16" width="24" height="34" rx="6" fill="#fff"/>
  <circle cx="32" cy="33" r="6" fill="#2b6cb0"/>
</svg>
EOF

cat > "${STAGE}/DEBIAN/control" <<EOF
Package: easycontrol
Version: ${VERSION}
Section: utils
Priority: optional
Architecture: ${ARCH}
Depends: python3, libgl1, libegl1, libx11-6, libxtst6
Maintainer: EasyControl <https://github.com/222H17050/nectarcontrol>
Description: Control your Linux PC from an Android phone
 EasyControl pairs an Android phone with a Linux PC over the local network
 and lets the phone use the PC touchpad: move the pointer, click, drag,
 scroll, type, use shortcuts and desktop gestures.
EOF

mkdir -p "${DIST}"
dpkg-deb --root-owner-group --build "${STAGE}" "${DIST}/easycontrol_${VERSION}_${ARCH}.deb"
echo "Built ${DIST}/easycontrol_${VERSION}_${ARCH}.deb"
