# AGENTS.md

## Arquitectura
- Servidor Python **sin GUI** en `src/server`: `main.py` (CLI en terminal), `server.py` (TLS + PIN + token), `input_wayland.py` (uinput, nativo en Wayland) y `input_linux.py` (XTest como fallback X11). PySide6/Kivy ya no existen en el repo.
- App Android nativa en Kotlin, `src/android` (Gradle wrapper 8.14, AGP 8.11.1, Kotlin 2.2.20, minSdk 26). `Gestures.kt` es Kotlin puro —sin clases Android— y reprodujo la máquina de gestos de NectarLink.
- `src/common/protocol.py` es la fuente del protocolo (JSON por línea, TLS, puerto 8765). `src/common/protocol_vectors.jsonl` se valida en Python y en Kotlin: cualquier mensaje nuevo debe actualizar `Protocol.kt` y ese fichero.

## Comandos
```sh
PYTHONPATH=src .venv/bin/python src/server/main.py [--pin 123456] [--input auto|wayland|x11|none] [--debug] [--no-menu]
PYTHONPATH=src python3 -m unittest discover -s tests -t . -p 'test_*.py' -v
bash scripts/test.sh          # lo anterior + (cd src/android && ./gradlew test)
bash scripts/build-server.sh  # dist/easycontrol (PyInstaller onefile)
bash scripts/build-deb.sh     # dist/easycontrol_<version>_<arch>.deb
bash scripts/build-apk.sh     # dist/easycontrol-debug.apk
```
- `tests/test_server.py` levanta un TLS real en 8765 y comprueba emparejamiento y despacho: no necesita móvil, pero ocupa ese puerto.
- Con TTY, `main.py` abre un menú (estado, mostrar/nuevo QR, cambiar PIN, rotar token, eventos ON/OFF, desconectar, salir). Todo pasa por una cola y **sólo el bucle principal imprime**, para que los avisos de los hilos no rompan el prompt. Sin TTY o con `--no-menu` queda en modo silencioso.
- `--input auto` elige uinput si `XDG_SESSION_TYPE=wayland`, si no XTest. `--no-input` desactiva la inyección a propósito; en Wayland no hace falta `DISPLAY`.
- Los scripts escriben `src/android/local.properties` desde `$ANDROID_HOME` o `~/Android/Sdk`; no se commitea. Gradle usa JDK 17 (fijado en `~/.gradle/gradle.properties`). No se necesita Docker.

## Gotchas
- Para probar con el móvil, el PC debe aceptar TCP 8765 en la LAN: `pkexec ufw allow from 192.168.0.0/16 to any port 8765 proto tcp`. Sin esa regla el móvil hace ping pero el TCP da `ETIMEDOUT`.
- `RemoteClient` tiene hilos lector y emisor propios con un número de generación: un lector viejo no debe pisar el estado al reconectar, y **nunca se escribe en el socket desde el hilo de la UI** (`NetworkOnMainThreadException`). El `soTimeout` sólo vale para el handshake; después se pone a 0 o la conexión muere a los 5 s sin tráfico.
- En **Wayland** se usa `input_wayland.py`: crea un teclado/ratón virtual con `evdev.UInput` (`/dev/uinput`, grupo `input`), así que el compositor lo ve como hardware y sirve para **todo el escritorio**, no solo XWayland. `move()` envía `REL_X/REL_Y` relativos (XTest, en cambio, espera coordenadas absolutas: ahí hay que sumar el delta al puntero con `query_pointer()`).
- El texto ASCII se teclea con uinput y los caracteres fuera del teclado se pegan con `wl-copy` + Ctrl+V; por eso `wl-clipboard` es dependencia en Wayland. Las capacidades del UInput son una lista curada de `NAMED_KEYS`/`CHAR_KEYS`: pasar todos los `ev.KEY` da `EINVAL`.
- La app usa `windowSoftInputMode="adjustNothing"` y un `OnApplyWindowInsetsListener` en `#root` que suma la altura del IME como padding inferior; así el campo de texto queda justo sobre el teclado y ningún botón se tapa. No hace falta AndroidX (`WindowInsets.Type.ime()` con fallback a `systemWindowInsetBottom`). No hay botón de dictado ni permiso `RECORD_AUDIO`.
- En `padPanel` la fila `Solo pad | Solo teclas | Menú` es siempre el último hijo (fija). «Ajustes» e «Inicio» son items de un `PopupMenu`. «Solo teclas» cambia `layoutParams` de `modsRow`/`keysRow`/`extraRow` a `height=0, weight=1` y sus botones a `MATCH_PARENT`; hay que restaurar `WRAP_CONTENT/weight=0` al salir. El pad debe seguir visible con `weight=1` en modo Ajustes, si no la fila fija sube al top.
- TLS es trust-on-first-use: el móvil usa `CERT_NONE`/`check_hostname=false` pero guarda `certfp:<host>` (SHA-256 del certificado) y rechaza cambios; sin huella conocida exige PIN/QR y no envía el token. El servidor compara PIN/token con `hmac.compare_digest` y bloquea 5 intentos fallidos en 60 s (`MAX_AUTH_ATTEMPTS`/`AUTH_WINDOW_SECONDS`). Cualquier cambio de certificados debe tocar ambos lados.
- Emparejamiento por QR: `ControlServer` genera `secrets.token_urlsafe(18)` con TTL de 300 s (`QR_TTL_SECONDS`) y `segno` lo dibuja en la terminal; el payload JSON es `{"h":IP,"p":8765,"s":secreto,"f":huella}`. El móvil usa `ScanActivity` (cámara + ZXing `core:3.5.3`, permiso `CAMERA` en runtime) y envía `Protocol.pairQr(secret)`; `_use_qr()` es de un solo uso y `_serve` imprime uno nuevo al caducar/consumirse. La huella del QR se compara con el certificado real antes de aceptar. `MainActivity` tiene un *hook* sólo `BuildConfig.DEBUG` (`--es qr '<payload>'`) para simular el escaneo con adb; no está en releases.
- Estado local: PC `~/.config/easycontrol/{cert.pem,key.pem,token}`; móvil `SharedPreferences("easycontrol")` con `token_enc` (AES-256-GCM con clave en AndroidKeyStore, alias `easycontrol_token`; `token` plano se migra al arrancar), `mac`, `host` (última IP), `hosts` (PCs guardados), `certfp:<host>` y `sensitivity`. El PIN se rota desde la opción 4 del menú de terminal (`server.pin`); rotar el token (opción 5) desempareja los móviles. No hay botón global de «Borrar emparejamiento»: cada dispositivo de la lista tiene su `✕`, que llama a `client.forget(host)` y borra huella y credenciales.
- `GESTURES` tiene un orden fijado por test (compatibilidad NectarLink). Los umbrales de `Gestures.kt` están en píxeles de referencia y se escalan por `2.625 / density`; no cambiarlos sin actualizar los tests JVM.
- CI: `ci.yml` (tests), `build.yml` (artefactos en push/PR/manual), `release.yml` (tags `v*` o `workflow_dispatch` → `.deb` + APK release firmados, `SHA256SUMS(.txt)`, clave pública GPG y `.asc`; versión del `.deb` tomada del tag).
- Firma Android: `build.gradle.kts` crea `signingConfigs["release"]` sólo si están `KEYSTORE_FILE`/`KEYSTORE_PASSWORD`/`KEY_ALIAS`/`KEY_PASSWORD`; sin ellos el build local sigue funcionando sin firmar. `scripts/build-apk-release.sh` copia `app-release.apk` a `dist/easycontrol-release.apk`. CI decodifica `KEYSTORE_BASE64` a `$RUNNER_TEMP`, verifica con `apksigner` y borra el `.jks` con `if: always()`.
- Firma Linux: `release.yml` importa `GPG_PRIVATE_KEY` (base64 o armadura) con `GPG_PASSPHRASE`, genera `easycontrol-public.asc`, firma cada artefacto con `gpg --detach-sign --armor` y verifica con `gpg --verify`. `.gitignore` cubre `*.jks`, `*.keystore`, `keystore.properties`, `*.asc`, `*.gpg`, `*.pgp`.
