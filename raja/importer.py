"""Impor bookmark, riwayat, dan password dari Chrome/Chromium/Brave/Edge/Vivaldi/Opera dan Firefox.

File database browser lain disalin ke folder sementara dulu (bisa terkunci jika browser
sedang berjalan); file asli tidak pernah diubah.
"""
import configparser
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from PySide6.QtCore import QObject, QThread, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel,
                               QPlainTextEdit, QVBoxLayout)

HOME = Path.home()

CHROMIUMS = [
    ("Google Chrome", ".config/google-chrome", "chrome"),
    ("Chromium", ".config/chromium", "chromium"),
    ("Brave", ".config/BraveSoftware/Brave-Browser", "brave"),
    ("Microsoft Edge", ".config/microsoft-edge", "Microsoft Edge"),
    ("Vivaldi", ".config/vivaldi", "vivaldi"),
    ("Opera", ".config/opera", "opera"),
    ("Chromium (snap)", "snap/chromium/common/chromium", "chromium"),
]
FIREFOX_ROOTS = [
    ".mozilla/firefox",
    "snap/firefox/common/.mozilla/firefox",
    ".var/app/org.mozilla.firefox/.mozilla/firefox",
]

if sys.platform == "win32":
    _LOCAL = os.environ.get("LOCALAPPDATA", str(HOME / "AppData" / "Local"))
    _ROAMING = os.environ.get("APPDATA", str(HOME / "AppData" / "Roaming"))
    CHROMIUMS = [
        ("Google Chrome", f"{_LOCAL}/Google/Chrome/User Data", "chrome"),
        ("Chromium", f"{_LOCAL}/Chromium/User Data", "chromium"),
        ("Brave", f"{_LOCAL}/BraveSoftware/Brave-Browser/User Data", "brave"),
        ("Microsoft Edge", f"{_LOCAL}/Microsoft/Edge/User Data", "edge"),
        ("Vivaldi", f"{_LOCAL}/Vivaldi/User Data", "vivaldi"),
    ]
    FIREFOX_ROOTS = [f"{_ROAMING}/Mozilla/Firefox"]


@dataclass
class Source:
    kind: str        # "chromium" | "firefox"
    browser: str
    profile: str
    path: Path
    app: str = ""

    @property
    def label(self):
        return f"{self.browser} — {self.profile}"


def _host(url):
    try:
        return urlsplit(url).hostname or ""
    except ValueError:
        return ""


# ---------------------------------------------------------------- deteksi
def detect_sources():
    out = []
    for name, rel, app in CHROMIUMS:
        base = HOME / rel
        if not base.is_dir():
            continue
        names = {}
        try:
            ls = json.loads((base / "Local State").read_text("utf-8"))
            names = {k: v.get("name", k) for k, v in ls.get("profile", {}).get("info_cache", {}).items()}
        except (OSError, ValueError):
            pass
        for d in sorted(base.iterdir(), key=lambda p: (p.name != "Default", len(p.name), p.name)):
            if d.is_dir() and ((d / "Bookmarks").exists() or (d / "History").exists()):
                label = names.get(d.name, d.name)
                if label != d.name:
                    label = f"{label} ({d.name})"
                out.append(Source("chromium", name, label, d, app))
    for rel in FIREFOX_ROOTS:
        root = HOME / rel
        ini = root / "profiles.ini"
        if not ini.exists():
            continue
        cp = configparser.RawConfigParser()
        try:
            cp.read(ini, encoding="utf-8")
        except configparser.Error:
            continue
        browser = "Firefox (snap)" if "snap" in rel else "Firefox (flatpak)" if ".var" in rel else "Firefox"
        for sec in cp.sections():
            if not sec.startswith("Profile") or not cp.has_option(sec, "Path"):
                continue
            p = cp.get(sec, "Path")
            path = root / p if cp.get(sec, "IsRelative", fallback="1") == "1" else Path(p)
            if (path / "places.sqlite").exists():
                out.append(Source("firefox", browser, cp.get(sec, "Name", fallback=p), path))
    return out


def _copy_db(path, tmp):
    dst = Path(tmp) / path.name
    shutil.copy2(path, dst)
    for ext in ("-wal", "-shm"):
        side = path.with_name(path.name + ext)
        if side.exists():
            shutil.copy2(side, dst.with_name(dst.name + ext))
    return sqlite3.connect(dst)


# ---------------------------------------------------------------- bookmark
def import_bookmarks(src):
    prefix = f"Dari {src.browser.split(' (')[0]}"
    if src.kind == "chromium":
        data = json.loads((src.path / "Bookmarks").read_text("utf-8"))
        names = {"bookmark_bar": "Bilah bookmark", "other": "Lainnya", "synced": "Seluler"}
        out = []

        def walk(node, folder):
            if node.get("type") == "url":
                out.append((node.get("name", ""), node.get("url", ""), folder))
            elif node.get("type") == "folder":
                sub = f"{folder} / {node.get('name') or 'Tanpa nama'}"
                for ch in node.get("children", []):
                    walk(ch, sub)

        for key, root_node in data.get("roots", {}).items():
            if isinstance(root_node, dict) and key in names:
                for ch in root_node.get("children", []):
                    walk(ch, f"{prefix} / {names[key]}")
        return out

    with tempfile.TemporaryDirectory() as tmp:
        con = _copy_db(src.path / "places.sqlite", tmp)
        rows = con.execute("SELECT id, parent, type, title, fk, guid FROM moz_bookmarks").fetchall()
        urls = dict(con.execute("SELECT id, url FROM moz_places").fetchall())
        con.close()
    nodes = {r[0]: r for r in rows}
    special = {"toolbar_____": "Bilah bookmark", "menu________": "Menu bookmark",
               "unfiled_____": "Lainnya", "mobile______": "Seluler", "root________": None}

    def folder_of(pid):
        parts = []
        while pid in nodes:
            n = nodes[pid]
            if n[5] in special:
                if special[n[5]]:
                    parts.append(special[n[5]])
                break
            parts.append(n[3] or "Tanpa nama")
            pid = n[1]
        return " / ".join([prefix] + list(reversed(parts)))

    out = []
    for _id, parent, typ, title, fk, _guid in rows:
        if typ == 1 and fk in urls and not urls[fk].startswith("place:"):
            out.append((title or urls[fk], urls[fk], folder_of(parent)))
    return out


# ---------------------------------------------------------------- riwayat
def import_history(src, limit=5000):
    with tempfile.TemporaryDirectory() as tmp:
        if src.kind == "chromium":
            con = _copy_db(src.path / "History", tmp)
            rows = con.execute("SELECT url, title FROM urls ORDER BY last_visit_time DESC LIMIT ?",
                               (limit,)).fetchall()
        else:
            con = _copy_db(src.path / "places.sqlite", tmp)
            rows = con.execute("SELECT url, title FROM moz_places WHERE last_visit_date IS NOT NULL "
                               "AND hidden = 0 ORDER BY last_visit_date DESC LIMIT ?", (limit,)).fetchall()
        con.close()
    return [(u, t or "") for u, t in rows if u.startswith(("http://", "https://"))]


# ---------------------------------------------------------------- password
def _chrome_secrets(app):
    """Kandidat rahasia untuk kunci v11 (dari keyring) + kunci v10 bawaan."""
    secrets = []
    try:
        import secretstorage
        conn = secretstorage.dbus_init()
        col = secretstorage.get_default_collection(conn)
        if col.is_locked():
            col.unlock()
        for item in col.search_items({"application": app}):
            secrets.append(item.get_secret())
        if not secrets:
            for item in col.get_all_items():
                label = item.get_label()
                if "Safe Storage" in label and app.split()[0].lower() in label.lower():
                    secrets.append(item.get_secret())
    except Exception:
        pass
    return secrets + [b"peanuts", b""]


def chrome_decrypt(blob, secrets, db_version=0):
    from cryptography.hazmat.primitives import hashes, padding
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    if not blob:
        return ""
    if blob[:3] not in (b"v10", b"v11"):
        return blob.decode("utf-8", "replace")
    ct = blob[3:]
    cands = [b"peanuts"] if blob[:3] == b"v10" else secrets
    for secret in cands:
        key = PBKDF2HMAC(algorithm=hashes.SHA1(), length=16, salt=b"saltysalt", iterations=1).derive(secret)
        dec = Cipher(algorithms.AES(key), modes.CBC(b" " * 16)).decryptor()
        try:
            pt = dec.update(ct) + dec.finalize()
            unpad = padding.PKCS7(128).unpadder()
            pt = unpad.update(pt) + unpad.finalize()
        except ValueError:
            continue
        if db_version >= 24:
            pt = pt[32:]   # Chrome >= 130: awalan hash domain 32 byte
        try:
            return pt.decode("utf-8")
        except UnicodeDecodeError:
            continue
    return None


def import_passwords(src):
    """Mengembalikan (list[(host, user, password)], pesan_error_atau_None)."""
    if src.kind == "firefox":
        if getattr(sys, "frozen", False):   # versi terkompilasi: exe yang sama dalam mode khusus
            cmd = [sys.executable, "--ff-decrypt", str(src.path)]
        else:
            cmd = [sys.executable, "-I", str(Path(__file__).with_name("ff_decrypt.py")), str(src.path)]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            data = json.loads(r.stdout or "{}")
        except (subprocess.SubprocessError, ValueError) as e:
            return [], f"Gagal membaca password Firefox: {e}"
        items = [(_host(x["url"]) or x["url"], x["username"], x["password"]) for x in data.get("logins", [])]
        return items, data.get("error")

    if sys.platform == "win32":
        return [], ("impor password dari Chrome/Edge di Windows belum didukung (dilindungi enkripsi "
                    "khusus Windows); ekspor ke CSV dari browser asal lalu tambahkan manual")
    db = src.path / "Login Data"
    if not db.exists():
        return [], None
    with tempfile.TemporaryDirectory() as tmp:
        con = _copy_db(db, tmp)
        try:
            ver = int((con.execute("SELECT value FROM meta WHERE key='version'").fetchone() or [0])[0])
        except sqlite3.Error:
            ver = 0
        rows = con.execute("SELECT origin_url, username_value, password_value FROM logins "
                           "WHERE blacklisted_by_user = 0").fetchall()
        con.close()
    secrets = _chrome_secrets(src.app)
    out, failed = [], 0
    for url, user, blob in rows:
        pw = chrome_decrypt(blob, secrets, ver)
        if pw is None:
            failed += 1
            continue
        if pw:
            out.append((_host(url) or url, user or "", pw))
    err = None
    if failed:
        err = (f"{failed} password tidak bisa didekripsi (kunci keyring {src.browser} tidak ditemukan "
               f"atau keyring terkunci)")
    return out, err


# ---------------------------------------------------------------- cookie (sesi login)
def _chrome_cookie_db(profile):
    for rel in ("Network/Cookies", "Cookies"):
        f = profile / rel
        if f.exists():
            return f
    return None


def import_cookies(src, domain_filter=None):
    """(list[dict], error). dict: host,name,value,path,expires(unix|None),secure,httponly,samesite."""
    out = []
    keep = domain_filter or (lambda h: True)
    if src.kind == "firefox":
        f = src.path / "cookies.sqlite"
        if not f.exists():
            return [], None
        with tempfile.TemporaryDirectory() as tmp:
            con = _copy_db(f, tmp)
            try:
                rows = con.execute("SELECT host, name, value, path, expiry, isSecure, isHttpOnly, sameSite "
                                   "FROM moz_cookies").fetchall()
            except sqlite3.Error as e:
                con.close()
                return [], f"cookies.sqlite tidak terbaca: {e}"
            con.close()
        for host, name, value, path, expiry, secure, httponly, samesite in rows:
            if not host or not keep(host.lstrip(".")):
                continue
            out.append({"host": host, "name": name, "value": value, "path": path or "/",
                        "expires": int(expiry) if expiry else None, "secure": bool(secure),
                        "httponly": bool(httponly), "samesite": int(samesite or 0)})
        return out, None

    if sys.platform == "win32":
        return [], "impor cookie dari Chrome/Edge di Windows belum didukung (enkripsi khusus Windows)"
    db = _chrome_cookie_db(src.path)
    if not db:
        return [], None
    with tempfile.TemporaryDirectory() as tmp:
        con = _copy_db(db, tmp)
        try:
            ver = int((con.execute("SELECT value FROM meta WHERE key='version'").fetchone() or [0])[0])
        except sqlite3.Error:
            ver = 0
        try:
            rows = con.execute("SELECT host_key, name, value, encrypted_value, path, expires_utc, "
                               "is_secure, is_httponly, samesite FROM cookies").fetchall()
        except sqlite3.Error as e:
            con.close()
            return [], f"tabel cookies tidak terbaca: {e}"
        con.close()
    secrets = _chrome_secrets(src.app)
    failed = 0
    for host, name, value, enc, path, expires_utc, secure, httponly, samesite in rows:
        if not host or not keep(host.lstrip(".")):
            continue
        val = value
        if not val and enc:
            val = chrome_decrypt(enc, secrets, ver)
            if val is None:
                failed += 1
                continue
        exp = None
        if expires_utc:
            exp = int(expires_utc / 1_000_000 - 11644473600)   # mikrodetik sejak 1601 -> unix
            if exp <= 0:
                exp = None
        out.append({"host": host, "name": name, "value": val, "path": path or "/", "expires": exp,
                    "secure": bool(secure), "httponly": bool(httponly),
                    "samesite": int(samesite if samesite is not None else -1)})
    err = f"{failed} cookie tidak bisa didekripsi" if failed else None
    return out, err


# ---------------------------------------------------------------- dialog
class _Worker(QObject):
    done = Signal(dict)

    def __init__(self, src, what, cookie_filter=None):
        super().__init__()
        self.src, self.what, self.cookie_filter = src, what, cookie_filter

    def run(self):
        res = {"bookmarks": [], "history": [], "passwords": [], "cookies": [], "errors": []}
        for key, fn in (("bookmarks", import_bookmarks), ("history", import_history)):
            if key in self.what:
                try:
                    res[key] = fn(self.src)
                except Exception as e:
                    res["errors"].append(f"{key}: {e}")
        if "passwords" in self.what:
            try:
                res["passwords"], err = import_passwords(self.src)
                if err:
                    res["errors"].append(f"password: {err}")
            except Exception as e:
                res["errors"].append(f"password: {e}")
        if "cookies" in self.what:
            try:
                res["cookies"], err = import_cookies(self.src, self.cookie_filter)
                if err:
                    res["errors"].append(f"cookie: {err}")
            except Exception as e:
                res["errors"].append(f"cookie: {e}")
        self.done.emit(res)


class ImportDialog(QDialog):
    def __init__(self, browser):
        super().__init__(browser)
        self.browser = browser
        self.setWindowTitle("Impor dari browser lain")
        self.resize(560, 420)
        v = QVBoxLayout(self)
        f = QFormLayout()
        self.sources = detect_sources()
        self.combo = QComboBox()
        for s in self.sources:
            self.combo.addItem(s.label)
        f.addRow("Sumber", self.combo)
        self.cb_bm = QCheckBox("Bookmark", checked=True)
        self.cb_hist = QCheckBox("Riwayat (5.000 terakhir)", checked=True)
        self.cb_pw = QCheckBox("Password (disimpan terenkripsi)", checked=True)
        self.cb_ck = QCheckBox("Cookie dan sesi login (agar tetap masuk, mis. akun Google)", checked=False)
        for cb in (self.cb_bm, self.cb_hist, self.cb_pw, self.cb_ck):
            f.addRow("", cb)
        self.ck_google = QCheckBox("Hanya cookie Google (disarankan)", checked=True, enabled=False)
        self.ck_google.setStyleSheet("margin-left:24px;")
        f.addRow("", self.ck_google)
        self.cb_ck.toggled.connect(self.ck_google.setEnabled)
        v.addLayout(f)
        v.addWidget(QLabel("Tip: tutup browser sumber agar data terbaru terbaca. Cookie diimpor ke container Default."))
        self.log = QPlainTextEdit(readOnly=True)
        v.addWidget(self.log, 1)
        self.bb = QDialogButtonBox()
        self.btn = self.bb.addButton("Impor", QDialogButtonBox.ButtonRole.AcceptRole)
        _close = self.bb.addButton(QDialogButtonBox.StandardButton.Close)
        _close.setText("Tutup")
        _close.clicked.connect(self.reject)
        self.btn.clicked.connect(self.start)
        v.addWidget(self.bb)
        if not self.sources:
            self.log.setPlainText("Tidak ada profil Chrome/Chromium/Brave/Edge/Vivaldi/Opera/Firefox ditemukan.")
            self.btn.setEnabled(False)

    def start(self):
        src = self.sources[self.combo.currentIndex()]
        what = {k for k, cb in (("bookmarks", self.cb_bm), ("history", self.cb_hist),
                                ("passwords", self.cb_pw), ("cookies", self.cb_ck)) if cb.isChecked()}
        if not what:
            return
        cookie_filter = None
        if "cookies" in what and self.ck_google.isChecked():
            cookie_filter = lambda h: "google" in h or "youtube" in h or h.endswith("gstatic.com")
        self.btn.setEnabled(False)
        self.log.appendPlainText(f"Mengimpor dari {src.label}…")
        self._thread = QThread(self)
        self._worker = _Worker(src, what, cookie_filter)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.done.connect(self.finish)
        self._worker.done.connect(self._thread.quit)
        self._thread.start()

    def finish(self, res):
        b = self.browser
        if res["bookmarks"]:
            n = b.bookmarks.add_many(res["bookmarks"])
            self.log.appendPlainText(f"✔ Bookmark: {n} baru (dari {len(res['bookmarks'])})")
        if res["history"]:
            n = b.import_history(res["history"])
            self.log.appendPlainText(f"✔ Riwayat: {n} entri baru")
        if res["passwords"]:
            try:
                n = b.passwords.put_many(res["passwords"])
                self.log.appendPlainText(f"✔ Password: {n} baru/diperbarui (dari {len(res['passwords'])})")
            except Exception as e:
                self.log.appendPlainText(f"✘ Password gagal disimpan: {e}")
        if res.get("cookies"):
            n = b.import_cookies(res["cookies"])
            self.log.appendPlainText(f"✔ Cookie: {n} dipasang (dari {len(res['cookies'])}). "
                                     "Buka/segarkan situsnya untuk memakai sesi login.")
        for e in res["errors"]:
            self.log.appendPlainText("⚠ " + e)
        self.log.appendPlainText("Selesai.")
        self.btn.setEnabled(True)
