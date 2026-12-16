"""One-time desktop consent. Only gmail.send and basic account identity."""
import os, base64, json, time, secrets, webbrowser
from urllib.parse import parse_qs,urlsplit,urlencode
from urllib.request import Request,urlopen
from http.server import HTTPServer,BaseHTTPRequestHandler
import google_access as oauth
from local_config import folder,protect

store=folder/'gmail-oauth.dat'
scope='https://www.googleapis.com/auth/gmail.send'

def fetch(url,token=None,data=None):
    req=Request(url,data=data,headers={'Authorization':'Bearer '+token} if token else {})
    if data and url.endswith('/send'):
        req.add_header('Content-Type','application/json')
    with urlopen(req,timeout=18) as response:
        return json.load(response)

def deliver(message,refresh):
    cfg=oauth.client()
    if not cfg: raise ValueError('Falta el cliente OAuth.')
    data=urlencode(dict(client_id=cfg['client_id'],client_secret=cfg['client_secret'],
        grant_type='refresh_token',refresh_token=refresh)).encode()
    token=fetch('https://oauth2.googleapis.com/token',data=data)['access_token']
    raw=base64.urlsafe_b64encode(message.as_bytes()).decode()
    fetch('https://gmail.googleapis.com/gmail/v1/users/me/messages/send',token,json.dumps({'raw':raw}).encode())

def credentials():
    if os.getenv('TURNOLAB_DEMO') or not store.exists():return None
    return json.loads(protect(store.read_text('ascii'),False))

def connect():
    cfg=oauth.client()
    if not cfg:
        print('Primero ejecuta Configurar Google.cmd con un cliente de escritorio.')
        return
    class Callback(BaseHTTPRequestHandler):
        def log_message(self,*a):pass
        def do_GET(self):
            parsed=urlsplit(self.path)
            q=parse_qs(parsed.query)
            if parsed.path!='/oauth' or q.get('state')!=[state]:
                self.send_error(400);return
            self.server.result=q
            self.send_response(200);self.end_headers()
            self.wfile.write(b'Vuelve a la consola de TurnoLab para ver el resultado.')
    with HTTPServer(('127.0.0.1',0),Callback) as srv:
        redirect=f'http://127.0.0.1:{srv.server_port}/oauth'
        link,_=oauth.start(cfg,redirect)
        params=parse_qs(urlsplit(link).query)
        state=params['state'][0]
        params.update(scope='openid email '+scope,access_type='offline',prompt='consent select_account')
        url='https://accounts.google.com/o/oauth2/v2/auth?'+urlencode(params,doseq=True)
        print('Selecciona el correo remitente en Google y autoriza el envío.')
        webbrowser.open(url)
        srv.timeout=2
        deadline=time.monotonic()+240
        while not hasattr(srv,'result') and time.monotonic()<deadline:
            srv.handle_request()
        if not hasattr(srv,'result') or not srv.result.get('code'):
            print('Autorización cancelada o vencida.');return
        data=urlencode(dict(code=srv.result['code'][0],client_id=cfg['client_id'],client_secret=cfg['client_secret'],
            redirect_uri=redirect,grant_type='authorization_code',code_verifier=oauth.pending.pop(state)[1])).encode()
        tokens=fetch('https://oauth2.googleapis.com/token',data=data)
    profile=fetch('https://openidconnect.googleapis.com/v1/userinfo',tokens['access_token'])
    if not profile.get('email_verified') or scope not in tokens['scope'].split():
        print('Falta correo verificado o permiso de envío.');return
    folder.mkdir(parents=True,exist_ok=True)
    email=profile['email']
    store.write_text(protect(json.dumps([email,tokens['refresh_token']]),True),'ascii')
    print('Cuenta conectada:',email)
    import notices
    from datetime import datetime,timedelta
    from email.utils import make_msgid
    if input('¿Enviar ahora confirmación y recordatorio de prueba a esa misma dirección? [s/N] ').strip().lower()=='s':
        row=dict(email=email,day=str((datetime.now()+timedelta(days=1)).date()),name='Usuario de prueba',
                 clinic='Dental Sonrisa (PRUEBA, sin cita real)',hour=datetime.now().strftime('%H:%M'),duration=30,id=0)
        for kind in ('confirmacion','recordatorio'):
            notices.send(row,dict(kind=kind,message_id=make_msgid(domain='turnolab.local')))
            print('Gmail aceptó:',kind)
    print('Reinicia TurnoLab en esta cuenta de Windows.')

if __name__=='__main__':
    try:connect()
    except Exception as e:
        print('No se pudo completar la conexión:',type(e).__name__,getattr(e,'code',''))
        if getattr(e,'code',0)==403:print('Habilita la API de Gmail en Google Cloud y verifica el permiso de envío.')
        raise SystemExit(1)
