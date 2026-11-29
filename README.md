# EasyControl

Controla un PC Linux **Wayland o X11** desde un móvil Android con la misma
pantalla de touchpad de NectarLink. Nada más: sin notificaciones, archivos,
cámara, gamepad ni ver la pantalla del PC. Todo ocurre en tu red local.

## Qué incluye

- **Servidor Python sin interfaz gráfica**: corre en la terminal o en segundo
  plano, escucha TLS en el puerto `8765`, muestra un menú interactivo y un QR
  de emparejamiento.
- **App Android nativa en Kotlin**: pad táctil, botones de ratón, teclado en
  vivo, atajos, gestos y Wake-on-LAN. La conexión vive en un servicio en primer
  plano, así que sigue controlando el PC aunque salgas de la app. Sin Kivy, sin
  Python en el móvil.
- **Protocolo compartido**: `src/common/protocol.py` es la fuente; los mismos
  vectores se validan en Python y en Kotlin.

## Instalación en el PC

### Forma rápida (instalador)

```sh
curl -fsSL https://raw.githubusercontent.com/222H17050/easycontrol/main/install.sh | bash
```

El instalador detecta `amd64`/`arm64`, descarga el `.deb` de la última release,
verifica su SHA-256 y lo instala con `pkexec`. Para usar `sudo` en vez de
`pkexec`:

```sh
EASYCONTROL_INSTALL_SUDO=1 bash install.sh
```

Sólo verificar sin instalar:

```sh
bash install.sh --check
```

### Desde un paquete `.deb`

```sh
pkexec dpkg -i dist/easycontrol_0.3.0_amd64.deb
```

El paquete instala `/usr/bin/easycontrol`, el binario autocontenido en
`/usr/lib/easycontrol/` y una entrada en el menú de aplicaciones.

### Desde el código (desarrollo)

```sh
cd ~/Development/easycontrol
PYTHONPATH=src .venv/bin/python src/server/main.py --pin 123456
```

## Arrancar el servidor

Tras instalar el `.deb`, basta con:

```sh
easycontrol --pin 123456
```

Si omites `--pin`, se genera uno aleatorio en cada arranque. Otras opciones:

| Opción | Qué hace |
| --- | --- |
| `--pin 123456` | fija el PIN de 6 dígitos |
| `--input auto\|wayland\|x11\|none` | método de inyección (detecta la sesión) |
| `--no-input` | emparejar sin mover el ratón ni teclear |
| `--debug` | imprimir cada evento recibido |
| `--no-menu` | modo silencioso, sin menú interactivo |

Al arrancar se imprimen la IP, el puerto, el PIN y un **QR** con la IP, el
puerto, la huella del certificado y un secreto de emparejamiento de un solo
uso, válido 5 minutos. Debajo del QR están los datos en texto por si la cámara
no lo lee.

### Servidor en segundo plano

Para dejarlo corriendo y poder cerrar la terminal:

```sh
easycontrol start --pin 123456
# ...cierra la terminal, abre otra...
easycontrol connect   # muestra el QR vigente y el estado
easycontrol status    # sólo el estado
easycontrol stop      # detiene el servicio y libera el puerto
```

Sólo puede haber una instancia: si ya está activo, `start` avisa en vez de
fallar con `Address already in use`. El servicio escribe su PID, su log y un
socket de control en `~/.config/easycontrol/`; `connect` habla con ese socket,
así que el QR mostrado siempre es el vigente (se renueva solo cada 5 minutos).
Equivalen al menú: `connect` es la opción 2 y `stop` la opción 8.

### Menú de terminal

Con una TTY aparece este menú; `Ctrl+C` también sale:

```
=== EasyControl ===
  1) Estado      2) Mostrar QR   3) Nuevo QR
  4) Cambiar PIN 5) Rotar token  6) Eventos ON/OFF
  7) Desconectar 8) Salir
```

- **1** muestra PIN, token, huella TLS, IP/puerto, conexión e intentos fallidos.
- **2/3** reimprimen el QR o generan uno nuevo (invalida el anterior).
- **4** cambia el PIN en caliente.
- **5** rota el token: los móviles emparejados tendrán que usar PIN o QR.
- **6** activa o desactiva el volcado de eventos.
- **7** desconecta el móvil actual.
- **8** detiene el servidor y libera el puerto y el dispositivo uinput.

## Instalación en el móvil

Descarga `easycontrol-release.apk` de la release (firmado) e instálalo
(`adb install -r`, o abriendo el APK en el teléfono). La primera pantalla muestra:

- **Dispositivos guardados**: toca una IP para cargarla, o `✕` para borrar ese
  PC (huella y credenciales incluidas).
- **Escanear QR**: abre la cámara, lee el QR del PC y conecta sin teclear nada.
- **Conectar**: con la IP y el PIN de 6 dígitos. La primera vez se guarda un
  token; las siguientes reconectan sin PIN.
- **Encender PC (WoL)**: envía el *magic packet* a la MAC guardada, si la
  tarjeta y la BIOS/UEFI tienen activado Wake-on-LAN.

Una vez conectado, el servicio en primer plano mantiene el TLS y una notificación
discreta; al volver a abrir la app sigues en el pad, sin volver a emparejar. Si
se cae la red, reconecta solo con el token guardado. «Inicio» desconecta y
detiene el servicio a propósito.

La zona de control tiene tres modos: **Solo pad**, **Solo teclas** (teclas
grandes, sin pad) y el panel normal. La fila `Solo pad | Solo teclas | Menú`
queda siempre abajo. En «Menú» están **Ajustes** (sensibilidad del puntero) e
**Inicio**. El teclado en vivo se coloca justo sobre el teclado del sistema.

Un dedo mueve y arrastra; dos dedos hacen scroll, zoom y clic derecho; tres y
cuatro dedos abren Buscar, Notificaciones, Task View, switcher de apps y
escritorios virtuales, con los nombres y el orden de NectarLink.

## Cómo funciona y seguridad

- El protocolo es **un objeto JSON por línea sobre TLS**, puerto `8765`. Los
  mismos vectores se comprueban en `tests/test_protocol.py` y en `ProtocolTest.kt`.
- El emparejamiento puede hacerse con **PIN**, con el **QR autorizado por el
  servidor** o, después, con un **token aleatorio de 64 hexadecimales**.
- El QR no basta con conocer la IP: lleva un secreto de un solo uso que caduca
  a los 5 minutos y la huella del certificado, que el móvil compara con el
  certificado TLS real antes de aceptar.
- TLS es *trust on first use*: el móvil guarda la huella SHA-256 del certificado
  por IP (`certfp:<host>`) y rechaza cambios. Mientras no conozca esa huella,
  no envía el token.
- El servidor compara PIN y token con `hmac.compare_digest` y bloquea un minuto
  tras 5 intentos fallidos, aunque vengan de conexiones distintas.
- En el móvil el token se guarda cifrado con **AES-256-GCM** y una clave no
  exportable de AndroidKeyStore (`token_enc`); en `SharedPreferences` no queda
  token en texto plano.

## Verificación de las descargas

Cada release publica `SHA256SUMS.txt` (y su copia `SHA256SUMS`), firmas GPG
`.asc` para cada archivo y la clave pública `easycontrol-public.asc`. Para
comprobar lo que descargaste:

```sh
# 1) Suma SHA-256 (--ignore-missing porque el fichero incluye varios artefactos)
sha256sum -c SHA256SUMS.txt --ignore-missing

# 2) Importa la clave pública publicada en la release
gpg --import easycontrol-public.asc

# 3) Verifica las firmas detached
gpg --verify easycontrol_0.3.0_amd64.deb.asc easycontrol_0.3.0_amd64.deb
gpg --verify easycontrol-release.apk.asc easycontrol-release.apk
```

El instalador `install.sh` ya comprueba el SHA-256 del `.deb`; la firma GPG es
una capa adicional opcional. En Android, `apksigner verify` se ejecuta en CI
antes de publicar.

## Secretos de GitHub para las releases

El workflow `release.yml` (tag `v*` o ejecución manual) necesita estos secretos
en **Settings → Secrets and variables → Actions → New repository secret**.
No hay valores reales en el repositorio: son todos placeholders.

| Secreto | Contenido |
| --- | --- |
| `KEYSTORE_BASE64` | `base64 -w0 release.jks` del keystore de firma de Android |
| `KEYSTORE_PASSWORD` | contraseña del keystore (`<password-del-keystore>`) |
| `KEY_ALIAS` | alias de la clave (`<alias-de-la-clave>`) |
| `KEY_PASSWORD` | contraseña de esa clave; con el PKCS12 de JDK 17 debe ser **la misma** que `KEYSTORE_PASSWORD` |
| `GPG_PRIVATE_KEY` | clave privada GPG armada y codificada en base64 |
| `GPG_PASSPHRASE` | frase de paso de esa clave GPG |

Generación orientativa (en tu máquina, nunca en el repo):

```sh
# Keystore Android (PKCS12: usa la misma contraseña para store y key)
keytool -genkeypair -v -keystore release.jks -alias <alias-de-la-clave> \
  -keyalg RSA -keysize 2048 -validity 10000
base64 -w0 release.jks        # -> KEYSTORE_BASE64

# Clave GPG
gpg --full-generate-key
gpg --armor --export-secret-keys <ID-DE-TU-CLAVE> | base64 -w0   # -> GPG_PRIVATE_KEY
```

Si los secretos no están configurados, el workflow falla con un mensaje claro
en lugar de publicar artefactos sin firmar. Los builds locales siguen
funcionando sin ellos: `scripts/build-apk.sh` genera el debug y
`scripts/build-apk-release.sh` genera un release sin firmar si no hay variables
de entorno de firma.

## Wayland y permisos

En Wayland se usa `input_wayland.py`: crea un teclado/ratón virtual con
`evdev.UInput`, así que el compositor lo ve como hardware y funciona en **todo
el escritorio**, no sólo en XWayland. Necesita `/dev/uinput`.

El lanzador del `.deb` detecta la sesión Wayland y, si tu usuario no está en el
grupo `input`, vuelve a ejecutar el servidor con **`pkexec`** (ventana gráfica
de autorización) conservando tu `HOME`, `USER` y variables Wayland, para que el
certificado y el token sigan guardados en tu configuración y no en `/root`.
Si prefieres `sudo`:

```sh
EASYCONTROL_ROOT_HELPER=sudo easycontrol --pin 123456
```

También puedes evitar la elevación añadiendo tu usuario al grupo `input`, o
instalar el paquete y ejecutar el binario como root. En X11 se usa XTest como
fallback (`libxtst6`).

El texto ASCII se teclea con uinput; los caracteres fuera del teclado se pegan
con `wl-copy` + Ctrl+V, así que `wl-clipboard` es recomendable en Wayland.

## Compilación y pruebas

```sh
bash scripts/test.sh               # unittest + pruebas JVM de Kotlin
bash scripts/build-server.sh       # dist/easycontrol (PyInstaller onefile)
bash scripts/build-deb.sh          # dist/easycontrol_<versión>_<arch>.deb
bash scripts/build-apk.sh          # dist/easycontrol-debug.apk
bash scripts/build-apk-release.sh  # dist/easycontrol-release.apk (firmado si hay env)
```

Requisitos: Python 3 con `cryptography`, `evdev`, `python-xlib`, `segno` (el QR
en terminal) y `pyinstaller`; JDK 17 y Android SDK (`ANDROID_HOME` o
`~/Android/Sdk`). El wrapper de Gradle está incluido: no hacen falta Docker ni
Gradle instalados globalmente.

`tests/test_server.py` levanta TLS real en el puerto `8765`: detén el servidor
antes de correr los tests. Sólo puede haber una instancia: si el puerto ya está
ocupado, el servidor avisa «ya hay otra instancia usando el puerto 8765» y
termina con código 1, sin traceback. Cierra la otra terminal (opción 8 «Salir»)
antes de iniciarlo de nuevo.

## CI y releases

- `ci.yml`: tests en push a `main`, PRs y ejecución manual.
- `build.yml`: artefactos de prueba `.deb` y APK debug en push/PR/manual.
- `release.yml`: con un tag `v*` o `workflow_dispatch` compila el `.deb` y el
  APK release, verifica `apksigner`, firma todo con GPG, comprueba cada firma
  con `gpg --verify` y publica en el Release: `.deb`, `.apk`, `SHA256SUMS`,
  `SHA256SUMS.txt`, `easycontrol-public.asc` y los `.asc` de cada archivo. La
  versión se toma del tag (por ejemplo, `v0.3.0` → `0.3.0`).

## Licencia

MIT. Código nuevo escrito para este proyecto.
