"""Prueba HTTPS personal con base independiente y correo verificado."""
import argparse, json, os, re, subprocess, threading
from pathlib import Path
from urllib.parse import urlsplit
import mobile, server, notices, gmail_sender, local_config

def live_server(origin, port, path, recipient):
    if not re.fullmatch(r'https://[a-z0-9-]+\.trycloudflare\.com',origin):
        raise ValueError('Origen de prueba inválido')
    http=server.create_server('127.0.0.1',port,path)
    if not server.resolve_route(path,'dental-sonrisa'):
        mobile.seed(path)
    os.environ['TURNOLAB_MOBILE_RECIPIENT']=recipient
    class Live(http.RequestHandlerClass):
        def log_message(self,*args): pass
        def parse_request(self):
            if not super().parse_request(): return False
            if self.headers.get('Host')!=urlsplit(origin).netloc or self.headers.get('X-Forwarded-Proto')!='https':
                self.send_error(403)
                return False
            if self.command!='GET' and self.headers.get('Origin')!=origin:
                self.send_error(403)
                return False
            return True
        def send_header(self,key,value):
            if key.lower()=='set-cookie': value+='; Secure'
            super().send_header(key,value)
        def google(self,request):
            if request.path=='/api/google/status':
                return self.send_json(200,dict(google=True,correo=True,personal=True))
            super().google(request)
        def do_POST(self):
            if urlsplit(self.path).path not in ('/api/logout','/api/reservas','/api/calificaciones'):
                return self.send_json(403,{'mensaje':'En esta prueba entra con Google.'})
            super().do_POST()
    http.RequestHandlerClass=Live
    return http

def serve(origin,port):
    folder=local_config.folder
    cfg=json.loads(local_config.protect((folder/'mobile-web.dat').read_text('ascii'),False))
    recipient=gmail_sender.credentials()[0].lower()
    os.environ['TURNOLAB_PUBLIC_ORIGIN']=origin
    server.google_access.mobile_config=cfg
    path=folder/'dental-mobile.sqlite3'
    with live_server(origin,port,path,recipient) as http:
        threading.Thread(target=notices.worker,args=(path,),daemon=True).start()
        print('Liga personal:',origin+'/dental-sonrisa',flush=True)
        http.serve_forever()

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--origin')
    parser.add_argument('--port',type=int,default=38127)
    args=parser.parse_args()
    if not (local_config.folder/'mobile-web.dat').exists():
        file=Path(input('Ruta al JSON del cliente web de Google (fuera de GitHub): ').strip().strip('"'))
        cfg=json.loads(file.read_text('utf-8-sig'))['web']
        if not cfg.get('client_secret') or not cfg['client_id'].endswith('.apps.googleusercontent.com'):
            raise ValueError('Elige el JSON de una aplicación web.')
        local_config.folder.mkdir(parents=True,exist_ok=True)
        (local_config.folder/'mobile-web.dat').write_text(local_config.protect(json.dumps(cfg),True),'ascii')
    if not gmail_sender.store.exists():
        raise SystemExit('Primero ejecuta Conectar Gmail.cmd.')
    if args.origin:
        serve(args.origin,args.port)
    else:
        import socket
        with socket.socket() as probe:
            probe.bind(('127.0.0.1',args.port))
        with subprocess.Popen([mobile.tunnel(),'tunnel','--no-autoupdate','--protocol','http2','--url',
              f'http://127.0.0.1:{args.port}'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT) as proc:
            try:
                for line in proc.stdout:
                    match=re.search(r'https://[a-z0-9-]+\.trycloudflare\.com',line.decode(errors='ignore'))
                    if match:
                        origin=match[0]
                        print('En Google Cloud > Clientes > TurnoLab Móvil, sustituye la URI de redireccionamiento por')
                        print(origin+'/api/google/callback')
                        input('Guarda el cambio y pulsa Enter para iniciar. ')
                        threading.Thread(target=lambda: sum(1 for _ in proc.stdout),daemon=True).start()
                        serve(origin,args.port)
                        break
            finally: proc.terminate()
