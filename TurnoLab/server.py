import argparse
import notices, google_access, local_config
import threading
import base64
import binascii
import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import time
import webbrowser
import unicodedata
from contextlib import closing
from datetime import date, datetime, timedelta
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from receipt import receipt_pdf


BASE = Path(__file__).resolve().parent
LABS = {'redes': 'Laboratorio de Redes', 'software': 'Laboratorio de Software'}
HOURS = ('09:00', '10:00', '11:00', '12:00', '13:00', '14:00', '15:00', '16:00')


class RequestError(ValueError):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def connect(path):
    connection = sqlite3.connect(path, timeout=5)
    connection.row_factory = sqlite3.Row
    connection.execute('PRAGMA foreign_keys = ON')
    return connection


def assign_route(db, lab, name, requested=''):
    if requested:
        if len(requested)>60 or not re.fullmatch('[a-z0-9]+(?:-[a-z0-9]+)*',requested) or requested=='api':
            raise RequestError(400,'Elige una ruta con minúsculas, números y guiones. La ruta api está reservada.')
        base = requested
    else:
        plain = unicodedata.normalize('NFKD',name.lower()).encode('ascii','ignore').decode()
        base = re.sub('[^a-z0-9]+','-',plain)[:52].strip('-') or 'agenda'
        if base=='api':
            base='agenda-api'
    candidate = base
    i = 1
    while db.execute('SELECT 1 FROM routes WHERE slug=?',(candidate,)).fetchone():
        if requested:
            raise RequestError(409,'Ya existe una agenda con ese enlace. Elige otro o deja la ruta vacía.')
        i += 1
        candidate = f'{base}-{i}'
    db.execute('INSERT INTO routes VALUES (?,?)',(lab,candidate))
    return candidate


def resolve_route(path, slug):
    with closing(connect(path)) as db:
        row = db.execute('SELECT lab FROM routes WHERE slug=?',(slug,)).fetchone()
        return row[0] if row else None


def initialize(path):
    with closing(connect(path)) as db, db:
        db.execute('''CREATE TABLE IF NOT EXISTS reservations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            lab TEXT NOT NULL,
            day TEXT NOT NULL,
            hour TEXT NOT NULL,
            name TEXT NOT NULL,
            UNIQUE (lab, day, hour)
        )''')
        db.executescript('''
            CREATE TABLE IF NOT EXISTS accounts (
                id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
                salt TEXT NOT NULL, password TEXT NOT NULL, role TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sessions (
                digest TEXT PRIMARY KEY, account_id INTEGER NOT NULL REFERENCES accounts(id), expires INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS blocks (
                lab TEXT NOT NULL, day TEXT NOT NULL, hour TEXT NOT NULL, PRIMARY KEY (lab, day, hour)
            );
            CREATE TABLE IF NOT EXISTS cancellations (
                id INTEGER PRIMARY KEY, lab TEXT NOT NULL, day TEXT NOT NULL, hour TEXT NOT NULL,
                name TEXT NOT NULL, account_id INTEGER NOT NULL REFERENCES accounts(id)
            );
            CREATE TABLE IF NOT EXISTS spaces (
                id INTEGER PRIMARY KEY, account_id INTEGER NOT NULL REFERENCES accounts(id),
                purpose TEXT NOT NULL, name TEXT NOT NULL, address TEXT NOT NULL,
                instructions TEXT NOT NULL, logo TEXT
            );
        ''')
        columns = {row['name'] for row in db.execute('PRAGMA table_info(reservations)')}
        if 'account_id' not in columns:
            db.execute('ALTER TABLE reservations ADD COLUMN account_id INTEGER REFERENCES accounts(id)')


        db.execute('CREATE TABLE IF NOT EXISTS settings (lab TEXT PRIMARY KEY, config TEXT NOT NULL)')
        for table in ('reservations', 'cancellations', 'blocks'):
            fields = {r['name'] for r in db.execute(f'PRAGMA table_info({table})')}
            for field, spec in [('duration','INTEGER DEFAULT 60'),('service',"TEXT DEFAULT 'Turno'"),('price','INTEGER DEFAULT 0')]:
                if field not in fields:
                    db.execute(f'ALTER TABLE {table} ADD COLUMN {field} {spec}')


        db.execute('CREATE TABLE IF NOT EXISTS branding (lab TEXT PRIMARY KEY, color TEXT NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS routes (lab TEXT PRIMARY KEY, slug TEXT NOT NULL UNIQUE)')
        notices.initialize(db)
        db.executescript('''
            CREATE TABLE IF NOT EXISTS doctors (
                id INTEGER PRIMARY KEY, clinic TEXT NOT NULL REFERENCES routes(lab),
                name TEXT NOT NULL, specialty TEXT NOT NULL,
                account INTEGER UNIQUE REFERENCES accounts(id), UNIQUE(clinic,name)
            );
            CREATE TABLE IF NOT EXISTS ratings (
                booking INTEGER PRIMARY KEY REFERENCES reservations(id) ON DELETE CASCADE,
                stars INTEGER NOT NULL CHECK(stars BETWEEN 1 AND 5)
            );
        ''')
        entries = list(LABS.items()) + [(f'espacio-{i}',name) for i,name in db.execute('SELECT id,name FROM spaces ORDER BY id')]
        for lab,name in entries:
            if not db.execute('SELECT 1 FROM routes WHERE lab=?',(lab,)).fetchone():
                assign_route(db,lab,name)


def password_hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()


def public_account(account):
    if account is None:
        return None
    return {'nombre': account['name'], 'correo': account['email'], 'rol': account['role']}


def create_account(path, payload, role='estudiante', existing_ok=False):
    name = clean(payload, 'nombre')
    email = clean(payload, 'correo').lower()
    password = payload.get('password')
    if not 3 <= len(name) <= 80 or len(email) > 120 or not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email):
        raise RequestError(400, 'Escribe tu nombre y un correo válido.')
    if not isinstance(password, str) or not 8 <= len(password) <= 128:
        raise RequestError(400, 'La contraseña debe tener de 8 a 128 caracteres.')
    salt = secrets.token_hex(16)
    try:
        with closing(connect(path)) as db, db:
            if existing_ok and db.execute('SELECT 1 FROM accounts WHERE email = ?', (email,)).fetchone():
                return
            db.execute('INSERT INTO accounts (name, email, salt, password, role) VALUES (?, ?, ?, ?, ?)',
                       (name, email, salt, password_hash(password, salt), role))
    except sqlite3.IntegrityError:
        raise RequestError(409, 'El correo ya tiene una cuenta.') from None


def clean(payload, key):
    value = payload.get(key)
    return ' '.join(value.split()) if isinstance(value, str) else ''


def sign_in(path, payload):
    password = payload.get('password')
    email = clean(payload, 'correo').lower()
    with closing(connect(path)) as db, db:
        account = db.execute('SELECT * FROM accounts WHERE email = ?', (email,)).fetchone()
        if not isinstance(password, str) or not 8 <= len(password) <= 128:
            raise RequestError(401, 'Revisa tu correo y contraseña.')
        calculated = password_hash(password, account['salt'] if account else '0' * 32)
        if not account or not hmac.compare_digest(account['password'], calculated):
            raise RequestError(401, 'Revisa tu correo y contraseña.')
        token = secrets.token_urlsafe(32)
        now = int(time.time())
        db.execute('DELETE FROM sessions WHERE expires <= ?', (now,))
        db.execute('INSERT INTO sessions VALUES (?, ?, ?)', (session_digest(token), account['id'], now + 28800))
    return token, public_account(account)


def session_digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def current_account(path, token):
    with closing(connect(path)) as db:
        return db.execute('''SELECT accounts.id, accounts.name, accounts.email, accounts.role
            FROM sessions JOIN accounts ON accounts.id = sessions.account_id
            WHERE sessions.digest = ? AND sessions.expires > ?''', (session_digest(token), int(time.time()))).fetchone()


def resources(path, account=None, include_logo=False, only=None):
    platform_admin = account is not None and account['role'] == 'administrador'
    result = [{'id': lab, 'nombre': name, 'proposito': 'Prácticas escolares', 'direccion': '', 'logo': None,
               'gestion': platform_admin} for lab, name in LABS.items()]
    with closing(connect(path)) as db:
        if only:
            result = [x for x in result if x['id']==only]
            rows = db.execute("SELECT * FROM spaces WHERE 'espacio-' || id=?",(only,)).fetchall()
        else:
            rows = db.execute('SELECT * FROM spaces ORDER BY name, id').fetchall()
    for row in rows:
        result.append({'id': f"espacio-{row['id']}", 'nombre': row['name'], 'proposito': row['purpose'],
                       'direccion': row['address'], 'instrucciones': row['instructions'],
                       'logo': row['logo'] if include_logo else None,
                       'gestion': platform_admin or (account is not None and row['account_id'] == account['id'])})
    with closing(connect(path)) as db:
        for item in result:
            brand=db.execute('SELECT color FROM branding WHERE lab=?',(item['id'],)).fetchone()
            item['color']=brand[0] if brand else '#202126'
            item['ruta'] = db.execute('SELECT slug FROM routes WHERE lab=?',(item['id'],)).fetchone()[0]
            cfg = settings(db, item['id'])
            item['servicios'] = cfg['servicios']
            if item['gestion']:
                item['config'] = cfg
        clinics = {item['id']:item for item in result}
        for doctor in db.execute('''SELECT d.*, COUNT(v.stars) AS votes, ROUND(AVG(v.stars),1) AS score
                FROM doctors d LEFT JOIN reservations r ON r.lab='medico-' || d.id
                LEFT JOIN ratings v ON v.booking=r.id GROUP BY d.id ORDER BY d.name'''):
            parent = clinics.get(doctor['clinic'])
            if not parent:
                continue
            parent['equipo'] = True
            key = f"medico-{doctor['id']}"
            manages = parent['gestion'] or (account is not None and doctor['account']==account['id'])
            child = dict(parent, id=key, clinica=parent['id'], medico=doctor['name'],
                         nombre=parent['nombre']+' · '+doctor['name'], especialidad=doctor['specialty'],
                         votos=doctor['votes'], promedio=doctor['score'], gestion=manages, logo=None)
            child.pop('equipo',None)
            child.pop('config',None)
            if manages:
                child['config'] = settings(db,key)
            result.append(child)
    return result


def add_doctor(path, data, account):
    clinic = find_resource(path,data.get('laboratorio'),account)
    if not clinic['gestion'] or 'clinica' in clinic:
        raise RequestError(403,'Solo la administración de la clínica puede agregar profesionales.')
    name, specialty, email = (clean(data,k) for k in ('nombre','especialidad','correo'))
    if not 2<=len(name)<=42 or not 2<=len(specialty)<=60:
        raise RequestError(400,'Revisa el nombre y la especialidad.')
    with closing(connect(path)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        owner = None
        if email:
            row = db.execute('SELECT id FROM accounts WHERE email=?',(email.lower(),)).fetchone()
            if not row:
                raise RequestError(400,'El profesional debe registrar su cuenta antes de vincularla.')
            owner = row[0]
        try:
            cur = db.execute('INSERT INTO doctors(clinic,name,specialty,account) VALUES(?,?,?,?)',
                             (clinic['id'],name,specialty,owner))
        except sqlite3.IntegrityError:
            raise RequestError(409,'Ese nombre ya figura en la clínica o la cuenta ya tiene agenda.') from None
        key = f'medico-{cur.lastrowid}'
        db.execute('INSERT INTO settings VALUES(?,?)',(key,json.dumps(settings(db,clinic['id']))))
    return {'id':key}


def ended(row):
    return datetime.fromisoformat(row['day']+'T'+row['hour']) + timedelta(minutes=row['duration']) <= datetime.now()


def rate(path,data,account):
    stars = data.get('estrellas')
    folio = clean(data,'folio')
    if type(stars)!=int or not 1<=stars<=5 or not re.fullmatch('TL-[0-9]{4,12}',folio):
        raise RequestError(400,'Elige una calificación entre 1 y 5.')
    with closing(connect(path)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT * FROM reservations WHERE id=? AND account_id=?',(int(folio[3:]),account['id'])).fetchone()
        if not row or not row['lab'].startswith('medico-') or not ended(row):
            raise RequestError(403,'Solo puedes calificar una cita propia que ya terminó.')
        if db.execute("SELECT 1 FROM doctors WHERE 'medico-'||id=? AND account=?",(row['lab'],account['id'])).fetchone():
            raise RequestError(403,'No puedes calificar tu propia agenda.')
        try:
            db.execute('INSERT INTO ratings VALUES(?,?)',(row['id'],stars))
        except sqlite3.IntegrityError:
            raise RequestError(409,'Esta cita ya tiene una calificación.') from None
    return {'estrellas':stars}


    return result


def find_resource(path, lab, account=None):
    result = next((item for item in resources(path, account) if item['id'] == lab), None)
    if not result:
        raise RequestError(400, 'Selecciona un espacio válido.')
    return result


def write_color(db,lab,color):
    if not isinstance(color,str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',color):
        raise RequestError(400,'Elige un color válido.')
    db.execute('INSERT OR REPLACE INTO branding VALUES (?,?)',(lab,color))


def create_space(path, payload, account):
    purpose, name, address, instructions = (clean(payload, key) for key in ('proposito', 'nombre', 'direccion', 'instrucciones'))
    if not 3 <= len(purpose) <= 60 or not 2 <= len(name) <= 70 or not 5 <= len(address) <= 140 or len(instructions) > 140:
        raise RequestError(400, 'Revisa el propósito, nombre, dirección e instrucciones del espacio.')
    logo = payload.get('logo')
    if logo:
        match = re.fullmatch(r'data:image/(png|jpeg|webp);base64,([A-Za-z0-9+/=]+)', logo) if isinstance(logo, str) else None
        if not match or len(match[2]) > 286720:
            raise RequestError(400, 'Usa un logo PNG, JPEG o WebP de hasta 210 KB.')
        try:
            image = base64.b64decode(match[2], validate=True)
        except binascii.Error:
            raise RequestError(400, 'El archivo del logo no se pudo leer.') from None
        signatures = {'png': b'\x89PNG\r\n\x1a\n', 'jpeg': b'\xff\xd8\xff', 'webp': b'RIFF'}
        if not image.startswith(signatures[match[1]]) or (match[1] == 'webp' and image[8:12] != b'WEBP'):
            raise RequestError(400, 'El archivo no coincide con el formato de imagen.')
    with closing(connect(path)) as db, db:
        result = db.execute('INSERT INTO spaces (account_id, purpose, name, address, instructions, logo) VALUES (?, ?, ?, ?, ?, ?)',
                            (account['id'], purpose, name, address, instructions, logo or None))
        lab = f'espacio-{result.lastrowid}'
        slug = assign_route(db,lab,name,clean(payload,'ruta'))
        write_color(db,lab,payload.get('color','#202126'))
        return {'id':lab,'nombre':name,'ruta':slug}


BOOKING_DAYS = 365


def check_slot(path, lab, day):
    find_resource(path, lab)
    try:
        parsed = date.fromisoformat(day)
    except (ValueError, TypeError):
        raise RequestError(400, 'Selecciona una fecha válida.') from None
    today = date.today()
    if parsed.isoformat() != day or not today <= parsed <= today + timedelta(days=BOOKING_DAYS):
        raise RequestError(400, 'Selecciona una fecha entre hoy y los próximos 365 días.')
    return parsed


DEFAULT = dict(inicio='09:00', fin='17:00', comida='', regreso='', dias=list(range(7)), vacaciones=[],
               servicios=[dict(nombre='Turno', minutos=60, centavos=0)])


def settings(db, lab):
    row = db.execute('SELECT config FROM settings WHERE lab=?', (lab,)).fetchone()
    cfg = json.loads(row[0]) if row else DEFAULT.copy()
    if lab.startswith('medico-'):
        parent = db.execute("SELECT clinic FROM doctors WHERE 'medico-'||id=?",(lab,)).fetchone()
        cfg['servicios'] = settings(db,parent[0])['servicios']
    return cfg


def minutes(h):
    if not isinstance(h, str) or not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]', h):
        raise RequestError(400, 'Revisa el horario.')
    return int(h[:2])*60 + int(h[3:])


def save_settings(path, payload, account):
    lab = payload.get('laboratorio')
    if not find_resource(path, lab, account)['gestion']:
        raise RequestError(403, 'No administras este espacio.')
    try:
        cfg = {k: payload[k] for k in DEFAULT}
        start, end = minutes(cfg['inicio']), minutes(cfg['fin'])
        if start >= end:
            raise ValueError
        longest = end-start
        if cfg['comida'] or cfg['regreso']:
            lunch, resume = minutes(cfg['comida']), minutes(cfg['regreso'])
            if not start < lunch < resume < end:
                raise RequestError(400, 'La comida debe comenzar y terminar dentro de la jornada.')
            longest = max(lunch-start, end-resume)
        days = cfg['dias']
        if not isinstance(days,list) or not days or any(type(d)!=int or d not in range(7) for d in days):
            raise RequestError(400,'Selecciona al menos un día de atención.')
        if not isinstance(cfg['vacaciones'],list):
            raise ValueError
        for pair in cfg['vacaciones']:
            if not isinstance(pair,list) or len(pair)!=2 or any(date.fromisoformat(d).isoformat()!=d for d in pair) or pair[0]>pair[1]:
                raise ValueError
        services = cfg['servicios']
        if not isinstance(services,list) or not 1 <= len(services) <= 30:
            raise ValueError
        seen = set()
        for item in services:
            name = clean(item,'nombre')
            duration, price = item['minutos'], item['centavos']
            if not 1 <= len(name) <= 36 or name.casefold() in seen:
                raise RequestError(400,'Usa un nombre distinto para cada servicio.')
            seen.add(name.casefold())
            if type(duration)!=int or not 5 <= duration <= longest or type(price)!=int or not 0 <= price <= 99999999:
                raise RequestError(400,'Revisa el precio y la duración. Cada servicio debe caber en la jornada sin cruzar la comida.')
            item.clear()
            item.update(nombre=name,minutos=duration,centavos=price)
    except (KeyError, ValueError, TypeError, AttributeError) as exc:
        if isinstance(exc, RequestError):
            raise
        raise RequestError(400,'Revisa la jornada, las fechas y los servicios.') from None
    with closing(connect(path)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        if lab.startswith('medico-') and cfg['servicios'] != settings(db,lab)['servicios']:
            raise RequestError(409,'La clínica administra los servicios. Recarga la agenda.')
        for row in db.execute('SELECT day,hour,duration FROM reservations WHERE lab=? AND day>=?',(lab,date.today().isoformat())):
            if row['day']+' '+row['hour'] <= datetime.now().strftime('%Y-%m-%d %H:%M'):
                continue
            t = minutes(row['hour'])
            if not any(a<=t and t+row['duration']<=b for a,b in periods(cfg,row['day'])):
                raise RequestError(409, f"Hay una cita el {row['day']} a las {row['hour']} fuera del nuevo horario. Ajusta las fechas antes de guardar.")
        db.execute('INSERT OR REPLACE INTO settings VALUES (?,?)',(lab,json.dumps(cfg)))
    return cfg


def periods(cfg, day):
    if date.fromisoformat(day).weekday() not in cfg['dias'] or any(a<=day<=b for a,b in cfg['vacaciones']):
        return []
    start, end = minutes(cfg['inicio']), minutes(cfg['fin'])
    if cfg['comida']:
        return [(start, minutes(cfg['comida'])), (minutes(cfg['regreso']), end)]
    return [(start,end)]


def service(cfg, name):
    for item in cfg['servicios']:
        if name is None or name == item['nombre']:
            return item
    raise RequestError(409,'El servicio cambió. Actualiza la agenda.')


def slots(db, lab, day, cfg, item):
    duration = item['minutos']
    busy = []
    for table, state in [('reservations','reservado'),('blocks','bloqueado')]:
        for row in db.execute(f'SELECT hour,duration FROM {table} WHERE lab=? AND day=?',(lab,day)):
            t = minutes(row['hour'])
            busy.append((t,t+row['duration'],state))
    now = datetime.now().strftime('%Y-%m-%d %H:%M')
    for start,end in periods(cfg,day):
        for t in range(start,end-duration+1,duration):
            hour = f'{t//60:02}:{t%60:02}'
            state = 'vencido' if day+' '+hour <= now else 'disponible'
            for a,b,kind in busy:
                if t<b and t+duration>a:
                    state = 'ocupado' if kind=='bloqueado' and a!=t else kind
                    break
            yield dict(hora=hour, disponible=state=='disponible', estado=state)


def team(db,lab):
    return ['medico-'+str(r[0]) for r in db.execute('SELECT id FROM doctors WHERE clinic=?',(lab,))]


def availability(db,lab,day,name):
    schedules = team(db,lab) or [lab]
    combined = {}
    for key in schedules:
        cfg = settings(db,key)
        for slot in slots(db,key,day,cfg,service(cfg,name)):
            if slot['disponible'] or slot['hora'] not in combined:
                combined[slot['hora']] = slot
    return [combined[h] for h in sorted(combined)]


def get_schedule(path, lab, day, name=None):
    check_slot(path,lab,day)
    with closing(connect(path)) as db:
        return availability(db,lab,day,name)


def get_calendar(path, lab, month, name=None):
    find_resource(path, lab)
    if not re.fullmatch(r'[0-9]{4}-(?:0[1-9]|1[0-2])', month):
        raise RequestError(400, 'Selecciona un laboratorio y un mes válidos.')
    today = date.today()
    last = today + timedelta(days=BOOKING_DAYS)
    if not today.isoformat()[:7] <= month <= last.isoformat()[:7]:
        raise RequestError(400, 'El mes está fuera de la ventana de reservas.')
    start = max(today, date.fromisoformat(month + '-01'))
    end = min(last, (start.replace(day=1) + timedelta(days=31)).replace(day=1) - timedelta(days=1))
    with closing(connect(path)) as db:
        result = {}
        while start <= end:
            day = start.isoformat()
            result[day] = sum(slot['disponible'] for slot in availability(db,lab,day,name))
            start += timedelta(days=1)
        return result


def admin_day(path, day, account):
    check_slot(path, next(iter(LABS)), day)
    managed = [item for item in resources(path, account) if item['gestion']]
    if not managed:
        raise RequestError(403, 'Tu cuenta todavía no administra espacios.')
    with closing(connect(path)) as db:
        active = db.execute('SELECT id, lab, name, hour, service, duration FROM reservations WHERE day = ? ORDER BY hour, lab', (day,)).fetchall()
    result = []
    for space in managed:
        lab, label = space['id'], space['nombre']
        reservations = {row['hour']: row for row in active if row['lab'] == lab}
        schedule = [] if space.get('equipo') else [x for x in get_schedule(path,lab,day) if x['estado'] not in ('reservado','bloqueado','ocupado')]
        for row in reservations.values():
            schedule.append(dict(hora=row['hour'],estado='reservado',titular=row['name'],folio=f"TL-{row['id']:04}",
                                 servicio=row['service'], minutos=row['duration'], disponible=False))
        with closing(connect(path)) as db:
            for row in db.execute('SELECT hour,duration FROM blocks WHERE lab=? AND day=?',(lab,day)):
                schedule.append(dict(hora=row['hour'],estado='bloqueado',minutos=row['duration'],disponible=False))
        result.append({'id':lab,'nombre': label, 'horarios': sorted(schedule,key=lambda x:x['hora'])})
    return result


def validate_slot(db,lab,day,hour,payload):
    cfg = settings(db,lab)
    item = service(cfg,payload.get('servicio'))
    if any(payload.get(k,item[k])!=item[k] for k in ('minutos','centavos')):
        raise RequestError(409,'Cambió el precio o la duración. Actualiza la agenda.')
    for slot in slots(db,lab,day,cfg,item):
        if slot['hora']==hour:
            if not slot['disponible']:
                raise RequestError(409,'Horario ocupado. Elige otro turno.')
            return item
    raise RequestError(400,'El horario está fuera de la jornada del servicio.')


def require_future(path, lab, day, hour):
    check_slot(path, lab, day)
    minutes(hour)
    if f'{day} {hour}' <= datetime.now().strftime('%Y-%m-%d %H:%M'):
        raise RequestError(400, 'Elige un turno válido que todavía no haya comenzado.')


def reserve(path, payload, account):
    if not isinstance(payload, dict):
        raise RequestError(400, 'La solicitud debe contener los datos de la reserva.')
    lab, day, hour = (payload.get(key) for key in ('laboratorio', 'fecha', 'hora'))
    require_future(path, lab, day, hour)
    try:
        with closing(connect(path)) as db, db:
            db.execute('BEGIN IMMEDIATE')
            doctors = team(db,lab)
            doctor_name = None
            if doctors:
                available = []
                for key in doctors:
                    cfg = settings(db,key)
                    svc = service(cfg,payload.get('servicio'))
                    if any(x['hora']==hour and x['disponible'] for x in slots(db,key,day,cfg,svc)):
                        available.append(key)
                if not available:
                    raise RequestError(409,'No quedan profesionales disponibles a esa hora.')
                lab = secrets.choice(available)
            if lab.startswith('medico-'):
                doctor_name = db.execute("SELECT name FROM doctors WHERE 'medico-'||id=?",(lab,)).fetchone()[0]
            item = validate_slot(db,lab,day,hour,payload)
            cursor = db.execute(
                'INSERT INTO reservations (lab,day,hour,name,account_id,service,duration,price) VALUES (?,?,?,?,?,?,?,?)',
                (lab,day,hour,account['name'],account['id'],item['nombre'],item['minutos'],item['centavos']))
            reservation_id = cursor.lastrowid
            mail = notices.enqueue(db, reservation_id)
    except sqlite3.IntegrityError:
        raise RequestError(409, 'Alguien reservó ese horario. Elige otro turno.') from None
    notices.wake.set()
    return {'medico':doctor_name,'avisos':mail, 'folio': f'TL-{reservation_id:04}', 'laboratorio': lab, 'fecha': day, 'hora': hour}


def list_reservations(path, account, only=None):
    catalog = {item['id']:item for item in resources(path,account)}
    labels = {key:item['nombre'] for key,item in catalog.items()}
    with closing(connect(path)) as db:
        ratings = dict(db.execute('SELECT booking,stars FROM ratings JOIN reservations ON booking=id WHERE account_id=?',(account['id'],)))
        rows = db.execute('''SELECT id, lab, day, hour, service, duration, price, 'confirmada' AS state FROM reservations WHERE account_id = ?
            UNION ALL SELECT id, lab, day, hour, service, duration, price, 'cancelada' FROM cancellations WHERE account_id = ?
            ORDER BY day DESC, hour DESC, id DESC''', (account['id'], account['id'])).fetchall()
    now = datetime.now().strftime('%Y-%m-%d %H:%M')
    return [{'folio': f"TL-{row['id']:04}", 'laboratorio': labels[row['lab']], 'fecha': row['day'],
             'servicio':row['service'], 'minutos':row['duration'], 'centavos':row['price'], 'hora': row['hour'], 'estado': row['state'],
             'estrellas':ratings.get(row['id']),
             'calificable':bool(row['state']=='confirmada' and catalog[row['lab']].get('medico') and
                                row['id'] not in ratings and ended(row) and not catalog[row['lab']]['gestion']),
             'cancelable': row['state'] == 'confirmada' and f"{row['day']} {row['hour']}" > now} for row in rows if not only or row["lab"]==only or catalog[row["lab"]].get("clinica")==only]


def cancel(path, reservation_id, account):
    with closing(connect(path)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT * FROM reservations WHERE id = ? AND account_id = ?',
                         (reservation_id, account['id'])).fetchone()
        if not row:
            raise RequestError(404, 'No se encontró una reserva activa con ese folio.')
        require_future(path, row['lab'], row['day'], row['hour'])
        db.execute('INSERT INTO cancellations SELECT id, lab, day, hour, name, account_id, duration, service, price FROM reservations WHERE id = ?', (reservation_id,))
        db.execute('DELETE FROM reservations WHERE id = ?', (reservation_id,))


def change_block(path, payload, account):
    lab, day, hour, blocked = (payload.get(key) for key in ('laboratorio', 'fecha', 'hora', 'bloqueado'))
    require_future(path, lab, day, hour)
    if not find_resource(path, lab, account)['gestion']:
        raise RequestError(403, 'Tu cuenta no administra este espacio.')
    if not isinstance(blocked, bool):
        raise RequestError(400, 'Indica si deseas bloquear o reabrir el turno.')
    with closing(connect(path)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        if blocked and team(db,lab):
            raise RequestError(400,'Selecciona la agenda de un profesional.')
        if blocked:
            item = validate_slot(db,lab,day,hour,payload)
            db.execute('INSERT INTO blocks (lab,day,hour,duration) VALUES (?,?,?,?)',(lab,day,hour,item['minutos']))
        else:
            db.execute('DELETE FROM blocks WHERE lab = ? AND day = ? AND hour = ?', (lab, day, hour))


def seed_classroom(path):
    create_account(path, {'nombre': 'Andrea Morales', 'correo': 'estudiante@turnolab.test', 'password': 'TurnoLab2026'}, existing_ok=True)
    create_account(path, {'nombre': 'Coordinación de laboratorios', 'correo': 'admin@turnolab.test', 'password': 'TurnoLab2026'},
                   role='administrador', existing_ok=True)


def google_session(path,profile):
    email=profile['email'].lower().strip()
    name=' '.join((profile.get('name') or email.split('@')[0]).split())[:80]
    with closing(connect(path)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS google_users (sub TEXT PRIMARY KEY, account INTEGER UNIQUE REFERENCES accounts(id))')
        row=db.execute('SELECT account FROM google_users WHERE sub=?',(profile['sub'],)).fetchone()
        if row:
            account=row[0]
            if db.execute('SELECT email FROM accounts WHERE id=?',(account,)).fetchone()[0]!=email:
                raise ValueError()
        else:
            if db.execute('SELECT 1 FROM accounts WHERE email=?',(email,)).fetchone():
                raise RequestError(409,'Entra con tu contraseña.')
            salt=secrets.token_hex(16)
            account=db.execute('INSERT INTO accounts(name,email,salt,password,role) VALUES(?,?,?,?,?)',
                (name,email,salt,password_hash(secrets.token_urlsafe(48),salt),'estudiante')).lastrowid
            db.execute('INSERT INTO google_users VALUES(?,?)',(profile['sub'],account))
        token=secrets.token_urlsafe(32)
        db.execute('INSERT INTO sessions VALUES(?,?,?)',(session_digest(token),account,int(time.time())+28800))
        return token


def create_server(host, port, db_path, classroom=False):
    initialize(db_path)
    if classroom:
        seed_classroom(db_path)

    class Handler(BaseHTTPRequestHandler):
        def send_content(self, status, content, content_type, cookie=None, filename=None):
            self.send_response(status)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(content)))
            self.send_header('Cache-Control', 'no-store')
            if cookie:
                self.send_header('Set-Cookie', cookie)
            if filename:
                self.send_header('Content-Disposition', f'attachment; filename="{filename}"')
            self.end_headers()
            self.wfile.write(content)

        def send_json(self, status, value, cookie=None):
            self.send_content(status, json.dumps(value, ensure_ascii=False).encode(), 'application/json; charset=utf-8', cookie)

        def token(self):
            cookies = SimpleCookie(self.headers.get('Cookie', ''))
            return cookies['turnolab'].value if 'turnolab' in cookies else ''

        def require_account(self, role=None):
            account = current_account(db_path, self.token())
            if not account:
                raise RequestError(401, 'Inicia sesión para continuar.')
            if role and account['role'] != role:
                raise RequestError(403, 'Tu cuenta no tiene permiso para esta operación.')
            return account

        def read_json(self, max_bytes=4096):
            if self.headers.get_content_type() != 'application/json':
                raise RequestError(415, 'Usa application/json.')
            length = self.headers.get('Content-Length', '')
            if not re.fullmatch(r'[0-9]{1,6}', length) or not 0 < int(length) <= max_bytes:
                raise RequestError(400, 'La solicitud está vacía o es demasiado grande.')
            payload = json.loads(self.rfile.read(int(length)))
            if not isinstance(payload, dict):
                raise RequestError(400, 'La solicitud debe ser un objeto JSON.')
            return payload

        def log_request(self, code='-', size='-'):
            self.log_message('%s %s %s',self.command,self.path.split('?')[0],code)

        def google(self, request):
            host=self.headers.get('Host')
            if host==f'127.0.0.1:{self.server.server_port}':
                config=google_access.client()
                redirect=f'http://{host}/api/google/callback'
            else:
                config,redirect=google_access.web_client(host)
            if request.path=='/api/google/status':
                self.send_json(200,dict(google=bool(config),correo=notices.configured()))
                return
            cookie='tl_oauth=; Max-Age=0; Path=/api/google; HttpOnly; SameSite=Lax'
            location='/?google=config'
            if config and request.path=='/api/google/start':
                slug=parse_qs(request.query).get('ruta',[''])[0]
                if not re.fullmatch('[a-z0-9-]+',slug) or not resolve_route(db_path,slug):
                    slug=''
                location,nonce=google_access.start(config,redirect,slug)
                cookie=f'tl_oauth={nonce}; Max-Age=600; Path=/api/google; HttpOnly; SameSite=Lax'
            elif config:
                try:
                    profile=google_access.identity(config,redirect,parse_qs(request.query),self.headers.get('Cookie',''))
                    token=google_session(db_path,profile)
                    cookie=f'turnolab={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age=28800'
                    location='/'+profile.get('route','')
                except RequestError:
                    location='/?google=existing'
                except Exception:
                    location='/?google=failed'
            self.send_response(303)
            self.send_header('Cache-Control','no-store')
            self.send_header('Referrer-Policy','no-referrer')
            self.send_header('Location',location)
            self.send_header('Set-Cookie',cookie)
            self.end_headers()

        def do_GET(self):
            request = urlsplit(self.path)
            if request.path in ('/api/google/start','/api/google/status','/api/google/callback'):
                self.google(request)
                return
            slug = parse_qs(request.query,keep_blank_values=True).get('ruta',[None])[0]
            only = None
            if slug is not None and request.path in ('/api/laboratorios','/api/reservas'):
                only = resolve_route(db_path,slug)
                if not only:
                    self.send_json(404,{'mensaje':'No existe esta agenda.'})
                    return
            if request.path == '/api/laboratorios':
                self.send_json(200, resources(db_path, None if only else current_account(db_path, self.token()), include_logo=True, only=only))
                return
            if request.path == '/api/horarios':
                query = parse_qs(request.query)
                try:
                    self.send_json(200, get_schedule(db_path, query.get('laboratorio', [''])[0], query.get('fecha', [''])[0],query.get('servicio',[None])[0]))
                except RequestError as error:
                    self.send_json(error.status, {'mensaje': str(error)})
                return
            if request.path in ('/api/calendario', '/api/admin/agenda'):
                query = parse_qs(request.query)
                try:
                    if request.path == '/api/calendario':
                        data = get_calendar(db_path, query.get('laboratorio', [''])[0], query.get('mes', [''])[0],query.get('servicio',[None])[0])
                    else:
                        data = admin_day(db_path, query.get('fecha', [''])[0], self.require_account())
                    self.send_json(200, data)
                except RequestError as error:
                    self.send_json(error.status, {'mensaje': str(error)})
                return
            receipt_match = re.fullmatch(r'/api/reservas/(TL-([0-9]{4,12}))\.pdf', request.path)
            if receipt_match:
                folio, identifier = receipt_match.groups()
                try:
                    account = self.require_account('estudiante')
                    with closing(connect(db_path)) as db:
                        row = db.execute('SELECT * FROM reservations WHERE id = ? AND account_id = ?', (int(identifier), account['id'])).fetchone()
                    if not row:
                        raise RequestError(404, 'El comprobante corresponde a una reserva activa de tu cuenta.')
                    booking = dict(row)
                    resource = find_resource(db_path, row['lab'])
                    booking['lab'] = resource['nombre'].removesuffix(' · '+resource.get('medico',''))
                    booking['doctor'] = resource.get('medico')
                    booking['address'] = resource['direccion']
                    booking['instructions'] = resource.get('instrucciones')
                    self.send_content(200, receipt_pdf(booking), 'application/pdf', filename=f'{folio}-TurnoLab.pdf')
                except RequestError as error:
                    self.send_json(error.status, {'mensaje': str(error)})
                return
            if request.path == '/api/sesion':
                self.send_json(200, public_account(current_account(db_path, self.token())))
                return
            if request.path == '/api/reservas':
                try:
                    self.send_json(200, list_reservations(db_path, self.require_account(), only))
                except RequestError as error:
                    self.send_json(error.status, {'mensaje': str(error)})
                return
            assets = {'/': ('index.html', 'text/html'), '/app.js': ('app.js', 'text/javascript'), '/style.css': ('style.css', 'text/css')}
            assets['/favicon.svg'] = ('favicon.svg', 'image/svg+xml')
            if re.fullmatch('/[a-z0-9-]+/?',request.path) and resolve_route(db_path,request.path.strip('/')):
                assets[request.path] = assets['/']
            if request.path in assets:
                filename, content_type = assets[request.path]
                self.send_content(200, (BASE / 'public' / filename).read_bytes(), f'{content_type}; charset=utf-8')
                return
            self.send_json(404, {'mensaje': 'Ruta no encontrada.'})

        def do_POST(self):
            path = urlsplit(self.path).path
            try:
                if path == '/api/logout':
                    with closing(connect(db_path)) as db, db:
                        db.execute('DELETE FROM sessions WHERE digest = ?', (session_digest(self.token()),))
                    self.send_json(200, None, 'turnolab=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0')
                    return
                if path == '/api/color':
                    owner=self.require_account()
                    payload=self.read_json()
                    lab=payload.get('laboratorio')
                    site=find_resource(db_path,lab,owner)
                    if not site['gestion'] or site.get('clinica'):
                        raise RequestError(403,'Solo el responsable del espacio puede modificar el color.')
                    with closing(connect(db_path)) as db, db:
                        write_color(db,lab,payload.get('color'))
                    self.send_json(200,{'color':payload['color']})
                    return
                if path == '/api/registro':
                    create_account(db_path, self.read_json())
                    self.send_json(201, {'mensaje': 'Cuenta creada. Ya puedes entrar.'})
                    return
                if path == '/api/login':
                    token, account = sign_in(db_path, self.read_json())
                    self.send_json(200, account, f'turnolab={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age=28800')
                    return
                if path == '/api/reservas':
                    self.send_json(201, reserve(db_path, self.read_json(), self.require_account('estudiante')))
                    return
                if path == '/api/medicos':
                    self.send_json(201,add_doctor(db_path,self.read_json(),self.require_account()))
                    return
                if path == '/api/calificaciones':
                    self.send_json(201,rate(db_path,self.read_json(),self.require_account('estudiante')))
                    return
                if path == '/api/configuracion':
                    self.send_json(200,save_settings(db_path,self.read_json(32000),self.require_account()))
                    return
                if path == '/api/bloqueos':
                    account = self.require_account()
                    change_block(db_path, self.read_json(), account)
                    self.send_json(200, {'mensaje': 'Disponibilidad actualizada.'})
                    return
                if path == '/api/espacios':
                    account = self.require_account()
                    self.send_json(201, create_space(db_path, self.read_json(300000), account))
                    return
                self.send_json(404, {'mensaje': 'Ruta no encontrada.'})
            except (json.JSONDecodeError, UnicodeDecodeError):
                self.send_json(400, {'mensaje': 'El JSON enviado no es válido.'})
            except RequestError as error:
                self.send_json(error.status, {'mensaje': str(error)})

        def do_DELETE(self):
            match = re.fullmatch(r'/api/reservas/TL-([0-9]{4,12})', urlsplit(self.path).path)
            if not match:
                self.send_json(404, {'mensaje': 'Ruta no encontrada.'})
                return
            try:
                cancel(db_path, int(match.group(1)), self.require_account('estudiante'))
                self.send_json(200, {'mensaje': 'Reserva cancelada. El horario vuelve a estar disponible.'})
            except RequestError as error:
                self.send_json(error.status, {'mensaje': str(error)})

    return ThreadingHTTPServer((host, port), Handler)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Agenda local de TurnoLab')
    parser.add_argument('--port', type=int, default=8091)
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--db', type=Path, default=BASE / 'turnolab.sqlite3')
    parser.add_argument('--aula', action='store_true', help='Crea las cuentas de práctica en la base local.')
    parser.add_argument('--abrir', action='store_true', help='Abre TurnoLab en el navegador predeterminado.')
    options = parser.parse_args()
    local_config.load_mail()
    with create_server(options.host, options.port, options.db, options.aula) as server:
        url = f'http://127.0.0.1:{server.server_port}'
        print(f'TurnoLab disponible en {url}', flush=True)
        if notices.configured():
            threading.Thread(target=notices.worker,args=(options.db,),daemon=True).start()
        else:
            print('Correo en modo de vista previa. No se enviarán mensajes externos.')
        if options.abrir:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
