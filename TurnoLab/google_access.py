"""Google desktop OAuth. Loopback redirect and one-use PKCE challenges."""
import secrets, time, hashlib, base64, json, threading, os
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from http.cookies import SimpleCookie
from local_config import folder

pending = {}
mobile_config = None
lock = threading.Lock()

def client():
    try:
        file=folder/'google.json'
        if not file.exists():
            file=Path.home()/'Documents/Codex/.turnolab/google.json'
        config=json.loads(Path(os.getenv('TURNOLAB_GOOGLE_JSON',file)).read_text('utf-8-sig'))['installed']
        if config['client_id'].endswith('.apps.googleusercontent.com') and config.get('client_secret'):
            return config
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        pass
    return None

def start(config,redirect,route=""):
    state=secrets.token_urlsafe(32)
    verifier=secrets.token_urlsafe(48)
    nonce=secrets.token_urlsafe(32)
    challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
    with lock:
        for key in list(pending):
            if pending[key][0]<time.monotonic():
                del pending[key]
        pending[state]=(time.monotonic()+600,verifier,nonce,redirect,route)
    return 'https://accounts.google.com/o/oauth2/v2/auth?'+urlencode(dict(client_id=config['client_id'],
        response_type='code',redirect_uri=redirect,scope='openid email profile',prompt='select_account',
        state=state,code_challenge=challenge,code_challenge_method='S256')),nonce

def identity(config,redirect,query,header):
    cookies=SimpleCookie(header)
    state=query.get('state',[''])[0]
    with lock:
        item=pending.get(state)
        if (not item or item[0]<time.monotonic() or item[3]!=redirect or 'tl_oauth' not in cookies or
            not secrets.compare_digest(item[2],cookies['tl_oauth'].value)):
            raise ValueError()
        del pending[state]
    body=urlencode(dict(code=query['code'][0],client_id=config['client_id'],
        client_secret=config['client_secret'],redirect_uri=redirect,grant_type='authorization_code',
        code_verifier=item[1])).encode()
    with urlopen('https://oauth2.googleapis.com/token',body,timeout=12) as response:
        token=json.load(response)['access_token']
    req=Request('https://openidconnect.googleapis.com/v1/userinfo',headers={'Authorization':'Bearer '+token})
    with urlopen(req,timeout=12) as response:
        profile=json.load(response)
    if profile.get('email_verified') is not True or not profile.get('sub') or not profile.get('email'):
        raise ValueError()
    allowed=os.getenv('TURNOLAB_MOBILE_RECIPIENT')
    if allowed and profile['email'].lower()!=allowed:
        raise ValueError('Cuenta de prueba distinta')
    if item[4]: profile["route"]=item[4]
    return profile

def web_client(host):
    """Only accept a server-configured HTTPS origin and registered callback."""
    origin=os.getenv('TURNOLAB_PUBLIC_ORIGIN','').rstrip('/')
    if not host or origin!='https://'+host:
        return None,None
    callback=origin+'/api/google/callback'
    if mobile_config:
        return mobile_config,callback
    try:
        file=Path(os.environ['TURNOLAB_GOOGLE_WEB_JSON'])
        config=json.loads(file.read_text('utf-8-sig'))['web']
        if (callback in config['redirect_uris'] and config['client_id'].endswith('.apps.googleusercontent.com')
                and config.get('client_secret')):
            return config,callback
    except (OSError,KeyError,TypeError,ValueError,AttributeError):
        pass
    return None,None
