"""Layar sambutan saat pertama kali Raja Browser dibuka.

Menawarkan Raja Cloud (backup & sinkronisasi) secara OPT-IN dan transparan: pengguna memilih sendiri,
dengan penjelasan jelas data apa yang dikirim dan bahwa data dienkripsi di perangkatnya. Kalau
CLOUD_SERVER belum diisi (lihat config.py), tawaran ini tidak muncul.
"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QStackedWidget, QVBoxLayout, QWidget)

from . import resource_path
from .config import CLOUD_INVITE, CLOUD_NAME, CLOUD_SERVER
from .sync import ServerBackend, WrongPassphrase, _secret, api, api_error, auth_key, decrypt_blob


class WelcomeDialog(QDialog):
    def __init__(self, browser):
        super().__init__(browser)
        self.browser = browser
        self.setWindowTitle(f"Selamat datang di {browser.windowTitle() or 'Raja Browser'}")
        self.setModal(True)
        self.resize(560, 0)
        v = QVBoxLayout(self)
        v.setContentsMargins(28, 24, 28, 20)
        v.setSpacing(14)

        head = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(QPixmap(str(resource_path("assets", "raja.png"))).scaled(
            64, 64, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        head.addWidget(logo)
        head.addWidget(QLabel("<h2 style='margin:0'>Selamat datang di Raja Browser</h2>"
                              "<div style='color:gray'>Ringan, privat, dan bisa disinkronkan.</div>"), 1)
        v.addLayout(head)

        self.stack = QStackedWidget()
        v.addWidget(self.stack)
        self.stack.addWidget(self._intro_page())
        self.stack.addWidget(self._account_page())

    # ---------------------------------------------------------- halaman intro
    def _intro_page(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        lay.addWidget(_wrap(
            f"<b>{CLOUD_NAME}</b> menyimpan cadangan <b>bookmark, password, dan pengaturan</b> Anda, dan "
            "menyinkronkannya ke perangkat lain.<br><br>"
            "🔒 <b>Terenkripsi di perangkat Anda</b> dengan password akun. Server hanya menyimpan data "
            "teracak — kami tidak bisa membaca isinya.<br>"
            "✅ <b>Opsional.</b> Anda bisa melewati sekarang dan mengaktifkannya kapan saja, atau "
            "mematikannya lagi dari menu Sinkronisasi.<br>"
            "🔑 Riwayat tidak ikut kecuali Anda pilih sendiri."))
        row = QHBoxLayout()
        skip = QPushButton("Nanti saja")
        skip.clicked.connect(self._skip)
        go = QPushButton(f"Aktifkan {CLOUD_NAME}", objectName="primary")
        go.clicked.connect(lambda: self.stack.setCurrentIndex(1))
        row.addWidget(skip)
        row.addStretch()
        row.addWidget(go)
        lay.addLayout(row)
        return w

    # ---------------------------------------------------------- halaman akun
    def _account_page(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self.tab_new = QPushButton("Buat akun baru", checkable=True, checked=True)
        self.tab_have = QPushButton("Sudah punya akun", checkable=True)
        trow = QHBoxLayout()
        trow.addWidget(self.tab_new)
        trow.addWidget(self.tab_have)
        trow.addStretch()
        self.tab_new.clicked.connect(lambda: self._set_kind("register"))
        self.tab_have.clicked.connect(lambda: self._set_kind("login"))
        lay.addLayout(trow)
        self.user = QLineEdit(placeholderText="username")
        self.pw = QLineEdit(echoMode=QLineEdit.EchoMode.Password, placeholderText="password (minimal 8 karakter)")
        self.pw2 = QLineEdit(echoMode=QLineEdit.EchoMode.Password, placeholderText="ulangi password")
        for widget in (self.user, self.pw, self.pw2):
            lay.addWidget(widget)
        self.hint = _wrap("<span style='color:gray'>Ingat password ini baik-baik. Karena data dienkripsi "
                          "dengan password Anda, tanpa itu cadangan tidak bisa dibuka.</span>")
        lay.addWidget(self.hint)
        self.msg = QLabel()
        self.msg.setWordWrap(True)
        lay.addWidget(self.msg)
        row = QHBoxLayout()
        back = QPushButton("Kembali")
        back.clicked.connect(lambda: self.stack.setCurrentIndex(0))
        self.submit = QPushButton("Daftar dan aktifkan", objectName="primary")
        self.submit.clicked.connect(self._submit)
        row.addWidget(back)
        row.addStretch()
        row.addWidget(self.submit)
        lay.addLayout(row)
        self.kind = "register"
        return w

    def _set_kind(self, kind):
        self.kind = kind
        self.tab_new.setChecked(kind == "register")
        self.tab_have.setChecked(kind == "login")
        self.pw2.setVisible(kind == "register")
        self.hint.setVisible(kind == "register")
        self.submit.setText("Daftar dan aktifkan" if kind == "register" else "Masuk dan aktifkan")

    def _submit(self):
        user, pw = self.user.text().strip(), self.pw.text()
        if not user or not pw:
            return self.msg.setText("Isi username dan password.")
        if self.kind == "register":
            if len(pw) < 8:
                return self.msg.setText("Password minimal 8 karakter.")
            if pw != self.pw2.text():
                return self.msg.setText("Ulangi password tidak sama.")
        self.msg.setText("Menghubungi server…")
        self.submit.setEnabled(False)
        try:
            payload = {"username": user, "auth_key": auth_key(pw, user)}
            if self.kind == "register":
                payload["invite"] = CLOUD_INVITE
            code, body, _ = api(CLOUD_SERVER, "POST", f"/api/{self.kind}", payload=payload)
        except Exception as e:
            self.submit.setEnabled(True)
            return self.msg.setText(f"Server tidak bisa dihubungi: {e}")
        self.submit.setEnabled(True)
        if code != 200:
            return self.msg.setText(api_error(body, f"Server menjawab {code}"))
        import json
        token = json.loads(body)["token"]
        if self.kind == "login":
            try:
                raw, _ = ServerBackend(CLOUD_SERVER, token).get()
                if raw:
                    decrypt_blob(raw, pw)
            except WrongPassphrase:
                return self.msg.setText("Login berhasil, tetapi password tidak cocok dengan data tersimpan.")
            except Exception:
                pass
        _secret("set", token, purpose="sync-token")
        _secret("set", pw)
        cfg = self.browser.config
        cfg.data.setdefault("sync", {}).update(enabled=True, mode="cloud", username=user)
        cfg.set("onboarding_done", True)
        self.browser.sync.reconfigure()
        self.browser.sync.sync_async()
        self.browser.flash(f"✔ {CLOUD_NAME} aktif untuk {user}")
        self.accept()

    def _skip(self):
        self.browser.config.set("onboarding_done", True)
        self.reject()

    def closeEvent(self, e):
        self.browser.config.set("onboarding_done", True)
        super().closeEvent(e)


def _wrap(text):
    lbl = QLabel(text)
    lbl.setWordWrap(True)
    lbl.setTextFormat(Qt.TextFormat.RichText)
    return lbl


def maybe_show(browser):
    """Tampilkan sekali saat pertama dibuka, hanya jika Raja Cloud dikonfigurasi."""
    cfg = browser.config
    if cfg.get("onboarding_done") or not CLOUD_SERVER:
        if not CLOUD_SERVER:
            cfg.set("onboarding_done", True)
        return
    WelcomeDialog(browser).show()
