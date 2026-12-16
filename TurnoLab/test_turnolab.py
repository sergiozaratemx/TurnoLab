import json
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from http.client import HTTPConnection
from pathlib import Path

from server import HOURS, create_server


class ReservationTests(unittest.TestCase):
    def start_server(self):
        self.server = create_server('127.0.0.1', 0, self.db, classroom=True)
        self.worker = threading.Thread(target=self.server.serve_forever)
        self.worker.start()

    def stop_server(self):
        self.server.shutdown()
        self.worker.join()
        self.server.server_close()

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.db = Path(self.directory.name) / 'test.sqlite3'
        self.start_server()
        self.addCleanup(self.stop_server)
        self.day = (date.today() + timedelta(days=1)).isoformat()
        self.payload = {'laboratorio': 'redes', 'fecha': self.day, 'hora': '09:00'}
        self.login()

    def http(self, path, payload=None, method=None, cookie=None):
        connection = HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
        try:
            body = None if payload is None else json.dumps(payload).encode()
            connection.request(method or ('POST' if payload is not None else 'GET'), path, body,
                               headers={'Content-Type': 'application/json', 'Cookie': self.cookie if cookie is None else cookie})
            with connection.getresponse() as response:
                body = response.read()
                kind = response.headers.get_content_type()
                self.set_cookie = response.headers.get('Set-Cookie')
                return response.status, json.loads(body) if kind == 'application/json' else body if kind == 'application/pdf' else body.decode()
        finally:
            connection.close()

    def login(self, email='estudiante@turnolab.test', password='TurnoLab2026'):
        self.assertEqual(self.http('/api/login', {'correo': email, 'password': password}, cookie='')[0], 200)
        self.cookie = self.set_cookie.split(';')[0]

    def schedule(self, lab='redes'):
        return self.http(f'/api/horarios?laboratorio={lab}&fecha={self.day}')

    def test_08_annual_calendar(self):
        last = (date.today() + timedelta(days=365)).isoformat()
        beyond = (date.today() + timedelta(days=366)).isoformat()
        url = f'/api/calendario?laboratorio=redes&mes={last[:7]}'
        status, days = self.http(url)
        self.assertEqual(status, 200)
        self.assertNotIn(beyond, days)
        self.assertEqual(self.http('/api/reservas', dict(self.payload, fecha=last))[0], 201)
        self.assertEqual(self.http(url)[1][last], days[last] - 1)
        self.assertEqual(self.http('/api/reservas', dict(self.payload, fecha=beyond))[0], 400)

    def test_01_browser_entry_catalog_and_schedule(self):
        self.assertIn('Agenda de turnos', self.http('/')[1])
        for asset in ('/app.js', '/style.css'):
            self.assertEqual(self.http(asset)[0], 200)
        self.assertEqual(len(self.http('/api/laboratorios')[1]), 2)
        self.assertEqual(self.schedule()[1][0], {'hora': '09:00', 'disponible': True, 'estado': 'disponible'})

    def test_02_reservation_survives_restart(self):
        status, reservation = self.http('/api/reservas', self.payload)
        self.assertEqual(status, 201)
        self.assertRegex(reservation['folio'], '^TL-[0-9]{4}$')
        self.stop_server()
        self.start_server()
        self.assertFalse(self.schedule()[1][0]['disponible'])
        self.assertTrue(self.schedule('software')[1][0]['disponible'])

    def test_03_parallel_requests_cannot_book_same_slot(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = pool.map(lambda _: self.http('/api/reservas', self.payload)[0], range(2))
            self.assertEqual(sorted(responses), [201, 409])

    def test_04_invalid_inputs_leave_slot_open(self):
        for invalid in ({'laboratorio': []}, {'fecha': '2000-01-01'}, {'hora': '08:00'}):
            with self.subTest(invalid=invalid):
                self.assertEqual(self.http('/api/reservas', dict(self.payload, **invalid))[0], 400)
        self.assertTrue(self.schedule()[1][0]['disponible'])

    def test_05_pdf_and_cancellation(self):
        _, reservation = self.http('/api/reservas', self.payload)
        route = f"/api/reservas/{reservation['folio']}"
        status, pdf = self.http(f'{route}.pdf')
        self.assertEqual(status, 200)
        self.assertTrue(pdf.startswith(b'%PDF-1.4'))
        self.assertEqual(self.http(f'{route}.pdf', cookie='')[0], 401)
        self.assertEqual(self.http(route, method='DELETE')[0], 200)
        self.assertTrue(self.schedule()[1][0]['disponible'])
        self.assertEqual(self.http('/api/reservas')[1][0]['estado'], 'cancelada')

    def test_06_admin_availability(self):
        block = {**self.payload, 'bloqueado': True}
        self.assertEqual(self.http('/api/bloqueos', block)[0], 403)
        self.login('admin@turnolab.test')
        self.assertEqual(self.http('/api/bloqueos', block)[0], 200)
        self.assertEqual(self.schedule()[1][0]['estado'], 'bloqueado')
        self.assertEqual(self.http(f'/api/calendario?laboratorio=redes&mes={self.day[:7]}')[1][self.day], 7)
        self.assertEqual(len(self.http(f'/api/admin/agenda?fecha={self.day}')[1]), 2)
        self.assertEqual(self.http('/api/bloqueos', {**block, 'bloqueado': False})[0], 200)
        self.assertTrue(self.schedule()[1][0]['disponible'])
        for hour in HOURS:
            self.assertEqual(self.http('/api/bloqueos', {**block, 'hora': hour})[0], 200)
        self.assertEqual(self.http(f'/api/calendario?laboratorio=redes&mes={self.day[:7]}')[1][self.day], 0)

    def test_clinic_brand(self):
        fields = dict(proposito='Dentista',nombre='Dental Norte',direccion='Calle Central 23',color='#127868')
        status, resource = self.http('/api/espacios',fields)
        self.assertEqual(status,201)
        link='/api/laboratorios?ruta='+resource['ruta']
        self.assertEqual(self.http(link,cookie='')[1][0]['color'],'#127868')
        data=dict(laboratorio=resource['id'],color='#ffeecc')
        self.assertEqual(self.http('/api/color',dict(data,color='red;'))[0],400)
        self.assertEqual(self.http('/api/color',data)[0],200)
        self.assertEqual(self.http(link,cookie='')[1][0]['color'],'#ffeecc')
        self.assertEqual(self.http('/api/color',dict(data,laboratorio='redes'))[0],403)
        self.assertEqual(self.http('/api/laboratorios')[1][0]['color'],'#202126')

    def test_07_workspace_setup_and_scope(self):
        fields = {'proposito': 'Consulta dental', 'nombre': 'Clínica Norte', 'direccion': 'Avenida Central 123'}
        status, resource = self.http('/api/espacios', fields)
        self.assertEqual(status, 201)
        self.assertEqual(len(self.http(f'/api/admin/agenda?fecha={self.day}')[1]), 1)
        self.assertEqual(self.http('/api/bloqueos', {**self.payload, 'laboratorio': resource['id'], 'bloqueado': True})[0], 200)
        self.assertTrue(self.schedule()[1][0]['disponible'])
        self.assertEqual(self.http('/api/logout', method='POST')[0], 200)
        self.assertEqual(self.http('/api/sesion')[1], None)


    def test_09_personalized_services(self):
        lab = self.http('/api/espacios',dict(proposito='Dental',nombre='Dental Sur',direccion='Centro 12'))[1]['id']
        cfg = dict(laboratorio=lab, inicio='09:00', fin='12:00', comida='10:30', regreso='11:00',
                   dias=list(range(7)), vacaciones=[], servicios=[
                       dict(nombre='Consulta',minutos=30,centavos=25000),
                       dict(nombre='Limpieza',minutos=60,centavos=55000)])
        save = '/api/configuracion'
        self.assertEqual(self.http(save,dict(cfg,laboratorio='redes'))[0],403)
        self.assertEqual(self.http(save,cfg)[0],200)
        self.assertEqual(len(self.schedule(lab)[1]),5)
        route = f'/api/horarios?laboratorio={lab}&fecha={self.day}&servicio=Limpieza'
        self.assertEqual([x['hora'] for x in self.http(route)[1]],['09:00','11:00'])
        body = dict(self.payload,laboratorio=lab,servicio='Consulta',hora='09:30')
        status, booking = self.http('/api/reservas',body)
        self.assertEqual(status,201)
        self.assertEqual(self.http('/api/reservas',dict(body,servicio='Limpieza',hora='09:00'))[0],409)
        self.assertEqual(self.http(save,dict(cfg,vacaciones=[[self.day,self.day]]))[0],409)
        self.assertEqual(self.http(save,dict(cfg,servicios=cfg['servicios'][1:]))[0],200)
        url = '/api/reservas/'+booking['folio']
        data = self.http(url+'.pdf')[1]
        self.assertIn(b'09:30 a 10:00',data)
        self.assertIn(b'250.00',data)
        self.assertEqual(self.http(url,method='DELETE')[0],200)
        self.assertEqual(self.http(save,dict(cfg,vacaciones=[[self.day,self.day]]))[0],200)
        self.assertEqual(self.schedule(lab)[1],[])
        self.assertEqual(self.http('/api/reservas',body)[0],400)
        self.assertEqual(self.http(save,dict(cfg,dias=[(date.fromisoformat(self.day).weekday()+1)%7]))[0],200)
        self.assertEqual(self.schedule(lab)[1],[])
        self.assertEqual(len(self.schedule()[1]),8)


    def test_10_clinic_links(self):
        data = dict(nombre='Déntal Sonrisa',direccion='Centro 128',proposito='Dentista')
        path = '/api/espacios'
        clinic = self.http(path,data)[1]
        self.assertEqual(clinic['ruta'],'dental-sonrisa')
        self.assertEqual(self.http(path,data)[1]['ruta'],'dental-sonrisa-2')
        self.assertEqual(self.http(path,dict(data,ruta='dental-sonrisa'))[0],409)
        self.assertEqual(self.http(path,dict(data,ruta='api'))[0],400)
        self.assertEqual(self.http(path,dict(data,ruta='clinica-sur'))[1]['ruta'],'clinica-sur')
        self.stop_server()
        self.start_server()
        self.assertEqual(self.http('/dental-sonrisa/',cookie='')[0],200)
        self.assertEqual(self.http('/inexistente')[0],404)
        spaces = self.http('/api/laboratorios?ruta=dental-sonrisa')[1]
        self.assertEqual([s['id'] for s in spaces],[clinic['id']])
        self.assertNotIn('config',spaces[0])
        for lab in ('redes',clinic['id']):
            self.assertEqual(self.http('/api/reservas',dict(self.payload,laboratorio=lab))[0],201)
        self.assertEqual(len(self.http('/api/reservas?ruta=dental-sonrisa')[1]),1)
        self.assertEqual(self.http('/api/reservas?ruta=inexistente')[0],404)


    def test_11_confirmation_reminder_and_cancel(self):
        import notices
        from unittest.mock import patch
        from datetime import datetime
        from server import connect
        from contextlib import closing
        day = (date.today()+timedelta(days=3)).isoformat()
        start = int(datetime.fromisoformat(day+'T09:00').timestamp())
        payload = dict(self.payload,fecha=day)
        preview = self.http('/api/reservas',payload)[1]
        self.assertEqual(len(preview['avisos']['muestras']),2)
        self.http('/api/reservas/'+preview['folio'],method='DELETE')
        with closing(connect(self.db)) as db, db:
            db.execute("UPDATE accounts SET email='paciente@example.org' WHERE email='estudiante@turnolab.test'")
        def book():
            with patch.object(notices,'configured',return_value=True):
                return self.http('/api/reservas',payload)[1]
        result = book()
        delivered = []
        def collect(row, job):
            delivered.append((row['email'], job['kind']))
        def tick(t):
            return notices.dispatch(self.db,t,collect)
        self.assertTrue(tick(start-90000))
        self.assertFalse(tick(start-86401))
        self.assertTrue(tick(start-86400))
        self.assertFalse(tick(start-86399))
        self.assertEqual(delivered,[('paciente@example.org','confirmacion'),('paciente@example.org','recordatorio')])
        self.http('/api/reservas/'+result['folio'],method='DELETE')
        again = book()
        tick(start-90000)
        self.http('/api/reservas/'+again['folio'],method='DELETE')
        self.assertFalse(tick(start-86400))
        self.assertEqual(len(delivered),3)
        payload['fecha'] = self.day
        with patch('notices.datetime',wraps=datetime) as clock:
            clock.now.return_value=datetime.fromisoformat(self.day+'T08:00')
            short=book()
        self.assertFalse(short['avisos']['recordatorio'])


    def test_12_doctor_selection_hours_and_ratings(self):
        from server import connect
        from contextlib import closing
        mail = 'medica@example.test'
        self.http('/api/registro',dict(nombre='Ana Ríos',correo=mail,password='TurnoLab2026'))
        self.login('admin@turnolab.test')
        def add(name,email=''):
            status,data=self.http('/api/medicos',dict(laboratorio='redes',nombre=name,especialidad='Consulta',correo=email))
            self.assertEqual(status,201)
            return data['id']
        a,b=add('Ana',mail),add('Luis')
        self.login(mail)
        catalog=self.http('/api/laboratorios')[1]
        self.assertEqual([x['id'] for x in catalog if x['gestion']],[a])
        cfg=next(x['config'] for x in catalog if x['id']==a)
        self.assertEqual(self.http('/api/configuracion',dict(cfg,laboratorio=b,inicio='10:00'))[0],403)
        self.assertEqual(self.http('/api/configuracion',dict(cfg,laboratorio=a,inicio='10:00'))[0],200)
        self.assertEqual(self.schedule(a)[1][0]['hora'],'10:00')
        self.login()
        status,assigned=self.http('/api/reservas',self.payload)
        self.assertEqual(status,201)
        self.assertEqual(assigned['medico'],'Luis')
        self.assertFalse(self.schedule()[1][0]['disponible'])
        self.assertIn('Luis',assigned['avisos']['muestras'][0]['texto'])
        self.assertIn(b'Luis',self.http('/api/reservas/'+assigned['folio']+'.pdf')[1])
        status,chosen=self.http('/api/reservas',dict(self.payload,laboratorio=a,hora='10:00'))
        self.assertEqual(chosen['medico'],'Ana')
        self.assertEqual(self.http('/api/reservas',dict(self.payload,hora='10:00'))[1]['medico'],'Luis')
        self.assertEqual(self.http('/api/reservas',dict(self.payload,hora='10:00'))[0],409)
        vote=dict(folio=chosen['folio'],estrellas=5)
        route='/api/calificaciones'
        self.assertEqual(self.http(route,vote)[0],403)
        with closing(connect(self.db)) as db, db:
            db.execute("UPDATE reservations SET day='2020-01-04' WHERE lab=?",(a,))
        self.login(mail)
        self.assertEqual(self.http(route,vote)[0],403)
        self.login()
        self.assertEqual(self.http(route,vote)[0],201)
        self.assertEqual(self.http(route,vote)[0],409)
        doctors=self.http('/api/laboratorios?ruta=laboratorio-de-redes')[1]
        self.assertEqual([(x['promedio'],x['votos']) for x in doctors if x.get('medico')],[(5.0,1),(None,0)])
        self.assertEqual(len(self.http('/api/reservas?ruta=laboratorio-de-redes')[1]),3)


if __name__ == '__main__':
    unittest.main()
