#!/usr/bin/env python3
"""Prueba de monitor/vigilar.py contra servidores locales: un sitio, un juego y un Discord falsos.

Uso: python3 tests/monitor_test.py
"""
import contextlib
import http.server
import importlib.util
import io
import json
import os
from pathlib import Path
import socketserver
import tempfile
import threading

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('vigilar', ROOT / 'monitor/vigilar.py')
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)

sitio, discord = {'codigo': 200}, {'codigo': 204, 'recibido': []}
tfs = {'respuesta': b'<?xml version="1.0"?><tsqp><players online="0"/></tsqp>'}


class Sitio(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(sitio['codigo'])
        self.end_headers()

    def do_POST(self):
        cuerpo = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        if discord['codigo'] < 300:
            discord['recibido'].append(cuerpo)
        self.send_response(discord['codigo'])
        self.end_headers()

    def log_message(self, *_):
        pass


class Juego(socketserver.BaseRequestHandler):
    def handle(self):
        assert self.request.recv(64) == b'\x06\x00\xff\xffinfo'
        self.request.sendall(tfs['respuesta'])  # sin largo adelante, como tfs


def servir(clase, manejador):
    servidor = clase(('127.0.0.1', 0), manejador)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    return servidor.server_address[1]


def check(condicion, que):
    if not condicion:
        raise SystemExit('FALLA: ' + que)
    print('ok  ', que)


web = servir(http.server.ThreadingHTTPServer, Sitio)
mundo = servir(socketserver.ThreadingTCPServer, Juego)
SECRETO = f'http://127.0.0.1:{web}/api/webhooks/1/token-secreto'
os.environ['DISCORD_WEBHOOK'] = SECRETO
v.SERVICIOS = {
    'juego': ('el juego', lambda: v.status('127.0.0.1', mundo)),
    'sitio': ('el sitio', lambda: v.pagina(f'http://127.0.0.1:{web}/')),
}
esperas = []
v.time.sleep = esperas.append
estado = Path(tempfile.mkdtemp()) / 'estado.json'


def correr(*args):
    """(codigo de salida, avisos que llegaron a Discord, cuantas esperas hizo)"""
    discord['recibido'].clear()
    esperas.clear()
    salida = io.StringIO()
    with contextlib.redirect_stdout(salida):
        codigo = v.main(list(args))
    check('token-secreto' not in salida.getvalue(), '  el log no lleva el webhook')
    return codigo, [m['content'] for m in discord['recibido']], len(esperas)


E = ('--estado', str(estado))
check(correr(*E) == (0, [], 0) and not estado.exists(), 'todo arriba: ni avisa, ni espera, ni guarda')

sitio['codigo'] = 403
check(correr(*E) == (0, [], 0), 'un 4xx es una respuesta, no una caida')

sitio['codigo'] = 530
v.time.sleep = lambda s: (esperas.append(s), sitio.update(codigo=200))
check(correr(*E) == (0, [], 1), 'una falla que se va en un minuto no se avisa')
v.time.sleep = esperas.append

sitio['codigo'], tfs['respuesta'] = 530, b''
check(correr() == (1, [], 4) and not estado.exists(), 'sin --estado muestra la caida y no avisa')

discord['codigo'] = 500
check(correr(*E)[:2] == (1, []) and not estado.exists(), 'si Discord falla no se da por avisado')
discord['codigo'] = 204

codigo, avisos, n = correr(*E)
check((codigo, n) == (1, 4) and avisos == [
    'Desde afuera no responde el juego y el sitio. Acá avisamos apenas vuelva.'], 'caida nueva: un aviso y sale con 1')
check(discord['recibido'][0]['allowed_mentions'] == {'parse': []}, 'el aviso no puede mencionar a nadie')
check(correr(*E) == (0, [], 0), 'mientras sigue caido no repite ni espera')

tfs['respuesta'] = b'<players online="0"/>'
guardado = json.loads(estado.read_text())
guardado['caidos'] = {n: t - 36 * 3600 for n, t in guardado['caidos'].items()}
estado.write_text(json.dumps(guardado))
check(correr(*E)[:2] == (0, ['Ya responde de nuevo el juego. La caída duró cerca de 36 h.']), 'vuelve uno solo')
check(list(json.loads(estado.read_text())['caidos']) == ['sitio'], 'el otro sigue anotado')

sitio['codigo'], tfs['respuesta'] = 200, b''
codigo, avisos, _ = correr(*E)
check(codigo == 1 and avisos == ['Ya responde de nuevo el sitio. La caída duró cerca de 36 h.\n'
                                 'Desde afuera no responde el juego. Acá avisamos apenas vuelva.'], 'uno vuelve y otro cae')

tfs['respuesta'] = b'<players online="0"/>'
del os.environ['DISCORD_WEBHOOK']
check(correr(*E)[:2] == (0, []) and json.loads(estado.read_text()) == {'caidos': {}}, 'sin secreto sigue sin romperse')
check(correr('--comprobar-webhook')[0] == 1, '--comprobar-webhook falla si falta el secreto')
print('todo bien')
