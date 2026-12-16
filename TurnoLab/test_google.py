import io, json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs,urlsplit
import server,google_access as oauth

class GoogleTest(unittest.TestCase):
    def test_mobile_recipient(self):
        redirect='https://agenda.example.org/api/google/callback'
        cfg=dict(client_id='test',client_secret='example')
        with patch.dict('os.environ',TURNOLAB_MOBILE_RECIPIENT='owner@example.org'):
            for email in ('other@example.org','owner@example.org'):
                url,nonce=oauth.start(cfg,redirect,'dental-sonrisa')
                q=parse_qs(urlsplit(url).query)
                q['code']=['test']
                profile=dict(sub='abc',email_verified=True,email=email)
                with patch.object(oauth,'urlopen',side_effect=[io.BytesIO(b'{"access_token":"test"}'),io.BytesIO(json.dumps(profile).encode())]):
                    if email.startswith('other'):
                        with self.assertRaises(ValueError):
                            oauth.identity(cfg,redirect,q,'tl_oauth='+nonce)
                    else:
                        self.assertEqual(oauth.identity(cfg,redirect,q,'tl_oauth='+nonce)['route'],'dental-sonrisa')

    def test_live_mobile(self):
        import mobile_live, threading
        from http.client import HTTPConnection
        host='test.trycloudflare.com'
        origin='https://'+host
        with tempfile.TemporaryDirectory() as tmp, patch.dict('os.environ'), mobile_live.live_server(origin,0,Path(tmp)/'m.db','owner@example.org') as http:
            threading.Thread(target=http.serve_forever,daemon=True).start()
            try:
                for url,method,source,status in [('/api/google/status','GET',origin,200),('/api/registro','POST',origin,403),('/api/reservas','POST','https://other.example',403),('/dental-sonrisa','GET',origin,200)]:
                    conn=HTTPConnection('127.0.0.1',http.server_port,timeout=5)
                    conn.request(method,url,headers={'Host':host,'X-Forwarded-Proto':'https','Origin':source})
                    with conn.getresponse() as response:
                        self.assertEqual(response.status,status)
                    conn.close()
            finally:
                http.shutdown()

    def test_session_and_collision(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'test.db'
            server.initialize(path)
            profile=dict(sub='one',name='Usuario de Prueba',email='user@example.test')
            first=server.current_account(path,server.google_session(path,profile))
            second=server.current_account(path,server.google_session(path,profile))
            self.assertEqual(first['id'],second['id'])
            self.assertEqual(first['role'],'estudiante')
            with self.assertRaises(server.RequestError):
                server.google_session(path,dict(profile,sub='other'))

    def test_callback(self):
        client=dict(client_id='test',client_secret='test')
        redirect='http://127.0.0.1:1234/api/google/callback'
        link,nonce=oauth.start(client,redirect)
        q=parse_qs(urlsplit(link).query)
        self.assertEqual(q['code_challenge_method'],['S256'])
        q['code']=['demo']
        with self.assertRaises(ValueError):
            oauth.identity(client,redirect,q,'')
        profile=dict(sub='one',email_verified=True,email='user@example.test')
        with patch.object(oauth,'urlopen',side_effect=[io.BytesIO(b'{"access_token":"test"}'),io.BytesIO(json.dumps(profile).encode())]):
            self.assertEqual(oauth.identity(client,redirect,q,'tl_oauth='+nonce),profile)
        with self.assertRaises(ValueError):
            oauth.identity(client,redirect,q,'tl_oauth='+nonce)

    def test_gmail_delivery(self):
        import gmail_sender,notices
        from email.message import EmailMessage
        from unittest.mock import patch
        with patch.object(gmail_sender.oauth,'client',return_value=dict(client_id='example',client_secret='example')), patch.object(gmail_sender,'fetch',side_effect=[dict(access_token='temp'),dict(id='accepted')]) as post:
            message=EmailMessage()
            message['To']='paciente@example.test'
            message.set_content('Confirmación de prueba')
            gmail_sender.deliver(message,'sample')
            self.assertTrue(post.call_args.args[0].endswith('/users/me/messages/send'))
            self.assertIn('raw',json.loads(post.call_args.args[2]))

    def test_web_client(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'web.json'
            callback='https://agenda.example.org/api/google/callback'
            path.write_text(json.dumps(dict(web=dict(redirect_uris=[callback],client_id='test.apps.googleusercontent.com',client_secret='test'))))
            with patch.dict('os.environ',TURNOLAB_PUBLIC_ORIGIN='https://agenda.example.org',TURNOLAB_GOOGLE_WEB_JSON=str(path)):
                self.assertEqual(oauth.web_client('agenda.example.org')[1],callback)
                self.assertEqual(oauth.web_client('otro.example.org'),(None,None))
                self.assertEqual(oauth.web_client('192.168.1.19:51697'),(None,None))
