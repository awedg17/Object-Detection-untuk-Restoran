import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import webbrowser

ROOT = Path(__file__).resolve().parent
FILES = {'/': ('index.html', 'text/html'), '/ui.mjs': ('ui.mjs', 'text/javascript'), '/engine.mjs': ('engine.mjs', 'text/javascript')}

class LocalApp(BaseHTTPRequestHandler):
    def do_GET(self):
        target = FILES.get(self.path)
        if not target:
            self.send_error(404)
            return
        name, mime = target
        body = (ROOT / name).read_bytes()
        self.send_response(200)
        self.send_header('Content-Type', mime + '; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Security-Policy', "default-src 'self'; style-src 'unsafe-inline'; media-src blob:; img-src 'self' blob: data:; object-src 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--test', action='store_true')
    parser.add_argument('--port', type=int, default=8769)
    args = parser.parse_args()
    with ThreadingHTTPServer(('127.0.0.1', 0 if args.test else args.port), LocalApp) as server:
        url = f'http://127.0.0.1:{server.server_port}'
        print(url, flush=True)
        if not args.test:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
