import io, json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs,urlsplit
import server,google_access as oauth

class GoogleTest(unittest.TestCase):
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
