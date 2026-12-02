"""Command palette (Ctrl+K): satu kotak untuk tab, bookmark, riwayat, dan semua perintah.

Awalan untuk menyaring:  >  perintah   @  tab   *  bookmark   #  riwayat
"""
from PySide6.QtCore import QEvent, QRect, QSize, Qt, QUrl
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (QDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QStyle,
                               QStyledItemDelegate, QVBoxLayout)

from . import icons

PREFIX = {">": "cmd", "@": "tab", "*": "bookmark", "#": "history"}
KIND_ICON = {"cmd": "terminal", "tab": "layers", "bookmark": "star", "history": "clock",
             "search": "search", "url": "globe"}
KIND_LABEL = {"cmd": "Perintah", "tab": "Tab", "bookmark": "Bookmark", "history": "Riwayat",
              "search": "Cari", "url": "Buka"}


def fuzzy(q, text):
    """Skor sederhana: substring > awal kata > subsequence. 0 = tidak cocok."""
    if not q:
        return 1
    t = text.lower()
    i = t.find(q)
    if i >= 0:
        return 1000 - i + (200 if i == 0 or t[i - 1] in " /.-_" else 0)
    pos, score, last = 0, 0, -1
    for ch in q:
        j = t.find(ch, pos)
        if j < 0:
            return 0
        score += 10 if j == last + 1 else 1
        last, pos = j, j + 1
    # subsequence harus sebagian besar berurutan agar tidak terlalu longgar
    return score if score >= len(q) * 6 else 0


ROLE_TITLE = Qt.ItemDataRole.UserRole + 1
ROLE_SUB = Qt.ItemDataRole.UserRole + 2
ROLE_KEY = Qt.ItemDataRole.UserRole + 3


class PaletteDelegate(QStyledItemDelegate):
    def __init__(self, pal, parent):
        super().__init__(parent)
        self.pal = pal

    def sizeHint(self, option, index):
        return QSize(0, 46)

    def paint(self, p, option, index):
        p.save()
        r = option.rect.adjusted(2, 1, -2, -1)
        sel = bool(option.state & QStyle.StateFlag.State_Selected)
        if sel:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(self.pal["accent"]))
            p.drawRoundedRect(r, 7, 7)
        icon = index.data(Qt.ItemDataRole.DecorationRole)
        if icon is not None:
            icon.paint(p, QRect(r.left() + 10, r.top() + (r.height() - 16) // 2, 16, 16))
        x = r.left() + 36
        key = index.data(ROLE_KEY) or ""
        fm = option.fontMetrics
        kw = fm.horizontalAdvance(key) + 16 if key else 0
        w = r.right() - x - kw - 8
        f = QFont(option.font)
        f.setWeight(QFont.Weight.DemiBold)
        p.setFont(f)
        p.setPen(QColor("white" if sel else self.pal["text"]))
        p.drawText(QRect(x, r.top() + 5, w, 18), Qt.AlignmentFlag.AlignVCenter,
                   p.fontMetrics().elidedText(index.data(ROLE_TITLE) or "", Qt.TextElideMode.ElideRight, w))
        f.setWeight(QFont.Weight.Normal)
        f.setPointSizeF(f.pointSizeF() * 0.88)
        p.setFont(f)
        p.setPen(QColor("#e8e6ff" if sel else self.pal["muted"]))
        p.drawText(QRect(x, r.top() + 24, w, 16), Qt.AlignmentFlag.AlignVCenter,
                   p.fontMetrics().elidedText(index.data(ROLE_SUB) or "", Qt.TextElideMode.ElideMiddle, w))
        if key:
            p.setFont(option.font)
            p.drawText(QRect(r.right() - kw - 4, r.top(), kw, r.height()),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, key)
        p.restore()


class CommandPalette(QDialog):
    def __init__(self, browser):
        super().__init__(browser, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.browser = browser
        self.setObjectName("palette")
        pal = browser.palette_colors
        self.setStyleSheet(f"""
            QDialog#palette {{ background:{pal['surface']}; border:1px solid {pal['border']}; border-radius:12px; }}
            QLineEdit {{ font-size:16px; padding:10px 14px; border:none; border-bottom:1px solid {pal['border']};
                         border-radius:0; background:transparent; }}
            QListWidget {{ border:none; background:transparent; outline:none; }}
            QListWidget::item {{ padding:6px 8px; border-radius:6px; }}
            QListWidget::item:selected {{ background:{pal['accent']}; color:white; }}
            QLabel#hint {{ color:{pal['muted']}; padding:4px 12px 8px; font-size:12px; }}""")
        v = QVBoxLayout(self)
        v.setContentsMargins(6, 6, 6, 6)
        v.setSpacing(4)
        self.edit = QLineEdit(placeholderText="Cari tab, bookmark, riwayat, atau perintah…")
        self.edit.textChanged.connect(self.refresh)
        self.edit.installEventFilter(self)
        self.list = QListWidget()
        self.list.setIconSize(QSize(16, 16))
        self.list.setItemDelegate(PaletteDelegate(pal, self.list))
        self.list.itemActivated.connect(self.run)
        self.list.itemClicked.connect(self.run)
        hint = QLabel("↑↓ pilih · Enter jalankan · Esc tutup   |   > perintah  @ tab  * bookmark  # riwayat",
                      objectName="hint")
        v.addWidget(self.edit)
        v.addWidget(self.list, 1)
        v.addWidget(hint)
        w = min(720, int(browser.width() * 0.8))
        self.resize(w, 460)
        geo = browser.geometry()
        self.move(geo.x() + (geo.width() - w) // 2, geo.y() + 70)
        self.refresh("")

    def eventFilter(self, obj, ev):
        if obj is self.edit and ev.type() == QEvent.Type.KeyPress:
            k = ev.key()
            if k in (Qt.Key.Key_Down, Qt.Key.Key_Up, Qt.Key.Key_PageDown, Qt.Key.Key_PageUp):
                n = self.list.count()
                if n:
                    step = {Qt.Key.Key_Down: 1, Qt.Key.Key_Up: -1, Qt.Key.Key_PageDown: 8,
                            Qt.Key.Key_PageUp: -8}[k]
                    self.list.setCurrentRow(max(0, min(n - 1, self.list.currentRow() + step)))
                return True
            if k in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                it = self.list.currentItem()
                if it:
                    self.run(it)
                return True
            if k == Qt.Key.Key_Escape:
                self.close()
                return True
        return super().eventFilter(obj, ev)

    def _candidates(self):
        b = self.browser
        for key, (label, fn, seq) in b.commands().items():
            yield ("cmd", label, "", fn, seq or "")
        for t in b.tablist.tabs():
            url = t.current_url().toDisplayString()
            yield ("tab", t.title or url or "Tab baru", f"[{t.container}] {url}",
                   lambda t=t: b.tablist.setCurrentItem(t.item) if t.item else None, "")
        for bm in b.bookmarks.items:
            yield ("bookmark", bm["title"], bm["url"], lambda u=bm["url"]: b.navigate(QUrl(u)), "")
        for url, title, *_ in b.history[:3000]:
            yield ("history", title or url, url, lambda u=url: b.navigate(QUrl(u)), "")

    def refresh(self, text):
        text = text.strip()
        only = None
        if text[:1] in PREFIX:
            only, text = PREFIX[text[0]], text[1:].strip()
        q = text.lower()
        scored = []
        seen = set()
        weight = {"tab": 300, "cmd": 250, "bookmark": 200, "history": 0}
        for kind, title, sub, fn, key in self._candidates():
            if only and kind != only:
                continue
            if kind in ("bookmark", "history") and sub in seen:
                continue
            s = max(fuzzy(q, title), fuzzy(q, sub) * 0.8) if q else (1 if kind in ("tab", "cmd") else 0)
            if s <= 0:
                continue
            seen.add(sub)
            scored.append((s + weight[kind], kind, title, sub, fn, key))
        scored.sort(key=lambda x: -x[0])
        items = [x[1:] for x in scored[:60]]
        if text and not only:
            b = self.browser
            if " " not in text and "." in text:
                items.insert(0, ("url", text, "Buka alamat", lambda: b.navigate(text), ""))
            items.append(("search", f"Cari “{text}”", b.config.get("search_engine"),
                          lambda: b.navigate(QUrl(b.config.search_url(text))), ""))
        self.list.clear()
        color = self.browser.palette_colors["muted"]
        for kind, title, sub, fn, key in items:
            it = QListWidgetItem(icons.icon(KIND_ICON[kind], color, 16), title)
            it.setData(Qt.ItemDataRole.UserRole, fn)
            it.setData(ROLE_TITLE, title)
            it.setData(ROLE_SUB, f"{KIND_LABEL[kind]} · {sub}" if sub else KIND_LABEL[kind])
            it.setData(ROLE_KEY, key)
            self.list.addItem(it)
        if self.list.count():
            self.list.setCurrentRow(0)

    def run(self, item):
        fn = item.data(Qt.ItemDataRole.UserRole)
        self.close()
        if fn:
            fn()
