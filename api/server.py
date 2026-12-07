#!/usr/bin/env python3
"""Familjens statistik för Gångerkungen: ett litet API med SQLite, bara för hemmanätet.

Körs bakom nginx (som bara släpper in hemmanätet) och lyssnar bara på 127.0.0.1.
  GET    /players        alla spelare
  PUT    /players/<id>   spara en spelare (den nyaste versionen vinner, enligt "updated")
  DELETE /players/<id>   ta bort en spelare (bara från telefonen som har den)
Inga beroenden utöver Python 3.
"""
import json, os, re, sqlite3, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get('GK_PORT', '8791'))
DB = os.environ.get('GK_DB', os.path.expanduser('~/.local/share/gangerkungen/family.db'))
# Gamla appen (GitHub Pages) får skicka sina spelare hit en gång när man flyttar
CORS_ORIGINS = {'https://perkarom.github.io'}
MAX_BODY = 1_000_000
ID_RE = re.compile(r'^[A-Za-z0-9_-]{1,40}$')


def db():
    c = sqlite3.connect(DB, timeout=10)
    c.execute('PRAGMA journal_mode=WAL')
    c.execute('''CREATE TABLE IF NOT EXISTS players (
        id TEXT PRIMARY KEY, name TEXT NOT NULL, avatar TEXT NOT NULL, device TEXT NOT NULL,
        updated INTEGER NOT NULL, data TEXT NOT NULL)''')
    return c


class H(BaseHTTPRequestHandler):
    server_version = 'gangerkungen'

    def log_message(self, fmt, *args):  # kort logg till journalen
        sys.stderr.write('%s %s\n' % (self.command, self.path))

    def cors(self):
        o = self.headers.get('Origin')
        if o in CORS_ORIGINS:
            self.send_header('Access-Control-Allow-Origin', o)
            self.send_header('Vary', 'Origin')
            self.send_header('Access-Control-Allow-Methods', 'GET, PUT, OPTIONS')
            self.send_header('Access-Control-Allow-Headers', 'Content-Type')
            self.send_header('Access-Control-Allow-Private-Network', 'true')
            self.send_header('Access-Control-Max-Age', '600')

    def reply(self, code, obj=None):
        body = json.dumps(obj, ensure_ascii=False).encode() if obj is not None else b''
        self.send_response(code)
        self.cors()
        self.send_header('Cache-Control', 'no-store')
        if obj is not None:
            self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def pid(self):
        m = re.match(r'^/players/([^/?]+)', self.path)
        return m.group(1) if m and ID_RE.match(m.group(1)) else None

    def do_OPTIONS(self):
        self.reply(204)

    def do_GET(self):
        if self.path.split('?')[0].rstrip('/') != '/players':
            return self.reply(404, {'error': 'not found'})
        with db() as c:
            rows = c.execute('SELECT id, name, avatar, device, updated, data FROM players ORDER BY name').fetchall()
        self.reply(200, [{'id': r[0], 'name': r[1], 'avatar': r[2], 'device': r[3], 'updated': r[4],
                          'data': json.loads(r[5])} for r in rows])

    def do_PUT(self):
        pid = self.pid()
        if not pid:
            return self.reply(404, {'error': 'not found'})
        n = int(self.headers.get('Content-Length') or 0)
        if n <= 0 or n > MAX_BODY:
            return self.reply(413, {'error': 'too large'})
        try:
            b = json.loads(self.rfile.read(n))
            name = str(b['name']).strip()[:20]
            avatar = str(b['avatar'])[:8]
            device = str(b['device'])[:40]
            updated = int(b['updated'])
            data = b['data']
            if not name or not isinstance(data, dict):
                raise ValueError
        except Exception:
            return self.reply(400, {'error': 'bad request'})
        with db() as c:
            row = c.execute('SELECT updated FROM players WHERE id=?', (pid,)).fetchone()
            if row and row[0] > updated:
                return self.reply(200, {'ok': True, 'stale': True})  # servern har en nyare version
            c.execute('INSERT OR REPLACE INTO players (id, name, avatar, device, updated, data) VALUES (?,?,?,?,?,?)',
                      (pid, name, avatar, device, updated, json.dumps(data, ensure_ascii=False)))
        self.reply(200, {'ok': True})

    def do_DELETE(self):
        pid = self.pid()
        dev = re.search(r'[?&]device=([A-Za-z0-9_-]{1,40})', self.path)
        if not pid or not dev:
            return self.reply(400, {'error': 'bad request'})
        with db() as c:
            c.execute('DELETE FROM players WHERE id=? AND device=?', (pid, dev.group(1)))
        self.reply(200, {'ok': True})


if __name__ == '__main__':
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    db().close()
    ThreadingHTTPServer(('127.0.0.1', PORT), H).serve_forever()
