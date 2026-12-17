"""Local fallback for a trusted private Wi-Fi network. No separate database."""
import ipaddress
import socket
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from docker_tunnel import LOCAL, snapshot


class WifiHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def forward(self):
        if (self.headers.get('Host') != self.server.address or
                ipaddress.ip_address(self.client_address[0]) not in self.server.network or
                not self.path.startswith('/') or self.path.startswith('//')):
            return self.send_error(403)
        if self.command != 'GET' and self.headers.get('Origin') != 'http://' + self.server.address:
            return self.send_error(403)
        length = self.headers.get('Content-Length', '0')
        if not length.isdecimal() or len(length) > 7 or int(length) > 2000000:
            return self.send_error(413)
        backend = HTTPConnection('127.0.0.1', 18091, timeout=15)
        try:
            headers = {key: self.headers[key] for key in ('Host', 'Cookie', 'Content-Type') if key in self.headers}
            backend.request(self.command, self.path, self.rfile.read(int(length)), headers)
            response = backend.getresponse()
            data = response.read()
            self.send_response(response.status)
            for key, value in response.getheaders():
                if key.lower() in ('content-type', 'content-disposition', 'set-cookie', 'location', 'cache-control'):
                    self.send_header(key, value)
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except (OSError, HTTPException):
            self.send_error(502)
        finally:
            backend.close()

    do_GET = do_POST = do_DELETE = forward


if __name__ == '__main__':
    snapshot(LOCAL)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.connect(('192.0.2.1', 80))
        host = sock.getsockname()[0]
    if not ipaddress.ip_address(host).is_private:
        raise SystemExit('Se necesita una red privada de confianza.')
    with ThreadingHTTPServer((host, 18092), WifiHandler) as http:
        http.network = ipaddress.ip_network(host + '/24', strict=False)
        http.address = host + ':18092'
        print('Mismo Wi-Fi. Solo datos de prueba. Para detener pulsa Ctrl+C.', flush=True)
        print('http://' + http.address, flush=True)
        http.serve_forever()
