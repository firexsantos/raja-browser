"""Bangun identitas visual Raja Browser.

Menghasilkan:
  assets/raja.svg                 ikon aplikasi (vektor)
  assets/raja.png                 ikon 256 px (jendela, dialog Tentang)
  assets/raja.ico                 ikon Windows (16–256 px)
  assets/icons/raja-<n>.png       ikon berbagai ukuran untuk paket Linux
  assets/logo.svg / logo-dark.svg logo + wordmark (teks dikonversi ke path, tidak butuh font)
  assets/logo.png / logo-dark.png versi raster logo

Jalankan:  QT_QPA_PLATFORM=offscreen .venv/bin/python scripts/make_brand.py
"""
import struct
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, Qt
from PySide6.QtGui import QFont, QFontDatabase, QGuiApplication, QImage, QPainter, QPainterPath
from PySide6.QtSvg import QSvgRenderer

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"

# ------------------------------------------------------------------ ikon
CROWN = """
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#2b1c63"/>
      <stop offset="1" stop-color="#110b2b"/>
    </linearGradient>
    <radialGradient id="glow" cx="0.32" cy="0.22" r="0.75">
      <stop offset="0" stop-color="#8a6bff" stop-opacity="0.55"/>
      <stop offset="0.55" stop-color="#5b3fd0" stop-opacity="0.12"/>
      <stop offset="1" stop-color="#5b3fd0" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="gold" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#fdf0c2"/>
      <stop offset="0.35" stop-color="#efcf7a"/>
      <stop offset="0.75" stop-color="#cf9d43"/>
      <stop offset="1" stop-color="#a8762b"/>
    </linearGradient>
    <linearGradient id="band" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#f3d78c"/>
      <stop offset="1" stop-color="#b8852f"/>
    </linearGradient>
    <radialGradient id="pearl" cx="0.38" cy="0.32" r="0.7">
      <stop offset="0" stop-color="#ffffff"/>
      <stop offset="0.45" stop-color="#fbeec6"/>
      <stop offset="1" stop-color="#d9ae58"/>
    </radialGradient>
    <radialGradient id="shadow" cx="0.5" cy="0.5" r="0.5">
      <stop offset="0" stop-color="#000000" stop-opacity="0.45"/>
      <stop offset="1" stop-color="#000000" stop-opacity="0"/>
    </radialGradient>
  </defs>
  <rect x="16" y="16" width="480" height="480" rx="112" fill="url(#bg)"/>
  <rect x="16" y="16" width="480" height="480" rx="112" fill="url(#glow)"/>
  <rect x="25" y="25" width="462" height="462" rx="104" fill="none" stroke="#f5d68a" stroke-opacity="0.22" stroke-width="3"/>
  <ellipse cx="256" cy="402" rx="150" ry="22" fill="url(#shadow)"/>
  <path d="M138 338 L120 190 L190 262 L256 146 L322 262 L392 190 L374 338 Z"
        fill="url(#gold)" stroke="#fff4cf" stroke-opacity="0.75" stroke-width="5" stroke-linejoin="round"/>
  <path d="M190 262 L256 146 L322 262 L256 236 Z" fill="#ffffff" fill-opacity="0.16"/>
  <rect x="128" y="348" width="256" height="40" rx="14" fill="url(#band)" stroke="#fff4cf" stroke-opacity="0.6" stroke-width="4"/>
  <circle cx="120" cy="184" r="17" fill="url(#pearl)"/>
  <circle cx="256" cy="138" r="19" fill="url(#pearl)"/>
  <circle cx="392" cy="184" r="17" fill="url(#pearl)"/>
  <path d="M256 354 L270 368 L256 382 L242 368 Z" fill="#ffffff" fill-opacity="0.92"/>
  <circle cx="196" cy="368" r="5.5" fill="#fff4cf" fill-opacity="0.85"/>
  <circle cx="316" cy="368" r="5.5" fill="#fff4cf" fill-opacity="0.85"/>
"""
ICON_SVG = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">{CROWN}</svg>\n'


def render_svg(svg_text, w, h):
    r = QSvgRenderer(QByteArray(svg_text.encode()))
    img = QImage(w, h, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    r.render(p)
    p.end()
    return img


def png_bytes(img):
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    return bytes(ba)


def write_ico(path, svg_text, sizes=(16, 24, 32, 48, 64, 128, 256)):
    pngs = [png_bytes(render_svg(svg_text, s, s)) for s in sizes]
    out = struct.pack("<HHH", 0, 1, len(sizes))
    offset = 6 + 16 * len(sizes)
    for s, data in zip(sizes, pngs):
        out += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    path.write_bytes(out + b"".join(pngs))


# ------------------------------------------------------------------ wordmark → path SVG
def text_path(text, family, size, weight, spacing=0.0):
    f = QFont(family)
    f.setPixelSize(size)
    f.setWeight(weight)
    if spacing:
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
    path = QPainterPath()
    path.addText(QPointF(0, 0), f, text)
    return path


def path_d(path, dx, dy):
    parts, i, n = [], 0, path.elementCount()
    while i < n:
        e = path.elementAt(i)
        if e.isMoveTo():
            parts.append(f"M{e.x + dx:.1f} {e.y + dy:.1f}")
        elif e.isLineTo():
            parts.append(f"L{e.x + dx:.1f} {e.y + dy:.1f}")
        elif e.isCurveTo():
            c1, c2 = path.elementAt(i + 1), path.elementAt(i + 2)
            parts.append(f"C{e.x + dx:.1f} {e.y + dy:.1f} {c1.x + dx:.1f} {c1.y + dy:.1f} "
                         f"{c2.x + dx:.1f} {c2.y + dy:.1f}")
            i += 2
        i += 1
    return " ".join(parts) + " Z"


def pick(families, fallback):
    available = set(QFontDatabase.families())
    return next((f for f in families if f in available), fallback)


def logo_svg(dark):
    serif = pick(["EB Garamond", "Noto Serif Display", "Noto Serif", "DejaVu Serif"], "serif")
    sans = pick(["Cantarell", "Noto Sans", "DejaVu Sans"], "sans-serif")
    raja = text_path("Raja", serif, 150, QFont.Weight.DemiBold)
    sub = text_path("BROWSER", sans, 30, QFont.Weight.Medium, spacing=11)
    icon_size = 200
    gap = 40
    x0 = icon_size + gap
    rb, sb = raja.boundingRect(), sub.boundingRect()
    # susun: "Raja" di atas, "BROWSER" di bawah; keduanya rata kiri dan sejajar tengah dengan ikon
    total_h = rb.height() + 18 + sb.height()
    top = (icon_size - total_h) / 2
    raja_d = path_d(raja, x0 - rb.left(), top - rb.top())
    sub_d = path_d(sub, x0 - sb.left() + 4, top + rb.height() + 18 - sb.top())
    width = int(x0 + max(rb.width(), sb.width() + 4) + 12)
    fg, accent = ("#f6efff", "#e6c46e") if dark else ("#1c1442", "#9a6f22")
    icon = CROWN.replace('id="', 'id="i').replace("url(#", "url(#i")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {icon_size}" '
            f'width="{width}" height="{icon_size}">'
            f'<g transform="scale({icon_size / 512})">{icon}</g>'
            f'<path d="{raja_d}" fill="{fg}"/><path d="{sub_d}" fill="{accent}"/></svg>\n'), width, icon_size


def main():
    app = QGuiApplication(sys.argv[:1])  # noqa: F841
    ASSETS.mkdir(exist_ok=True)
    (ASSETS / "raja.svg").write_text(ICON_SVG, "utf-8")
    render_svg(ICON_SVG, 256, 256).save(str(ASSETS / "raja.png"))
    write_ico(ASSETS / "raja.ico", ICON_SVG)
    icons = ASSETS / "icons"
    icons.mkdir(exist_ok=True)
    for s in (16, 24, 32, 48, 64, 128, 256, 512):
        render_svg(ICON_SVG, s, s).save(str(icons / f"raja-{s}.png"))
    for dark, name in ((False, "logo"), (True, "logo-dark")):
        svg, w, h = logo_svg(dark)
        (ASSETS / f"{name}.svg").write_text(svg, "utf-8")
        render_svg(svg, w * 2, h * 2).save(str(ASSETS / f"{name}.png"))
    print("aset dibuat di", ASSETS)


if __name__ == "__main__":
    main()
