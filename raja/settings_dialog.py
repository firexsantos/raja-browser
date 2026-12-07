"""Dialog pengaturan. Semua juga bisa diubah langsung di ~/.config/raja-browser/settings.json
(perubahan pada file langsung diterapkan tanpa restart)."""
import copy

from PySide6.QtCore import QUrl
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox,
                               QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit,
                               QPushButton, QSpinBox, QTabWidget, QVBoxLayout, QWidget)

from .config import CONFIG_DIR, SETTINGS_FILE


def _kv_text(d):
    return "\n".join(f"{k} = {v}" for k, v in d.items())


def _parse_kv(text):
    out = {}
    for line in text.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            if k.strip() and v.strip():
                out[k.strip()] = v.strip()
    return out


class SettingsDialog(QDialog):
    def __init__(self, browser):
        super().__init__(browser)
        self.browser = browser
        self.cfg = browser.config
        self.data = copy.deepcopy(self.cfg.data)
        self.setWindowTitle("Pengaturan Raja Browser")
        self.resize(620, 560)
        lay = QVBoxLayout(self)
        tabs = QTabWidget()
        lay.addWidget(tabs)
        d = self.data

        # --- Umum
        w = QWidget(); f = QFormLayout(w)
        self.engine = QComboBox(); self.engine.addItems(d["search_engines"].keys())
        self.engine.setCurrentText(d["search_engine"])
        f.addRow("Mesin pencari", self.engine)
        self.engines = QPlainTextEdit(_kv_text(d["search_engines"]))
        self.engines.setToolTip("Format: Nama = URL dengan {} sebagai kata kunci")
        f.addRow("Daftar mesin pencari\n(Nama = URL{})", self.engines)
        self.homepage = QLineEdit(d["homepage"])
        self.homepage.setPlaceholderText("newtab atau https://…")
        f.addRow("Halaman awal", self.homepage)
        self.translate = QComboBox()
        self._langs = [("id", "Bahasa Indonesia"), ("en", "English"), ("ms", "Bahasa Melayu"),
                       ("jv", "Basa Jawa"), ("su", "Basa Sunda"), ("ar", "العربية"), ("ja", "日本語"),
                       ("ko", "한국어"), ("zh-CN", "中文"), ("fr", "Français"), ("de", "Deutsch"), ("es", "Español")]
        for code, label in self._langs:
            self.translate.addItem(label, code)
        self.translate.setCurrentIndex(max(0, self.translate.findData(d.get("translate", {}).get("target", "id"))))
        f.addRow("Terjemahkan ke", self.translate)
        self.restore = QCheckBox("Pulihkan tab dari sesi sebelumnya")
        self.restore.setChecked(d["tabs"]["restore_session"])
        f.addRow("", self.restore)
        tabs.addTab(w, "Umum")

        # --- Tampilan
        w = QWidget(); f = QFormLayout(w)
        self.mode = QComboBox(); self.mode.addItems(["dark", "light"])
        self.mode.setCurrentText(d["theme"]["mode"])
        f.addRow("Mode", self.mode)
        self.accent = d["theme"]["accent"]
        self.accent_btn = QPushButton(self.accent)
        self.accent_btn.clicked.connect(self._pick_accent)
        self._paint_accent()
        f.addRow("Warna aksen", self.accent_btn)
        self.vertical = QCheckBox("Tab vertikal (sidebar)"); self.vertical.setChecked(d["tabs"]["vertical"])
        f.addRow("", self.vertical)
        self.force_dark = QCheckBox("Paksa mode gelap di semua situs")
        self.force_dark.setChecked(d["theme"]["force_dark_web"])
        f.addRow("", self.force_dark)
        tabs.addTab(w, "Tampilan")

        # --- Performa
        w = QWidget(); f = QFormLayout(w)
        self.freeze = QSpinBox(); self.freeze.setRange(0, 600); self.freeze.setSuffix(" menit")
        self.freeze.setValue(d["tabs"]["freeze_after_minutes"])
        f.addRow("Bekukan tab latar setelah", self.freeze)
        self.sleep = QSpinBox(); self.sleep.setRange(0, 1440); self.sleep.setSuffix(" menit")
        self.sleep.setValue(d["tabs"]["sleep_after_minutes"])
        f.addRow("Tidurkan tab (lepas RAM) setelah", self.sleep)
        f.addRow(QLabel("0 = nonaktif. Tab yang memutar audio tidak dibekukan."))
        self.flags = QLineEdit(d["performance"]["chromium_flags"])
        f.addRow("Flag Chromium*", self.flags)
        self.rdp = QSpinBox(minimum=0, maximum=65535, value=int(d["performance"].get("remote_debugging_port", 0)))
        self.rdp.setSpecialValueText("mati")
        self.rdp.setToolTip("Untuk Chrome DevTools eksternal, Playwright, atau Puppeteer (hanya dari komputer ini)")
        f.addRow("Port remote debugging*", self.rdp)
        self.json_view = QCheckBox("Tampilkan file JSON sebagai pohon yang rapi (penampil JSON)")
        self.json_view.setChecked(bool(d.get("devtools", {}).get("json_viewer", True)))
        f.addRow("", self.json_view)
        f.addRow(QLabel("* berlaku setelah browser dibuka ulang"))
        tabs.addTab(w, "Performa")

        # --- Privasi
        w = QWidget(); f = QFormLayout(w)
        self.adblock = QCheckBox("Blokir iklan dan pelacak"); self.adblock.setChecked(d["adblock"]["enabled"])
        f.addRow("", self.adblock)
        self.cookies = QCheckBox("Blokir cookie pihak ketiga")
        self.cookies.setChecked(d["privacy"]["block_third_party_cookies"])
        f.addRow("", self.cookies)
        self.dnt = QCheckBox("Kirim Do-Not-Track dan Global Privacy Control")
        self.dnt.setChecked(d["privacy"]["do_not_track"])
        f.addRow("", self.dnt)
        self.strip = QCheckBox("Hapus parameter pelacak dari URL (utm_, fbclid, gclid…)")
        self.strip.setChecked(d["privacy"]["strip_tracking_params"])
        f.addRow("", self.strip)
        self.pw_related = QCheckBox("Tawarkan juga password dari subdomain lain (mis. akun siakad.kampus.ac.id\n"
                                    "di portal.kampus.ac.id)")
        self.pw_related.setChecked(bool(d.get("passwords", {}).get("suggest_related", False)))
        f.addRow("", self.pw_related)
        self.ua = QComboBox()
        self._ua_opts = [("auto", "Bawaan (Chrome)"), ("firefox", "Firefox — untuk login Google/Microsoft yang diblokir")]
        for val, label in self._ua_opts:
            self.ua.addItem(label, val)
        cur_ua = d["privacy"].get("user_agent", "auto")
        idx = self.ua.findData(cur_ua)
        if idx < 0:
            self.ua.addItem(f"Kustom: {cur_ua[:40]}…", cur_ua); idx = self.ua.count() - 1
        self.ua.setCurrentIndex(max(0, idx))
        self.ua.setToolTip("Identitas browser. Pilih Firefox bila Google menolak login dengan pesan "
                           "'browser mungkin tidak aman'. Setelah diubah, buka ulang halaman login.")
        f.addRow("Identitas browser", self.ua)
        from .dns import PROVIDERS
        self.dns = QComboBox()
        for key, (label, _url) in PROVIDERS.items():
            self.dns.addItem(label, key)
        self.dns.setCurrentIndex(max(0, self.dns.findData(d["privacy"].get("dns", "system"))))
        f.addRow("DNS terenkripsi (DoH)", self.dns)
        self.dns_custom = QLineEdit(d["privacy"].get("dns_custom", ""))
        self.dns_custom.setPlaceholderText("https://contoh.dns/dns-query  (untuk pilihan Kustom)")
        f.addRow("", self.dns_custom)
        self.lists = QPlainTextEdit("\n".join(d["adblock"]["lists"]))
        f.addRow("Daftar blokir (URL)", self.lists)
        self.allow = QPlainTextEdit("\n".join(d["adblock"]["allowlist"]))
        f.addRow("Situs dikecualikan", self.allow)
        upd = QPushButton("Perbarui daftar blokir sekarang")
        upd.clicked.connect(lambda: browser.adblocker.maybe_update(force=True))
        f.addRow("", upd)
        tabs.addTab(w, "Privasi")

        # --- Fitur bawaan (pengganti ekstensi)
        w = QWidget(); f = QFormLayout(w)
        f.addRow(QLabel("Fitur bawaan Raja Browser — pengganti ekstensi populer, tanpa kode pihak ketiga."))
        ad = d.get("addons", {})
        self.addon_boxes = {}
        for key, text in (
                ("youtube_adblock", "Blokir iklan YouTube (iklan video, banner, popup anti-adblock)"),
                ("sponsorblock", "Lewati sponsor, promosi, dan ajakan subscribe di YouTube (data SponsorBlock)"),
                ("cookie_banners", "Tolak / tutup banner persetujuan cookie otomatis"),
                ("video_speed", "Pengatur kecepatan video di semua situs (tombol S lebih lambat, D lebih cepat, R normal)"),
                ("video_downloader", "Tombol unduh video di bilah alamat (YouTube, Instagram, TikTok, dan lainnya)"),
                ("whatsapp_privacy", "Privasi WhatsApp Web: kaburkan isi chat sampai kursor diarahkan (Alt+X nyala/mati)")):
            cb = QCheckBox(text)
            cb.setChecked(bool(ad.get(key, True)))
            self.addon_boxes[key] = cb
            f.addRow("", cb)
        # bagian WhatsApp yang dikaburkan
        from .addons import WA_PARTS
        wa = d.get("whatsapp_privacy", {})
        self.wa_boxes = {}
        for key, (label, default) in WA_PARTS.items():
            cb = QCheckBox(label)
            cb.setChecked(bool(wa.get(key, default)))
            self.wa_boxes[key] = cb
            f.addRow("      ", cb)
        self.wa_blur = QSpinBox(minimum=2, maximum=20, suffix=" px")
        self.wa_blur.setValue(int(wa.get("blur", 7) or 7))
        f.addRow("      Kekuatan blur", self.wa_blur)
        wa_on = self.addon_boxes["whatsapp_privacy"]
        def _wa_enable(v):
            for w2 in [*self.wa_boxes.values(), self.wa_blur]:
                w2.setEnabled(v)
        wa_on.toggled.connect(_wa_enable)
        _wa_enable(wa_on.isChecked())
        tabs.addTab(w, "Fitur")

        # --- Container & AI
        w = QWidget(); f = QFormLayout(w)
        self.containers = QPlainTextEdit(_kv_text(d["containers"]))
        f.addRow("Container\n(Nama = #warna)", self.containers)
        self.providers = QPlainTextEdit(_kv_text(d["ai"]["providers"]))
        f.addRow("Penyedia AI\n(Nama = URL)", self.providers)
        self.ai_default = QLineEdit(d["ai"]["default"])
        f.addRow("AI default", self.ai_default)
        self.ai_shared = QCheckBox("Panel AI memakai login yang sama dengan tab biasa")
        self.ai_shared.setChecked(d["ai"].get("shared_login", True))
        self.ai_shared.setToolTip("Matikan bila ingin panel AI punya login terpisah (berlaku setelah Raja dibuka ulang)")
        f.addRow("", self.ai_shared)
        self.template = QPlainTextEdit(d["ai"]["prompt_template"])
        self.template.setToolTip("Variabel: {title} {url} {content}")
        f.addRow("Template konteks\n{title} {url} {content}", self.template)
        tabs.addTab(w, "Container dan AI")

        row = QHBoxLayout()
        b1 = QPushButton("Buka settings.json")
        b1.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(SETTINGS_FILE))))
        b3 = QPushButton("☁ Sinkronisasi…")
        b3.clicked.connect(browser.open_sync)
        row.addWidget(b3)
        b2 = QPushButton("Folder userscript/userstyle")
        b2.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(CONFIG_DIR))))
        row.addWidget(b1); row.addWidget(b2); row.addStretch()
        lay.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
                              | QDialogButtonBox.StandardButton.Apply)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        bb.button(QDialogButtonBox.StandardButton.Apply).clicked.connect(self.apply)
        lay.addWidget(bb)

    def _paint_accent(self):
        self.accent_btn.setText(self.accent)
        self.accent_btn.setStyleSheet(f"background:{self.accent};color:white;")

    def _pick_accent(self):
        c = QColorDialog.getColor(QColor(self.accent), self, "Warna aksen")
        if c.isValid():
            self.accent = c.name()
            self._paint_accent()

    def apply(self):
        d = self.data
        engines = _parse_kv(self.engines.toPlainText()) or d["search_engines"]
        d["search_engines"] = engines
        d["search_engine"] = self.engine.currentText() if self.engine.currentText() in engines \
            else next(iter(engines))
        d["homepage"] = self.homepage.text().strip() or "newtab"
        d["tabs"].update(restore_session=self.restore.isChecked(), vertical=self.vertical.isChecked(),
                         freeze_after_minutes=self.freeze.value(), sleep_after_minutes=self.sleep.value())
        d["theme"].update(mode=self.mode.currentText(), accent=self.accent,
                          force_dark_web=self.force_dark.isChecked())
        d["performance"]["chromium_flags"] = self.flags.text().strip()
        d["performance"]["remote_debugging_port"] = self.rdp.value()
        d.setdefault("devtools", {})["json_viewer"] = self.json_view.isChecked()
        d["adblock"].update(enabled=self.adblock.isChecked(),
                            lists=[x.strip() for x in self.lists.toPlainText().splitlines() if x.strip()],
                            allowlist=[x.strip() for x in self.allow.toPlainText().splitlines() if x.strip()])
        d.setdefault("addons", {}).update({k: cb.isChecked() for k, cb in self.addon_boxes.items()})
        d.setdefault("whatsapp_privacy", {}).update({k: cb.isChecked() for k, cb in self.wa_boxes.items()})
        d["whatsapp_privacy"]["blur"] = self.wa_blur.value()
        d.setdefault("translate", {})["target"] = self.translate.currentData()
        d["privacy"]["user_agent"] = self.ua.currentData()
        d["privacy"]["dns"] = self.dns.currentData()
        d["privacy"]["dns_custom"] = self.dns_custom.text().strip()
        d["privacy"].update(block_third_party_cookies=self.cookies.isChecked(),
                            do_not_track=self.dnt.isChecked(), strip_tracking_params=self.strip.isChecked())
        d.setdefault("passwords", {})["suggest_related"] = self.pw_related.isChecked()
        d["containers"] = _parse_kv(self.containers.toPlainText())
        d["ai"]["providers"] = _parse_kv(self.providers.toPlainText()) or d["ai"]["providers"]
        d["ai"]["default"] = self.ai_default.text().strip() or next(iter(d["ai"]["providers"]))
        d["ai"]["prompt_template"] = self.template.toPlainText()
        d["ai"]["shared_login"] = self.ai_shared.isChecked()
        self.cfg.replace(d)
        from .dns import apply_dns
        apply_dns(self.cfg)

    def accept(self):
        self.apply()
        super().accept()
