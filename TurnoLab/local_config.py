"""Local Windows configuration. Never store credentials in the repository."""
import os, json, subprocess, getpass, re
from pathlib import Path
from email.utils import make_msgid

folder = Path(os.getenv('LOCALAPPDATA', Path.home())) / 'TurnoLab'

def protect(value, encrypt):
    script = ("$s=ConvertTo-SecureString ([Console]::ReadLine()) -AsPlainText -Force; ConvertFrom-SecureString $s"
              if encrypt else "$s=ConvertTo-SecureString ([Console]::ReadLine()); [Net.NetworkCredential]::new('', $s).Password")
    return subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',
        "$ErrorActionPreference='Stop';"+script], input=value+'\n', text=True,
        capture_output=True, check=True).stdout.strip()

def load_mail():
    path = folder/'gmail.dat'
    if not path.exists() or os.getenv('TURNOLAB_SMTP_HOST'):
        return
    try:
        email, key = json.loads(protect(path.read_text('ascii'),False))
        set_mail(email,key)
    except Exception:
        print('No se pudo leer la configuración de Gmail. Ejecuta Configurar correo.cmd.')

def set_mail(email,key):
    for k,v in dict(HOST='smtp.gmail.com',PORT='465',USER=email,FROM=email,PASSWORD=key).items():
        os.environ['TURNOLAB_SMTP_'+k]=v

def setup():
    import notices, smtplib, ssl
    email=input('Dirección de Gmail que enviará los avisos: ').strip().lower()
    if not re.fullmatch(r'[a-z0-9._+-]+@gmail\.com',email):
        raise ValueError('Usa una dirección de Gmail.')
    key=''.join(getpass.getpass('Contraseña de aplicación de 16 letras (oculta): ').split())
    if not re.fullmatch('[a-zA-Z]{16}',key):
        raise ValueError('Se requiere la contraseña de aplicación de Google.')
    with smtplib.SMTP_SSL('smtp.gmail.com',465,timeout=15,context=ssl.create_default_context()) as smtp:
        smtp.login(email,key)
    folder.mkdir(exist_ok=True,parents=True)
    (folder/'gmail.dat').write_text(protect(json.dumps([email,key]),True),'ascii')
    set_mail(email,key)
    print('Gmail validado. Reinicia TurnoLab para activar el envío.')
    if input('¿Enviar ahora dos mensajes de prueba a tu propio correo? [s/N] ').lower()=='s':
        from datetime import datetime,timedelta
        row=dict(email=email,day=str((datetime.now()+timedelta(days=1)).date()),name='Usuario de prueba',
                 clinic='TurnoLab (PRUEBA, sin cita real)',hour=datetime.now().strftime('%H:%M'),duration=30,id=0)
        for kind in ('confirmacion','recordatorio'):
            notices.send(row,dict(kind=kind,message_id=make_msgid(domain='turnolab.local')))
            print('Gmail aceptó el mensaje de prueba:',kind)

if __name__=='__main__':
    try:
        setup()
    except Exception as e:
        print('Error:',type(e).__name__, 'Revisa Internet, la cuenta y la contraseña de aplicación.')
        raise SystemExit(1)
