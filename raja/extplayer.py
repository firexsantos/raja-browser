"""Pemutar Raja: cadangan untuk video yang tidak bisa diputar Qt WebEngine.

Qt WebEngine dari PyPI dibangun TANPA codec H.264/AAC (lisensi paten), sedangkan banyak video Instagram,
Facebook, dan Threads hanya tersedia dalam H.264 → muncul "Maaf, kami mengalami kesulitan memutar video ini".
QtMultimedia (FFmpeg bawaan PySide6) bisa mendekode H.264, jadi video tersebut diambil lewat yt-dlp (memakai
cookie login dari profil Raja bila perlu) lalu diputar di jendela pemutar ini.

Halaman diberi skrip kecil (H264_FALLBACK) yang menampilkan tombol "▶ Putar di Pemutar Raja" di atas video
yang gagal diputar; tombol itu mengirim pesan console khusus yang ditangkap BrowserView.
"""
import os
import tempfile
import threading

from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSlider, QToolButton, QVBoxLayout, QWidget
try:
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
    from PySide6.QtMultimediaWidgets import QVideoWidget
    AVAILABLE = True
except ImportError:                       # paket tanpa QtMultimedia: tombol tetap aman, pemutar dinonaktifkan
    AVAILABLE = False

MESSAGE = "__raja_extplay__ "
# situs yang boleh meminta Pemutar Raja (pesan dari situs lain diabaikan)
HOSTS = ("instagram.com", "facebook.com", "fb.watch", "threads.net", "threads.com")
COOKIE_DOMAINS = ("instagram.com", "facebook.com", "threads.net", "threads.com")


def host_allowed(host):
    host = (host or "").lower()
    return any(host == h or host.endswith("." + h) for h in HOSTS)


H264_FALLBACK = r"""
(function(){
  if (window.__rajaH264) return; window.__rajaH264 = 1;
  const host = location.hostname;
  if (!/(^|\.)(instagram\.com|facebook\.com|threads\.net|threads\.com)$/.test(host)) return;
  if (window.MediaSource && MediaSource.isTypeSupported('video/mp4; codecs="avc1.64001F"')) return;
  const BAD = /kesulitan memutar video|trouble playing this video|problem playing this video|tidak dapat memutar video|can.t play this video|video tidak tersedia/i;
  const postUrl = (el) => {
    if (/\/(reels?|p|tv)\/[\w-]+/.test(location.pathname) && !el.closest('article')) return location.href;
    const root = el.closest('article, [role=dialog], [role=article]') || document;
    const a = root.querySelector('a[href*="/reel/"], a[href*="/p/"], a[href*="/videos/"], a[href*="/watch"], a[href*="/post/"]');
    return a ? a.href : location.href;
  };
  const addBtn = (box, el) => {
    if (!box || box.querySelector(':scope > .raja-extplay')) return;
    const b = document.createElement('button');
    b.className = 'raja-extplay';
    b.textContent = '▶ Putar di Pemutar Raja';
    b.title = 'Video ini memakai codec H.264 yang belum didukung mesin browser — putar di pemutar bawaan Raja';
    b.style.cssText = 'position:relative;z-index:2147483646;margin:12px auto 0;display:block;padding:9px 16px;'
      + 'border:0;border-radius:999px;background:#7c5cff;color:#fff;font:600 14px system-ui,sans-serif;cursor:pointer;'
      + 'box-shadow:0 4px 16px rgba(0,0,0,.35)';
    b.addEventListener('click', (ev) => { ev.preventDefault(); ev.stopPropagation();
      document.querySelectorAll('video').forEach(v => { try { v.pause(); } catch (e) {} });
      console.log('__raja_extplay__ ' + postUrl(el)); }, true);
    box.appendChild(b);
  };
  const check = (node) => {
    if (!node || node.nodeType !== 1 || node.closest('.raja-extplay')) return;
    const t = node.textContent || '';
    if (t.length > 300 || !BAD.test(t)) return;
    let el = node;
    while (el.firstElementChild && el.children.length === 1 && BAD.test(el.firstElementChild.textContent || '')) el = el.firstElementChild;
    addBtn(el.parentElement || el, el);
  };
  let queued = [];
  const flush = () => { const q = queued; queued = []; q.forEach(check); };
  new MutationObserver(ms => {
    for (const m of ms) for (const n of m.addedNodes) {
      if (n.nodeType === 3) queued.push(n.parentElement); else if (n.nodeType === 1) {
        queued.push(n);
        if ((n.textContent || '').length < 2000) n.querySelectorAll && n.querySelectorAll('div,span').forEach(x => queued.push(x));
      }
    }
    if (queued.length) requestAnimationFrame(flush);
  }).observe(document.documentElement, {childList: true, subtree: true});
  document.querySelectorAll('div,span').forEach(check);
})();
"""


def _fmt(ms):
    s = max(0, int(ms // 1000))
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


class _Resolver(QObject):
    ready = Signal(str, str)          # url, judul
    failed = Signal(str)

    def __init__(self, page_url, cookie_file):
        super().__init__()
        self.page_url, self.cookie_file = page_url, cookie_file

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        try:
            import yt_dlp
            from .video_dl import _clean_error
            opts = {"quiet": True, "no_warnings": True, "noplaylist": True, "socket_timeout": 30,
                    # satu berkas berisi gambar + suara; utamakan H.264 (didukung FFmpeg QtMultimedia)
                    "format": "best[vcodec^=avc1][acodec!=none]/best[acodec!=none][vcodec!=none]/best"}
            if self.cookie_file:
                opts["cookiefile"] = self.cookie_file
            try:
                with yt_dlp.YoutubeDL(opts) as y:
                    info = y.extract_info(self.page_url, download=False)
            except Exception as e:
                self.failed.emit(_clean_error(e))
                return
            if info.get("_type") == "playlist" and info.get("entries"):
                info = next((e for e in info["entries"] if e), info)
            url = info.get("url") or next((f.get("url") for f in reversed(info.get("formats") or [])
                                           if f.get("url") and f.get("acodec") not in (None, "none")), "")
            if not url:
                self.failed.emit("alamat video tidak ditemukan")
                return
            self.ready.emit(url, info.get("title") or info.get("description") or "Video")
        finally:
            if self.cookie_file:
                try:
                    os.remove(self.cookie_file)
                except OSError:
                    pass


def collect_cookies(profile, done, wait_ms=400):
    """Kumpulkan cookie situs video dari profil → berkas Netscape sementara (izin 600). done(path atau None)."""
    store = profile.cookieStore()
    found = {}

    def added(c):
        dom = str(c.domain()).lstrip(".").lower()
        if any(dom == d or dom.endswith("." + d) for d in COOKIE_DOMAINS):
            found[(c.domain(), bytes(c.name()).decode(errors="replace"), c.path())] = c

    store.cookieAdded.connect(added)
    store.loadAllCookies()

    def finish():
        try:
            store.cookieAdded.disconnect(added)
        except (RuntimeError, TypeError):
            pass
        if not found:
            return done(None)
        fd, path = tempfile.mkstemp(prefix="raja-cookies-", suffix=".txt")
        os.chmod(path, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write("# Netscape HTTP Cookie File\n")
            for c in found.values():
                dom = c.domain()
                exp = int(c.expirationDate().toSecsSinceEpoch()) if c.expirationDate().isValid() else 0
                f.write("\t".join([dom, "TRUE" if dom.startswith(".") else "FALSE", c.path() or "/",
                                   "TRUE" if c.isSecure() else "FALSE", str(max(exp, 0)),
                                   bytes(c.name()).decode(errors="replace"),
                                   bytes(c.value()).decode(errors="replace")]) + "\n")
        done(path)

    QTimer.singleShot(wait_ms, finish)


class ExternalPlayer(QWidget):
    def __init__(self, browser, page_url, profile):
        super().__init__(browser, Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.browser = browser
        self.setWindowTitle("Pemutar Raja — memuat…")
        self.resize(420, 720)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.video = QVideoWidget()
        self.video.setStyleSheet("background: black;")
        lay.addWidget(self.video, 1)
        self.status = QLabel("Mengambil video…", alignment=Qt.AlignmentFlag.AlignCenter)
        self.status.setWordWrap(True)
        self.status.setStyleSheet("padding: 8px;")
        lay.addWidget(self.status)
        bar = QHBoxLayout()
        bar.setContentsMargins(8, 4, 8, 8)
        self.btn = QToolButton(text="⏸")
        self.btn.clicked.connect(self.toggle)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.sliderMoved.connect(lambda v: self.player.setPosition(v))
        self.time = QLabel("0:00 / 0:00")
        self.btn_top = QToolButton(text="📌", checkable=True, toolTip="Selalu di atas")
        self.btn_top.toggled.connect(self._on_top)
        for w in (self.btn, self.slider, self.time, self.btn_top):
            bar.addWidget(w, 1 if w is self.slider else 0)
        lay.addLayout(bar)

        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoOutput(self.video)
        self.player.setLoops(QMediaPlayer.Loops.Infinite)
        self.player.durationChanged.connect(lambda d: (self.slider.setRange(0, d), self._tick()))
        self.player.positionChanged.connect(lambda p: (self.slider.isSliderDown() or self.slider.setValue(p),
                                                       self._tick()))
        self.player.playbackStateChanged.connect(
            lambda s: self.btn.setText("⏸" if s == QMediaPlayer.PlaybackState.PlayingState else "▶"))
        self.player.errorOccurred.connect(lambda _e, msg: self._fail(msg or "video tidak bisa diputar"))
        self.show()
        collect_cookies(profile, lambda path: self._resolve(page_url, path))

    def _resolve(self, page_url, cookie_file):
        self._resolver = _Resolver(page_url, cookie_file)
        self._resolver.ready.connect(self._play)
        self._resolver.failed.connect(self._fail)
        self._resolver.start()

    def _play(self, url, title):
        self.setWindowTitle(f"Pemutar Raja — {title[:60]}")
        self.status.hide()
        self.player.setSource(QUrl(url))
        self.player.play()

    def _fail(self, msg):
        self.status.show()
        self.status.setText(f"⚠ Gagal memutar: {msg}\nPastikan Anda sudah login di situsnya pada tab biasa, lalu coba lagi.")
        self.setWindowTitle("Pemutar Raja — gagal")

    def _tick(self):
        self.time.setText(f"{_fmt(self.player.position())} / {_fmt(self.player.duration())}")

    def _on_top(self, on):
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, on)
        self.show()

    def toggle(self):
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def keyPressEvent(self, e):
        k = e.key()
        if k == Qt.Key.Key_Space:
            self.toggle()
        elif k == Qt.Key.Key_Left:
            self.player.setPosition(max(0, self.player.position() - 5000))
        elif k == Qt.Key.Key_Right:
            self.player.setPosition(self.player.position() + 5000)
        elif k == Qt.Key.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(e)

    def closeEvent(self, e):
        self.player.stop()
        super().closeEvent(e)


def open_player(browser, page_url, profile):
    if not AVAILABLE:
        browser.flash("Pemutar Raja tidak tersedia di paket ini (QtMultimedia tidak ada)")
        return None
    w = ExternalPlayer(browser, page_url, profile)
    browser._ext_players = [p for p in getattr(browser, "_ext_players", []) if p.isVisible()] + [w]
    return w
