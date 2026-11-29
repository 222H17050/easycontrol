#!/usr/bin/env bash
# APK de release: se firma sólo si KEYSTORE_FILE/PASSWORD/KEY_ALIAS/KEY_PASSWORD
# están definidos. En local sin esas variables genera un APK sin firmar.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SDK="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-$HOME/Android/Sdk}}"
if [ ! -d "$SDK" ]; then
  echo "SDK de Android no encontrado en $SDK (define ANDROID_HOME)" >&2
  exit 1
fi
printf 'sdk.dir=%s\n' "$SDK" > "$ROOT/src/android/local.properties"

cd "$ROOT/src/android"
./gradlew :app:assembleRelease

APK="$(find app/build/outputs/apk/release -maxdepth 1 -name '*.apk' -print -quit)"
if [ -z "$APK" ]; then
  echo "No se generó el APK de release" >&2
  exit 1
fi
mkdir -p "$ROOT/dist"
cp "$APK" "$ROOT/dist/easycontrol-release.apk"
echo "APK: $ROOT/dist/easycontrol-release.apk"
