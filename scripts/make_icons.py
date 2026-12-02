"""Buat assets/raja.png (256px) dan assets/raja.ico (multi-ukuran) dari assets/raja.svg."""
import struct
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

root = Path(__file__).resolve().parents[1]
app = QGuiApplication(sys.argv[:1])
renderer = QSvgRenderer(str(root / "assets" / "raja.svg"))


def render(size):
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    renderer.render(p)
    p.end()
    return img


def png_bytes(img):
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    return bytes(ba)


render(256).save(str(root / "assets" / "raja.png"))
sizes = [16, 24, 32, 48, 64, 128, 256]
pngs = [png_bytes(render(s)) for s in sizes]
# ICO berisi PNG (didukung Windows Vista ke atas)
out = struct.pack("<HHH", 0, 1, len(sizes))
offset = 6 + 16 * len(sizes)
for s, data in zip(sizes, pngs):
    out += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(data), offset)
    offset += len(data)
out += b"".join(pngs)
(root / "assets" / "raja.ico").write_bytes(out)
print("ikon dibuat:", root / "assets")
