#!/usr/bin/env bash
# Paquete .deb del servidor Python (sin Qt).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="${VERSION:-0.2.0}"
ARCH="${ARCH:-$(dpkg --print-architecture 2>/dev/null || echo amd64)}"

bash "$ROOT/scripts/build-server.sh"

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
PKG="${STAGE}/easycontrol_${VERSION}_${ARCH}"
mkdir -p "$PKG/DEBIAN" "$PKG/usr/lib/easycontrol" "$PKG/usr/bin" \
  "$PKG/usr/share/applications" "$PKG/usr/share/metainfo" \
  "$PKG/usr/share/icons/hicolor/scalable/apps"

install -m 0755 "$ROOT/dist/easycontrol" "$PKG/usr/lib/easycontrol/easycontrol"
cat > "$PKG/usr/bin/easycontrol" <<'EOF'
#!/bin/sh
# Lanzador: en Wayland necesitamos /dev/uinput. Si el usuario no está en el
# grupo 'input', repetimos con pkexec (ventana gráfica) conservando su HOME y
# su entorno Wayland para que el certificado/token sigan siendo suyos.
BIN=/usr/lib/easycontrol/easycontrol
HELPER="${EASYCONTROL_ROOT_HELPER:-pkexec}"

if [ "$(id -u)" -eq 0 ]; then
  exec "$BIN" "$@"
fi

need_root=0
if [ "${XDG_SESSION_TYPE:-}" = "wayland" ] || [ -n "${WAYLAND_DISPLAY:-}" ]; then
  need_root=1
fi

if [ "$need_root" -eq 1 ] && ! id -nG 2>/dev/null | tr ' ' '\n' | grep -qx input; then
  if ! command -v "$HELPER" >/dev/null 2>&1; then
    echo "EasyControl necesita root para uinput en Wayland." >&2
    echo "Instala policykit-1, añade tu usuario al grupo 'input' o usa" >&2
    echo "EASYCONTROL_ROOT_HELPER=sudo easycontrol --pin 123456" >&2
    exit 1
  fi
  exec "$HELPER" env \
    HOME="${HOME:-/root}" \
    USER="${USER:-$(id -un)}" \
    LOGNAME="${LOGNAME:-${USER:-$(id -un)}}" \
    XDG_SESSION_TYPE="${XDG_SESSION_TYPE:-wayland}" \
    WAYLAND_DISPLAY="${WAYLAND_DISPLAY:-}" \
    XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-}" \
    DISPLAY="${DISPLAY:-}" \
    "$BIN" "$@"
fi

exec "$BIN" "$@"
EOF
chmod 0755 "$PKG/usr/bin/easycontrol"
install -m 0644 "$ROOT/src/server/packaging/easycontrol.desktop" "$PKG/usr/share/applications/easycontrol.desktop"
install -m 0644 "$ROOT/src/server/packaging/org.easycontrol.metainfo.xml" \
  "$PKG/usr/share/metainfo/org.easycontrol.metainfo.xml"
cat > "$PKG/usr/share/icons/hicolor/scalable/apps/easycontrol.svg" <<'EOF'
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <rect x="6" y="6" width="52" height="52" rx="14" fill="#2b6cb0"/>
  <rect x="20" y="16" width="24" height="34" rx="6" fill="#fff"/>
  <circle cx="32" cy="33" r="6" fill="#2b6cb0"/>
</svg>
EOF
cat > "$PKG/DEBIAN/control" <<EOF
Package: easycontrol
Version: ${VERSION}
Section: utils
Priority: optional
Architecture: ${ARCH}
Depends: python3, libx11-6, libxtst6, policykit-1
Maintainer: EasyControl <https://github.com/222H17050/easycontrol>
Description: Control your Linux PC from an Android phone
 EasyControl pairs an Android phone with a Linux PC over the local network
 and lets the phone use the PC touchpad: move the pointer, click, drag,
 scroll, type, use shortcuts and desktop gestures.
EOF

mkdir -p "$ROOT/dist"
dpkg-deb --root-owner-group --build "$PKG" "$ROOT/dist/easycontrol_${VERSION}_${ARCH}.deb"
echo "Paquete: $ROOT/dist/easycontrol_${VERSION}_${ARCH}.deb"
