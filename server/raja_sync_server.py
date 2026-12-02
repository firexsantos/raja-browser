#!/usr/bin/env python3
"""Server sinkronisasi Raja Browser — satu file, hanya butuh Python 3.9+ (tanpa library tambahan).

Data pengguna dienkripsi di browser (end-to-end). Server hanya menyimpan blob terenkripsi per akun
dan TIDAK PERNAH menerima password asli: browser mengirim "auth_key" (turunan PBKDF2 dari password),
yang di server di-hash lagi dengan scrypt.

Jalankan:
    python3 raja_sync_server.py --host 127.0.0.1 --port 8787 --data /var/lib/raja-sync

Variabel lingkungan:
    RAJA_SYNC_REGISTER   1 = pendaftaran dibuka (bawaan), 0 = ditutup
    RAJA_SYNC_INVITE     kode undangan wajib saat mendaftar (kosong = tanpa kode)
    RAJA_SYNC_MAX_MB     ukuran maksimum data per akun dalam MB (bawaan 25)

Taruh di belakang reverse proxy HTTPS (mis. Caddy) — lihat server/README.md.

API (JSON, token di header Authorization: Bearer <token>):
    GET    /api/info                         -> {"name","version","register","invite"}
    POST   /api/register {username,auth_key,invite?} -> {"token"}
    POST   /api/login    {username,auth_key}         -> {"token"}
    POST   /api/logout
    GET    /api/blob                         -> isi blob (ETag = versi) | 404 bila kosong
    PUT    /api/blob   (If-Match: versi)     -> {"version"} | 409 bila versi tidak cocok
    DELETE /api/account
"""
import argparse
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = "1.0"
USER_RE = re.compile(r"^[a-zA-Z0-9_.-]{3,40}$")
TOKEN_DAYS = 180
_lock = threading.Lock()
_attempts = {}          # ip -> [waktu percobaan gagal]


def env_flag(name, default):
    return os.environ.get(name, default).strip().lower() in ("1", "true", "yes", "ya")


class Store:
    def __init__(self, folder):
        os.makedirs(folder, exist_ok=True)
        self.db = sqlite3.connect(os.path.join(folder, "raja-sync.db"), check_same_thread=False)
        self.db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL COLLATE NOCASE,
                salt BLOB NOT NULL, hash BLOB NOT NULL, created INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS tokens (
                token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL, created INTEGER NOT NULL,
                expires INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS blobs (
                user_id INTEGER PRIMARY KEY, version INTEGER NOT NULL, data BLOB NOT NULL, updated INTEGER NOT NULL);
        """)

    @staticmethod
    def _hash(auth_key, salt):
        return hashlib.scrypt(auth_key.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)

    def register(self, username, auth_key):
        salt = secrets.token_bytes(16)
        with _lock:
            try:
                cur = self.db.execute("INSERT INTO users(username, salt, hash, created) VALUES (?,?,?,?)",
                                      (username, salt, self._hash(auth_key, salt), int(time.time())))
                self.db.commit()
            except sqlite3.IntegrityError:
                return None
        return cur.lastrowid

    def check(self, username, auth_key):
        row = self.db.execute("SELECT id, salt, hash FROM users WHERE username=?", (username,)).fetchone()
        if not row:
            self._hash(auth_key, b"x" * 16)  # samakan waktu proses agar tidak bocor info akun
            return None
        uid, salt, h = row
        return uid if hmac.compare_digest(self._hash(auth_key, salt), h) else None

    def new_token(self, uid):
        tok = secrets.token_urlsafe(32)
        now = int(time.time())
        with _lock:
            self.db.execute("INSERT INTO tokens VALUES (?,?,?,?)",
                            (hashlib.sha256(tok.encode()).hexdigest(), uid, now, now + TOKEN_DAYS * 86400))
            self.db.execute("DELETE FROM tokens WHERE expires < ?", (now,))
            self.db.commit()
        return tok

    def user_for(self, tok):
        if not tok:
            return None
        row = self.db.execute("SELECT user_id FROM tokens WHERE token_hash=? AND expires>?",
                              (hashlib.sha256(tok.encode()).hexdigest(), int(time.time()))).fetchone()
        return row[0] if row else None

    def drop_token(self, tok):
        with _lock:
            self.db.execute("DELETE FROM tokens WHERE token_hash=?", (hashlib.sha256(tok.encode()).hexdigest(),))
            self.db.commit()

    def get_blob(self, uid):
        return self.db.execute("SELECT version, data FROM blobs WHERE user_id=?", (uid,)).fetchone()

    def put_blob(self, uid, data, expected):
        with _lock:
            row = self.db.execute("SELECT version FROM blobs WHERE user_id=?", (uid,)).fetchone()
            current = row[0] if row else 0
            if expected is not None and expected != current:
                return None, current
            new = current + 1
            self.db.execute("INSERT INTO blobs VALUES (?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET "
                            "version=excluded.version, data=excluded.data, updated=excluded.updated",
                            (uid, new, data, int(time.time())))
            self.db.commit()
        return new, current

    def delete_user(self, uid):
        with _lock:
            for t in ("blobs", "tokens"):
                self.db.execute(f"DELETE FROM {t} WHERE user_id=?", (uid,))
            self.db.execute("DELETE FROM users WHERE id=?", (uid,))
            self.db.commit()


def rate_limited(ip):
    now = time.time()
    with _lock:
        hits = [t for t in _attempts.get(ip, []) if now - t < 600]
        _attempts[ip] = hits
        return len(hits) >= 10           # maks 10 percobaan gagal per 10 menit per IP


def record_fail(ip):
    with _lock:
        _attempts.setdefault(ip, []).append(time.time())


class Handler(BaseHTTPRequestHandler):
    server_version = "RajaSync/" + VERSION
    store = None

    # ------------------------------------------------------------ util
    def _ip(self):
        fwd = self.headers.get("X-Forwarded-For", "")
        return fwd.split(",")[0].strip() if fwd else self.client_address[0]

    def _json(self, code, obj, headers=None):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _body(self, limit):
        n = int(self.headers.get("Content-Length") or 0)
        if n > limit:
            raise ValueError("terlalu besar")
        return self.rfile.read(n) if n else b""

    def _token(self):
        auth = self.headers.get("Authorization", "")
        return auth[7:].strip() if auth.startswith("Bearer ") else ""

    def _user(self):
        uid = self.store.user_for(self._token())
        if uid is None:
            self._json(401, {"error": "Sesi tidak valid, silakan masuk lagi"})
        return uid

    def log_message(self, fmt, *args):
        pass  # jangan catat isi permintaan

    # ------------------------------------------------------------ rute
    def do_GET(self):
        if self.path == "/api/info":
            return self._json(200, {"name": "Raja Browser Sync", "version": VERSION,
                                    "register": env_flag("RAJA_SYNC_REGISTER", "1"),
                                    "invite": bool(os.environ.get("RAJA_SYNC_INVITE"))})
        if self.path == "/api/blob":
            uid = self._user()
            if uid is None:
                return
            row = self.store.get_blob(uid)
            if not row:
                return self._json(404, {"error": "belum ada data"}, {"ETag": '"0"'})
            version, data = row
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("ETag", f'"{version}"')
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)
            return
        self._json(404, {"error": "tidak ditemukan"})

    def do_POST(self):
        ip = self._ip()
        try:
            data = json.loads(self._body(64 * 1024) or b"{}")
        except (ValueError, json.JSONDecodeError):
            return self._json(400, {"error": "permintaan tidak valid"})
        if self.path in ("/api/register", "/api/login"):
            if rate_limited(ip):
                return self._json(429, {"error": "Terlalu banyak percobaan. Coba lagi 10 menit lagi."})
            user = str(data.get("username", "")).strip()
            key = str(data.get("auth_key", ""))
            if not USER_RE.match(user) or not (32 <= len(key) <= 256):
                return self._json(400, {"error": "Username 3–40 karakter (huruf, angka, . _ -)"})
            if self.path == "/api/register":
                if not env_flag("RAJA_SYNC_REGISTER", "1"):
                    return self._json(403, {"error": "Pendaftaran di server ini ditutup"})
                invite = os.environ.get("RAJA_SYNC_INVITE", "")
                if invite and not hmac.compare_digest(invite, str(data.get("invite", ""))):
                    record_fail(ip)
                    return self._json(403, {"error": "Kode undangan salah"})
                uid = self.store.register(user, key)
                if uid is None:
                    return self._json(409, {"error": "Username sudah dipakai"})
            else:
                uid = self.store.check(user, key)
                if uid is None:
                    record_fail(ip)
                    return self._json(401, {"error": "Username atau password salah"})
            return self._json(200, {"token": self.store.new_token(uid), "username": user})
        if self.path == "/api/logout":
            self.store.drop_token(self._token())
            return self._json(200, {"ok": True})
        self._json(404, {"error": "tidak ditemukan"})

    def do_PUT(self):
        if self.path != "/api/blob":
            return self._json(404, {"error": "tidak ditemukan"})
        uid = self._user()
        if uid is None:
            return
        limit = int(float(os.environ.get("RAJA_SYNC_MAX_MB", "25")) * 1024 * 1024)
        try:
            data = self._body(limit)
        except ValueError:
            return self._json(413, {"error": "Data melebihi batas server"})
        if not data.startswith(b'{"app": "raja-browser"'):
            return self._json(400, {"error": "Format data tidak dikenal"})
        m = re.match(r'^"?(\d+)"?$', self.headers.get("If-Match", "").strip())
        new, cur = self.store.put_blob(uid, data, int(m.group(1)) if m else None)
        if new is None:
            return self._json(409, {"error": "Data di server lebih baru", "version": cur}, {"ETag": f'"{cur}"'})
        self._json(200, {"version": new}, {"ETag": f'"{new}"'})

    def do_DELETE(self):
        if self.path != "/api/account":
            return self._json(404, {"error": "tidak ditemukan"})
        uid = self._user()
        if uid is not None:
            self.store.delete_user(uid)
            self._json(200, {"ok": True})


def main():
    ap = argparse.ArgumentParser(description="Server sinkronisasi Raja Browser")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8787)
    ap.add_argument("--data", default=os.path.expanduser("~/.local/share/raja-sync-server"))
    a = ap.parse_args()
    Handler.store = Store(a.data)
    srv = ThreadingHTTPServer((a.host, a.port), Handler)
    print(f"Raja Browser Sync {VERSION} mendengarkan di http://{a.host}:{a.port}  (data: {a.data})", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
