"""Pengelola unduhan: progres, kecepatan, jeda/lanjut/batal, buka file/folder, riwayat."""
import json
import time
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWebEngineCore import QWebEngineDownloadRequest
from PySide6.QtWidgets import (QDialogButtonBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QProgressBar, QPushButton,
                               QScrollArea, QToolButton, QVBoxLayout, QWidget)

from .config import DATA_DIR

FILE = DATA_DIR / "downloads.json"
DS = QWebEngineDownloadRequest.DownloadState


def human(n):
    for unit in ("B", "KB", "MB", "GB"):
        if abs(n) < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


class DownloadManager(QObject):
    changed = Signal()
    added = Signal(object)

    def __init__(self, config):
        super().__init__()
        self.config = config
        self.active = []   # QWebEngineDownloadRequest
        try:
            self.history = json.loads(FILE.read_text("utf-8"))
        except (OSError, ValueError):
            self.history = []

    def directory(self):
        from PySide6.QtCore import QStandardPaths
        d = self.config.get("downloads.directory") or QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DownloadLocation) or str(Path.home() / "Downloads")
        Path(d).mkdir(parents=True, exist_ok=True)
        return d

    def handle(self, req, parent=None):
        if self.config.get("downloads.ask_location"):
            path, _ = QFileDialog.getSaveFileName(parent, "Simpan sebagai",
                                                  str(Path(self.directory()) / req.downloadFileName()))
            if not path:
                req.cancel()
                return
            req.setDownloadDirectory(str(Path(path).parent))
            req.setDownloadFileName(Path(path).name)
        else:
            req.setDownloadDirectory(self.directory())
        req.accept()
        self.active.append(req)
        req.isFinishedChanged.connect(lambda r=req: self._finished(r))
        self.added.emit(req)
        self.changed.emit()

    def _finished(self, req):
        if not req.isFinished():
            return
        self.history.insert(0, {
            "name": req.downloadFileName(), "dir": req.downloadDirectory(),
            "url": req.url().toString(), "size": req.receivedBytes(),
            "ok": req.state() == DS.DownloadCompleted, "time": int(time.time()),
        })
        self.history = self.history[:200]
        self.save()
        self.changed.emit()

    def running(self):
        return [r for r in self.active if not r.isFinished()]

    def save(self):
        try:
            FILE.write_text(json.dumps(self.history, ensure_ascii=False), "utf-8")
        except OSError:
            pass

    def clear_history(self):
        self.history = []
        self.active = [r for r in self.active if not r.isFinished()]
        self.save()
        self.changed.emit()


class DownloadRow(QWidget):
    def __init__(self, req=None, record=None):
        super().__init__()
        self.req = req
        self.record = record
        self._last = (time.monotonic(), 0)
        self.setObjectName("dlrow")
        h = QHBoxLayout(self)
        h.setContentsMargins(10, 8, 10, 8)
        v = QVBoxLayout()
        v.setSpacing(3)
        self.name = QLabel()
        self.name.setStyleSheet("font-weight:600")
        self.bar = QProgressBar(textVisible=False, maximumHeight=4)
        self.info = QLabel()
        self.info.setStyleSheet("opacity:.7; font-size:12px")
        v.addWidget(self.name)
        v.addWidget(self.bar)
        v.addWidget(self.info)
        h.addLayout(v, 1)
        self.btn_pause = QToolButton(text="Jeda")
        self.btn_cancel = QToolButton(text="Batal")
        self.btn_open = QToolButton(text="Buka")
        self.btn_folder = QToolButton(text="Folder")
        for b in (self.btn_pause, self.btn_cancel, self.btn_open, self.btn_folder):
            h.addWidget(b)
        self.btn_open.clicked.connect(self.open_file)
        self.btn_folder.clicked.connect(self.open_folder)
        if req is not None:
            self.btn_pause.clicked.connect(self.toggle_pause)
            self.btn_cancel.clicked.connect(req.cancel)
            req.receivedBytesChanged.connect(self.refresh)
            req.stateChanged.connect(self.refresh)
            req.isPausedChanged.connect(self.refresh)
        self.refresh()

    def path(self):
        if self.req is not None:
            return Path(self.req.downloadDirectory()) / self.req.downloadFileName()
        return Path(self.record["dir"]) / self.record["name"]

    def open_file(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.path())))

    def open_folder(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.path().parent)))

    def toggle_pause(self):
        if self.req.isPaused():
            self.req.resume()
        else:
            self.req.pause()

    def refresh(self, *_):
        if self.req is None:
            r = self.record
            self.name.setText(r["name"])
            self.bar.setRange(0, 1)
            self.bar.setValue(1 if r["ok"] else 0)
            exists = self.path().exists()
            self.info.setText(f'{human(r["size"])} · ' + ("selesai" if r["ok"] else "gagal/dibatalkan")
                              + ("" if exists or not r["ok"] else " · file sudah dihapus"))
            self.btn_pause.hide()
            self.btn_cancel.hide()
            self.btn_open.setEnabled(exists)
            return
        req = self.req
        self.name.setText(req.downloadFileName())
        got, total = req.receivedBytes(), req.totalBytes()
        now = time.monotonic()
        t0, b0 = self._last
        speed = (got - b0) / (now - t0) if now - t0 > 0.5 else None
        if speed is not None:
            self._last = (now, got)
        state = req.state()
        if total > 0:
            self.bar.setRange(0, 1000)
            self.bar.setValue(int(got * 1000 / total))
        else:
            self.bar.setRange(0, 0 if state == DS.DownloadInProgress else 1)
        if state == DS.DownloadInProgress:
            txt = f"{human(got)}" + (f" / {human(total)}" if total > 0 else "")
            if req.isPaused():
                txt += " · dijeda"
            elif speed:
                txt += f" · {human(speed)}/dtk"
                if total > 0 and speed > 0:
                    txt += f" · sisa {int((total - got) / speed)} dtk"
            self.info.setText(txt)
            self.btn_pause.setText("Lanjut" if req.isPaused() else "Jeda")
            self.btn_open.setEnabled(False)
        else:
            ok = state == DS.DownloadCompleted
            self.info.setText(f"{human(got)} · " + ("selesai" if ok else
                              "dibatalkan" if state == DS.DownloadCancelled else
                              "gagal: " + req.interruptReasonString()))
            self.bar.setRange(0, 1)
            self.bar.setValue(1 if ok else 0)
            self.btn_pause.hide()
            self.btn_cancel.hide()
            self.btn_open.setEnabled(ok)


class DownloadsDialog(QDialog):
    def __init__(self, browser):
        super().__init__(browser)
        self.mgr = browser.downloads
        self.setWindowTitle("Unduhan")
        self.resize(640, 520)
        v = QVBoxLayout(self)
        top = QHBoxLayout()
        self.lbl = QLabel()
        top.addWidget(self.lbl, 1)
        b = QPushButton("Buka folder unduhan")
        b.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(self.mgr.directory())))
        top.addWidget(b)
        c = QPushButton("Bersihkan riwayat")
        c.clicked.connect(self.mgr.clear_history)
        top.addWidget(c)
        v.addLayout(top)
        self.area = QScrollArea(widgetResizable=True)
        v.addWidget(self.area, 1)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        bb.rejected.connect(self.reject)
        bb.button(QDialogButtonBox.StandardButton.Close).setText("Tutup")
        v.addWidget(bb)
        self.mgr.changed.connect(self.rebuild)
        self._timer = QTimer(self, interval=1000, timeout=self._tick)
        self._timer.start()
        self.rebuild()

    def _tick(self):
        for row in self.findChildren(DownloadRow):
            if row.req is not None and not row.req.isFinished():
                row.refresh()

    def rebuild(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(2)
        running = self.mgr.running()
        for req in running:
            lay.addWidget(DownloadRow(req=req))
        for rec in self.mgr.history:
            lay.addWidget(DownloadRow(record=rec))
        if not running and not self.mgr.history:
            e = QLabel("Belum ada unduhan")
            e.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lay.addWidget(e)
        lay.addStretch()
        self.area.setWidget(w)
        self.lbl.setText(f"{len(running)} berjalan · {len(self.mgr.history)} di riwayat · "
                         f"tersimpan ke {self.mgr.directory()}")
