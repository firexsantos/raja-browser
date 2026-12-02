"""Dialog "Tentang Raja Browser": versi, cara pemasangan, pengaturan update, catatan perubahan."""
import platform

from PySide6 import __version__ as pyside_version
from PySide6.QtCore import Qt, QUrl, qVersion
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QPushButton,
                               QTextBrowser, QVBoxLayout)

from . import APP_REPO, __version__, resource_path
from .updater import KIND_LABEL


class AboutDialog(QDialog):
    def __init__(self, browser):
        super().__init__(browser)
        self.browser = browser
        cfg = browser.config
        up = browser.updater
        self.setWindowTitle("Tentang Raja Browser")
        self.resize(620, 600)
        v = QVBoxLayout(self)

        head = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(QPixmap(str(resource_path("assets", "raja.png"))).scaled(
            72, 72, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        head.addWidget(logo)
        info = QLabel(
            f"<h2 style='margin:0'>Raja Browser</h2>"
            f"<div>Versi <b>{__version__}</b> · {KIND_LABEL.get(up.kind, up.kind)}</div>"
            f"<div style='color:gray'>Qt {qVersion()} · PySide6 {pyside_version} · "
            f"{platform.system()} {platform.machine()}</div>")
        info.setTextFormat(Qt.TextFormat.RichText)
        head.addWidget(info, 1)
        v.addLayout(head)

        self.status = QLabel()
        if up.latest:
            self.status.setText(f"Versi terbaru: <b>v{up.latest['version']}</b>"
                                + (" — siap dipasang" if up.prepared else ""))
        v.addWidget(self.status)

        row = QHBoxLayout()
        chk = QPushButton("Periksa update sekarang", objectName="primary")
        chk.clicked.connect(self._check)
        rel = QPushButton("Semua versi (GitHub Releases)")
        rel.clicked.connect(lambda: QDesktopServices.openUrl(
            QUrl(f"https://github.com/{cfg.get('update.repo') or APP_REPO}/releases")))
        row.addWidget(chk)
        row.addWidget(rel)
        row.addStretch()
        v.addLayout(row)

        for key, text in (("update.check", "Periksa update otomatis (saat dibuka dan tiap 6 jam)"),
                          ("update.auto_download", "Unduh update otomatis di latar belakang"),
                          ("update.install_on_exit", "Pasang update otomatis saat Raja Browser ditutup")):
            cb = QCheckBox(text, checked=bool(cfg.get(key, True)))
            cb.toggled.connect(lambda val, k=key: cfg.set(k, val))
            v.addWidget(cb)

        v.addWidget(QLabel("<b>Catatan perubahan</b>"))
        notes = QTextBrowser(openExternalLinks=True)
        try:
            text = resource_path("CHANGELOG.md").read_text("utf-8")
        except OSError:
            text = "(CHANGELOG.md tidak ditemukan)"
        if up.latest and up.latest.get("notes") and up.latest["version"] != __version__:
            text = f"## [{up.latest['version']}] — versi baru\n\n{up.latest['notes']}\n\n" + text
        notes.setMarkdown(text)
        v.addWidget(notes, 1)

        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

        up.up_to_date.connect(self.status.setText)
        up.failed.connect(self.status.setText)
        up.available.connect(lambda i: self.status.setText(f"Versi baru tersedia: <b>v{i['version']}</b>"))

    def _check(self):
        self.status.setText("Memeriksa…")
        self.browser.updater.check(manual=True)
