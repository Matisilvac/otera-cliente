# Cliente de Otera

El cliente para jugar en **[oteraot.com](https://oteraot.com)**, un servidor de
Tibia 8.6 con el mapa real.

Este repositorio publica las descargas y compila los binarios nativos: el juego y el actualizador.

## Bajarlo

| Sistema | Descarga |
|---|---|
| Windows (64 bits) | [otera-windows.zip](https://github.com/Matisilvac/otera-cliente/releases/latest/download/otera-windows.zip) |
| macOS (Apple Silicon) | [otera-macos.zip](https://github.com/Matisilvac/otera-cliente/releases/latest/download/otera-macos.zip) |
| Linux (x86-64) | [otera-linux.tar.gz](https://github.com/Matisilvac/otera-cliente/releases/latest/download/otera-linux.tar.gz) |

Se descomprime y se abre. No hay instalador. Trae los graficos adentro, el
servidor ya cargado y el mapa entero descubierto en el minimapa.

Se entra con la misma cuenta y contrasena de [oteraot.com](https://oteraot.com).

La primera vez el sistema avisa que el programa viene de internet, porque no
esta firmado:

- **Windows**: Mas informacion -> Ejecutar de todas formas.
- **macOS**: `xattr -dr com.apple.quarantine <la carpeta Otera>` en la Terminal.
  `Otera.app` tiene que quedar junto a `data/`, `modules/` e `init.lua`: el
  cliente busca sus archivos al lado de la app.
- **Linux**: `chmod +x Otera` si hace falta.

## Que es

[OTClient](https://github.com/opentibiabr/otclient) 4.1 sin modificaciones al
binario, con:

- el set de graficos de 8.60 extendido, que el mapa real necesita;
- `minimap.otmm` con el mundo entero ya descubierto;
- el servidor precargado, asi el login solo pide cuenta y contrasena;
- los modulos propios del servidor (market sobre protocolo 8.60, barra de
  aliento de la sala de entrenamiento);
- sin cavebot, sin tienda y sin los paneles que dependen de servicios de
  Tibia 12 que este servidor no tiene.

Desde Otera 1.9.0 los tres binarios se compilan desde el
[tag 4.1](https://github.com/opentibiabr/otclient/releases/tag/4.1) de opentibiabr
con un parche chico de autowalk, [`client/patches/otclient-4.1-autowalk.patch`](client/patches/otclient-4.1-autowalk.patch).
Windows y Linux los compila el workflow
[`client-native.yml`](.github/workflows/client-native.yml) de este repo, que
deja `native-build.json` con el commit de origen, el hash del parche y el SHA256
del ejecutable; el empaquetador del servidor verifica eso antes de aceptar cada
binario. El de macOS se compila localmente desde el mismo tag y parche.

## Actualizaciones

Desde Otera 1.10.0 el cliente se actualiza solo, ejecutable incluido: al abrirlo
baja lo que cambio, se cierra, se reemplaza y vuelve a abrirse. Lo hace
`bin/otera-updater`, cuyo codigo esta en [`client/native/updater`](client/native/updater):

- cada release lleva `otera-release.json`, firmado con ECDSA P-256; la clave
  publica ([`client/firma-actualizaciones.pub.pem`](client/firma-actualizaciones.pub.pem))
  va compilada en el actualizador, que rechaza cualquier release que no este
  firmado con ella;
- solo se baja lo que cambio, con HTTP Range sobre los `otera-pack-*.bin` de
  este y de releases anteriores (por eso no se borran releases viejos);
- los archivos se reemplazan con copia de respaldo y journal: si algo falla,
  vuelve la version anterior.

El workflow [`client-updater.yml`](.github/workflows/client-updater.yml) lo
compila para Windows y Linux y corre ahi [`tests/client_updater.py`](tests/client_updater.py),
las pruebas de punta a punta contra un servidor HTTPS local.

## Chat de voz

`bin/otera-voice` es el ayudante del chat de voz, con el codigo en
[`client/native/voice`](client/native/voice). El cliente lo lanza al entrar al juego
y le habla por un websocket en 127.0.0.1. El ayudante captura el microfono, cancela
el eco, detecta cuando hablas, comprime con Opus y manda la voz cifrada
(ChaCha20-Poly1305) por UDP al servidor, que la reparte a tu party y a los que estan
cerca. El microfono solo se abre cuando alguien te puede oir. En macOS va como
`bin/Otera Voz.app`, para que el sistema pida el permiso de microfono a su nombre.

El workflow [`client-voice.yml`](.github/workflows/client-voice.yml) lo compila para
Windows y Linux y corre [`tests/client_voice.py`](tests/client_voice.py).

## Monitor

El workflow [`monitor.yml`](.github/workflows/monitor.yml) corre
[`monitor/vigilar.py`](monitor/vigilar.py) cada cinco minutos: mira desde afuera si
responden el juego y el sitio, y avisa en el Discord de Otera cuando algo lleva unos
cuatro minutos caido y cuando vuelve. Necesita el secreto `DISCORD_WEBHOOK` del repo.

## Licencias

OTClient es MIT (ver el repositorio de upstream). El actualizador trae las
licencias de lo que lleva adentro (IXWebSocket, mbedTLS, zlib, nlohmann-json) en
`bin/otera-updater-licenses.txt`, y el ayudante de voz las suyas (miniaudio, Opus,
speexdsp, mbedTLS, IXWebSocket, nlohmann-json) en `bin/otera-voice-licenses.txt`.
Los archivos de graficos
(`Tibia.spr`, `Tibia.dat`) son propiedad de CipSoft GmbH y no estan cubiertos
por esa licencia: se incluyen para poder jugar, como hace cualquier cliente de
Open Tibia. Otera no tiene relacion con CipSoft.
