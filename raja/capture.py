"""Simpan sebagai PDF, cetak, dan screenshot (area terlihat atau halaman penuh)."""
import re
import time
from pathlib import Path

from PySide6.QtCore import QMarginsF, QObject, QPoint, QStandardPaths, QTimer
from PySide6.QtGui import QGuiApplication, QImage, QPainter, QPageLayout, QPageSize
from PySide6.QtWidgets import QFileDialog

MAX_HEIGHT = 30000  # batas tinggi screenshot halaman penuh (piksel)


def _safe_name(title, ext):
    name = re.sub(r'[\\/:*?"<>|]+', " ", title or "halaman").strip()[:80] or "halaman"
    return f"{name}.{ext}"


def _default_dir(kind):
    loc = (QStandardPaths.StandardLocation.PicturesLocation if kind == "png"
           else QStandardPaths.StandardLocation.DocumentsLocation)
    return QStandardPaths.writableLocation(loc) or str(Path.home())


def save_pdf(browser, tab):
    if tab is None or tab.view is None:
        return
    path, _ = QFileDialog.getSaveFileName(browser, "Simpan sebagai PDF",
                                          str(Path(_default_dir("pdf")) / _safe_name(tab.title, "pdf")),
                                          "PDF (*.pdf)")
    if not path:
        return
    if not path.lower().endswith(".pdf"):
        path += ".pdf"
    page = tab.view.page()

    def done(file_path, ok):
        try:
            page.pdfPrintingFinished.disconnect(done)
        except (RuntimeError, TypeError):
            pass
        browser.flash(f"📄 PDF tersimpan: {file_path}" if ok else "Gagal menyimpan PDF", 8000)

    page.pdfPrintingFinished.connect(done)
    layout = QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Portrait,
                         QMarginsF(12, 12, 12, 12),
                         QPageLayout.Unit.Millimeter)
    page.printToPdf(path, layout)
    browser.flash("Membuat PDF…")


def print_page(browser, tab):
    if tab is None or tab.view is None:
        return
    from PySide6.QtPrintSupport import QPrintDialog, QPrinter
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    dlg = QPrintDialog(printer, browser)
    dlg.setWindowTitle("Cetak")
    if dlg.exec() != QPrintDialog.DialogCode.Accepted:
        return
    view = tab.view
    browser._printer = printer  # tetap hidup sampai selesai

    def finished(ok):
        try:
            view.printFinished.disconnect(finished)
        except (RuntimeError, TypeError):
            pass
        browser._printer = None
        browser.flash("🖨 Dokumen dikirim ke printer" if ok else "Pencetakan gagal", 6000)

    view.printFinished.connect(finished)
    view.print(printer)
    browser.flash("Menyiapkan cetakan…")


def screenshot_visible(browser, tab):
    """Area terlihat → langsung ke editor anotasi."""
    if tab is None or tab.view is None:
        return
    from .screenshot import open_editor
    open_editor(browser, tab.view.grab().toImage(), tab.title)


class FullPageShot(QObject):
    """Gulir halaman sedikit demi sedikit, ambil gambar tiap layar, lalu jahit jadi satu."""

    def __init__(self, browser, tab, on_done=None):
        super().__init__(browser)
        self.browser, self.tab, self.view = browser, tab, tab.view
        self.on_done = on_done
        self.page = self.view.page()
        self.parts = []
        self.start()

    def start(self):
        self.browser.flash("📸 Mengambil screenshot halaman penuh…")
        js = ("JSON.stringify({x:scrollX,y:scrollY,h:Math.max(document.documentElement.scrollHeight,"
              "document.body?document.body.scrollHeight:0),vh:innerHeight,dpr:devicePixelRatio})")
        self.page.runJavaScript(js, 0, self._got_size)

    def _got_size(self, res):
        import json
        try:
            d = json.loads(res)
        except (TypeError, ValueError):
            screenshot_visible(self.browser, self.tab)
            return
        self.orig = (d["x"], d["y"])
        self.total = min(int(d["h"]), MAX_HEIGHT)
        self.vh = max(1, int(d["vh"]))
        self.positions = list(range(0, max(self.total - self.vh, 0) + 1, self.vh))
        if self.positions[-1] + self.vh < self.total:
            self.positions.append(self.total - self.vh)
        self._next()

    def _next(self):
        if not self.positions:
            return self._stitch()
        y = self.positions.pop(0)
        self.page.runJavaScript(f"window.scrollTo(0,{y}); scrollY", 0,
                                lambda actual, y=y: QTimer.singleShot(250, lambda: self._grab(actual)))

    def _grab(self, actual):
        self.parts.append((int(actual or 0), self.view.grab().toImage()))
        self._next()

    def _stitch(self):
        self.page.runJavaScript(f"window.scrollTo({self.orig[0]},{self.orig[1]})")
        if not self.parts:
            return
        first = self.parts[0][1]
        scale = first.height() / self.vh  # piksel gambar per piksel CSS
        out = QImage(first.width(), int(self.total * scale), QImage.Format.Format_RGB32)
        out.fill(0xFFFFFF)
        p = QPainter(out)
        for y, img in self.parts:
            p.drawImage(QPoint(0, int(y * scale)), img)
        p.end()
        if self.on_done:
            self.on_done(out)
        else:
            _finish(self.browser, self.tab, out)
        self.deleteLater()


def screenshot_full(browser, tab):
    """Seluruh halaman → editor anotasi."""
    if tab is not None and tab.view is not None:
        from .screenshot import open_editor
        FullPageShot(browser, tab, on_done=lambda img: open_editor(browser, img, tab.title))


def _finish(browser, tab, image):
    QGuiApplication.clipboard().setImage(image)
    folder = Path(_default_dir("png")) / "Raja Browser"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (time.strftime("%Y-%m-%d %H.%M.%S ") + _safe_name(tab.title, "png"))
    image.save(str(path))
    browser.flash(f"📸 Screenshot disalin ke clipboard & disimpan: {path}", 10000)
