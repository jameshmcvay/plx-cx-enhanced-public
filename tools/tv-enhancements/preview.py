#!/usr/bin/env python3
"""Loopback-only preview. No TV transport, subprocesses, boot hooks or root actions."""
import argparse
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import secrets
import time
from prompt import Prompt

ROOT = Path(__file__).resolve().parent


class Preview(HTTPServer):
    def __init__(self, port):
        super().__init__(('127.0.0.1', port), Handler)
        self.prompt = None
        self.run_id = None
        self.origin = 'http://127.0.0.1:' + str(self.server_port)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def send(self, status, content, kind='application/json'):
        self.send_response(status)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(content)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'self'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        files = {'/': ('index.html', 'text/html'), '/preview.js': ('preview.js', 'text/javascript'),
                 '/theme.css': ('theme.css', 'text/css')}
        if self.path not in files:
            return self.send(404, b'{}')
        name, kind = files[self.path]
        self.send(200, (ROOT / name).read_bytes(), kind)

    def do_POST(self):
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 1024:
                raise ValueError('body size')
            # Drain bounded requests before refusal; unread bytes can cause a TCP
            # reset that truncates the response on macOS.
            payload = self.rfile.read(size)
            if self.path != '/event' or self.headers.get('Origin') != self.server.origin:
                return self.send(403, b'{}')
            data = json.loads(payload)
            now = time.monotonic()
            if data['action'] == 'new':
                # A deliberate preview restart simulates a fresh boot. Never automatic.
                self.server.prompt = Prompt()
                self.server.run_id = secrets.token_hex(16)
                state = self.server.prompt.snapshot(now)
            else:
                if self.server.prompt is None or data.get('run') != self.server.run_id:
                    return self.send(409, b'{}')
                state = self.server.prompt.event(data['action'], now)
            state['run'] = self.server.run_id
            self.send(200, json.dumps(state).encode())
        except (ValueError, KeyError, TypeError):
            self.send(400, b'{}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8766)
    args = parser.parse_args()
    server = Preview(args.port)
    print(server.origin, flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
