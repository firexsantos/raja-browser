"""Integrasi desktop Linux saat dijalankan dari source: entri menu aplikasi + ikon.

Dock/launcher (GNOME, KDE) memakai ikon dari file .desktop yang namanya cocok dengan ID aplikasi
(`raja-browser`), bukan ikon jendela. File ini memasangnya ke ~/.local/share dan memperbaruinya
otomatis bila ikon atau lokasi aplikasi berubah.
"""
import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

from . import ROOT, __version__
from .config import APP_ID

APPS = Path.home() / ".local" / "share" / "applications"
ICONS = Path.home() / ".local" / "share" / "icons" / "hicolor"
SIZES = (16, 24, 32, 48, 64, 128, 256, 512)


def _icon_stamp():
    h = hashlib.sha256()
    for s in SIZES:
        f = ROOT / "assets" / "icons" / f"raja-{s}.png"
        if f.exists():
            h.update(f.read_bytes())
    return h.hexdigest()[:16]


def desktop_text():
    return f"""[Desktop Entry]
Name=Raja Browser
GenericName=Browser Web
Comment=Browser ringan: Chromium + privasi ala Firefox + panel AI
Exec="{ROOT / 'run.sh'}" %U
Icon={APP_ID}
Terminal=false
Type=Application
Categories=Network;WebBrowser;
MimeType=text/html;x-scheme-handler/http;x-scheme-handler/https;
StartupWMClass={APP_ID}
X-Raja-Icon={_icon_stamp()}
X-Raja-Version={__version__}
"""


def ensure(force=False):
    """Pasang/perbarui entri desktop & ikon. Aman dipanggil setiap start (cepat bila sudah terpasang)."""
    if not sys.platform.startswith("linux") or getattr(sys, "frozen", False):
        return False
    target = APPS / f"{APP_ID}.desktop"
    text = desktop_text()
    try:
        if not force and target.exists() and target.read_text("utf-8") == text:
            return False
        for s in SIZES:
            src = ROOT / "assets" / "icons" / f"raja-{s}.png"
            if src.exists():
                d = ICONS / f"{s}x{s}" / "apps"
                d.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, d / f"{APP_ID}.png")
        svg = ROOT / "assets" / "raja.svg"
        if svg.exists():
            d = ICONS / "scalable" / "apps"
            d.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(svg, d / f"{APP_ID}.svg")
        APPS.mkdir(parents=True, exist_ok=True)
        old = APPS / "fusi.desktop"          # launcher dari nama lama
        if old.exists():
            old.unlink()
        target.write_text(text, "utf-8")
        for cmd in (["update-desktop-database", str(APPS)], ["gtk-update-icon-cache", "-q", "-t", str(ICONS)]):
            if shutil.which(cmd[0]):
                subprocess.run(cmd, capture_output=True, timeout=20)
        return True
    except OSError:
        return False


if __name__ == "__main__":
    print("terpasang" if ensure(force=True) else "tidak ada perubahan")
