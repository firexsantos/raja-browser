"""Sinkronisasi antar-komputer, dua mode:
  - folder : satu file terenkripsi di folder cloud (Google Drive, Dropbox, OneDrive, Syncthing, …)
  - server : server sinkronisasi sendiri (mis. di VPS, lihat server/raja_sync_server.py) dengan akun
             yang didaftarkan dari browser. Enkripsi end-to-end: server hanya menyimpan blob terenkripsi
             dan tidak pernah menerima password asli.

- File: <folder>/raja-browser-sync.enc, dienkripsi Fernet (AES-128-CBC + HMAC) dengan kunci
  PBKDF2-SHA256 (600.000 iterasi) dari frasa sandi pengguna. Frasa sandi disimpan di keyring.
- Penggabungan dua arah: bookmark & password per item (yang terbaru menang), penghapusan
  dicatat sebagai "tombstone"; pengaturan tampilan/perilaku diambil dari sisi yang lebih baru;
  riwayat digabung (opsional).
"""
import base64
import hashlib
import json
import os
import socket
import threading
import time
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout,
                               QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox)

from .config import CLOUD_INVITE, CLOUD_NAME, CLOUD_SERVER, DATA_DIR

SYNC_NAME = "raja-browser-sync.enc"
STATE_FILE = DATA_DIR / "sync-state.json"
ITERATIONS = 600_000
TOMBSTONE_DAYS = 120
SETTINGS_KEYS = ["theme", "search_engine", "search_engines", "containers", "ai", "shortcuts", "tabs",
                 "adblock", "privacy", "bookmarks", "passwords", "translate"]


# ---------------------------------------------------------------- penyimpanan frasa sandi
def _secret(action, value=None, purpose="sync-passphrase"):
    attrs = {"application": "raja-browser", "purpose": purpose}
    try:
        import secretstorage
        conn = secretstorage.dbus_init()
        col = secretstorage.get_default_collection(conn)
        if col.is_locked():
            col.unlock()
        items = list(col.search_items(attrs))
        if action == "get":
            return items[0].get_secret().decode() if items else None
        for it in items:
            it.delete()
        if action == "set" and value:
            col.create_item(f"Raja Browser {purpose}", attrs, value.encode())
        return True
    except Exception:
        f = DATA_DIR / f".{purpose}"
        if action == "get":
            return f.read_text("utf-8") if f.exists() else None
        if action == "set" and value:
            fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as fh:
                fh.write(value)
        elif f.exists():
            f.unlink()
        return True


# ---------------------------------------------------------------- enkripsi file
_key_cache = {}


def _key(passphrase, salt):
    ck = (passphrase, salt)
    if ck not in _key_cache:
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
        raw = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=ITERATIONS) \
            .derive(passphrase.encode())
        _key_cache[ck] = base64.urlsafe_b64encode(raw)
    return _key_cache[ck]


class WrongPassphrase(Exception):
    pass


class AuthError(Exception):
    pass


class Conflict(Exception):
    pass


def decrypt_blob(raw, passphrase):
    from cryptography.fernet import Fernet, InvalidToken
    header, token = raw.split(b"\n", 1)
    h = json.loads(header)
    try:
        return json.loads(Fernet(_key(passphrase, base64.b64decode(h["salt"]))).decrypt(token.strip()))
    except InvalidToken:
        raise WrongPassphrase("Frasa sandi / password salah untuk data sinkronisasi ini")


def encrypt_blob(data, passphrase, salt=None):
    from cryptography.fernet import Fernet
    salt = salt or os.urandom(16)
    header = json.dumps({"app": "raja-browser", "v": 1, "kdf": "pbkdf2-sha256", "iter": ITERATIONS,
                         "salt": base64.b64encode(salt).decode()}).encode()
    token = Fernet(_key(passphrase, salt)).encrypt(json.dumps(data, ensure_ascii=False).encode())
    return header + b"\n" + token + b"\n"


def blob_salt(raw):
    try:
        return base64.b64decode(json.loads(raw.split(b"\n", 1)[0])["salt"])
    except Exception:
        return None


def read_file(path, passphrase):
    return decrypt_blob(Path(path).read_bytes(), passphrase)


def write_file(path, passphrase, data, salt=None):
    path = Path(path)
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    tmp.write_bytes(encrypt_blob(data, passphrase, salt))
    tmp.replace(path)


# ---------------------------------------------------------------- penyimpanan: folder / server
class FolderBackend:
    def __init__(self, folder):
        self.path = Path(folder) / SYNC_NAME

    def get(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        return (self.path.read_bytes() if self.path.exists() else None), None

    def put(self, raw, version):
        tmp = self.path.with_name(self.path.name + f".{os.getpid()}.tmp")
        tmp.write_bytes(raw)
        tmp.replace(self.path)


def auth_key(password, username):
    """Turunan password untuk login ke server. Berbeda dari kunci enkripsi (salt lain), jadi server
    tidak bisa memakai auth_key untuk membuka data."""
    raw = hashlib.pbkdf2_hmac("sha256", password.encode(), b"raja-browser-auth|" + username.lower().encode(), 200_000)
    return raw.hex()


def api(base, method, path, token=None, payload=None, raw=None, headers=None, timeout=25):
    import urllib.error
    import urllib.request
    url = base.rstrip("/") + path
    data = raw if raw is not None else (json.dumps(payload).encode() if payload is not None else None)
    h = {"User-Agent": "RajaBrowser-Sync", "Accept": "application/json"}
    if payload is not None:
        h["Content-Type"] = "application/json"
    if raw is not None:
        h["Content-Type"] = "application/octet-stream"
    if token:
        h["Authorization"] = f"Bearer {token}"
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers or {})


def api_error(body, default):
    try:
        return json.loads(body).get("error") or default
    except Exception:
        return default


class ServerBackend:
    def __init__(self, url, token):
        self.url, self.token = url, token

    def get(self):
        code, body, hdr = api(self.url, "GET", "/api/blob", self.token)
        if code == 401:
            raise AuthError("Sesi di server berakhir, silakan masuk lagi")
        if code == 404:
            return None, 0
        if code != 200:
            raise OSError(api_error(body, f"server menjawab {code}"))
        etag = (hdr.get("ETag") or hdr.get("Etag") or '"0"').strip('"')
        return body, int(etag or 0)

    def put(self, raw, version):
        code, body, _ = api(self.url, "PUT", "/api/blob", self.token, raw=raw,
                            headers={"If-Match": f'"{version or 0}"'})
        if code == 409:
            raise Conflict()
        if code == 401:
            raise AuthError("Sesi di server berakhir, silakan masuk lagi")
        if code != 200:
            raise OSError(api_error(body, f"server menjawab {code}"))


# ---------------------------------------------------------------- penggabungan
def _bkey(b):
    return b["url"].rstrip("/").lower()


def _pkey(e):
    return f'{e["host"]}\x00{e["username"]}'


def _merge_items(local, remote, keyf, stamp, tomb_local, tomb_remote):
    tombs = dict(tomb_remote)
    for k, ts in tomb_local.items():
        tombs[k] = max(ts, tombs.get(k, 0))
    out = {}
    for item in list(remote) + list(local):
        k = keyf(item)
        if k not in out or stamp(item) >= stamp(out[k]):
            out[k] = item
    merged = [it for k, it in out.items() if tombs.get(k, 0) < stamp(it)]
    cutoff = time.time() - TOMBSTONE_DAYS * 86400
    tombs = {k: ts for k, ts in tombs.items() if ts > cutoff and k not in {keyf(i) for i in merged}}
    return merged, tombs


def _settings_subset(data):
    return {k: data[k] for k in SETTINGS_KEYS if k in data}


def _hash(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


# ---------------------------------------------------------------- manajer
class SyncManager(QObject):
    status = Signal(str)
    merged = Signal(dict)      # hasil gabungan untuk diterapkan di thread utama

    def __init__(self, browser):
        super().__init__(browser)
        self.browser = browser
        self.config = browser.config
        self._lock = threading.Lock()
        self.merged.connect(self._apply)
        self.timer = QTimer(self, timeout=self.sync_async)
        self.reconfigure()

    def mode(self):
        return self.config.get("sync.mode", "folder")

    def server_url(self):
        return CLOUD_SERVER if self.mode() == "cloud" else self.config.get("sync.server_url", "")

    def enabled(self):
        if not self.config.get("sync.enabled") or not _secret("get"):
            return False
        if self.mode() in ("server", "cloud"):
            return bool(self.server_url() and _secret("get", purpose="sync-token"))
        return bool(self.config.get("sync.folder"))

    def backend(self):
        if self.mode() in ("server", "cloud"):
            return ServerBackend(self.server_url(), _secret("get", purpose="sync-token"))
        return FolderBackend(self.config.get("sync.folder", ""))

    def reconfigure(self):
        self.timer.stop()
        if self.enabled():
            self.timer.start(max(1, int(self.config.get("sync.interval_min", 10))) * 60_000)

    # ------------------------------------------------------------ snapshot lokal
    def _local(self):
        b = self.browser
        items = self.config.get("sync.items", {})
        snap = {"bookmarks": [dict(x) for x in b.bookmarks.items] if items.get("bookmarks", True) else None,
                "history": [list(h) for h in b.history] if items.get("history", False) else None,
                "settings": _settings_subset(self.config.data) if items.get("settings", True) else None,
                "passwords": None}
        if items.get("passwords", True):
            try:
                snap["passwords"] = [dict(e) for e in b.passwords.entries]
            except Exception:
                snap["passwords"] = None
        return snap

    def sync_async(self):
        if self.enabled():
            snap = self._local()
            threading.Thread(target=self._run, args=(snap, False), daemon=True).start()

    def sync_now_blocking(self):
        """Dipakai saat aplikasi ditutup."""
        if self.enabled():
            res = self._run(self._local(), True)
            if res:
                self._apply(res, quiet=True)

    def _run(self, snap, blocking):
        if not self._lock.acquire(blocking=blocking):
            return None
        try:
            return self._merge(snap, blocking)
        except (WrongPassphrase, AuthError) as e:
            self.status.emit(f"⚠ Sinkronisasi: {e}")
        except OSError as e:
            where = "server tidak bisa dihubungi" if self.mode() == "server" else "folder tidak bisa diakses"
            self.status.emit(f"⚠ Sinkronisasi gagal: {where} ({e.strerror or e})")
        except Exception as e:
            self.status.emit(f"⚠ Sinkronisasi gagal: {e}")
        finally:
            self._lock.release()
        return None

    def _merge(self, snap, blocking, attempt=0):
        passphrase = _secret("get")
        backend = self.backend()
        raw, version = backend.get()
        remote = decrypt_blob(raw, passphrase) if raw else {}
        try:
            state = json.loads(STATE_FILE.read_text("utf-8"))
        except (OSError, ValueError):
            state = {}
        now = int(time.time())
        out = {"updated": now, "device": socket.gethostname()}
        result = {}

        def tomb_from_snapshot(kind, current_keys):
            prev = set(state.get(f"{kind}_keys", []))
            return {k: now for k in prev - set(current_keys)}

        if snap["bookmarks"] is not None:
            loc = snap["bookmarks"]
            t_local = tomb_from_snapshot("bookmarks", [_bkey(b) for b in loc])
            merged, tombs = _merge_items(loc, remote.get("bookmarks", []), _bkey,
                                         lambda b: b.get("updated", b.get("added", 0)),
                                         t_local, remote.get("bookmark_tombstones", {}))
            out["bookmarks"], out["bookmark_tombstones"] = merged, tombs
            result["bookmarks"] = merged
        else:
            for k in ("bookmarks", "bookmark_tombstones"):
                if k in remote:
                    out[k] = remote[k]

        if snap["passwords"] is not None:
            loc = snap["passwords"]
            t_local = tomb_from_snapshot("passwords", [_pkey(e) for e in loc])
            merged, tombs = _merge_items(loc, remote.get("passwords", []), _pkey,
                                         lambda e: e.get("updated", e.get("created", 0)),
                                         t_local, remote.get("password_tombstones", {}))
            out["passwords"], out["password_tombstones"] = merged, tombs
            result["passwords"] = merged
        else:
            for k in ("passwords", "password_tombstones"):
                if k in remote:
                    out[k] = remote[k]

        if snap["settings"] is not None:
            h = _hash(snap["settings"])
            local_ts = state.get("settings_ts", 0) if h == state.get("settings_hash") else now
            rs = remote.get("settings")
            if rs and rs.get("ts", 0) > local_ts:
                out["settings"] = rs
                result["settings"] = rs["data"]
                state["settings_hash"], state["settings_ts"] = _hash(rs["data"]), rs["ts"]
            else:
                out["settings"] = {"ts": local_ts, "data": snap["settings"]}
                state["settings_hash"], state["settings_ts"] = h, local_ts
        elif "settings" in remote:
            out["settings"] = remote["settings"]

        if snap["history"] is not None:
            best = {}
            for url, title, ts in [tuple(x) for x in remote.get("history", [])] + [tuple(x) for x in snap["history"]]:
                if url not in best or ts > best[url][2]:
                    best[url] = (url, title, ts)
            merged = sorted(best.values(), key=lambda x: -x[2])[:5000]
            out["history"] = [list(x) for x in merged]
            result["history"] = merged
        elif "history" in remote:
            out["history"] = remote["history"]

        try:
            backend.put(encrypt_blob(out, passphrase, blob_salt(raw) if raw else None), version)
        except Conflict:
            # perangkat lain baru saja menyimpan: ambil versi terbaru lalu gabungkan ulang
            if attempt < 4:
                return self._merge(snap, blocking, attempt + 1)
            raise OSError("data berubah terus di server, coba lagi nanti")
        if "bookmarks" in result:
            state["bookmarks_keys"] = [_bkey(b) for b in result["bookmarks"]]
        if "passwords" in result:
            state["passwords_keys"] = [_pkey(e) for e in result["passwords"]]
        state["last"] = now
        # status baru disimpan SETELAH hasil diterapkan ke data lokal (lihat _apply); kalau disimpan
        # di sini lalu aplikasi tertutup sebelum _apply, item baru akan dikira "dihapus" lain kali.
        result["_state"] = state
        result["_summary"] = (f"✔ Tersinkron {time.strftime('%H:%M')} — "
                              f"{len(out.get('bookmarks', []))} bookmark, {len(out.get('passwords', []))} password")
        return result if blocking else (self.merged.emit(result) or None)

    def _apply(self, result, quiet=False):
        b = self.browser
        state = result.pop("_state", None)
        if "bookmarks" in result and result["bookmarks"] != b.bookmarks.items:
            b.bookmarks.items = result["bookmarks"]
            b.bookmarks.save()
        if "passwords" in result:
            try:
                if result["passwords"] != b.passwords.entries:
                    b.passwords._entries = result["passwords"]
                    b.passwords.save()
            except Exception:
                pass
        if "history" in result:
            b.history = [tuple(x) for x in result["history"]]
            b._refresh_completer()
        if "settings" in result:
            data = dict(self.config.data)
            data.update(result["settings"])
            data["sync"] = self.config.data.get("sync", {})
            self.config.replace(data)
        if state is not None:
            try:
                STATE_FILE.write_text(json.dumps(state), "utf-8")
            except OSError:
                pass
        if not quiet:
            self.status.emit(result.get("_summary", "✔ Tersinkron"))


# ---------------------------------------------------------------- dialog
class SyncDialog(QDialog):
    def __init__(self, browser):
        super().__init__(browser)
        from PySide6.QtWidgets import QButtonGroup, QRadioButton, QStackedWidget, QVBoxLayout, QWidget
        self.browser = browser
        self.mgr = browser.sync
        cfg = browser.config
        self.setWindowTitle("Sinkronisasi")
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 16)
        v.setSpacing(12)
        from PySide6.QtWidgets import QGridLayout, QFrame
        row = QHBoxLayout()
        row.setSpacing(16)
        row.addWidget(QLabel("Sinkronkan ke:"))
        self.r_cloud = QRadioButton(CLOUD_NAME)
        self.r_server = QRadioButton("Server sendiri (VPS)")
        self.r_folder = QRadioButton("Folder cloud")
        grp = QButtonGroup(self)
        for r in (self.r_cloud, self.r_server, self.r_folder):
            grp.addButton(r)
            row.addWidget(r)
        row.addStretch()
        v.addLayout(row)
        self.r_cloud.setVisible(bool(CLOUD_SERVER))

        # penjelasan: satu label membungkus penuh lebar dialog (di luar form, agar tidak terpotong)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setStyleSheet("color: palette(mid);")
        v.addWidget(self.note)

        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setStyleSheet("color: palette(mid);")
        v.addWidget(line)

        self.pages = QStackedWidget()
        v.addWidget(self.pages)

        # --- halaman server / cloud
        ps = QWidget()
        f = QFormLayout(ps)
        f.setContentsMargins(0, 0, 0, 0)
        f.setHorizontalSpacing(12)
        f.setVerticalSpacing(8)
        self.url = QLineEdit(cfg.get("sync.server_url", ""), placeholderText="https://sync.domainanda.com")
        self.url_label = QLabel("Alamat server")
        f.addRow(self.url_label, self.url)
        self.user = QLineEdit(cfg.get("sync.username", ""), placeholderText="username")
        f.addRow("Username", self.user)
        self.pw = QLineEdit(echoMode=QLineEdit.EchoMode.Password, placeholderText="minimal 8 karakter")
        f.addRow("Password", self.pw)
        self.pw2 = QLineEdit(echoMode=QLineEdit.EchoMode.Password, placeholderText="ulangi (untuk daftar)")
        f.addRow("Ulangi password", self.pw2)
        self.invite = QLineEdit(placeholderText="jika server meminta kode undangan")
        self.invite_label = QLabel("Kode undangan")
        f.addRow(self.invite_label, self.invite)
        self.btn_login = QPushButton("Masuk", objectName="primary")
        self.btn_reg = QPushButton("Daftar akun baru")
        self.btn_logout = QPushButton("Keluar")
        self.btn_delacc = QPushButton("Hapus akun dan data")
        self.btn_login.clicked.connect(lambda: self._account("login"))
        self.btn_reg.clicked.connect(lambda: self._account("register"))
        self.btn_logout.clicked.connect(self._logout)
        self.btn_delacc.clicked.connect(self._delete_account)
        brow = QHBoxLayout()
        brow.setSpacing(6)
        for b in (self.btn_login, self.btn_reg, self.btn_logout, self.btn_delacc):
            brow.addWidget(b)
        brow.addStretch()
        f.addRow("", brow)
        self.acct = QLabel()
        self.acct.setWordWrap(True)
        f.addRow("", self.acct)
        self.pages.addWidget(ps)

        # --- halaman folder
        pf = QWidget()
        f2 = QFormLayout(pf)
        f2.setContentsMargins(0, 0, 0, 0)
        f2.setHorizontalSpacing(12)
        f2.setVerticalSpacing(8)
        frow = QHBoxLayout()
        self.folder = QLineEdit(cfg.get("sync.folder", ""))
        pick = QPushButton("Pilih…")
        pick.clicked.connect(self._pick)
        frow.addWidget(self.folder, 1)
        frow.addWidget(pick)
        f2.addRow("Folder", frow)
        self.fpw = QLineEdit(echoMode=QLineEdit.EchoMode.Password,
                             placeholderText="(tersimpan)" if _secret("get") else "minimal 8 karakter")
        f2.addRow("Frasa sandi", self.fpw)
        self.pages.addWidget(pf)

        line2 = QFrame()
        line2.setFrameShape(QFrame.Shape.HLine)
        line2.setStyleSheet("color: palette(mid);")
        v.addWidget(line2)

        # --- pilihan data (dua kolom) + interval
        v.addWidget(QLabel("Data yang disinkronkan:"))
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(24)
        items = cfg.get("sync.items", {})
        self.cbs = {}
        entries = (("bookmarks", "Bookmark", True), ("passwords", "Password", True),
                   ("settings", "Pengaturan dan tema", True), ("history", "Riwayat", False))
        for i, (key, text, default) in enumerate(entries):
            cb = QCheckBox(text, checked=bool(items.get(key, default)))
            self.cbs[key] = cb
            grid.addWidget(cb, i // 2, i % 2)
        v.addLayout(grid)
        irow = QHBoxLayout()
        irow.addWidget(QLabel("Sinkron tiap"))
        self.interval = QSpinBox(minimum=1, maximum=240, suffix=" menit", value=int(cfg.get("sync.interval_min", 10)))
        self.interval.setMaximumWidth(140)
        irow.addWidget(self.interval)
        irow.addStretch()
        v.addLayout(irow)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setStyleSheet("color: palette(mid);")
        v.addWidget(self.status)
        bb = QDialogButtonBox()
        self.btn_on = bb.addButton("Aktifkan sekarang", QDialogButtonBox.ButtonRole.AcceptRole)
        self.btn_on.setMinimumWidth(self.btn_on.sizeHint().width() + 28)
        off = bb.addButton("Nonaktifkan", QDialogButtonBox.ButtonRole.DestructiveRole)
        bb.addButton("Tutup", QDialogButtonBox.ButtonRole.RejectRole)
        self.btn_on.clicked.connect(self._enable)
        off.clicked.connect(self._disable)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

        self.r_cloud.toggled.connect(self._mode_changed)
        self.r_server.toggled.connect(self._mode_changed)
        self.r_folder.toggled.connect(self._mode_changed)
        m = self.mgr.mode()
        start = self.r_cloud if (m == "cloud" and CLOUD_SERVER) else self.r_server if m == "server" else \
            self.r_folder if m == "folder" else (self.r_cloud if CLOUD_SERVER else self.r_server)
        start.setChecked(True)
        self._mode_changed()
        self.mgr.status.connect(self.status.setText)
        try:
            last = json.loads(STATE_FILE.read_text("utf-8")).get("last")
            if last:
                self.status.setText("Terakhir tersinkron: " + time.strftime("%d-%m-%Y %H:%M", time.localtime(last)))
        except (OSError, ValueError):
            pass
        self._refresh_account()
        self.resize(620, 0)

    # ------------------------------------------------------------ akun server
    def _refresh_account(self):
        tok = _secret("get", purpose="sync-token")
        user = self.browser.config.get("sync.username", "")
        logged = bool(tok and user)
        where = CLOUD_NAME if self.browser.config.get("sync.mode") == "cloud" else \
            self.browser.config.get("sync.server_url", "")
        self.acct.setText(f"✔ Masuk sebagai <b>{user}</b> di {where}" if logged else "Belum masuk.")
        self.btn_logout.setVisible(logged)
        self.btn_delacc.setVisible(logged)

    def _mode_changed(self, *_):
        cloud = self.r_cloud.isChecked()
        folder = self.r_folder.isChecked()
        self.pages.setCurrentIndex(1 if folder else 0)
        # mode Raja Cloud: alamat server sudah tetap, jadi kolom URL & undangan disembunyikan
        self.url.setVisible(not cloud)
        self.url_label.setVisible(not cloud)
        self.invite.setVisible(not cloud)
        self.invite_label.setVisible(not cloud)
        if folder:
            self.note.setText("Pilih folder yang disinkronkan layanan cloud Anda (Google Drive, Dropbox, …). "
                              "Di komputer lain, pilih folder dan frasa sandi yang sama. Data dienkripsi sebelum disimpan.")
        elif cloud:
            self.note.setText(f"Backup & sinkron ke {CLOUD_NAME}. Data dienkripsi di perangkat Anda dengan "
                              "password akun — server tidak bisa membacanya. Jangan lupa password: tanpa itu "
                              "data tidak bisa dibuka.")
        else:
            self.note.setText("Sinkron ke server Anda sendiri. Data dienkripsi di browser sebelum dikirim; server "
                              "hanya menyimpan data terenkripsi dan tidak pernah menerima password. "
                              "Jangan lupa password: tanpa itu data tidak bisa dibuka.")

    def _is_cloud(self):
        return self.r_cloud.isChecked()

    def _url(self):
        if self._is_cloud():
            return CLOUD_SERVER.rstrip("/")
        u = self.url.text().strip().rstrip("/")
        if u and "://" not in u:
            u = "https://" + u
        return u

    def _account(self, kind):
        url, user, pw = self._url(), self.user.text().strip(), self.pw.text()
        if not url or not user or not pw:
            QMessageBox.warning(self, "Sinkronisasi", "Isi alamat server, username, dan password.")
            return
        if url.startswith("http://") and not any(h in url for h in ("localhost", "127.0.0.1", "192.168.", "10.")):
            if QMessageBox.question(self, "Koneksi tidak aman", "Server memakai http (tanpa HTTPS). Token login "
                                    "bisa disadap di jaringan. Lanjutkan?") != QMessageBox.StandardButton.Yes:
                return
        if kind == "register":
            if len(pw) < 8:
                QMessageBox.warning(self, "Sinkronisasi", "Password minimal 8 karakter.")
                return
            if pw != self.pw2.text():
                QMessageBox.warning(self, "Sinkronisasi", "Ulangi password tidak sama.")
                return
        try:
            payload = {"username": user, "auth_key": auth_key(pw, user)}
            if kind == "register":
                payload["invite"] = CLOUD_INVITE if self._is_cloud() else self.invite.text().strip()
            code, body, _ = api(url, "POST", f"/api/{kind}", payload=payload)
        except Exception as e:
            QMessageBox.warning(self, "Sinkronisasi", f"Server tidak bisa dihubungi:\n{e}")
            return
        if code != 200:
            QMessageBox.warning(self, "Sinkronisasi", api_error(body, f"Server menjawab {code}"))
            return
        token = json.loads(body)["token"]
        # cek: bila sudah ada data di server, pastikan password bisa membukanya
        try:
            raw, _ = ServerBackend(url, token).get()
            if raw:
                decrypt_blob(raw, pw)
        except WrongPassphrase:
            QMessageBox.warning(self, "Sinkronisasi", "Login berhasil, tetapi password tidak bisa membuka data yang "
                                "tersimpan. Data mungkin dienkripsi dengan password lama.")
            return
        except Exception:
            pass
        _secret("set", token, purpose="sync-token")
        _secret("set", pw)
        cfg = self.browser.config
        upd = {"mode": "cloud" if self._is_cloud() else "server", "username": user}
        if not self._is_cloud():
            upd["server_url"] = url
        cfg.data.setdefault("sync", {}).update(upd)
        cfg.save()
        self.pw.clear()
        self.pw2.clear()
        self._refresh_account()
        self._enable(skip_secret=True)

    def _delete_account(self):
        if QMessageBox.warning(self, "Hapus akun", "Hapus akun dan SEMUA data Anda di server? Tindakan ini tidak "
                               "bisa dibatalkan. Data di perangkat ini tetap ada.",
                               QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No) \
                != QMessageBox.StandardButton.Yes:
            return
        url = self.mgr.server_url()
        tok = _secret("get", purpose="sync-token")
        try:
            code, body, _ = api(url, "DELETE", "/api/account", tok)
        except Exception as e:
            QMessageBox.warning(self, "Hapus akun", f"Gagal menghubungi server: {e}")
            return
        if code == 200:
            _secret("delete", purpose="sync-token")
            self.browser.config.set("sync.enabled", False)
            self.mgr.reconfigure()
            self._refresh_account()
            self.status.setText("Akun dan data di server dihapus.")
        else:
            QMessageBox.warning(self, "Hapus akun", api_error(body, f"Server menjawab {code}"))

    def _logout(self):
        url, tok = self.browser.config.get("sync.server_url", ""), _secret("get", purpose="sync-token")
        if url and tok:
            try:
                api(url, "POST", "/api/logout", tok, payload={})
            except Exception:
                pass
        _secret("delete", purpose="sync-token")
        self.browser.config.set("sync.enabled", False)
        self.mgr.reconfigure()
        self._refresh_account()
        self.status.setText("Keluar dari server. Data di perangkat ini tetap ada.")

    # ------------------------------------------------------------ folder
    def _pick(self):
        d = QFileDialog.getExistingDirectory(self, "Folder sinkronisasi", self.folder.text() or str(Path.home()))
        if d:
            self.folder.setText(d)

    # ------------------------------------------------------------ aktif / nonaktif
    def _enable(self, skip_secret=False):
        cfg = self.browser.config
        server = self.r_server.isChecked() or self.r_cloud.isChecked()
        if server:
            if not _secret("get", purpose="sync-token"):
                QMessageBox.information(self, "Sinkronisasi", "Masuk atau daftar akun dulu.")
                return
        else:
            folder = self.folder.text().strip()
            pw = self.fpw.text()
            if not folder:
                QMessageBox.warning(self, "Sinkronisasi", "Pilih folder dulu.")
                return
            if pw:
                if len(pw) < 8:
                    QMessageBox.warning(self, "Sinkronisasi", "Frasa sandi minimal 8 karakter.")
                    return
                target = Path(folder) / SYNC_NAME
                if target.exists():
                    try:
                        read_file(target, pw)
                    except WrongPassphrase as e:
                        QMessageBox.warning(self, "Sinkronisasi", str(e))
                        return
                    except Exception:
                        pass
                _secret("set", pw)
            elif not _secret("get"):
                QMessageBox.warning(self, "Sinkronisasi", "Isi frasa sandi.")
                return
            cfg.data.setdefault("sync", {})["folder"] = folder
        mode = ("cloud" if self.r_cloud.isChecked() else "server") if server else "folder"
        cfg.data.setdefault("sync", {}).update(
            enabled=True, mode=mode, interval_min=self.interval.value(),
            items={k: cb.isChecked() for k, cb in self.cbs.items()})
        cfg.save()
        cfg.changed.emit()
        self.mgr.reconfigure()
        self.status.setText("Menyinkronkan…")
        self.mgr.sync_async()

    def _disable(self):
        self.browser.config.set("sync.enabled", False)
        self.mgr.reconfigure()
        self.status.setText("Sinkronisasi dinonaktifkan. Data di folder/server tidak dihapus.")
