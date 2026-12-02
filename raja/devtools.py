"""Fitur pengembang: DevTools yang bisa dipindah (bawah/kanan/jendela), buka panel langsung
(Console, Elements, Network, …), pemilih elemen, mode responsif (ukuran perangkat),
lihat sumber, muat ulang tanpa cache, matikan JavaScript/cache, dan penampil JSON."""
from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineScript, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (QComboBox, QDockWidget, QHBoxLayout, QLabel, QSizePolicy, QSpinBox, QToolButton,
                               QWidget)

DEVICES = [
    ("Responsif (bebas)", 0, 0),
    ("iPhone SE", 375, 667), ("iPhone 15 Pro", 393, 852), ("iPhone 15 Pro Max", 430, 932),
    ("Samsung Galaxy S23", 360, 780), ("Google Pixel 8", 412, 915), ("Xiaomi Redmi Note", 393, 873),
    ("iPad Mini", 768, 1024), ("iPad Air", 820, 1180), ("iPad Pro 12.9\"", 1024, 1366),
    ("Laptop 1366", 1366, 768), ("Laptop 1440", 1440, 900), ("Desktop Full HD", 1920, 1080),
]
PANELS = {"console": "Console", "elements": "Elements", "network": "Network", "sources": "Sources",
          "resources": "Application", "timeline": "Performance"}

_FRONTEND = """(function attempt(n) {
  (async () => {
    try {
      const UI = await import('devtools://devtools/bundled/ui/legacy/legacy.js');
      if (!UI.InspectorView.InspectorView.instance) throw new Error('belum siap');
      %s
    } catch (e) {
      // DevTools mungkin masih dimuat: coba lagi beberapa kali
      if (n < 10) setTimeout(() => attempt(n + 1), 500);
    }
  })();
})(0)"""


class DevTools:
    def __init__(self, browser):
        self.b = browser
        self.view = None
        dock = self.dock = QDockWidget("DevTools", browser)
        dock.setObjectName("devtools")
        dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable
                         | QDockWidget.DockWidgetFeature.DockWidgetMovable
                         | QDockWidget.DockWidgetFeature.DockWidgetFloatable)
        dock.setTitleBarWidget(self._title_bar())
        browser.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, dock)
        dock.hide()
        dock.visibilityChanged.connect(self._visibility)
        self._inspecting = False
        self.responsive = None

    # ------------------------------------------------------------ bilah judul dock
    def _title_bar(self):
        bar = QWidget(objectName="findbar")
        h = QHBoxLayout(bar)
        h.setContentsMargins(10, 2, 4, 2)
        h.setSpacing(2)
        lbl = QLabel("🛠  DevTools")
        lbl.setStyleSheet("font-weight:600;")
        h.addWidget(lbl)
        h.addSpacing(10)
        for key, name in (("elements", "Elements"), ("console", "Console"), ("network", "Network"),
                          ("sources", "Sources"), ("resources", "Application")):
            b = QToolButton(text=name)
            b.clicked.connect(lambda _=False, k=key: self.show_panel(k))
            h.addWidget(b)
        h.addStretch()
        for text, tip, slot in (("⬓", "Tempel di bawah", lambda: self.dock_to(Qt.DockWidgetArea.BottomDockWidgetArea)),
                                ("◨", "Tempel di kanan", lambda: self.dock_to(Qt.DockWidgetArea.RightDockWidgetArea)),
                                ("⧉", "Jendela terpisah", self.undock),
                                ("✕", "Tutup DevTools (F12)", self.dock.hide)):
            b = QToolButton(text=text, toolTip=tip)
            b.clicked.connect(slot)
            h.addWidget(b)
        return bar

    def dock_to(self, area):
        self.dock.setFloating(False)
        self.b.addDockWidget(area, self.dock)
        self.b.config.set("devtools.dock", "right" if area == Qt.DockWidgetArea.RightDockWidgetArea else "bottom")
        self.show()

    def undock(self):
        self.show()
        self.dock.setFloating(True)
        self.dock.resize(1000, 700)

    # ------------------------------------------------------------ tampil / sembunyi
    def toggle(self):
        if self.dock.isVisible():
            self.dock.hide()
        else:
            self.show()

    def show(self):
        if self.view is None:
            self.view = QWebEngineView()
            self.dock.setWidget(self.view)
            if self.b.config.get("devtools.dock") == "right":
                self.b.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.dock)
        self.dock.show()
        self.link(self.b.current_tab())
        if self.dock.isFloating():
            self.dock.raise_()

    def link(self, tab):
        if tab is None or self.view is None or not self.dock.isVisible():
            return
        view = tab.ensure_view()
        if view.page().devToolsPage() is not self.view.page():
            self.view.page().setInspectedPage(view.page())

    def unlink_page(self, page):
        if self.view is not None and page.devToolsPage() is self.view.page():
            page.setDevToolsPage(None)

    def _visibility(self, visible):
        if not visible and self.view is not None:
            self.view.page().setInspectedPage(None)

    def is_visible(self):
        return self.dock.isVisible()

    # ------------------------------------------------------------ panel & pemilih elemen
    def _frontend(self, code, tries=0):
        """Jalankan kode di antarmuka DevTools; tunggu sampai DevTools benar-benar termuat."""
        v = self.view
        if v is None:
            return
        if v.url().scheme() != "devtools":     # masih about:blank / belum termuat
            if tries < 20:
                QTimer.singleShot(300, lambda: self._frontend(code, tries + 1))
            return
        v.page().runJavaScript(_FRONTEND % code)

    def _ensure_then(self, code):
        self.show()
        QTimer.singleShot(150, lambda: self._frontend(code))

    def show_panel(self, name):
        self._ensure_then(f"await UI.InspectorView.InspectorView.instance().showPanel({name!r});")

    def pick_element(self):
        self._ensure_then("await UI.InspectorView.InspectorView.instance().showPanel('elements');"
                          "UI.ActionRegistry.ActionRegistry.instance().getAction('elements.toggle-element-search')"
                          ".execute();")

    def inspect(self, tab):
        """Dipanggil dari menu klik kanan 'Inspect'."""
        if self._inspecting:
            return
        if not self.dock.isVisible():
            self.show()
            self._inspecting = True

            def again():
                if tab.view is not None:
                    tab.view.page().triggerAction(QWebEnginePage.WebAction.InspectElement)
                self._inspecting = False
            QTimer.singleShot(400, again)

    # ------------------------------------------------------------ aksi halaman
    def view_source(self, tab):
        if tab is None:
            return
        url = tab.current_url()
        if url.scheme() == "view-source" or url.isEmpty():
            return
        self.b.new_tab(QUrl("view-source:" + url.toString()), container=tab.container, after=tab)

    def hard_reload(self, tab):
        if tab is not None and tab.view is not None:
            tab.view.page().triggerAction(QWebEnginePage.WebAction.ReloadAndBypassCache)
            self.b.flash("Dimuat ulang tanpa cache")

    def toggle_js(self, tab):
        if tab is None or tab.view is None:
            return
        s = tab.view.page().settings()
        A = QWebEngineSettings.WebAttribute.JavascriptEnabled
        on = not s.testAttribute(A)
        s.setAttribute(A, on)
        tab.view.reload()
        self.b.flash("JavaScript " + ("aktif" if on else "DIMATIKAN") + " untuk tab ini")

    def toggle_cache(self, tab):
        if tab is None or tab.view is None:
            return
        from PySide6.QtWebEngineCore import QWebEngineProfile
        p = tab.view.page().profile()
        T = QWebEngineProfile.HttpCacheType
        off = p.httpCacheType() != T.NoCache
        p.setHttpCacheType(T.NoCache if off else T.DiskHttpCache)
        self.b.flash("Cache HTTP " + ("DIMATIKAN" if off else "aktif kembali") + f" (container {tab.container})")

    # ------------------------------------------------------------ mode responsif
    def toggle_responsive(self):
        if self.responsive is not None:
            self.responsive.close_mode()
            self.responsive = None
        else:
            self.responsive = ResponsiveMode(self.b)


class ResponsiveMode:
    """Batasi ukuran tampilan halaman ke ukuran perangkat, di tengah area konten."""

    def __init__(self, browser):
        self.b = browser
        bar = self.bar = QWidget(objectName="findbar")
        h = QHBoxLayout(bar)
        h.setContentsMargins(10, 4, 10, 4)
        h.addWidget(QLabel("📱 Mode responsif"))
        self.device = QComboBox()
        for name, w, hh in DEVICES:
            self.device.addItem(f"{name}  ({w}×{hh})" if w else name, (w, hh))
        self.device.setCurrentIndex(2)
        h.addWidget(self.device)
        self.w = QSpinBox(minimum=200, maximum=3840, value=393, suffix=" px")
        self.h = QSpinBox(minimum=200, maximum=3840, value=852, suffix=" px")
        h.addWidget(self.w)
        h.addWidget(QLabel("×"))
        h.addWidget(self.h)
        rot = QToolButton(text="⟲ Putar", toolTip="Potret / lanskap")
        rot.clicked.connect(self.rotate)
        h.addWidget(rot)
        self.scale_lbl = QLabel()
        h.addWidget(self.scale_lbl)
        h.addStretch()
        close = QToolButton(text="✕ Keluar", toolTip="Keluar dari mode responsif (Ctrl+Shift+M)")
        close.clicked.connect(browser.devtools.toggle_responsive)
        h.addWidget(close)
        self.device.currentIndexChanged.connect(self._device)
        self.w.valueChanged.connect(self.apply)
        self.h.valueChanged.connect(self.apply)
        browser.card_layout.insertWidget(0, bar)
        browser.stack.setObjectName("responsive")
        browser.stack.setStyleSheet("QStackedWidget#responsive { background: #20202a; }")
        # margin tidak boleh ikut memperbesar ukuran minimum area halaman (mencegah feedback loop)
        self._old_policy = browser.stack.sizePolicy()
        browser.stack.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self._resize_filter = _ResizeWatcher(browser.content_split, self.apply)
        self._device(self.device.currentIndex())
        browser.flash("Mode responsif: pilih perangkat atau atur lebar × tinggi. Tip: buka DevTools untuk emulasi sentuh.")

    def _device(self, i):
        w, h = self.device.itemData(i)
        if w:
            self.w.blockSignals(True)
            self.h.blockSignals(True)
            self.w.setValue(w)
            self.h.setValue(h)
            self.w.blockSignals(False)
            self.h.blockSignals(False)
        self.apply()

    def rotate(self):
        w, h = self.w.value(), self.h.value()
        self.w.blockSignals(True)
        self.w.setValue(h)
        self.w.blockSignals(False)
        self.h.setValue(w)

    def apply(self):
        stack = self.b.stack
        free = self.device.currentIndex() == 0
        split = self.b.content_split
        # ukuran tersedia dibaca dari wadah luar (tidak terpengaruh margin yang kita pasang)
        avail_w = split.sizes()[0] if self.b.split_pane.isVisible() else split.width()
        avail_h = split.height()
        avail_w, avail_h = max(100, avail_w), max(100, avail_h)
        if free:
            stack.setContentsMargins(0, 0, 0, 0)
            self._zoom(1.0)
            self.scale_lbl.setText("")
            return
        dw, dh = self.w.value(), self.h.value()
        scale = min(1.0, (avail_w - 24) / dw, (avail_h - 24) / dh)
        vw, vh = int(dw * scale), int(dh * scale)
        mx, my = max(0, (avail_w - vw) // 2), max(0, (avail_h - vh) // 2)
        stack.setContentsMargins(mx, my, avail_w - vw - mx, avail_h - vh - my)
        self._zoom(scale)
        self.scale_lbl.setText(f"skala {int(scale * 100)}%" if scale < 0.999 else "")

    def _zoom(self, z):
        tab = self.b.current_tab()
        if tab is not None and tab.view is not None:
            tab.view.setZoomFactor(z)

    def close_mode(self):
        self.b.stack.setContentsMargins(0, 0, 0, 0)
        self.b.stack.setSizePolicy(self._old_policy)
        self.b.stack.setStyleSheet("")
        self._zoom(1.0)
        self._resize_filter.remove()
        self.bar.deleteLater()


class _ResizeWatcher:
    def __init__(self, widget, cb):
        from PySide6.QtCore import QEvent, QObject

        class F(QObject):
            def eventFilter(s, obj, ev):
                if ev.type() == QEvent.Type.Resize:
                    QTimer.singleShot(0, cb)
                return False
        self.f = F()
        self.widget = widget
        widget.installEventFilter(self.f)

    def remove(self):
        self.widget.removeEventFilter(self.f)


# ------------------------------------------------------------------ penampil JSON
JSON_VIEWER = r"""
(function(){
  if (window.__rajaJSON) return; window.__rajaJSON = true;
  const ct = document.contentType || '';
  if (!/json/i.test(ct) || !document.body) return;
  const pre = document.body.querySelector('pre');
  const raw = (pre ? pre.textContent : document.body.innerText) || '';
  let data;
  try { data = JSON.parse(raw); } catch (e) { return; }
  const dark = matchMedia('(prefers-color-scheme: dark)').matches;
  const css = `
    body{margin:0;font:13px/1.55 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
      background:${dark ? '#17161d' : '#fbfbfd'};color:${dark ? '#e6e6ea' : '#1f1f24'}}
    #rj-bar{position:sticky;top:0;display:flex;gap:6px;align-items:center;padding:8px 14px;
      background:${dark ? '#211f2b' : '#f0eff6'};border-bottom:1px solid ${dark ? '#34313f' : '#dddbe8'};
      font-family:system-ui,sans-serif}
    #rj-bar button{border:1px solid ${dark ? '#3c3948' : '#d4d2df'};background:transparent;color:inherit;
      padding:5px 12px;border-radius:8px;cursor:pointer;font:600 12px system-ui}
    #rj-bar button.on{background:#7c5cff;color:#fff;border-color:#7c5cff}
    #rj-bar input{margin-left:auto;padding:5px 10px;border-radius:8px;border:1px solid ${dark ? '#3c3948' : '#d4d2df'};
      background:transparent;color:inherit;min-width:220px}
    #rj-body{padding:12px 18px}
    .k{color:${dark ? '#c4a5ff' : '#7a3fd6'}} .s{color:${dark ? '#8fd18f' : '#1c7c32'}}
    .n{color:${dark ? '#ffb86c' : '#b45309'}} .b{color:${dark ? '#7cc4ff' : '#0b62c4'}} .z{color:#888}
    details{margin-left:18px} summary{cursor:pointer;margin-left:-14px;list-style:none}
    summary::before{content:'▸ ';color:#888} details[open]>summary::before{content:'▾ '}
    .row{margin-left:18px} .hide{display:none} .cnt{color:#888;font-size:11px}
    pre#rj-raw{white-space:pre-wrap;word-break:break-all;margin:0}`;
  function esc(s){ return String(s).replace(/[&<>]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;'}[c])); }
  function val(v){
    if (v === null) return '<span class="z">null</span>';
    if (typeof v === 'string') return '<span class="s">"' + esc(v) + '"</span>';
    if (typeof v === 'number') return '<span class="n">' + v + '</span>';
    if (typeof v === 'boolean') return '<span class="b">' + v + '</span>';
    return '';
  }
  function node(key, v, depth){
    const label = key === null ? '' : '<span class="k">' + esc(key) + '</span>: ';
    if (v && typeof v === 'object') {
      const arr = Array.isArray(v), keys = Object.keys(v);
      const open = depth < 2 ? ' open' : '';
      const inner = keys.map(k => node(arr ? null : k, v[k], depth + 1)).join('');
      return '<details' + open + ' data-k="' + esc(key || '') + '"><summary>' + label + (arr ? '[' : '{') +
        ' <span class="cnt">' + keys.length + (arr ? ' item' : ' kunci') + '</span></summary>' + inner +
        '<div>' + (arr ? ']' : '}') + '</div></details>';
    }
    return '<div class="row" data-k="' + esc(key || '') + '">' + label + val(v) + '</div>';
  }
  document.head.insertAdjacentHTML('beforeend', '<style>' + css + '</style>');
  document.body.innerHTML = '<div id="rj-bar"><b style="margin-right:8px">JSON</b>' +
    '<button id="rj-tree" class="on">Pohon</button><button id="rj-pretty">Rapi</button>' +
    '<button id="rj-rawb">Mentah</button><button id="rj-copy">Salin</button>' +
    '<button id="rj-exp">Buka semua</button><button id="rj-col">Tutup semua</button>' +
    '<input id="rj-filter" placeholder="Saring kunci…"></div><div id="rj-body"></div>';
  const body = document.getElementById('rj-body');
  const show = mode => {
    for (const id of ['rj-tree', 'rj-pretty', 'rj-rawb']) document.getElementById(id).classList.remove('on');
    document.getElementById({tree: 'rj-tree', pretty: 'rj-pretty', raw: 'rj-rawb'}[mode]).classList.add('on');
    if (mode === 'tree') body.innerHTML = node(null, data, 0);
    else body.innerHTML = '<pre id="rj-raw">' + esc(mode === 'raw' ? raw : JSON.stringify(data, null, 2)) + '</pre>';
  };
  show('tree');
  document.getElementById('rj-tree').onclick = () => show('tree');
  document.getElementById('rj-pretty').onclick = () => show('pretty');
  document.getElementById('rj-rawb').onclick = () => show('raw');
  document.getElementById('rj-copy').onclick = () => navigator.clipboard.writeText(JSON.stringify(data, null, 2));
  document.getElementById('rj-exp').onclick = () => body.querySelectorAll('details').forEach(d => d.open = true);
  document.getElementById('rj-col').onclick = () => body.querySelectorAll('details').forEach(d => d.open = false);
  document.getElementById('rj-filter').oninput = e => {
    const q = e.target.value.toLowerCase();
    body.querySelectorAll('[data-k]').forEach(el => {
      const hit = !q || el.dataset.k.toLowerCase().includes(q) || el.querySelector && [...el.querySelectorAll('[data-k]')]
        .some(c => c.dataset.k.toLowerCase().includes(q));
      el.classList.toggle('hide', !hit);
      if (q && hit && el.tagName === 'DETAILS') el.open = true;
    });
  };
})();
"""


def json_viewer_script():
    s = QWebEngineScript()
    s.setName("raja-addon:json")
    s.setSourceCode(JSON_VIEWER)
    s.setWorldId(QWebEngineScript.ScriptWorldId.ApplicationWorld)
    s.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentReady)
    s.setRunsOnSubFrames(False)
    return s
