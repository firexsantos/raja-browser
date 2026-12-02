#!/usr/bin/env python3
"""Fusi Browser — jalankan dengan:  ./run.sh   atau   .venv/bin/python main.py [url]"""
import os
import sys

from fusi.config import APP_NAME, load_raw


def main():
    raw = load_raw()
    flags = raw.get("performance", {}).get("chromium_flags", "")
    if flags:
        os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = (os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
                                                    + " " + flags).strip()

    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication
    import shiboken6

    QApplication.setApplicationName(APP_NAME)
    QApplication.setOrganizationName(APP_NAME)
    QApplication.setDesktopFileName("fusi")
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon.fromTheme("web-browser"))

    from fusi.adblock import AdBlocker
    from fusi.config import Config
    from fusi.profiles import ProfileManager
    from fusi.window import MainWindow

    config = Config()
    adblocker = AdBlocker(config)
    profiles = ProfileManager(config, adblocker)
    win = MainWindow(config, adblocker, profiles)
    for arg in sys.argv[1:]:
        if not arg.startswith("-"):
            win.new_tab(QUrl.fromUserInput(arg))
    win.show()
    code = app.exec()
    # Hapus halaman sebelum profil agar Chromium menutup dengan bersih
    shiboken6.delete(win)
    shiboken6.delete(profiles)
    sys.exit(code)


if __name__ == "__main__":
    main()
