# EasyControl

Una app mínima para **controlar tu PC Linux desde el móvil Android** con la
misma pantalla de touchpad de NectarLink. Nada más: sin notificaciones, sin
archivos, sin cámara, sin gamepad, sin ver la pantalla del PC.

## Qué hace la pantalla

- Un dedo: mover el puntero; tap: clic izquierdo; doble tap y arrastrar: drag.
- Dos dedos: scroll; dos dedos tap: clic derecho; pellizco: zoom.
- Tres/cuatro dedos: Buscar, Notificaciones, Task View, mostrar escritorio,
  switcher de apps y cambio de escritorio virtual.
- Botones Left, Middle, Right y Keyboard.
- Campo de texto en vivo (backspaces, Enter) y modificadores Ctrl/Alt/Shift/Win
  para atajos.
- Teclas Esc, Tab, flechas, Home, End, Del, Copy y Paste.
- Dictado por voz con el recognizer de Android.
- Tira de touchpad mientras el teclado está abierto y modo «Solo pad» en horizontal.

## Cómo se conecta

1. Abre `easycontrol` en el PC (Linux, X11). Muestra un código de 6 dígitos y su IP.
2. En el móvil escribe la IP y el código. El teléfono guarda un token y la MAC
   del PC para no volver a escribirlos y poder usar **Wake** (Wake-on-LAN).
3. Conexión cifrada con TLS directa en la red local (puerto 8765).

## Desarrollo

```sh
python3 -m pip install -r requirements.txt
PYTHONPATH=src:src/phone python3 -m unittest discover -s tests -t . -p 'test_*.py' -v
PYTHONPATH=src python3 src/pc/main.py          # ventana del PC
PYTHONPATH=src python3 src/phone/main.py       # UI del móvil en escritorio
```

Para el APK (necesita Docker):

```sh
bash src/phone/build-apk.sh
```

Para el `.deb`:

```sh
bash src/pc/packaging/build-deb.sh
```

## Descargas de prueba desde GitHub Actions

El workflow **Build para pruebas (APK + DEB)** compila ambos artefactos en cada
push a `main`, en pull requests y también manualmente con *Run workflow*.

Entra en `Actions → Build para pruebas (APK + DEB) →` el run que quieras y
descarga los artefactos:

- `easycontrol-deb` → `.deb` para instalar en el PC Linux.
- `easycontrol-apk-debug` → APK debug para instalar en el móvil.

Los artefactos se conservan 14 días. Los tags `v*` además publican una release
con ambos archivos y `SHA256SUMS.txt`.

## Licencia

MIT. Código nuevo escrito para este proyecto.
