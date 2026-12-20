#!/usr/bin/env python3
"""Avisa en Discord cuando el juego o el sitio dejan de responder desde afuera.

Los otros avisos de #estado-del-servidor salen del propio servidor: si el equipo se apaga o se
queda sin red, no avisa nadie. Esto corre en GitHub Actions (.github/workflows/monitor.yml).

Algo se da por caido si falla INTENTOS veces seguidas, una por minuto: un reinicio del server
save dura menos. Se avisa una vez al caer y una al volver. Lo que ya se aviso queda en el archivo
de --estado ({"caidos": {"juego": <desde, epoch>}}), que el workflow guarda en la cache.

Sale con 1 cuando detecta una caida nueva, para que GitHub le mande el correo de "run failed" al
dueño; mientras sigue caido sale con 0, o seria un correo cada cinco minutos.

  python3 monitor/vigilar.py                      # prueba y muestra; no avisa ni guarda nada
  python3 monitor/vigilar.py --estado e.json      # ademas avisa con $DISCORD_WEBHOOK
  python3 monitor/vigilar.py --comprobar-webhook  # si el webhook existe, sin escribir en el canal
"""
import argparse
import json
import os
from pathlib import Path
import socket
import ssl
import sys
import time
import urllib.error
import urllib.request

INTENTOS = 5
ESPERA = 60
TIMEOUT = 15
# Con el User-Agent de urllib, Cloudflare corta el pedido.
AGENTE = 'DiscordBot (https://oteraot.com, 1.0)'


def pagina(url):
    """None si responde. Un 4xx es una respuesta; un 530 de Cloudflare es el tunel sin origen."""
    pedido = urllib.request.Request(url, headers={'User-Agent': AGENTE})
    try:
        with urllib.request.urlopen(pedido, timeout=TIMEOUT):
            return None
    except urllib.error.HTTPError as error:
        return f'HTTP {error.code}' if error.code >= 500 else None
    except OSError as error:
        return str(getattr(error, 'reason', error))


def status(host, port):
    """None si el juego contesta el status. Atraviesa todo el camino: playit, el relay y tfs.

    El pedido lleva su largo adelante; la respuesta no: es el XML pelado."""
    pedido = b'\xff\xffinfo'
    try:
        with socket.create_connection((host, port), timeout=TIMEOUT) as conexion:
            conexion.sendall(len(pedido).to_bytes(2, 'little') + pedido)
            respuesta = b''
            while b'<players' not in respuesta:
                parte = conexion.recv(4096)
                if not parte:
                    return f'status: cerro la conexion tras {len(respuesta)} bytes'
                respuesta += parte
    except OSError as error:
        return f'status: {error}'
    return None


def handshake(host, port):
    """None si la entrada al mundo abre TLS. El certificado no importa, solo el camino."""
    contexto = ssl.create_default_context()
    contexto.check_hostname = False
    contexto.verify_mode = ssl.CERT_NONE
    try:
        with socket.create_connection((host, port), timeout=TIMEOUT) as conexion:
            with contexto.wrap_socket(conexion, server_hostname=host):
                return None
    except OSError as error:
        return f'mundo: {error}'


def juego():
    return status('play.oteraot.com', 18494) or handshake('della-vhs.tun.ply.gg', 57706)


SERVICIOS = {
    'juego': ('el juego', juego),
    'sitio': ('el sitio (oteraot.com)', lambda: pagina('https://oteraot.com/')),
    'web': ('el cliente web (jugar.oteraot.com)', lambda: pagina('https://jugar.oteraot.com/')),
}


def probar(ya_caidos):
    """{servicio: error} de lo que esta caido.

    Lo que ya se sabia caido se cree al primer intento; una falla nueva tiene que repetirse."""
    caidos, dudosos = {}, list(SERVICIOS)
    for intento in range(INTENTOS):
        if intento:
            time.sleep(ESPERA)
        errores = {nombre: SERVICIOS[nombre][1]() for nombre in dudosos}
        for nombre, error in errores.items():
            print(f'[{intento + 1}/{INTENTOS}] {nombre}:', error or 'responde', flush=True)
        errores = {nombre: error for nombre, error in errores.items() if error}
        caidos.update({n: e for n, e in errores.items() if n in ya_caidos or intento == INTENTOS - 1})
        dudosos = [nombre for nombre in errores if nombre not in caidos]
        if not dudosos:
            break
    return caidos


def lista(nombres):
    textos = [SERVICIOS[nombre][0] for nombre in SERVICIOS if nombre in nombres]
    return ' y '.join([', '.join(textos[:-1]), textos[-1]] if len(textos) > 1 else textos)


def duracion(segundos):
    minutos = max(1, round(segundos / 60))
    horas, minutos = divmod(minutos, 60)
    if not horas:
        return f'{minutos} min'
    return f'{horas} h {minutos} min' if minutos else f'{horas} h'


def mensajes(antes, caidos, ahora):
    nuevos = [n for n in caidos if n not in antes]
    vueltos = [n for n in antes if n not in caidos]
    textos = []
    if vueltos:
        tiempo = duracion(ahora - min(antes[n] for n in vueltos))
        textos.append(f'Ya responde de nuevo {lista(vueltos)}. La caída duró cerca de {tiempo}.')
    if nuevos:
        textos.append(f'Desde afuera no responde {lista(nuevos)}. Acá avisamos apenas vuelva.')
    return nuevos, textos


def avisar(url, texto):
    """True si salio. Nunca imprime la URL: es la llave del canal, y este log es publico."""
    cuerpo = json.dumps({'content': texto, 'allowed_mentions': {'parse': []}}).encode()
    try:
        pedido = urllib.request.Request(url, data=cuerpo, method='POST', headers={
            'Content-Type': 'application/json', 'User-Agent': AGENTE})
        with urllib.request.urlopen(pedido, timeout=TIMEOUT):
            return True
    except (OSError, ValueError) as error:
        print('::error::Discord no acepto el aviso:', getattr(error, 'code', type(error).__name__))
        return False


def comprobar_webhook(url):
    """GET al webhook: Discord lo describe sin publicar nada."""
    try:
        pedido = urllib.request.Request(url, headers={'User-Agent': AGENTE})
        with urllib.request.urlopen(pedido, timeout=TIMEOUT) as respuesta:
            print('webhook valido:', json.load(respuesta).get('name'))
            return 0
    except (OSError, ValueError) as error:
        print('::error::el secreto DISCORD_WEBHOOK falta o no sirve:',
              getattr(error, 'code', type(error).__name__))
        return 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--estado', type=Path)
    parser.add_argument('--comprobar-webhook', action='store_true')
    args = parser.parse_args(argv)
    webhook = os.environ.get('DISCORD_WEBHOOK', '').strip()
    if args.comprobar_webhook:
        return comprobar_webhook(webhook)

    antes = {}
    if args.estado and args.estado.exists():
        guardado = json.loads(args.estado.read_text())['caidos']
        antes = {nombre: desde for nombre, desde in guardado.items() if nombre in SERVICIOS}
    inicio = int(time.time())
    caidos = probar(antes)
    nuevos, textos = mensajes(antes, caidos, int(time.time()))
    for texto in textos:
        print('aviso:', texto)
    if not args.estado:
        return 1 if caidos else 0
    if not textos:
        return 0
    if not webhook:
        print('::warning::falta el secreto DISCORD_WEBHOOK: no se aviso en Discord')
    elif not avisar(webhook, '\n'.join(textos)):
        return 1  # sin guardar el estado: la proxima corrida lo intenta de nuevo
    args.estado.write_text(json.dumps({'caidos': {n: antes.get(n, inicio) for n in caidos}}))
    return 1 if nuevos else 0


if __name__ == '__main__':
    sys.exit(main())
