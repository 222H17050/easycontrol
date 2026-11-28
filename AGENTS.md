# AGENTS.md

## Alcance y arquitectura
- Reescritura limpia en Python del touchpad de NectarLink: solo puntero/clic/scroll/gestos/teclado; sin notificaciones, archivos, cámara ni visión de la pantalla del PC. Sin Rust/FFI/QML propios.
- `src/common/protocol.py` es la fuente única del protocolo (JSON por línea sobre TLS, puerto 8765). `src/pc` = receptor PySide6 + XTest (**solo X11**); `src/phone` = app Kivy/Android.
- `GESTURES` tiene un orden exacto comprobado por test: cambiarlo rompe la compatibilidad con NectarLink.

## Comandos
```sh
python3 -m pip install -r requirements.txt
PYTHONPATH=src:src/phone python3 -m unittest discover -s tests -t . -p 'test_*.py' -v   # 15 pruebas
PYTHONPATH=src:src/phone python3 -m unittest tests.test_gestures.GestureTests.test_two_finger_scroll -v
PYTHONPATH=src python3 src/pc/main.py
PYTHONPATH=src python3 src/phone/main.py
bash src/pc/packaging/build-deb.sh
bash src/phone/build-apk.sh
```
- Los tests no necesitan Kivy ni PySide6: CI instala solo `cryptography`; `test_gestures.py` corre sin Kivy y añade `src`/`src/phone` a `sys.path` por su cuenta.
- `.deb`: admite overrides `VERSION`, `ARCH`, `DIST` (CI usa `VERSION=0.1.0+<run_number>`). PyInstaller regenera `easycontrol.spec` (ignorado): no editarlo a mano. Requiere `libgl1 libegl1 libx11-6 libxtst6`; el workflow de release instala además `qt6-l10n-tools`.
- APK: buildozer en Docker, dos pasadas; la primera falla a propósito (`|| true`) para poder aceptar las licencias del SDK. Caché en `src/phone/.buildozer-global`. El script copia `src/common/protocol.py` a `src/phone/protocol.py` y lo borra al terminar: no commitearlo (está en `.gitignore`).

## Gotchas específicos
- Android empaqueta solo `src/phone`: `main.py`, `net.py` y `gestures.py` intentan `from common import protocol` y caen a `import protocol`; lo mismo para `config` (`phone.config` vs `config`). Mantener ese doble import al añadir código compartido.
- TLS es trust-on-first-use: el móvil usa `CERT_NONE` y `check_hostname=False`; cualquier cambio de certificados debe tocar ambos lados.
- El PIN de 6 dígitos se regenera por sesión: al rotarlo hay que actualizar `server.pin` (ver `Window.new_code`). Token, MAC y certificado viven en `~/.config/easycontrol` (`token`, `phone-token`, `phone-mac`, `cert.pem`, `key.pem`).
- PC: `main.py` drena las colas del servidor cada 16 ms; sin `DISPLAY` la inyección se desactiva con aviso. `input_linux.py` cambia atajos si `XDG_CURRENT_DESKTOP` contiene `kde` y usa `xdotool` como fallback opcional para caracteres sin keysym (no está en `requirements.txt`).

## CI y releases
- `ci.yml`: tests en push a `main`, PRs y `workflow_dispatch`. `build.yml`: artefactos `.deb` y APK debug (14 días). `release.yml`: tags `v*` publican ambos binarios y `SHA256SUMS.txt`.
