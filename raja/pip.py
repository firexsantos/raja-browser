"""Video mengambang (mini player) — pengganti Picture-in-Picture.

Qt WebEngine belum mendukung Picture-in-Picture bawaan Chromium, jadi Raja Browser
membuka video yang sama di jendela kecil yang selalu di atas, melanjutkan dari detik
yang sama, dan menjeda video di tab asal. YouTube memakai pemutar embed agar bersih;
situs lain memakai halaman yang sama dengan video diperbesar memenuhi jendela.
"""
import json
import re
from urllib.parse import parse_qs, urlparse

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QHBoxLayout, QToolButton, QVBoxLayout, QWidget

# Cari video yang paling relevan (sedang diputar, atau yang terbesar).
FIND_VIDEO = r"""
(function(){
  const vids=[...document.querySelectorAll('video')].filter(v=>v.readyState>0 || v.currentSrc);
  if(!vids.length) return null;
  vids.sort((a,b)=>((!b.paused)-(!a.paused)) || (b.clientWidth*b.clientHeight - a.clientWidth*a.clientHeight));
  const v=vids[0];
  return JSON.stringify({t:v.currentTime||0, paused:v.paused, w:v.videoWidth||16, h:v.videoHeight||9});
})();
"""
PAUSE_VIDEO = "document.querySelectorAll('video').forEach(v=>v.pause());"


def _isolate_js(t):
    return r"""
(function(t){
  function go(){
    const vids=[...document.querySelectorAll('video')];
    if(!vids.length){ setTimeout(go, 500); return; }
    vids.sort((a,b)=>(b.clientWidth*b.clientHeight - a.clientWidth*a.clientHeight));
    const v=vids[0];
    const st=document.createElement('style');
    st.textContent='html,body{overflow:hidden!important;background:#000!important}';
    document.head.appendChild(st);
    Object.assign(v.style,{position:'fixed',inset:'0',width:'100vw',height:'100vh',zIndex:'2147483647',
                            background:'#000',objectFit:'contain',maxWidth:'none',maxHeight:'none'});
    document.body.appendChild(v);
    if(t>1) v.currentTime=t;
    v.play().catch(()=>{});
  }
  go();
})(%s);
""" % json.dumps(t)


def youtube_embed(url, t):
    u = urlparse(url)
    vid = None
    if u.hostname and u.hostname.endswith("youtube.com"):
        if u.path == "/watch":
            vid = parse_qs(u.query).get("v", [None])[0]
        elif u.path.startswith("/shorts/"):
            vid = u.path.split("/")[2]
    elif u.hostname == "youtu.be":
        vid = u.path.lstrip("/")
    if vid and re.fullmatch(r"[\w-]{6,20}", vid):
        return f"https://www.youtube.com/embed/{vid}?autoplay=1&start={int(t)}&rel=0"
    return None


class MiniPlayer(QWidget):
    def __init__(self, browser, tab, info):
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint)
        self.browser, self.tab = browser, tab
        self.setWindowTitle(f"▶ {tab.title or 'Video'} — Raja Browser")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        self.view = QWebEngineView()
        page = QWebEnginePage(tab.view.page().profile(), self.view)
        page.settings().setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)
        self.view.setPage(page)
        v.addWidget(self.view, 1)
        bar = QWidget(objectName="findbar")
        h = QHBoxLayout(bar)
        h.setContentsMargins(6, 2, 6, 2)
        back = QToolButton(text="⤶ Kembali ke tab", toolTip="Lanjutkan di tab asal dan tutup mini player")
        back.clicked.connect(self.return_to_tab)
        close = QToolButton(text="✕", toolTip="Tutup")
        close.clicked.connect(self.close)
        h.addWidget(back)
        h.addStretch()
        h.addWidget(close)
        v.addWidget(bar)

        url = tab.current_url().toString()
        t = float(info.get("t", 0))
        embed = youtube_embed(url, t)
        if embed:
            self.view.load(QUrl(embed))
        else:
            self.view.loadFinished.connect(lambda ok: self.view.page().runJavaScript(_isolate_js(t)))
            self.view.load(QUrl(url))

        ratio = (info.get("h") or 9) / (info.get("w") or 16)
        w = 480
        self.resize(w, int(w * ratio) + 32)
        screen = QGuiApplication.primaryScreen().availableGeometry()
        self.move(screen.right() - self.width() - 24, screen.bottom() - self.height() - 24)
        tab.view.page().runJavaScript(PAUSE_VIDEO)
        self.show()

    def return_to_tab(self):
        def got(res):
            try:
                t = json.loads(res)["t"] if res else 0
            except (ValueError, KeyError, TypeError):
                t = 0
            if self.tab.view is not None:
                self.tab.view.page().runJavaScript(
                    "(function(t){const v=[...document.querySelectorAll('video')].sort((a,b)=>"
                    "b.clientWidth*b.clientHeight-a.clientWidth*a.clientHeight)[0];"
                    "if(v){if(t>1)v.currentTime=t;v.play().catch(()=>{});}})(%s)" % json.dumps(t))
                if self.tab.item is not None:
                    self.browser.tablist.setCurrentItem(self.tab.item)
                    self.browser.activateWindow()
            self.close()

        self.view.page().runJavaScript(FIND_VIDEO, 0, got)

    def closeEvent(self, e):
        self.view.page().runJavaScript(PAUSE_VIDEO)
        QTimer.singleShot(0, self.view.deleteLater)
        super().closeEvent(e)


def open_mini_player(browser, tab):
    if tab is None or tab.view is None:
        return

    def got(res):
        if not res:
            browser.flash("Tidak ada video di halaman ini")
            return
        try:
            info = json.loads(res)
        except ValueError:
            info = {}
        import shiboken6
        browser._mini_players = [m for m in getattr(browser, "_mini_players", [])
                                 if shiboken6.isValid(m) and m.isVisible()]
        browser._mini_players.append(MiniPlayer(browser, tab, info))

    tab.view.page().runJavaScript(FIND_VIDEO, 0, got)
