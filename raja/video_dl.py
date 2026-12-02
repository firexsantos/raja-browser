"""Pengunduh video bawaan (yt-dlp): YouTube, Instagram, TikTok, Facebook, X, Vimeo, dan ribuan situs lain.

Gunakan hanya untuk konten yang boleh Anda unduh (milik sendiri, berlisensi bebas, atau diizinkan
pemiliknya). Hak cipta tetap berlaku.
"""
import re
import shutil
import threading
import time
from pathlib import Path

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel,
                               QProgressBar, QPushButton, QVBoxLayout)

KNOWN_SITES = re.compile(
    r"(^|\.)(youtube\.com|youtu\.be|instagram\.com|tiktok\.com|facebook\.com|fb\.watch|x\.com|twitter\.com|"
    r"vimeo\.com|dailymotion\.com|twitch\.tv|reddit\.com|soundcloud\.com|bilibili\.com|vidio\.com|"
    r"threads\.net|pinterest\.com|linkedin\.com|bandcamp\.com|rumble\.com|streamable\.com|9gag\.com|"
    r"kick\.com|mixcloud\.com|ted\.com|bitchute\.com|odysee\.com)$", re.I)


def ffmpeg_path():
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def js_runtimes():
    """yt-dlp butuh runtime JavaScript untuk sebagian format YouTube; pakai yang tersedia."""
    out = {}
    for name in ("deno", "node", "bun"):
        exe = shutil.which(name)
        if not exe and name == "node":
            nvm = sorted(Path.home().glob(".nvm/versions/node/*/bin/node"))
            exe = str(nvm[-1]) if nvm else None
        if exe:
            out[name] = {"path": exe}
    return out


def is_supported(url):
    return bool(KNOWN_SITES.search(QUrl(url).host() if not isinstance(url, QUrl) else url.host()))


def _human(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


class _Cancelled(Exception):
    pass


class VideoJob(QObject):
    info_ready = Signal(dict)
    progress = Signal(float, str)
    finished = Signal(str)
    failed = Signal(str)

    def __init__(self, url, folder):
        super().__init__()
        self.url, self.folder = url, folder
        self.cancelled = False

    def _base_opts(self):
        opts = {"quiet": True, "no_warnings": True, "noplaylist": True, "socket_timeout": 30}
        rts = js_runtimes()
        if rts:
            opts["js_runtimes"] = rts
        ff = ffmpeg_path()
        if ff:
            opts["ffmpeg_location"] = ff
        return opts

    def fetch_info(self):
        threading.Thread(target=self._info, daemon=True).start()

    def _info(self):
        try:
            import yt_dlp
            with yt_dlp.YoutubeDL(self._base_opts()) as y:
                info = y.extract_info(self.url, download=False)
            if info.get("_type") == "playlist" and info.get("entries"):
                info = next(e for e in info["entries"] if e)
            fm = info.get("formats") or []
            heights = sorted({f.get("height") for f in fm
                              if f.get("height") and f.get("vcodec") not in (None, "none")}, reverse=True)
            avc = sorted({f.get("height") for f in fm if f.get("height")
                          and str(f.get("vcodec", "")).startswith(("avc1", "h264"))}, reverse=True)
            has_audio = any(f.get("acodec") not in (None, "none") for f in fm) or info.get("acodec") not in (None, "none")
            self.info_ready.emit({"title": info.get("title") or "video", "uploader": info.get("uploader") or "",
                                  "duration": info.get("duration") or 0, "heights": heights, "avc": avc,
                                  "audio": has_audio, "webpage_url": info.get("webpage_url") or self.url,
                                  "extractor": info.get("extractor_key") or ""})
        except Exception as e:
            self.failed.emit(_clean_error(e))

    def download(self, choice):
        threading.Thread(target=self._download, args=(choice,), daemon=True).start()

    def _download(self, choice):
        try:
            import yt_dlp
            opts = self._base_opts()
            ff = opts.get("ffmpeg_location")
            kind, h = choice
            if kind == "best":
                opts["format"] = "bv*+ba/b"
                opts["merge_output_format"] = "mkv" if ff else None
            elif kind == "mp4":
                lim = f"[height<={h}]" if h else ""
                opts["format"] = (f"bv*{lim}[vcodec^=avc1]+ba[ext=m4a]/bv*{lim}[ext=mp4]+ba[ext=m4a]/"
                                  f"b{lim}[ext=mp4]/b{lim}" if ff else f"b{lim}[ext=mp4]/b{lim}")
                opts["merge_output_format"] = "mp4"
            elif kind == "mp3":
                opts["format"] = "ba/b"
                if ff:
                    opts["postprocessors"] = [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3",
                                               "preferredquality": "192"}]
            elif kind == "m4a":
                opts["format"] = "ba[ext=m4a]/ba/b"
            opts = {k: v for k, v in opts.items() if v is not None}
            opts["outtmpl"] = str(Path(self.folder) / "%(title).150B [%(id)s].%(ext)s")
            opts["progress_hooks"] = [self._hook]
            result = {}
            opts["postprocessor_hooks"] = [lambda d: result.update(path=d.get("info_dict", {}).get("filepath"))
                                           if d.get("status") == "finished" else None]
            with yt_dlp.YoutubeDL(opts) as y:
                info = y.extract_info(self.url, download=True)
                path = result.get("path") or info.get("filepath") or \
                    (info.get("requested_downloads") or [{}])[0].get("filepath") or y.prepare_filename(info)
            self.finished.emit(str(path))
        except _Cancelled:
            self.failed.emit("Dibatalkan")
        except Exception as e:
            if self.cancelled:
                self.failed.emit("Dibatalkan")
            else:
                self.failed.emit(_clean_error(e))

    def _hook(self, d):
        if self.cancelled:
            raise _Cancelled()
        if d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            got = d.get("downloaded_bytes") or 0
            pct = got * 100 / total if total else 0
            speed = d.get("speed") or 0
            eta = d.get("eta")
            txt = f"{_human(got)}" + (f" / {_human(total)}" if total else "")
            if speed:
                txt += f" · {_human(speed)}/dtk"
            if eta:
                txt += f" · sisa {int(eta)} dtk"
            self.progress.emit(pct, txt)
        elif d.get("status") == "finished":
            self.progress.emit(100, "Menggabungkan / memproses file…")


def _clean_error(e):
    msg = re.sub(r"\x1b\[[0-9;]*m", "", str(e)).replace("ERROR: ", "").strip()
    if "Unsupported URL" in msg:
        return "Situs atau halaman ini tidak didukung untuk diunduh"
    if "Sign in" in msg or "login" in msg.lower():
        return "Video ini butuh login atau bersifat privat"
    return msg[:300]


class VideoDialog(QDialog):
    def __init__(self, browser, url):
        super().__init__(browser)
        self.browser = browser
        self.setWindowTitle("Unduh video")
        self.resize(520, 0)
        self.job = VideoJob(url, browser.downloads.directory())
        v = QVBoxLayout(self)
        self.title = QLabel("Membaca informasi video…")
        self.title.setWordWrap(True)
        self.title.setStyleSheet("font-size:15px;font-weight:700;")
        self.meta = QLabel(url)
        self.meta.setWordWrap(True)
        self.meta.setStyleSheet("color:gray;")
        v.addWidget(self.title)
        v.addWidget(self.meta)
        f = QFormLayout()
        self.quality = QComboBox()
        self.quality.setEnabled(False)
        f.addRow("Kualitas", self.quality)
        v.addLayout(f)
        self.bar = QProgressBar(textVisible=False, maximumHeight=6)
        self.bar.setRange(0, 0)
        v.addWidget(self.bar)
        self.status = QLabel("")
        self.status.setStyleSheet("color:gray;")
        v.addWidget(self.status)
        note = QLabel("Unduh hanya konten milik sendiri, berlisensi bebas, atau yang diizinkan pemiliknya.")
        note.setWordWrap(True)
        note.setStyleSheet("color:gray;font-size:11px;")
        v.addWidget(note)
        row = QHBoxLayout()
        self.btn_folder = QPushButton("Buka folder")
        self.btn_folder.clicked.connect(lambda: QDesktopServices.openUrl(
            QUrl.fromLocalFile(browser.downloads.directory())))
        row.addWidget(self.btn_folder)
        row.addStretch()
        self.bb = QDialogButtonBox()
        self.btn_go = self.bb.addButton("Unduh", QDialogButtonBox.ButtonRole.AcceptRole)
        self.btn_go.setEnabled(False)
        self.btn_cancel = self.bb.addButton("Tutup", QDialogButtonBox.ButtonRole.RejectRole)
        self.btn_go.clicked.connect(self._start)
        self.btn_cancel.clicked.connect(self._cancel)
        row.addWidget(self.bb)
        v.addLayout(row)
        self.job.info_ready.connect(self._got_info)
        self.job.progress.connect(self._progress)
        self.job.finished.connect(self._done)
        self.job.failed.connect(self._failed)
        self._running = False
        self.job.fetch_info()

    def _got_info(self, info):
        self.info = info
        self.title.setText(info["title"])
        dur = info["duration"]
        d = f"{int(dur // 60)}:{int(dur % 60):02d}" if dur else ""
        self.meta.setText(" · ".join(x for x in (info["uploader"], d, info["extractor"]) if x))
        q = self.quality
        q.clear()
        ff = ffmpeg_path() is not None
        avc = [h for h in info["avc"] if h <= 1080] or [h for h in info["heights"] if h <= 1080]
        for h in avc[:5]:
            q.addItem(f"MP4 {h}p — kompatibel di semua perangkat", ("mp4", h))
        if not avc:
            q.addItem("MP4 — kualitas terbaik yang kompatibel", ("mp4", 0))
        if ff and info["heights"]:
            top = info["heights"][0]
            q.addItem(f"Kualitas tertinggi ({top}p, MKV)", ("best", top))
        if info["audio"]:
            if ff:
                q.addItem("Audio saja — MP3 192 kbps", ("mp3", 0))
            q.addItem("Audio saja — M4A (kualitas asli)", ("m4a", 0))
        q.setEnabled(True)
        self.btn_go.setEnabled(True)
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.status.setText("" if ff else "ffmpeg tidak ditemukan: pilihan dibatasi ke format yang sudah tergabung.")

    def _start(self):
        choice = self.quality.currentData()
        if not choice:
            return
        self._running = True
        self.btn_go.setEnabled(False)
        self.quality.setEnabled(False)
        self.btn_cancel.setText("Batalkan")
        self.status.setText("Memulai unduhan…")
        self.job.download(choice)

    def _progress(self, pct, text):
        self.bar.setValue(int(pct))
        self.status.setText(text)

    def _done(self, path):
        self._running = False
        self.bar.setValue(100)
        self.status.setText(f"✔ Tersimpan: {path}")
        self.btn_cancel.setText("Tutup")
        p = Path(path)
        dl = self.browser.downloads
        size = p.stat().st_size if p.exists() else 0
        dl.history.insert(0, {"name": p.name, "dir": str(p.parent), "url": self.job.url, "size": size,
                              "ok": True, "time": int(time.time())})
        dl.save()
        dl.changed.emit()
        self.browser.flash(f"🎬 Video tersimpan: {p.name}", 8000)

    def _failed(self, msg):
        self._running = False
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.status.setText("⚠ " + msg)
        self.btn_cancel.setText("Tutup")
        if not self.quality.count():
            self.title.setText("Tidak bisa membaca video")

    def _cancel(self):
        if self._running:
            self.job.cancelled = True
            self.status.setText("Membatalkan…")
        else:
            self.reject()

    def reject(self):
        if self._running:
            self.job.cancelled = True
        super().reject()
