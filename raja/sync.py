"""Sinkronisasi antar-komputer lewat satu file terenkripsi di folder pilihan pengguna
(Google Drive, Dropbox, OneDrive, Syncthing, flashdisk, dst.).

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

from .config import DATA_DIR

SYNC_NAME = "raja-browser-sync.enc"
STATE_FILE = DATA_DIR / "sync-state.json"
ITERATIONS = 600_000
TOMBSTONE_DAYS = 120
SETTINGS_KEYS = ["theme", "search_engine", "search_engines", "containers", "ai", "shortcuts", "tabs",
                 "adblock", "privacy", "bookmarks", "passwords", "translate"]


# ---------------------------------------------------------------- penyimpanan frasa sandi
def _secret(action, value=None):
    attrs = {"application": "raja-browser", "purpose": "sync-passphrase"}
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
            col.create_item("Raja Browser sync passphrase", attrs, value.encode())
        return True
    except Exception:
        f = DATA_DIR / ".sync-passphrase"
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


def read_file(path, passphrase):
    from cryptography.fernet import Fernet, InvalidToken
    header, token = path.read_bytes().split(b"\n", 1)
    h = json.loads(header)
    try:
        return json.loads(Fernet(_key(passphrase, base64.b64decode(h["salt"]))).decrypt(token.strip()))
    except InvalidToken:
        raise WrongPassphrase("Frasa sandi salah untuk file sinkronisasi ini")


def write_file(path, passphrase, data, salt=None):
    from cryptography.fernet import Fernet
    salt = salt or os.urandom(16)
    header = json.dumps({"app": "raja-browser", "v": 1, "kdf": "pbkdf2-sha256", "iter": ITERATIONS,
                         "salt": base64.b64encode(salt).decode()}).encode()
    token = Fernet(_key(passphrase, salt)).encrypt(json.dumps(data, ensure_ascii=False).encode())
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    tmp.write_bytes(header + b"\n" + token + b"\n")
    tmp.replace(path)
    return salt


def _file_salt(path):
    try:
        return base64.b64decode(json.loads(path.read_bytes().split(b"\n", 1)[0])["salt"])
    except Exception:
        return None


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

    def enabled(self):
        return bool(self.config.get("sync.enabled") and self.config.get("sync.folder") and _secret("get"))

    def path(self):
        return Path(self.config.get("sync.folder", "")) / SYNC_NAME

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
        except WrongPassphrase as e:
            self.status.emit(f"⚠ Sinkronisasi: {e}")
        except OSError as e:
            self.status.emit(f"⚠ Sinkronisasi gagal: folder tidak bisa diakses ({e.strerror or e})")
        except Exception as e:
            self.status.emit(f"⚠ Sinkronisasi gagal: {e}")
        finally:
            self._lock.release()
        return None

    def _merge(self, snap, blocking):
        passphrase = _secret("get")
        path = self.path()
        path.parent.mkdir(parents=True, exist_ok=True)
        remote = read_file(path, passphrase) if path.exists() else {}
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

        write_file(path, passphrase, out, _file_salt(path))
        if "bookmarks" in result:
            state["bookmarks_keys"] = [_bkey(b) for b in result["bookmarks"]]
        if "passwords" in result:
            state["passwords_keys"] = [_pkey(e) for e in result["passwords"]]
        state["last"] = now
        STATE_FILE.write_text(json.dumps(state), "utf-8")
        result["_summary"] = (f"✔ Tersinkron {time.strftime('%H:%M')} — "
                              f"{len(out.get('bookmarks', []))} bookmark, {len(out.get('passwords', []))} password")
        return result if blocking else (self.merged.emit(result) or None)

    def _apply(self, result, quiet=False):
        b = self.browser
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
        if not quiet:
            self.status.emit(result.get("_summary", "✔ Tersinkron"))


# ---------------------------------------------------------------- dialog
class SyncDialog(QDialog):
    def __init__(self, browser):
        super().__init__(browser)
        self.browser = browser
        self.mgr = browser.sync
        cfg = browser.config
        self.setWindowTitle("Sinkronisasi")
        f = QFormLayout(self)
        f.addRow(QLabel("Pilih folder yang disinkronkan oleh layanan cloud Anda (Google Drive, Dropbox,\n"
                        "OneDrive, Syncthing, …). Raja Browser menyimpan satu file terenkripsi di sana.\n"
                        "Di komputer lain, pilih folder yang sama dan frasa sandi yang sama."))
        row = QHBoxLayout()
        self.folder = QLineEdit(cfg.get("sync.folder", ""))
        pick = QPushButton("Pilih…")
        pick.clicked.connect(self._pick)
        row.addWidget(self.folder, 1)
        row.addWidget(pick)
        f.addRow("Folder", row)
        self.pw = QLineEdit(echoMode=QLineEdit.EchoMode.Password,
                            placeholderText="(tersimpan)" if _secret("get") else "minimal 8 karakter")
        f.addRow("Frasa sandi", self.pw)
        items = cfg.get("sync.items", {})
        self.cbs = {}
        for key, text, default in (("bookmarks", "Bookmark", True), ("passwords", "Password", True),
                                   ("settings", "Pengaturan & tema", True), ("history", "Riwayat", False)):
            cb = QCheckBox(text, checked=bool(items.get(key, default)))
            self.cbs[key] = cb
            f.addRow("", cb)
        self.interval = QSpinBox(minimum=1, maximum=240, suffix=" menit", value=int(cfg.get("sync.interval_min", 10)))
        f.addRow("Sinkron tiap", self.interval)
        self.status = QLabel()
        try:
            last = json.loads(STATE_FILE.read_text("utf-8")).get("last")
            if last:
                self.status.setText("Terakhir tersinkron: " + time.strftime("%d-%m-%Y %H:%M", time.localtime(last)))
        except (OSError, ValueError):
            pass
        f.addRow(self.status)
        bb = QDialogButtonBox()
        self.btn_on = bb.addButton("Aktifkan & sinkronkan sekarang", QDialogButtonBox.ButtonRole.AcceptRole)
        off = bb.addButton("Nonaktifkan", QDialogButtonBox.ButtonRole.DestructiveRole)
        bb.addButton(QDialogButtonBox.StandardButton.Close)
        self.btn_on.clicked.connect(self._enable)
        off.clicked.connect(self._disable)
        bb.rejected.connect(self.reject)
        f.addRow(bb)
        self.mgr.status.connect(self.status.setText)
        self.resize(560, 0)

    def _pick(self):
        d = QFileDialog.getExistingDirectory(self, "Folder sinkronisasi", self.folder.text() or str(Path.home()))
        if d:
            self.folder.setText(d)

    def _enable(self):
        folder = self.folder.text().strip()
        pw = self.pw.text()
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
        cfg = self.browser.config
        cfg.data.setdefault("sync", {})
        cfg.data["sync"].update(enabled=True, folder=folder, interval_min=self.interval.value(),
                                items={k: cb.isChecked() for k, cb in self.cbs.items()})
        cfg.save()
        cfg.changed.emit()
        self.mgr.reconfigure()
        self.status.setText("Menyinkronkan…")
        self.mgr.sync_async()

    def _disable(self):
        self.browser.config.set("sync.enabled", False)
        self.mgr.reconfigure()
        self.status.setText("Sinkronisasi dinonaktifkan (file di folder tidak dihapus).")
