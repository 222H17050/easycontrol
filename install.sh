#!/usr/bin/env bash
# Instalador de EasyControl para Linux (Debian/Ubuntu y derivados).
# Uso:
#   curl -fsSL https://raw.githubusercontent.com/222H17050/easycontrol/main/install.sh | bash
#   bash install.sh dist/easycontrol_0.2.0_amd64.deb
#   bash install.sh --check dist/easycontrol_0.2.0_amd64.deb
set -euo pipefail

REPO="222H17050/easycontrol"
BASE="https://github.com/${REPO}"
CHECK_ONLY=0
LOCAL_DEB=""

usage() {
    cat <<EOF
Instala el servidor de EasyControl en el PC.

Uso:
  curl -fsSL ${BASE}/raw/main/install.sh | bash
  bash install.sh [--check] [archivo.deb]

Opciones:
  --check     Sólo descarga/verifica, no instala.
  -h, --help  Muestra esta ayuda.

Variables:
  EASYCONTROL_INSTALL_SUDO=1   Usa 'sudo' en lugar de 'pkexec' para instalar.
EOF
}

while [ $# -gt 0 ]; do
    case "$1" in
        --check) CHECK_ONLY=1; shift ;;
        -h|--help) usage; exit 0 ;;
        *.deb) LOCAL_DEB="$1"; shift ;;
        *) echo "Argumento desconocido: $1" >&2; usage >&2; exit 2 ;;
    esac
done

detect_arch() {
    if command -v dpkg >/dev/null 2>&1; then
        dpkg --print-architecture
        return
    fi
    case "$(uname -m)" in
        x86_64|amd64) echo amd64 ;;
        aarch64|arm64) echo arm64 ;;
        *) echo unsupported ;;
    esac
}

ARCH="$(detect_arch)"
case "$ARCH" in
    amd64|arm64) ;;
    *) echo "Arquitectura no soportada: $ARCH (se necesita amd64 o arm64)" >&2; exit 1 ;;
esac

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

if [ -n "$LOCAL_DEB" ]; then
    [ -f "$LOCAL_DEB" ] || { echo "No existe $LOCAL_DEB" >&2; exit 1; }
    FILE="$(basename "$LOCAL_DEB")"
    cp "$LOCAL_DEB" "$TMP/$FILE"
    SUMS="$(dirname "$LOCAL_DEB")/SHA256SUMS.txt"
    [ -f "$SUMS" ] && cp "$SUMS" "$TMP/SHA256SUMS.txt"
else
    command -v curl >/dev/null 2>&1 || { echo "Hace falta curl" >&2; exit 1; }
    TAG="$(curl -fsSL "${BASE}/releases/latest" -o /dev/null -w '%{url_effective}' \
        | sed 's#.*/tag/##')"
    [ -n "$TAG" ] || { echo "No se pudo averiguar la última release" >&2; exit 1; }
    VERSION="${TAG#v}"
    FILE="easycontrol_${VERSION}_${ARCH}.deb"
    echo "Descargando $FILE ($TAG)..."
    curl -fL --retry 3 "${BASE}/releases/download/${TAG}/${FILE}" -o "$TMP/$FILE"
    curl -fL --retry 3 "${BASE}/releases/download/${TAG}/SHA256SUMS.txt" \
        -o "$TMP/SHA256SUMS.txt" || echo "Aviso: la release no trae SHA256SUMS.txt" >&2
fi

if [ -f "$TMP/SHA256SUMS.txt" ]; then
    echo "Verificando SHA-256..."
    (cd "$TMP" && grep -F "$FILE" SHA256SUMS.txt | sed "s/  .*/  $FILE/" | sha256sum -c -)
else
    echo "Aviso: sin SHA256SUMS.txt; no se pudo verificar la descarga" >&2
fi

if [ "$CHECK_ONLY" -eq 1 ]; then
    echo "Verificado: $TMP/$FILE"
    exit 0
fi

if [ "$(id -u)" -eq 0 ]; then
    dpkg -i "$TMP/$FILE"
elif [ "${EASYCONTROL_INSTALL_SUDO:-0}" = "1" ]; then
    command -v sudo >/dev/null 2>&1 || { echo "No hay sudo" >&2; exit 1; }
    sudo dpkg -i "$TMP/$FILE"
elif command -v pkexec >/dev/null 2>&1; then
    pkexec dpkg -i "$TMP/$FILE"
elif command -v sudo >/dev/null 2>&1; then
    echo "pkexec no está disponible; se usará sudo (pedirá contraseña)" >&2
    sudo dpkg -i "$TMP/$FILE"
else
    echo "Sin pkexec ni sudo: ejecuta 'dpkg -i $TMP/$FILE' como root" >&2
    exit 1
fi

echo
echo "Listo. Arranca el servidor con:"
echo "  easycontrol --pin 123456"
echo "Si KDE pide permisos en Wayland, el lanzador los solicita con pkexec."
