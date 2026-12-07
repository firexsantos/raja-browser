"""Panel AI samping: Claude, ChatGPT, Gemini (atau penyedia lain dari settings.json).

Memakai situs web resmi masing-masing dengan akun Anda sendiri (tanpa API key).
Login tersimpan di profil terpisah. Tombol "Halaman" mengirim isi halaman aktif
ke kotak chat sebagai konteks untuk dikerjakan bersama AI.
"""
from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QHBoxLayout, QSizePolicy, QStackedWidget,
                               QToolButton, QVBoxLayout, QWidget)
from PySide6.QtWebEngineWidgets import QWebEngineView

from . import js
from .assistant import NAME as ASSIST, AssistantWidget
from . import profiles as P
from .tabs import QuietPage


class PopupWindow(QDialog):
    """Jendela pop-up (mis. login Google/OAuth) memakai profil yang sama."""

    def __init__(self, profile, parent):
        super().__init__(parent)
        self.setWindowTitle("Masuk")
        self.resize(520, 680)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.view = AIView(profile, parent)
        lay.addWidget(self.view)
        self.view.page().windowCloseRequested.connect(self.close)
        self.view.titleChanged.connect(self.setWindowTitle)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.show()


class AIView(QWebEngineView):
    def __init__(self, profile, owner):
        super().__init__()
        self.owner = owner
        self.setPage(QuietPage(profile, self))
        self.loaded = False
        self.pending = []
        self.loadStarted.connect(lambda: setattr(self, "loaded", False))
        self.loadFinished.connect(self._on_loaded)

    def createWindow(self, wtype):
        return PopupWindow(self.page().profile(), self.owner).view

    def _on_loaded(self, ok):
        self.loaded = True
        if self.pending:
            # beri waktu aplikasi SPA (React dsb.) selesai dirender
            QTimer.singleShot(1800, self._flush)

    def _flush(self):
        items, self.pending = self.pending, []
        for text, cb in items:
            self.inject(text, cb)

    def inject(self, text, cb=None):
        if not self.loaded:
            self.pending.append((text, cb))
            return
        self.page().runJavaScript(js.inject_text(text), 0, cb or (lambda _: None))


class AIPanel(QWidget):
    def __init__(self, browser):
        super().__init__()
        self.browser = browser
        self.views = {}
        self.icon_buttons = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        bar = QWidget(objectName="aibar")
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(6, 6, 6, 6)
        bl.setSpacing(4)
        self.combo = QComboBox()
        self.combo.currentTextChanged.connect(self.show_provider)
        self.combo.currentTextChanged.connect(self._sync_segments)
        bl.addWidget(self.combo, 1)
        # tombol segmen (Claude | ChatGPT | Gemini) — dipakai bila penyedia <= 4
        self.segbox = QWidget(objectName="segbox")
        self.seg_layout = QHBoxLayout(self.segbox)
        self.seg_layout.setContentsMargins(3, 3, 3, 3)
        self.seg_layout.setSpacing(2)
        self.seg_buttons = {}
        bl.addWidget(self.segbox, 1)

        def btn(text, tip, slot):
            b = QToolButton(toolTip=tip)
            b.setProperty("icon_name", text)
            self.icon_buttons.append(b)
            b.clicked.connect(slot)
            bl.addWidget(b)
            return b

        btn("file", "Kirim isi halaman aktif ke AI", lambda: browser.ai_send_page())
        btn("scissors", "Kirim teks terpilih ke AI", lambda: browser.ai_send_selection())
        btn("reload", "Muat ulang", lambda: self.current_view() and self.current_view().reload())
        btn("external", "Buka di tab", self.open_in_tab)
        btn("close", "Tutup panel", lambda: browser.toggle_ai(False))
        lay.addWidget(bar)

        self.stack = QStackedWidget()
        lay.addWidget(self.stack, 1)
        self.refresh_providers()

    def providers(self):
        return self.browser.config.get("ai.providers", {})

    def _names(self):
        """Penyedia chat web + "Asisten" (AI yang menjalankan perintah browser lewat API)."""
        return [n for n in self.providers() if n != ASSIST] + [ASSIST]

    def refresh_providers(self):
        cur = self.combo.currentText() or self.browser.config.get("ai.default")
        self.combo.blockSignals(True)
        self.combo.clear()
        self.combo.addItems(self._names())
        idx = self.combo.findText(cur)
        self.combo.setCurrentIndex(max(0, idx))
        self.combo.blockSignals(False)
        for b in self.seg_buttons.values():
            b.deleteLater()
        self.seg_buttons = {}
        names = self._names()
        use_seg = 0 < len(names) <= 5
        self.segbox.setVisible(use_seg)
        self.combo.setVisible(not use_seg)
        if use_seg:
            for name in names:
                b = QToolButton(text=name, objectName="seg", checkable=True)
                b.setAutoExclusive(True)
                b.setCursor(Qt.CursorShape.PointingHandCursor)
                b.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
                b.clicked.connect(lambda _=False, n=name: self.combo.setCurrentText(n))
                self.seg_layout.addWidget(b)
                self.seg_buttons[name] = b
            self._sync_segments(self.combo.currentText())
        for name in list(self.views):
            if name not in names:
                v = self.views.pop(name)
                self.stack.removeWidget(v)
                v.deleteLater()

    def _sync_segments(self, name):
        b = self.seg_buttons.get(name)
        if b is not None and not b.isChecked():
            b.setChecked(True)

    def show_provider(self, name):
        if not name or not self.isVisible():
            return
        self.stack.setCurrentWidget(self.view_for(name))

    def showEvent(self, e):
        super().showEvent(e)
        self.show_provider(self.combo.currentText())

    def view_for(self, name):
        if name not in self.views and name == ASSIST:
            self.views[name] = AssistantWidget(self.browser)
            self.stack.addWidget(self.views[name])
        if name not in self.views:
            shared = self.browser.config.get("ai.shared_login", True)
            v = AIView(self.browser.profiles.get(P.DEFAULT if shared else P.AI), self.browser)
            v.load(QUrl(self.providers()[name]))
            self.views[name] = v
            self.stack.addWidget(v)
        return self.views[name]

    def current_view(self):
        name = self.combo.currentText()
        return self.view_for(name) if name else None

    def open_in_tab(self):
        v = self.current_view()
        if v and not v.url().isEmpty():
            self.browser.new_tab(v.url())

    def send(self, text):
        QApplication.clipboard().setText(text)
        v = self.current_view()
        if v is None:
            return
        self.stack.setCurrentWidget(v)

        def done(ok):
            if ok:
                self.browser.flash("✨ Konteks dikirim ke " + self.combo.currentText()
                                   + " — tambahkan pertanyaan lalu tekan Enter")
                v.setFocus()
            else:
                self.browser.flash("Kotak chat tidak ditemukan — teks sudah disalin, tempel dengan Ctrl+V")

        v.inject(text, done)
