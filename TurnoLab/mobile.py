"""Temporary mobile lab. Never opens the desktop database or the mail account."""
import os, sys, secrets, subprocess, threading, re, webbrowser, tempfile, hashlib, shutil
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit
import server

def public_server(path,host='127.0.0.1'):
    for key in list(os.environ):
        if key.startswith('TURNOLAB_SMTP_'):
            del os.environ[key]
    os.environ['TURNOLAB_DEMO']='1'
    http=server.create_server(host,0,path)
    seed(path)
    return protect_demo(http,host)

def seed(path):
    user=dict(nombre='Responsable Dental Sonrisa',correo='titular@example.test',password=secrets.token_urlsafe(32))
    server.create_account(path,user)
    token,_=server.sign_in(path,user)
    owner=server.current_account(path,token)
    space=server.create_space(path,dict(nombre='Dental Sonrisa',ruta='dental-sonrisa',color='#007766',
        proposito='Consulta dental',direccion='Prueba de aula. Usa datos ficticios.',instrucciones='Ejemplo sin cita real.'),owner)
    for name in ['Dra. Ana Ríos','Dr. Luis Pérez']:
        server.add_doctor(path,dict(laboratorio=space['id'],nombre=name,especialidad='Odontología general'),owner)
def protect_demo(http,host):
    class Mobile(http.RequestHandlerClass):
        def log_message(self,*args): pass
        def send_header(self,k,v):
            if host=='127.0.0.1' and k.lower()=='set-cookie': v+='; Secure'
            super().send_header(k,v)
        def do_GET(self):
            if urlsplit(self.path).path.startswith('/api/google/') and (host!='127.0.0.1' or not server.google_access.web_client(self.headers.get('Host'))[0]):
                return self.send_json(200,dict(google=False,correo=False))
            super().do_GET()
        def safe_origin(self):
            return self.headers.get('Origin')==('https://' if host=='127.0.0.1' else 'http://')+self.headers.get('Host','')
        def do_POST(self):
            if not self.safe_origin(): return self.send_error(403)
            super().do_POST()
        def do_DELETE(self):
            if not self.safe_origin(): return self.send_error(403)
            super().do_DELETE()
    http.RequestHandlerClass=Mobile
    return http

def tunnel():
    exe=shutil.which('cloudflared') or os.getenv('TURNOLAB_TUNNEL')
    if exe: return exe
    dest=Path(os.environ['LOCALAPPDATA'])/'TurnoLab'/'cloudflared.exe'
    dest.parent.mkdir(parents=True,exist_ok=True)
    digest='d0e5ea55d46d0d28e5b55029f5a960b08751594634eb75e43652aeeb0082bcba'
    if dest.exists() and hashlib.sha256(dest.read_bytes()).hexdigest()==digest: return str(dest)
    print('Descargando el conector oficial de Cloudflare para Windows x64...')
    data=urlopen('https://github.com/cloudflare/cloudflared/releases/download/2026.12.0/cloudflared-windows-amd64.exe',timeout=60).read()
    if hashlib.sha256(data).hexdigest()!=digest:raise ValueError('Descarga no verificada')
    dest.write_bytes(data)
    return str(dest)

def announce_when_ready(origin, stop, open_browser):
    url=origin+'/dental-sonrisa'
    attempts=0
    while not stop.is_set():
        try:
            with urlopen(url,timeout=6) as response:
                ready=response.status==200 and b'Agenda de turnos' in response.read()
            if ready and not stop.is_set():
                print('Liga para celular:',url,flush=True)
                print('Crea tu propio espacio en',origin,flush=True)
                if open_browser: webbrowser.open(url)
                return
        except OSError:
            pass
        attempts+=1
        if attempts==5:
            print('Sin conexión pública todavía. Prueba otra red que permita el puerto 7844 o usa Probar en WiFi.cmd. Se seguirá intentando.',flush=True)
        stop.wait(min(15,attempts*2))

if __name__=='__main__':
    if '--wifi' in sys.argv:
        import socket,ipaddress
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
            sock.connect(('192.0.2.1',80))
            host=sock.getsockname()[0]
        if not ipaddress.ip_address(host).is_private:sys.exit('Conecta la computadora a una red privada.')
        with tempfile.TemporaryDirectory() as d, public_server(Path(d)/'wifi.db',host) as http:
            url=f'http://{host}:{http.server_port}'
            print('Prueba Wi-Fi temporal. Usa solo datos ficticios. No uses contraseñas reales.',flush=True)
            print('Liga móvil:',url+'/dental-sonrisa',flush=True)
            print('Crear espacio:',url,flush=True)
            if '--abrir' in sys.argv:webbrowser.open(url)
            http.serve_forever()
        sys.exit()
    with tempfile.TemporaryDirectory() as d, public_server(Path(d)/'mobile.db') as http:
        threading.Thread(target=http.serve_forever,daemon=True).start()
        print('Prueba temporal. No utilices datos personales. Cierra la ventana para terminar.',flush=True)
        stop=threading.Event()
        with subprocess.Popen([tunnel(),'tunnel','--no-autoupdate','--protocol','auto','--url',f'http://127.0.0.1:{http.server_port}'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as proc:
            try:
                shown=False
                for line in proc.stdout:
                    match=re.search(r'https://[a-z0-9-]+\.trycloudflare\.com',line.decode(errors='ignore'))
                    if match and not shown:
                        shown=True
                        print('Verificando el acceso público a TurnoLab...',flush=True)
                        threading.Thread(target=announce_when_ready,args=(match[0],stop,'--abrir' in sys.argv),daemon=True).start()
                    if b'ERR' in line and not match:print(line.decode(errors='replace')[:170],flush=True)
            finally:
                stop.set()
                proc.terminate()
                http.shutdown()
