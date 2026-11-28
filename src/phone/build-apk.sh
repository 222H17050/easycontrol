#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Copia el protocolo compartido al root del APK y compila el debug con buildozer.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"
cp ../common/protocol.py ./protocol.py
trap 'rm -f protocol.py' EXIT

docker run --rm -v "$PWD":/home/user/hostcwd \
  -u "$(id -u):$(id -g)" kivy/buildozer android debug
