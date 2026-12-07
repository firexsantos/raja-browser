"""Bookmark: penyimpanan, bilah bookmark, dialog tambah/edit, dan pengelola.

Folder ditulis sebagai path dengan pemisah " / ", mis. "Dari Chrome / Kerja".
Item di folder "Bilah bookmark" tampil sebagai tombol di bilah; folder tingkat
atas lain tampil sebagai menu tarik-turun di bilah yang sama.
"""
import json
import time
import uuid

from PySide6.QtCore import QObject, QSize, Qt, QUrl, Signal
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
                               QHeaderView, QLineEdit, QMenu, QPushButton, QToolBar, QToolButton,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout)

from .config import DATA_DIR

BAR = "Bilah bookmark"
OTHER = "Lainnya"
FILE = DATA_DIR / "bookmarks.json"


class Bookmarks(QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        try:
            self.items = json.loads(FILE.read_text("utf-8"))
        except (OSError, ValueError):
            self.items = []

    def save(self):
        FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.items, ensure_ascii=False, indent=1), "utf-8")
        tmp.replace(FILE)
        self.changed.emit()

    def find(self, url):
        url = _norm(url)
        return next((b for b in self.items if _norm(b["url"]) == url), None)

    def add(self, url, title, folder=BAR, save=True):
        existing = self.find(url)
        if existing:
            return existing
        b = {"id": uuid.uuid4().hex[:12], "url": url, "title": title or url,
             "folder": folder or OTHER, "added": int(time.time())}
        self.items.append(b)
        if save:
            self.save()
        return b

    def add_many(self, entries):
        """entries: iterable (title, url, folder). Mengembalikan jumlah yang baru ditambahkan."""
        known = {_norm(b["url"]) for b in self.items}
        n = 0
        for title, url, folder in entries:
            if not url or _norm(url) in known or not url.startswith(("http", "file", "ftp")):
                continue
            known.add(_norm(url))
            self.add(url, title, folder, save=False)
            n += 1
        if n:
            self.save()
        return n

    def update(self, bid, **kw):
        for b in self.items:
            if b["id"] == bid:
                b.update(kw)
        self.save()

    def remove(self, bid):
        self.items = [b for b in self.items if b["id"] != bid]
        self.save()

    def folders(self):
        out = {BAR, OTHER}
        for b in self.items:
            parts = b["folder"].split(" / ")
            for i in range(1, len(parts) + 1):
                out.add(" / ".join(parts[:i]))
        return sorted(out, key=lambda f: (f != BAR, f.lower()))


def _norm(url):
    return url.rstrip("/").lower()


# ---------------------------------------------------------------- bilah bookmark
class BookmarkBar(QToolBar):
    def __init__(self, browser):
        super().__init__("Bookmark")
        self.browser = browser
        self.setObjectName("bookmarkbar")
        self.setMovable(False)
        self.setFloatable(False)
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.setIconSize(QSize(14, 14))
        self.setAcceptDrops(True)
        browser.bookmarks.changed.connect(self.rebuild)
        self.rebuild()

    # ---- jatuhkan tab (dari sidebar) atau tautan halaman ke bilah ini → jadi bookmark
    def _drop_urls(self, md):
        return [u for u in md.urls() if u.scheme() in ("http", "https", "file", "ftp")] if md.hasUrls() else []

    def dragEnterEvent(self, e):
        if self._drop_urls(e.mimeData()):
            e.setDropAction(Qt.DropAction.CopyAction)
            e.accept()
        else:
            e.ignore()

    def dragMoveEvent(self, e):
        self.dragEnterEvent(e)

    def dropEvent(self, e):
        md = e.mimeData()
        urls = self._drop_urls(md)
        if not urls:
            return e.ignore()
        titles = []
        if md.hasFormat("application/x-raja-tab-titles"):
            try:
                titles = json.loads(bytes(md.data("application/x-raja-tab-titles")).decode())
            except ValueError:
                titles = []
        store = self.browser.bookmarks
        new = 0
        for i, u in enumerate(urls):
            url = u.toString()
            title = titles[i] if i < len(titles) and titles[i] else (u.host() or url)
            if store.find(url) is None:
                new += 1
            store.add(url, title, BAR, save=False)
        store.save()
        e.setDropAction(Qt.DropAction.CopyAction)
        e.accept()
        if hasattr(self.browser, "flash"):
            self.browser.flash(f"{new} bookmark ditambahkan ke bilah" if new else "Sudah ada di bookmark", 2500)

    def _open(self, url, mods=None):
        self.browser.navigate(QUrl(url))

    def _icon(self, name):
        from . import icons
        return icons.icon(name, self.browser.palette_colors["muted"], 14)

    def rebuild(self):
        self.clear()
        items = self.browser.bookmarks.items
        tree = {}
        for b in items:
            if b["folder"] == BAR:
                a = self.addAction(self._icon("globe"), _short(b["title"]))
                a.setToolTip(f'{b["title"]}\n{b["url"]}')
                a.triggered.connect(lambda _=False, u=b["url"]: self._open(u))
            else:
                parts = b["folder"].split(" / ")
                if parts[0] == BAR:
                    parts = parts[1:]
                node = tree
                for p in parts:
                    node = node.setdefault(p, {})
                node.setdefault("__items__", []).append(b)
        if tree:
            self.addSeparator()
        for name, node in sorted(tree.items(), key=lambda kv: kv[0].lower()):
            btn = QToolButton(text=_short(name, 22))
            btn.setIcon(self._icon("folder"))
            btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            btn.setIconSize(QSize(14, 14))
            btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            menu = QMenu(btn)
            self._fill(menu, node)
            btn.setMenu(menu)
            self.addWidget(btn)
        if not items:
            a = self.addAction("Tekan Ctrl+D untuk menyimpan halaman ke bookmark, atau impor dari Chrome/Firefox")
            a.triggered.connect(self.browser.open_import)

    def _fill(self, menu, node):
        for name, sub in sorted(((k, v) for k, v in node.items() if k != "__items__"),
                                key=lambda kv: kv[0].lower()):
            m = menu.addMenu(self._icon("folder"), name)
            self._fill(m, sub)
        items = node.get("__items__", [])
        if items and len(node) > 1:
            menu.addSeparator()
        for b in items[:500]:
            a = menu.addAction(_short(b["title"], 60))
            a.setToolTip(b["url"])
            a.triggered.connect(lambda _=False, u=b["url"]: self._open(u))
        if len(items) > 1:
            menu.addSeparator()
            menu.addAction(f"Buka semua ({len(items)}) di tab baru",
                           lambda its=items: [self.browser.new_tab(QUrl(b["url"]), background=True)
                                              for b in its[:30]])


def _short(s, n=28):
    s = (s or "").strip()
    return s if len(s) <= n else s[: n - 1] + "…"


# ---------------------------------------------------------------- dialog tambah/edit
class BookmarkDialog(QDialog):
    """Muncul saat Ctrl+D / klik bintang: ubah judul, folder, atau hapus."""

    def __init__(self, browser, bookmark):
        super().__init__(browser)
        self.setWindowTitle("Bookmark")
        self.bm = browser.bookmarks
        self.b = bookmark
        f = QFormLayout(self)
        self.title = QLineEdit(bookmark["title"])
        self.folder = QComboBox(editable=True)
        self.folder.addItems(self.bm.folders())
        self.folder.setCurrentText(bookmark["folder"])
        f.addRow("Nama", self.title)
        f.addRow("Folder", self.folder)
        row = QHBoxLayout()
        rm = QPushButton("Hapus")
        rm.clicked.connect(self._remove)
        ok = QPushButton("Selesai", objectName="primary", default=True)
        ok.clicked.connect(self._save)
        row.addWidget(rm)
        row.addStretch()
        row.addWidget(ok)
        f.addRow(row)
        self.resize(420, 0)

    def _save(self):
        self.bm.update(self.b["id"], title=self.title.text().strip() or self.b["url"],
                       folder=self.folder.currentText().strip() or OTHER)
        self.accept()

    def _remove(self):
        self.bm.remove(self.b["id"])
        self.accept()


# ---------------------------------------------------------------- pengelola
class BookmarkManager(QDialog):
    def __init__(self, browser):
        super().__init__(browser)
        self.browser = browser
        self.bm = browser.bookmarks
        self.setWindowTitle("Pengelola Bookmark")
        self.resize(900, 600)
        v = QVBoxLayout(self)
        top = QHBoxLayout()
        self.search = QLineEdit(placeholderText="Cari bookmark…")
        self.search.textChanged.connect(self.refresh)
        top.addWidget(self.search, 1)
        imp = QPushButton("Impor dari Chrome/Firefox…")
        imp.clicked.connect(browser.open_import)
        top.addWidget(imp)
        v.addLayout(top)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Nama", "URL", "Folder"])
        self.tree.setRootIsDecorated(False)
        self.tree.setSelectionMode(QTreeWidget.SelectionMode.ExtendedSelection)
        self.tree.setSortingEnabled(True)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tree.itemDoubleClicked.connect(lambda it, _c: self._open([it]))
        self.tree.itemChanged.connect(self._edited)
        v.addWidget(self.tree, 1)

        row = QHBoxLayout()
        for text, slot in (("Buka", lambda: self._open(self.tree.selectedItems())),
                           ("Pindah ke folder…", self._move),
                           ("Hapus", self._delete)):
            b = QPushButton(text)
            b.clicked.connect(slot)
            row.addWidget(b)
        row.addStretch()
        self.count = QPushButton(flat=True, enabled=False)
        row.addWidget(self.count)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        bb.rejected.connect(self.reject)
        row.addWidget(bb)
        v.addLayout(row)
        self.bm.changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        q = self.search.text().lower().strip()
        self.tree.blockSignals(True)
        self.tree.setSortingEnabled(False)
        self.tree.clear()
        shown = 0
        for b in self.bm.items:
            if q and q not in b["title"].lower() and q not in b["url"].lower() and q not in b["folder"].lower():
                continue
            it = QTreeWidgetItem([b["title"], b["url"], b["folder"]])
            it.setData(0, Qt.ItemDataRole.UserRole, b["id"])
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsEditable)
            self.tree.addTopLevelItem(it)
            shown += 1
        self.tree.setSortingEnabled(True)
        self.tree.blockSignals(False)
        self.count.setText(f"{shown} dari {len(self.bm.items)} bookmark")

    def _edited(self, it, col):
        key = ("title", "url", "folder")[col]
        val = it.text(col).strip()
        if val:
            self.bm.changed.disconnect(self.refresh)
            self.bm.update(it.data(0, Qt.ItemDataRole.UserRole), **{key: val})
            self.bm.changed.connect(self.refresh)

    def _open(self, items):
        for it in items[:30]:
            self.browser.new_tab(QUrl(it.text(1)), background=len(items) > 1)

    def _move(self):
        items = self.tree.selectedItems()
        if not items:
            return
        d = QDialog(self)
        d.setWindowTitle("Pindah ke folder")
        f = QFormLayout(d)
        combo = QComboBox(editable=True)
        combo.addItems(self.bm.folders())
        f.addRow("Folder", combo)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(d.accept)
        bb.rejected.connect(d.reject)
        f.addRow(bb)
        if d.exec():
            ids = {it.data(0, Qt.ItemDataRole.UserRole) for it in items}
            for b in self.bm.items:
                if b["id"] in ids:
                    b["folder"] = combo.currentText().strip() or OTHER
            self.bm.save()

    def _delete(self):
        ids = {it.data(0, Qt.ItemDataRole.UserRole) for it in self.tree.selectedItems()}
        if ids:
            self.bm.items = [b for b in self.bm.items if b["id"] not in ids]
            self.bm.save()
