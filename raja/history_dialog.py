"""Halaman riwayat (Ctrl+H) dan dialog hapus data penjelajahan (Ctrl+Shift+Delete)."""
import datetime as dt
import time

from PySide6.QtCore import Qt, QUrl
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout)

from . import profiles as P

RANGES = [("1 jam terakhir", 3600), ("24 jam terakhir", 86400), ("7 hari terakhir", 7 * 86400),
          ("4 minggu terakhir", 28 * 86400), ("Semua waktu", None)]


def _day_label(ts):
    if not ts:
        return "Lebih lama (sebelum riwayat bertanggal)"
    d = dt.date.fromtimestamp(ts)
    today = dt.date.today()
    if d == today:
        return "Hari ini"
    if d == today - dt.timedelta(days=1):
        return "Kemarin"
    hari = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"][d.weekday()]
    bulan = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September",
             "Oktober", "November", "Desember"][d.month - 1]
    return f"{hari}, {d.day} {bulan} {d.year}"


class HistoryDialog(QDialog):
    def __init__(self, browser):
        super().__init__(browser)
        self.browser = browser
        self.setWindowTitle("Riwayat")
        self.resize(900, 620)
        v = QVBoxLayout(self)
        top = QHBoxLayout()
        self.search = QLineEdit(placeholderText="Cari di riwayat (judul atau alamat)…")
        self.search.textChanged.connect(self.refresh)
        top.addWidget(self.search, 1)
        clear = QPushButton("Hapus data penjelajahan…")
        clear.clicked.connect(lambda: (ClearDataDialog(browser).exec(), self.refresh()))
        top.addWidget(clear)
        v.addLayout(top)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Judul", "Alamat", "Waktu"])
        self.tree.setSelectionMode(QTreeWidget.SelectionMode.ExtendedSelection)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tree.itemDoubleClicked.connect(self._open_item)
        v.addWidget(self.tree, 1)

        row = QHBoxLayout()
        for text, slot in (("Buka", self._open_selected), ("Buka di tab baru", lambda: self._open_selected(True)),
                           ("Hapus yang dipilih", self._delete_selected)):
            b = QPushButton(text)
            b.clicked.connect(slot)
            row.addWidget(b)
        row.addStretch()
        self.count = QLabel()
        row.addWidget(self.count)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        bb.rejected.connect(self.reject)
        row.addWidget(bb)
        v.addLayout(row)
        self.refresh()

    def refresh(self):
        q = self.search.text().lower().strip()
        self.tree.clear()
        groups = {}
        shown = 0
        entries = sorted(self.browser.history, key=lambda h: -(h[2] or 0))
        for url, title, ts in entries:
            if q and q not in url.lower() and q not in (title or "").lower():
                continue
            label = _day_label(ts)
            grp = groups.get(label)
            if grp is None:
                grp = groups[label] = QTreeWidgetItem([label])
                grp.setFlags(Qt.ItemFlag.ItemIsEnabled)
                f = grp.font(0)
                f.setBold(True)
                grp.setFont(0, f)
                self.tree.addTopLevelItem(grp)
            when = time.strftime("%H:%M", time.localtime(ts)) if ts else ""
            it = QTreeWidgetItem([title or url, url, when])
            it.setData(0, Qt.ItemDataRole.UserRole, url)
            grp.addChild(it)
            shown += 1
            if shown >= 3000:
                break
        self.tree.expandAll()
        self.count.setText(f"{shown} entri" + (f" dari {len(self.browser.history)}" if q else ""))

    def _urls(self):
        return [it.data(0, Qt.ItemDataRole.UserRole) for it in self.tree.selectedItems()
                if it.data(0, Qt.ItemDataRole.UserRole)]

    def _open_item(self, it, _col):
        url = it.data(0, Qt.ItemDataRole.UserRole)
        if url:
            self.browser.navigate(QUrl(url))
            self.accept()

    def _open_selected(self, new_tab=False):
        urls = self._urls()
        if not urls:
            return
        if new_tab or len(urls) > 1:
            for u in urls[:20]:
                self.browser.new_tab(QUrl(u), background=len(urls) > 1)
        else:
            self.browser.navigate(QUrl(urls[0]))
        self.accept()

    def _delete_selected(self):
        urls = set(self._urls())
        if urls:
            self.browser.history = [h for h in self.browser.history if h[0] not in urls]
            self.browser._refresh_completer()
            self.refresh()


class ClearDataDialog(QDialog):
    def __init__(self, browser):
        super().__init__(browser)
        self.browser = browser
        self.setWindowTitle("Hapus data penjelajahan")
        f = QFormLayout(self)
        self.range = QComboBox()
        self.range.addItems([r[0] for r in RANGES])
        self.range.setCurrentIndex(1)
        f.addRow("Rentang waktu", self.range)
        self.cb_hist = QCheckBox("Riwayat penjelajahan", checked=True)
        self.cb_dl = QCheckBox("Riwayat unduhan (file tidak dihapus)", checked=True)
        self.cb_cookies = QCheckBox("Cookie (Anda akan keluar dari sebagian besar situs)", checked=False)
        self.cb_cache = QCheckBox("Gambar & file dalam cache", checked=True)
        self.cb_site = QCheckBox("Data situs lain: localStorage, IndexedDB (berlaku setelah dibuka ulang)",
                                 checked=False)
        for cb in (self.cb_hist, self.cb_dl, self.cb_cookies, self.cb_cache, self.cb_site):
            f.addRow("", cb)
        self.scope = QComboBox()
        self.scope.addItems(["Semua container", *browser.profiles.names()[:-1]])
        f.addRow("Cookie/cache untuk", self.scope)
        f.addRow(QLabel("Rentang waktu berlaku untuk riwayat & unduhan. Cookie, cache, dan data situs\n"
                        "dihapus seluruhnya untuk container yang dipilih."))
        bb = QDialogButtonBox()
        bb.addButton("Hapus data", QDialogButtonBox.ButtonRole.AcceptRole)
        bb.addButton(QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.apply)
        bb.rejected.connect(self.reject)
        f.addRow(bb)
        self.resize(540, 0)

    def apply(self):
        b = self.browser
        secs = RANGES[self.range.currentIndex()][1]
        cutoff = time.time() - secs if secs else None
        done = []
        if self.cb_hist.isChecked():
            before = len(b.history)
            # entri tanpa waktu (dari versi lama) hanya ikut terhapus jika "Semua waktu"
            b.history = [h for h in b.history if cutoff is not None and (not h[2] or h[2] < cutoff)]
            b._refresh_completer()
            done.append(f"{before - len(b.history)} riwayat")
        if self.cb_dl.isChecked():
            dl = b.downloads
            dl.history = [h for h in dl.history if cutoff is not None and h.get("time", 0) < cutoff]
            dl.save()
            dl.changed.emit()
            done.append("riwayat unduhan")
        names = b.profiles.names()[:-1] if self.scope.currentIndex() == 0 else [self.scope.currentText()]
        profiles = [b.profiles.get(n) for n in names if n != P.PRIVATE]
        if self.cb_cookies.isChecked():
            for p in profiles:
                p.cookieStore().deleteAllCookies()
            done.append("cookie")
        if self.cb_cache.isChecked():
            for p in profiles:
                p.clearHttpCache()
            done.append("cache")
        if self.cb_site.isChecked():
            b.schedule_storage_wipe(names)
            done.append("data situs (setelah dibuka ulang)")
        b.save_session()
        QMessageBox.information(self, "Selesai", "Dihapus: " + (", ".join(done) or "tidak ada"))
        self.accept()
