"""Bilah alamat menyatu (omnibox): ikon keamanan, URL dengan domain ditonjolkan,
label container, dan tombol-tombol aksi kecil di dalam satu kapsul."""
from PySide6.QtCore import QEvent, QRect, Qt, QUrl
from PySide6.QtGui import QColor, QFontMetrics, QPainter
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QStyle, QStyleOptionFrame, QToolButton


class UrlEdit(QLineEdit):
    """QLineEdit yang, saat tidak sedang diketik, menampilkan URL dengan domain tebal
    dan bagian lain (skema, path) diredupkan — seperti Firefox/Chrome."""

    def __init__(self, palette_getter):
        super().__init__(objectName="urlbar")
        self._pal = palette_getter
        self.setFrame(False)

    def _parts(self):
        text = self.text()
        if not text or self.hasFocus() or text.startswith("📖"):
            return None
        url = QUrl(text)
        host = url.host()
        if not host or url.scheme() not in ("http", "https"):
            return None
        i = text.find(host)
        if i < 0:
            return None
        prefix, rest = text[:i], text[i + len(host):]
        if url.scheme() == "https" and prefix == "https://":
            prefix = ""            # gembok sudah menandakan HTTPS
        if rest == "/":
            rest = ""
        if host.startswith("www."):
            prefix, host = prefix + "www.", host[4:]
        return prefix, host, rest

    def paintEvent(self, e):
        parts = self._parts()
        if parts is None:
            return super().paintEvent(e)
        # gambar latar/frame bawaan tanpa teks
        p = QPainter(self)
        opt = QStyleOptionFrame()
        self.initStyleOption(opt)
        self.style().drawPrimitive(QStyle.PrimitiveElement.PE_PanelLineEdit, opt, p, self)
        r = self.style().subElementRect(QStyle.SubElement.SE_LineEditContents, opt, self)
        m = self.textMargins()
        r = r.adjusted(m.left() + 2, m.top(), -m.right() - 2, -m.bottom())
        pal = self._pal()
        x = r.left()
        for chunk, color, bold in ((parts[0], pal["muted"], False), (parts[1], pal["text"], True),
                                   (parts[2], pal["muted"], False)):
            if not chunk:
                continue
            f = self.font()
            f.setBold(bold)
            p.setFont(f)
            p.setPen(QColor(color))
            w = QFontMetrics(f).horizontalAdvance(chunk)
            avail = r.right() - x
            if avail <= 0:
                break
            if w > avail:
                chunk = QFontMetrics(f).elidedText(chunk, Qt.TextElideMode.ElideRight, avail)
                w = avail
            p.drawText(QRect(x, r.top(), w + 2, r.height()), Qt.AlignmentFlag.AlignVCenter, chunk)
            x += w
        p.end()


class Omnibox(QFrame):
    def __init__(self, palette_getter):
        super().__init__(objectName="omnibox")
        self.setProperty("focused", False)
        h = QHBoxLayout(self)
        h.setContentsMargins(6, 0, 4, 0)
        h.setSpacing(0)
        self.lock = QToolButton(objectName="lock", toolTip="Info situs")
        self.edit = UrlEdit(palette_getter)
        self.tag = QLabel(objectName="containertag")
        self.tag.hide()
        h.addWidget(self.lock)
        h.addWidget(self.edit, 1)
        h.addWidget(self.tag)
        self._layout = h
        self.edit.installEventFilter(self)
        self.setMinimumHeight(36)

    def add_button(self, btn):
        btn.setObjectName("inbox")
        self._layout.addWidget(btn)
        return btn

    def eventFilter(self, obj, ev):
        if obj is self.edit and ev.type() in (QEvent.Type.FocusIn, QEvent.Type.FocusOut):
            self.setProperty("focused", ev.type() == QEvent.Type.FocusIn)
            self.style().unpolish(self)
            self.style().polish(self)
            self.edit.update()
        return super().eventFilter(obj, ev)

    def mousePressEvent(self, e):
        self.edit.setFocus()
        self.edit.selectAll()
        super().mousePressEvent(e)

    def set_container(self, name, color):
        if name and color:
            self.tag.setText(name)
            self.tag.setStyleSheet(f"background:{color};")
            self.tag.show()
        else:
            self.tag.hide()
