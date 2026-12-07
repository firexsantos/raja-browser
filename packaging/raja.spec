# -*- mode: python ; coding: utf-8 -*-
# PyInstaller: bangun folder dist/raja-browser berisi aplikasi siap jalan.
#   pyinstaller packaging/raja.spec --noconfirm
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

root = Path(SPECPATH).parent
# QtMultimedia (+ FFmpeg bawaannya) dipakai Pemutar Raja untuk video H.264 (raja/extplayer.py)
hidden = ["raja.ff_decrypt", "raja.extplayer", "PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets"] + collect_submodules("yt_dlp.extractor") + collect_submodules("yt_dlp.postprocessor")
extra_datas = collect_data_files("yt_dlp_ejs") + collect_data_files("imageio_ffmpeg")
if sys.platform.startswith("linux"):
    hidden += ["secretstorage", "jeepney"]

a = Analysis(
    [str(root / "main.py")],
    pathex=[str(root)],
    datas=[(str(root / "CHANGELOG.md"), "."), (str(root / "assets"), "assets")] + extra_datas,
    hiddenimports=hidden,
    excludes=["tkinter", "PySide6.Qt3DCore", "PySide6.QtQuick3D", "PySide6.QtCharts",
              "PySide6.QtDataVisualization", "PySide6.QtBluetooth",
              "PySide6.QtSensors", "PySide6.QtSerialPort", "PySide6.QtDesigner"],
    noarchive=False,
)
# Buang bagian Qt yang tidak dipakai browser ini (QML/Quick3D/Controls, terjemahan selain
# milik Chromium). Mesin Chromium (QtWebEngineCore) masih butuh QtQuick/QtQml inti, jadi itu tetap.
import re
_DROP = re.compile(
    r"(Qt6?Quick3D|Qt6?QuickControls2|Qt6?QuickDialogs2|Qt6?QuickTemplates2|Qt6?QuickEffects|"
    r"Qt6?QuickShapes|Qt6?QuickTimeline|Qt6?QuickParticles|Qt6?QuickVectorImage|Qt6?LabsStyleKit|"
    r"Qt6?Labs|Qt6?ShaderTools|Qt6?Pdf|Qt6?VirtualKeyboard|Qt6?Graphs|Qt6?Location|Qt6?Scxml|"
    r"Qt6?SpatialAudio|Qt6?TextToSpeech|Qt6?RemoteObjects|Qt6?Help|Qt6?Sql|Qt6?Test|Qt6?Svg?Widgets|"
    r"Qt6?MultimediaQuick|Qt6?3D|Qt6?QmlLocalStorage|Qt6?QuickTest|qmldbg_|libqpdf)", re.I)


def _keep(entry):
    dest = entry[0].replace("\\", "/")
    if "/qml/" in dest or dest.startswith("PySide6/Qt/qml") or dest.startswith("PySide6/qml"):
        return False
    if "/translations/" in dest and "qtwebengine_locales" not in dest:
        return False
    name = dest.rsplit("/", 1)[-1]
    return not _DROP.search(name)


a.binaries = [e for e in a.binaries if _keep(e)]
a.datas = [e for e in a.datas if _keep(e)]

pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="raja-browser",
    console=False,
    icon=str(root / "assets" / "raja.ico"),
    version=None,
)
coll = COLLECT(exe, a.binaries, a.datas, name="raja-browser", strip=False, upx=False)
