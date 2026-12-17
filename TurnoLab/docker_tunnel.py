"""Publish the existing Docker agenda without starting another Python server."""
import json
import re
import subprocess
import threading
from urllib.request import urlopen
from mobile import tunnel

LOCAL = 'http://127.0.0.1:18091'


def snapshot(origin):
    with urlopen(origin + '/', timeout=8) as page:
        html = page.read()
    if b'Agenda de turnos' not in html:
        raise ValueError('No se reconoce la página de TurnoLab.')
    with urlopen(origin + '/api/laboratorios', timeout=8) as api:
        spaces = json.load(api)
    return html, sorted((space['id'], space['ruta']) for space in spaces)


def verify(origin, stop):
    attempts = 0
    while not stop.is_set():
        try:
            if snapshot(origin) == snapshot(LOCAL) and not stop.is_set():
                print('Agenda de Docker verificada. Liga para celular:', origin, flush=True)
                return
        except (OSError, ValueError, KeyError, TypeError):
            pass
        attempts += 1
        if attempts == 4:
            print('Sin acceso público. Revisa la salida al puerto 7844 o cambia de red. Reintentando...', flush=True)
        stop.wait(min(15, attempts * 2))


def main():
    snapshot(LOCAL)
    print('La agenda de Docker quedará accesible por Internet. Comparte la liga solo con quienes deban entrar.')
    print('Para cerrar el túnel pulsa Ctrl+C. Docker y sus reservas se conservan.', flush=True)
    stop = threading.Event()
    command = [tunnel(), 'tunnel', '--no-autoupdate', '--protocol', 'auto', '--url', LOCAL]
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)) as proc:
        try:
            checking = False
            for line in proc.stdout:
                match = re.search(rb'https://[a-z0-9-]+\.trycloudflare\.com', line)
                if match and not checking:
                    checking = True
                    print('Comprobando la página y las agendas de Docker...', flush=True)
                    threading.Thread(target=verify, args=(match[0].decode(), stop), daemon=True).start()
                elif b'ERR' in line and not match:
                    print(line.decode(errors='replace').strip(), flush=True)
        except KeyboardInterrupt:
            pass
        finally:
            stop.set()
            proc.terminate()


if __name__ == '__main__':
    main()
