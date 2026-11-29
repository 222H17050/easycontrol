#!/usr/bin/env bash
# APK debug de la app Kotlin, compilada en local con Gradle + SDK de Android.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SDK="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-$HOME/Android/Sdk}}"
if [ ! -d "$SDK" ]; then
  echo "SDK de Android no encontrado en $SDK (define ANDROID_HOME)" >&2
  exit 1
fi
printf 'sdk.dir=%s\n' "$SDK" > "$ROOT/src/android/local.properties"

cd "$ROOT/src/android"
./gradlew assembleDebug

APK="$(find app/build/outputs/apk/debug -maxdepth 1 -name '*.apk' -print -quit)"
mkdir -p "$ROOT/dist"
cp "$APK" "$ROOT/dist/easycontrol-debug.apk"
echo "APK: $ROOT/dist/easycontrol-debug.apk"
