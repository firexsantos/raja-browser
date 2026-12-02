"""Pengelola password.

- Disimpan terenkripsi (Fernet/AES) di ~/.local/share/raja-browser/passwords.enc
- Kunci enkripsi disimpan di keyring sistem (GNOME Keyring / KWallet lewat Secret Service).
  Jika keyring tidak tersedia, kunci disimpan di file dengan izin 0600.
- Isi otomatis & tawaran simpan memakai skrip di "ApplicationWorld" (dunia JavaScript
  terisolasi), jadi skrip halaman tidak bisa memanggil jembatan ke Python.
"""
import json
import os
import time
import uuid

from PySide6.QtCore import QFile, QIODevice, QObject, Qt, Signal, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtWebEngineCore import QWebEngineScript
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QMessageBox, QPushButton, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout)

from .config import DATA_DIR

FILE = DATA_DIR / "passwords.enc"
KEY_FILE = DATA_DIR / ".passwords.key"
WORLD = QWebEngineScript.ScriptWorldId.ApplicationWorld


# Akhiran domain dua tingkat yang umum (mis. ac.id, co.id, co.uk) — supaya "domain dasar"
# dari portal.rokania.ac.id dihitung rokania.ac.id, bukan ac.id.
_SECOND_LEVEL = {
    "ac.id", "co.id", "go.id", "or.id", "sch.id", "web.id", "my.id", "biz.id", "net.id", "mil.id",
    "ponpes.id", "desa.id", "co.uk", "ac.uk", "org.uk", "gov.uk", "com.au", "net.au", "org.au", "edu.au",
    "co.jp", "ne.jp", "or.jp", "ac.jp", "com.my", "edu.my", "gov.my", "com.sg", "edu.sg", "com.br",
    "com.cn", "com.tw", "co.kr", "co.in", "ac.in", "co.za", "com.tr", "com.mx", "com.ph", "edu.ph",
}


def base_domain(host):
    host = _host_key(host)
    if not host or host.replace(".", "").isdigit() or ":" in host:
        return host
    parts = host.split(".")
    n = 3 if len(parts) >= 3 and ".".join(parts[-2:]) in _SECOND_LEVEL else 2
    return ".".join(parts[-n:])


def _host_key(host):
    host = (host or "").lower()
    return host[4:] if host.startswith("www.") else host


class PasswordStore(QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self._entries = None
        self._fernet = None
        self.key_location = None

    # ---------- kunci ----------
    def _get_fernet(self):
        if self._fernet:
            return self._fernet
        from cryptography.fernet import Fernet
        key = None
        try:
            import secretstorage
            conn = secretstorage.dbus_init()
            col = secretstorage.get_default_collection(conn)
            if col.is_locked():
                col.unlock()
            attrs = {"application": "raja-browser", "purpose": "password-store"}
            found = list(col.search_items(attrs))
            if found:
                key = found[0].get_secret()
            else:
                # kunci dari nama lama (Fusi) dipakai ulang supaya password lama tetap terbaca
                old = list(col.search_items({"application": "fusi-browser", "purpose": "password-store"}))
                key = old[0].get_secret() if old else Fernet.generate_key()
                col.create_item("Raja Browser password key", attrs, key)
            self.key_location = "keyring sistem"
        except Exception:
            key = None
        if key is None:
            if KEY_FILE.exists():
                key = KEY_FILE.read_bytes()
            else:
                key = Fernet.generate_key()
                KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
                fd = os.open(KEY_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(fd, "wb") as f:
                    f.write(key)
            self.key_location = f"file {KEY_FILE} (keyring tidak tersedia)"
        self._fernet = Fernet(key)
        return self._fernet

    # ---------- data ----------
    @property
    def entries(self):
        if self._entries is None:
            self._entries = []
            if FILE.exists():
                try:
                    self._entries = json.loads(self._get_fernet().decrypt(FILE.read_bytes()))
                except Exception:
                    # Jangan menimpa file yang tak bisa dibuka (mis. kunci keyring hilang)
                    raise RuntimeError("File password tidak dapat didekripsi dengan kunci saat ini")
        return self._entries

    def save(self):
        data = self._get_fernet().encrypt(json.dumps(self.entries, ensure_ascii=False).encode())
        FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = FILE.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        tmp.replace(FILE)
        self.changed.emit()

    def has_any(self, host):
        return FILE.exists() and bool(self.for_host(host))

    def for_host(self, host):
        k = _host_key(host)
        if not k:
            return []
        # hanya domain yang persis sama (www. diabaikan)
        return [e for e in self.entries if e["host"] == k]

    def related(self, host):
        """Akun dari domain dasar yang sama (mis. siakad.rokania.ac.id untuk portal.rokania.ac.id),
        di luar yang sudah cocok lewat for_host. Hanya ditawarkan, tidak diisi otomatis."""
        k = _host_key(host)
        base = base_domain(k)
        if not k or not base or base == k and "." not in k:
            return []
        exact = {id(e) for e in self.for_host(host)}
        return [e for e in self.entries if id(e) not in exact
                and (e["host"] == base or e["host"].endswith("." + base))]

    def find(self, host, username):
        k = _host_key(host)
        return next((e for e in self.entries if e["host"] == k and e["username"] == username), None)

    def put(self, host, username, password, save=True):
        e = self.find(host, username)
        if e:
            if e["password"] == password:
                return False
            e["password"] = password
            e["updated"] = int(time.time())
        else:
            self.entries.append({"id": uuid.uuid4().hex[:12], "host": _host_key(host),
                                 "username": username, "password": password,
                                 "created": int(time.time()), "updated": int(time.time())})
        if save:
            self.save()
        return True

    def put_many(self, items):
        n = sum(1 for host, user, pw in items if host and pw and self.put(host, user, pw, save=False))
        if n:
            self.save()
        return n

    def remove(self, eid):
        self._entries = [e for e in self.entries if e["id"] != eid]
        self.save()


# ---------------------------------------------------------------- jembatan halaman
def _qwebchannel_js():
    import PySide6.QtWebChannel  # noqa: F401  (memuat resource qwebchannel.js)
    f = QFile(":/qtwebchannel/qwebchannel.js")
    if f.open(QIODevice.OpenModeFlag.ReadOnly):
        return bytes(f.readAll()).decode()
    return ""


FORM_JS = r"""
(function(){
  if (window.__rajaForms || typeof qt === 'undefined' || !qt.webChannelTransport) return;
  window.__rajaForms = true;
  function visible(e){ return !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length); }
  function pwFields(){ return [...document.querySelectorAll('input[type=password]')].filter(visible); }
  function userFieldFor(pw){
    const scope = pw.form || document;
    const inputs = [...scope.querySelectorAll('input')].filter(i => visible(i) &&
      /^(text|email|tel|)$/i.test(i.type) );
    let best = null;
    for (const i of inputs){
      if (i.compareDocumentPosition(pw) & Node.DOCUMENT_POSITION_FOLLOWING) best = i;
    }
    return best || inputs[0] || null;
  }
  function setVal(el, v){
    const proto = Object.getPrototypeOf(el);
    const setter = Object.getOwnPropertyDescriptor(proto, 'value').set;
    setter.call(el, v);
    el.dispatchEvent(new Event('input', {bubbles:true}));
    el.dispatchEvent(new Event('change', {bubbles:true}));
  }
  new QWebChannel(qt.webChannelTransport, function(ch){
    const raja = ch.objects.raja;
    window.__rajaBridge = raja;                       // dipakai juga oleh fitur bawaan (SponsorBlock)
    (window.__rajaOnBridge || []).forEach(cb => { try { cb(raja); } catch (e) {} });
    window.__rajaOnBridge = [];
    window.__rajaFillNew = function(pass){
      const pws = pwFields(); pws.forEach(p => setVal(p, pass)); return pws.length;
    };
    window.__rajaFill = function(user, pass){
      const pws = pwFields(); if (!pws.length) return false;
      const u = userFieldFor(pws[0]);
      if (u && user) setVal(u, user);
      setVal(pws[0], pass);
      return true;
    };
    let lastSent = '';
    function report(){
      const pw = pwFields().find(p => p.value);
      if (!pw) return;
      const u = userFieldFor(pw);
      const key = (u ? u.value : '') + '\u0000' + pw.value;
      if (key === lastSent) return; lastSent = key;
      raja.formSubmitted(u ? u.value : '', pw.value);
    }
    document.addEventListener('submit', report, true);
    document.addEventListener('click', e => {
      if (e.target.closest && e.target.closest('button, input[type=submit], [role=button]')) report();
    }, true);
    document.addEventListener('keydown', e => {
      if (e.key === 'Enter' && e.target && e.target.tagName === 'INPUT') report();
    }, true);
    // tampilkan saran akun saat kolom username/password diklik
    let lastFocus = null;
    document.addEventListener('focusin', e => {
      const el = e.target;
      if (!el || el.tagName !== 'INPUT') return;
      const pws = pwFields();
      if (!pws.length) return;
      const isPw = el.type === 'password';
      const isUser = !isPw && pws.some(p => userFieldFor(p) === el);
      if (!isPw && !isUser) return;
      if (lastFocus === el && el.value) return;
      lastFocus = el;
      const r = el.getBoundingClientRect();
      // formulir pendaftaran: >1 kolom password, autocomplete=new-password, atau URL/teks "daftar"
      const formText = ((el.form && el.form.innerText) || '').slice(0, 2000);
      const isNew = isPw && (el.autocomplete === 'new-password' || pws.length >= 2 ||
        /regist|signup|sign-up|daftar|create.?account|buat.?akun/i.test(location.href + ' ' + formText));
      raja.fieldFocused(r.left, r.top, r.width, r.height, isNew);
    }, true);
    let found = false, t = null;
    function check(){ if (!found && pwFields().length){ found = true; raja.passwordFieldFound(); } }
    check();
    new MutationObserver(() => { clearTimeout(t); t = setTimeout(check, 400); })
      .observe(document.documentElement, {childList:true, subtree:true});
  });
})();
"""


def form_script():
    sc = QWebEngineScript()
    sc.setName("raja-forms")
    sc.setSourceCode(_qwebchannel_js() + "\n" + FORM_JS)
    sc.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentReady)
    sc.setWorldId(WORLD)
    sc.setRunsOnSubFrames(False)
    return sc


def generate_password(length=20):
    """Password acak kuat: huruf besar, kecil, angka, simbol (tanpa karakter yang mirip seperti l/1/O/0)."""
    import secrets
    length = max(12, min(64, int(length)))
    lower = "abcdefghijkmnpqrstuvwxyz"
    upper = "ABCDEFGHJKLMNPQRSTUVWXYZ"
    digits = "23456789"
    symbols = "!@#$%^&*-_=+?"
    pool = lower + upper + digits + symbols
    while True:
        pw = "".join(secrets.choice(pool) for _ in range(length))
        if (any(c in lower for c in pw) and any(c in upper for c in pw) and any(c in digits for c in pw)
                and any(c in symbols for c in pw)):
            return pw


def fill_new_js(password):
    """Isi semua kolom password yang terlihat (mis. 'password' + 'ulangi password' saat mendaftar)."""
    return "window.__rajaFillNew && window.__rajaFillNew(%s)" % json.dumps(password)


def fill_js(user, password):
    return "window.__rajaFill && window.__rajaFill(%s, %s)" % (json.dumps(user), json.dumps(password))


class FormBridge(QObject):
    """Objek yang dipanggil dari skrip formulir (dunia terisolasi) di halaman."""

    def __init__(self, tab):
        super().__init__(tab.view)
        self.tab = tab

    @Slot(str, str)
    def formSubmitted(self, username, password):
        self.tab.browser.offer_save_password(self.tab, username, password)

    @Slot()
    def passwordFieldFound(self):
        self.tab.browser.on_password_field(self.tab)

    @Slot(str)
    def sponsorSegments(self, video_id):
        self.tab.browser.sponsor.request(self.tab, video_id)

    @Slot(float, float, float, float, bool)
    def fieldFocused(self, x, y, w, h, is_new):
        self.tab.browser.show_password_suggestions(self.tab, x, y, w, h, is_new)


# ---------------------------------------------------------------- pengelola
class PasswordManager(QDialog):
    def __init__(self, browser, search=""):
        super().__init__(browser)
        self.store = browser.passwords
        self.setWindowTitle("Pengelola Password")
        self.resize(760, 520)
        v = QVBoxLayout(self)
        top = QHBoxLayout()
        self.search = QLineEdit(placeholderText="Cari situs atau username…")
        self.search.textChanged.connect(self.refresh)
        top.addWidget(self.search, 1)
        add = QPushButton("Tambah…")
        add.clicked.connect(self._add)
        imp = QPushButton("Impor dari Chrome/Firefox…")
        imp.clicked.connect(browser.open_import)
        sync = QPushButton("☁ Sinkronisasi…")
        sync.setToolTip("Sinkronkan password, bookmark, dan pengaturan antar-komputer")
        sync.clicked.connect(browser.open_sync)
        top.addWidget(add)
        top.addWidget(imp)
        top.addWidget(sync)
        v.addLayout(top)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Situs", "Username", "Password"])
        self.tree.setRootIsDecorated(False)
        self.tree.setSortingEnabled(True)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        v.addWidget(self.tree, 1)
        row = QHBoxLayout()
        for text, slot in (("Tampilkan", self._reveal), ("Salin username", lambda: self._copy("username")),
                           ("Salin password", lambda: self._copy("password")), ("Hapus", self._delete)):
            b = QPushButton(text)
            b.clicked.connect(slot)
            row.addWidget(b)
        row.addStretch()
        self.info = QLabel()
        row.addWidget(self.info)
        v.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        bb.rejected.connect(self.reject)
        bb.button(QDialogButtonBox.StandardButton.Close).setText("Tutup")
        v.addWidget(bb)
        self.store.changed.connect(self.refresh)
        if search:
            self.search.setText(search)
        self.refresh()

    def _entry(self):
        it = self.tree.currentItem()
        if it is None:
            return None
        eid = it.data(0, Qt.ItemDataRole.UserRole)
        return next((e for e in self.store.entries if e["id"] == eid), None)

    def refresh(self):
        try:
            entries = self.store.entries
        except RuntimeError as e:
            self.info.setText(str(e))
            return
        q = self.search.text().lower()
        self.tree.setSortingEnabled(False)
        self.tree.clear()
        for e in entries:
            if q and q not in e["host"] and q not in e["username"].lower():
                continue
            it = QTreeWidgetItem([e["host"], e["username"], "••••••••"])
            it.setData(0, Qt.ItemDataRole.UserRole, e["id"])
            self.tree.addTopLevelItem(it)
        self.tree.setSortingEnabled(True)
        self.info.setText(f"{len(entries)} password · kunci di {self.store.key_location or '-'}")

    def _reveal(self):
        e = self._entry()
        it = self.tree.currentItem()
        if e and it:
            it.setText(2, e["password"] if it.text(2).startswith("•") else "••••••••")

    def _copy(self, field):
        e = self._entry()
        if e:
            QGuiApplication.clipboard().setText(e[field])

    def _delete(self):
        e = self._entry()
        if e and QMessageBox.question(self, "Hapus", f"Hapus password {e['username']} di {e['host']}?") \
                == QMessageBox.StandardButton.Yes:
            self.store.remove(e["id"])

    def _add(self):
        d = QDialog(self)
        d.setWindowTitle("Tambah password")
        f = QFormLayout(d)
        host, user = QLineEdit(placeholderText="contoh.com"), QLineEdit()
        pw = QLineEdit(echoMode=QLineEdit.EchoMode.Password)
        f.addRow("Situs", host)
        f.addRow("Username", user)
        f.addRow("Password", pw)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(d.accept)
        bb.rejected.connect(d.reject)
        f.addRow(bb)
        if d.exec() and host.text().strip() and pw.text():
            h = host.text().strip()
            h = h.split("://", 1)[-1].split("/", 1)[0]
            self.store.put(h, user.text(), pw.text())
