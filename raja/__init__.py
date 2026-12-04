"""Raja Browser — browser ringan berbasis Chromium dengan fitur privasi ala Firefox dan panel AI."""
import sys
from pathlib import Path

__version__ = "0.9.10"
APP_REPO = "firexsantos/raja-browser"

ROOT = Path(__file__).resolve().parents[1]


def resource_path(*parts):
    """Lokasi file data (assets, CHANGELOG) baik saat dijalankan dari source maupun versi terkompilasi."""
    base = Path(getattr(sys, "_MEIPASS", ROOT))
    return base.joinpath(*parts)
