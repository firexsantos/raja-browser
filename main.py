#!/usr/bin/env python3
"""Raja Browser — jalankan dengan:  ./run.sh   atau   .venv/bin/python main.py [url]"""
import os
import sys

from raja.config import APP_ID, APP_NAME, load_raw


def main():
    # Mode khusus (dipakai versi terkompilasi & build CI) — tanpa membuka jendela
    if "--version" in sys.argv:
        from raja import __version__
        print(f"{APP_NAME} {__version__}")
        return
    if "--selftest" in sys.argv:
        # pemeriksaan komponen (dipakai CI untuk memastikan paket lengkap)
        from raja import __version__
        import yt_dlp
        from yt_dlp.extractor import gen_extractor_classes
        from raja.video_dl import ffmpeg_path, js_runtimes
        n = len(list(gen_extractor_classes()))
        ff = ffmpeg_path()
        print(f"{APP_NAME} {__version__} | yt-dlp {yt_dlp.version.__version__} ({n} situs) | "
              f"ffmpeg: {'ada' if ff else 'TIDAK ADA'} | runtime JS: {', '.join(js_runtimes()) or '-'}")
        sys.exit(0 if n > 100 and ff else 1)
    if len(sys.argv) >= 3 and sys.argv[1] == "--ff-decrypt":
        from raja.ff_decrypt import main as ff_main
        ff_main(sys.argv[2])
        return

    raw = load_raw()
    try:   # entri menu aplikasi + ikon untuk dock (hanya saat dijalankan dari source di Linux)
        from raja.desktop_integration import ensure
        ensure()
    except Exception:
        pass
    port = int(raw.get("performance", {}).get("remote_debugging_port", 0) or 0)
    if port > 0:   # Chrome DevTools eksternal / Playwright / Puppeteer: http://127.0.0.1:<port>
        os.environ.setdefault("QTWEBENGINE_REMOTE_DEBUGGING", f"127.0.0.1:{port}")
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
    app.setStyle("Fusion")   # gaya netral yang selalu mengikuti palet tema Raja Browser
    from raja import resource_path
    app.setWindowIcon(QIcon(str(resource_path("assets", "raja.png"))))

    from raja.adblock import AdBlocker
    from raja.config import Config
    from raja.profiles import ProfileManager
    from raja.window import MainWindow

    config = Config()
    from raja.dns import apply_dns
    apply_dns(config)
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
