#!/usr/bin/env python3
"""Raja Browser — jalankan dengan:  ./run.sh   atau   .venv/bin/python main.py [url]"""
import os
import sys

from raja.config import APP_ID, APP_NAME, load_raw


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

    # AppDataLocation = ~/.local/share/raja-browser (sama dengan DATA_DIR), jadi folder
    # bawaan Qt WebEngine ikut rapi di sana. Judul jendela diatur sendiri oleh MainWindow.
    QApplication.setApplicationName(APP_ID)
    QApplication.setDesktopFileName(APP_ID)
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon.fromTheme("web-browser"))

    from raja.adblock import AdBlocker
    from raja.config import Config
    from raja.profiles import ProfileManager
    from raja.window import MainWindow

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
