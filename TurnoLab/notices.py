"""Avisos por reserva. Las fechas se expresan en la hora local de la agenda."""
import logging
import gmail_sender
import os
import smtplib
import sqlite3
import ssl
import threading
from contextlib import closing
from datetime import datetime
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

wake = threading.Event()


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS notifications (
        booking INTEGER NOT NULL REFERENCES reservations(id) ON DELETE CASCADE,
        kind TEXT NOT NULL, due INTEGER NOT NULL, expires INTEGER NOT NULL,
        retry INTEGER NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
        state TEXT NOT NULL, message_id TEXT NOT NULL,
        PRIMARY KEY (booking,kind))""")
    db.execute("CREATE INDEX IF NOT EXISTS pending_mail ON notifications(state,retry)")


def configured():
    if os.getenv('TURNOLAB_DEMO'): return False
    return gmail_sender.store.exists() or all(os.getenv('TURNOLAB_SMTP_' + k) for k in ('HOST','USER','PASSWORD','FROM'))


def compose(row, kind):
    date = datetime.fromisoformat(row['day']).strftime('%d/%m/%Y')
    title = 'Reserva confirmada' if kind == 'confirmacion' else 'Recordatorio de cita'
    body = (f"Hola, {row['name']}.\n\n"
            f"Tu cita en {row['clinic']} está confirmada para el {date} a las {row['hour']}.\n"
            f"Duración: {row['duration']} minutos.\nFolio: TL-{row['id']:04}.\n\n"
            "Puedes consultar tu comprobante o cancelar antes de la cita desde Mis reservas.\n\nTurnoLab")
    return {'asunto': f"{title} · TL-{row['id']:04}", 'texto': body}


def booking(db, identifier):
    return db.execute("""SELECT r.*, a.email, COALESCE(s.name,
        CASE r.lab WHEN 'redes' THEN 'Laboratorio de Redes' ELSE 'Laboratorio de Software' END) || COALESCE(' · ' || d.name,'') AS clinic
        FROM reservations r JOIN accounts a ON a.id=r.account_id
        LEFT JOIN doctors d ON r.lab='medico-'||d.id LEFT JOIN spaces s ON COALESCE(d.clinic,r.lab)='espacio-' || s.id WHERE r.id=?""", (identifier,)).fetchone()


def enqueue(db, identifier, now=None):
    row = booking(db, identifier)
    now = int(now if now is not None else datetime.now().timestamp())
    start = int(datetime.fromisoformat(row['day']+'T'+row['hour']).timestamp())
    preview = not configured() or row['email'].endswith('.test')
    notices = [('confirmacion', now)]
    if start-86400 > now:
        notices.append(('recordatorio', start-86400))
    result = {'prueba':preview, 'recordatorio':len(notices)>1, 'muestras':[]}
    for kind, due in notices:
        if preview:
            result['muestras'].append(compose(row,kind))
            continue
        db.execute("""INSERT INTO notifications (booking,kind,due,expires,retry,state,message_id)
                    VALUES (?,?,?,?,?,'pending',?)""",
                   (identifier, kind, due, start, due, make_msgid(domain='turnolab.local')))
    return result


def send(row, job):
    content = compose(row, job['kind'])
    message = EmailMessage()
    try:
        oauth=gmail_sender.credentials()
    except Exception as exc:
        raise ValueError('No se pudo abrir la autorización de Gmail.') from exc
    message['From'] = oauth[0] if oauth else os.environ['TURNOLAB_SMTP_FROM']
    message['To'] = row['email']
    message['Subject'] = content['asunto']
    message['Message-ID'] = job['message_id']
    message['Date'] = formatdate(localtime=True)
    message.set_content(content['texto'])
    if oauth:
        return gmail_sender.deliver(message,oauth[1])
    host = os.environ['TURNOLAB_SMTP_HOST']
    port = int(os.getenv('TURNOLAB_SMTP_PORT','587'))
    context = ssl.create_default_context()
    transport = (smtplib.SMTP_SSL(host,port,timeout=15,context=context) if port==465
                 else smtplib.SMTP(host,port,timeout=15))
    with transport as smtp:
        if port != 465:
            smtp.starttls(context=context)
        smtp.login(os.environ['TURNOLAB_SMTP_USER'], os.environ['TURNOLAB_SMTP_PASSWORD'])
        smtp.send_message(message, to_addrs=[row['email']])


def dispatch(path, now=None, deliver=send):
    now = int(now if now is not None else datetime.now().timestamp())
    with closing(sqlite3.connect(path, timeout=5)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute('BEGIN IMMEDIATE')
        db.execute("DELETE FROM notifications WHERE expires<=?", (now,))
        job = db.execute("""SELECT * FROM notifications n WHERE state='pending' AND retry<=?
                         AND (kind='confirmacion' OR EXISTS (SELECT 1 FROM notifications c
                         WHERE c.booking=n.booking AND c.kind='confirmacion' AND c.state='sent'))
                         ORDER BY due LIMIT 1""",(now,)).fetchone()
        if not job:
            return False
        key = (job['booking'],job['kind'])
        # Reservar la tarea por cinco minutos sin bloquear la base durante SMTP.
        db.execute("UPDATE notifications SET retry=? WHERE booking=? AND kind=?", (now+300,*key))
        db.commit()
        row = booking(db,job['booking'])
        if not row:
            return True
        try:
            deliver(row,job)
        except (OSError, smtplib.SMTPException, ValueError, KeyError) as exc:
            logging.warning('Aviso TL-%04d pendiente (%s)', job['booking'],type(exc).__name__)
            delay = min(3600,60*2**min(6,job['attempts']))
            db.execute("""UPDATE notifications SET retry=?, attempts=attempts+1
                          WHERE booking=? AND kind=?""",(now+delay,*key))
        else:
            db.execute("UPDATE notifications SET state='sent' WHERE booking=? AND kind=?",key)
            if job['kind']=='confirmacion':
                db.execute("""DELETE FROM notifications WHERE booking=? AND kind='recordatorio'
                            AND due<=? AND state='pending'""",(job['booking'],now))
        return True


def worker(path):
    while True:
        wake.clear()
        try:
            while dispatch(path):
                pass
        except sqlite3.Error as exc:
            logging.warning('Reintentando la cola de correo (%s)',type(exc).__name__)
        wake.wait(15)
