"""Jendela utama browser Fusi."""
import json
import os
import re
import time
from pathlib import Path

from PySide6.QtCore import QStandardPaths, QStringListModel, Qt, QTimer, QUrl
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QCompleter, QDockWidget, QHBoxLayout, QLabel,
                               QLineEdit, QMainWindow, QMenu, QMessageBox, QProgressBar,
                               QSplitter, QStackedWidget, QToolButton, QVBoxLayout, QWidget)
from PySide6.QtWebEngineCore import QWebEnginePage
from PySide6.QtWebEngineWidgets import QWebEngineView

from . import icons, js
from .icons import ICON_SIZE
from . import profiles as P
from .ai_panel import AIPanel
from .config import APP_NAME, DATA_DIR, USERSCRIPTS_DIR
from .settings_dialog import SettingsDialog
from .tabs import LS, Tab, TabList
from .theme import palette, stylesheet

NEWTAB_FILE = DATA_DIR / "newtab.html"
SESSION_FILE = DATA_DIR / "session.json"
HISTORY_FILE = DATA_DIR / "history.json"

PERMISSION_NAMES = {
    "Geolocation": "lokasi", "MediaAudioCapture": "mikrofon", "MediaVideoCapture": "kamera",
    "MediaAudioVideoCapture": "kamera & mikrofon", "Notifications": "notifikasi",
    "DesktopVideoCapture": "berbagi layar", "DesktopAudioVideoCapture": "berbagi layar & audio",
    "MouseLock": "mengunci kursor", "ClipboardReadWrite": "clipboard", "LocalFontsAccess": "font lokal",
}

_SCHEME = re.compile(r"^[a-zA-Z][\w+.-]*:")
_HOSTLIKE = re.compile(r"^(localhost|\d{1,3}(\.\d{1,3}){3}|[\w-]+(\.[\w-]+)+)(:\d+)?([/?#].*)?$")


def _pss_kb(pid):
    """PSS = memori yang benar-benar 'dimiliki' proses (shared dibagi rata)."""
    try:
        with open(f"/proc/{pid}/smaps_rollup") as f:
            for line in f:
                if line.startswith("Pss:"):
                    return int(line.split()[1])
    except (OSError, ValueError):
        pass
    return 0


def process_tree_rss_mb():
    """Total RAM (PSS) proses browser + semua proses render Chromium."""
    me = os.getpid()
    children = {}
    try:
        pids = [p for p in os.listdir("/proc") if p.isdigit()]
    except OSError:
        return 0
    for pid in pids:
        try:
            with open(f"/proc/{pid}/stat") as f:
                ppid = int(f.read().rsplit(")", 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            continue
        children.setdefault(ppid, []).append(int(pid))
    total, stack = 0, [me]
    while stack:
        p = stack.pop()
        total += _pss_kb(p)
        stack.extend(children.get(p, []))
    return total / 1024


class MainWindow(QMainWindow):
    def __init__(self, config, adblocker, profiles):
        super().__init__()
        self.config = config
        self.adblocker = adblocker
        self.profiles = profiles
        self.closed_stack = []
        self._shortcuts = []
        self._page_fullscreen = False
        self._inspecting = False
        self.palette_colors = palette(config.get("theme.mode"), config.get("theme.accent"))
        self.history = self._load_history()

        self.setWindowTitle(APP_NAME)
        self.resize(1360, 860)
        self._write_newtab()
        self._build_ui()
        self.apply_config()

        profiles.profile_created.connect(self._hook_profile)
        for p in profiles.all().values():
            self._hook_profile(p)
        config.changed.connect(self.apply_config)
        adblocker.notifier.updated.connect(
            lambda n, ok: self.flash(f"🛡 Daftar blokir diperbarui: {n:,} domain ({ok} daftar)"))

        self._sleep_timer = QTimer(self, interval=20_000, timeout=self.check_sleep)
        self._sleep_timer.start()
        self._stat_timer = QTimer(self, interval=3000, timeout=self.update_stats)
        self._stat_timer.start()

        if not (config.get("tabs.restore_session") and self.restore_session()):
            self.new_tab()

    # =========================================================== UI
    def _build_ui(self):
        root = QWidget(objectName="root")
        self.setCentralWidget(root)
        v = QVBoxLayout(root)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        # --- toolbar
        self.toolbar = QWidget(objectName="toolbar")
        t = QHBoxLayout(self.toolbar)
        t.setContentsMargins(8, 6, 8, 6)
        t.setSpacing(2)

        self._icon_buttons = []

        def tb(icon_name, tip, slot, checkable=False, text=""):
            b = QToolButton(text=text, toolTip=tip, checkable=checkable)
            b.setIconSize(ICON_SIZE)
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon if text
                                 else Qt.ToolButtonStyle.ToolButtonIconOnly)
            b.setProperty("icon_name", icon_name)
            self._icon_buttons.append(b)
            b.clicked.connect(slot)
            t.addWidget(b)
            return b

        self.btn_sidebar = tb("sidebar", "Sembunyikan/tampilkan tab", self.toggle_sidebar)
        self.btn_back = tb("back", "Kembali", lambda: self._view_action(QWebEnginePage.WebAction.Back))
        self.btn_fwd = tb("forward", "Maju", lambda: self._view_action(QWebEnginePage.WebAction.Forward))
        self.btn_reload = tb("reload", "Muat ulang", self.reload_or_stop)
        tb("home", "Beranda", lambda: self.navigate(self.home_url()))

        self.urlbar = QLineEdit(objectName="urlbar")
        self.urlbar.setPlaceholderText("Cari atau ketik alamat")
        self.urlbar.returnPressed.connect(lambda: self.navigate(self.urlbar.text()))
        self._hist_model = QStringListModel([u for u, _ in self.history])
        comp = QCompleter(self._hist_model, self)
        comp.setFilterMode(Qt.MatchFlag.MatchContains)
        comp.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        comp.setMaxVisibleItems(10)
        comp.activated.connect(self.navigate)
        self.urlbar.setCompleter(comp)
        t.addSpacing(6)
        t.addWidget(self.urlbar, 1)
        t.addSpacing(6)

        self.btn_shield = tb("shield", "Pemblokir iklan & pelacak", self.shield_menu, text="0")
        self.btn_reader = tb("book", "Reader mode", lambda: self.open_reader())
        self.btn_ai = tb("sparkles", "Panel AI (Claude / ChatGPT / Gemini)", lambda: self.toggle_ai(), True, text="AI")
        self.btn_menu = QToolButton(toolTip="Menu")
        self.btn_menu.setProperty("icon_name", "more")
        self._icon_buttons.append(self.btn_menu)
        self.btn_menu.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.btn_menu.setMenu(self._build_menu())
        t.addWidget(self.btn_menu)
        v.addWidget(self.toolbar)

        self.loadbar = QProgressBar(objectName="loadbar", textVisible=False, maximumHeight=2)
        self.loadbar.setRange(0, 100)
        v.addWidget(self.loadbar)

        # --- sidebar + konten
        self.splitter = QSplitter()
        self.splitter.setChildrenCollapsible(False)
        self.sidebar = QWidget(objectName="sidebar")
        self.side_layout = QVBoxLayout(self.sidebar)
        self.side_layout.setContentsMargins(6, 4, 2, 6)
        self.side_layout.setSpacing(4)
        self.btn_newtab = QToolButton(text="Tab baru")
        self.btn_newtab.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.btn_newtab.setProperty("icon_name", "plus")
        self._icon_buttons.append(self.btn_newtab)
        self.btn_newtab.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.btn_newtab.clicked.connect(lambda: self.new_tab())
        self.container_menu = QMenu(self)
        self.btn_newtab.setMenu(self.container_menu)
        self.tablist = TabList(self)
        self.tablist.currentItemChanged.connect(self._on_current_changed)
        self.side_layout.addWidget(self.btn_newtab)
        self.side_layout.addWidget(self.tablist, 1)

        content = QWidget()
        cv = QVBoxLayout(content)
        cv.setContentsMargins(0, 0, 0, 0)
        cv.setSpacing(0)
        self.stack = QStackedWidget()
        cv.addWidget(self.stack, 1)
        cv.addWidget(self._build_findbar())

        self.splitter.addWidget(self.sidebar)
        self.splitter.addWidget(content)
        self.splitter.setStretchFactor(1, 1)
        v.addWidget(self.splitter, 1)

        # --- dock AI & DevTools
        self.ai_panel = AIPanel(self)
        self.ai_dock = QDockWidget("AI", self)
        self.ai_dock.setTitleBarWidget(QWidget())
        self.ai_dock.setWidget(self.ai_panel)
        self.ai_dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.ai_dock)
        self.ai_dock.hide()
        self.ai_dock.visibilityChanged.connect(self.btn_ai.setChecked)

        self.dev_view = None
        self.dev_dock = QDockWidget("DevTools", self)
        self.dev_dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable
                                  | QDockWidget.DockWidgetFeature.DockWidgetMovable)
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self.dev_dock)
        self.dev_dock.hide()
        self.dev_dock.visibilityChanged.connect(self._on_devtools_visibility)

        # --- status bar
        sb = self.statusBar()
        self.lbl_ram = QLabel()
        self.lbl_tabs = QLabel()
        sb.addPermanentWidget(self.lbl_tabs)
        sb.addPermanentWidget(self.lbl_ram)

    def _build_menu(self):
        m = QMenu(self)
        self._menu_actions = {}

        def add(key, text, slot):
            a = m.addAction(text, slot)
            self._menu_actions[key] = a
            return a

        add("new_tab", "Tab baru", lambda: self.new_tab())
        add("new_private_tab", "🕶 Tab privat", lambda: self.new_tab(container=P.PRIVATE))
        add("reopen_tab", "Buka lagi tab yang ditutup", self.reopen_tab)
        m.addSeparator()
        add("find", "Cari di halaman", self.show_find)
        zoom = m.addMenu("Zoom")
        zoom.addAction("Perbesar", lambda: self.zoom(0.1))
        zoom.addAction("Perkecil", lambda: self.zoom(-0.1))
        zoom.addAction("Reset", lambda: self.zoom(0))
        add("reader", "📖 Reader mode", lambda: self.open_reader())
        add("ai_panel", "✨ Panel AI", lambda: self.toggle_ai())
        add("ai_send_page", "🤖 Kirim halaman ke AI", lambda: self.ai_send_page())
        add("devtools", "🛠 DevTools", self.toggle_devtools)
        add("fullscreen", "Layar penuh", self.toggle_fullscreen)
        m.addSeparator()
        m.addAction("Tidurkan semua tab latar", lambda: [self.sleep_tab(t) for t in self.tablist.tabs()])
        m.addAction("Perbarui daftar blokir", lambda: (self.adblocker.maybe_update(force=True),
                                                       self.flash("Mengunduh daftar blokir…")))
        m.addAction("Folder userscript", lambda: self.new_tab(QUrl.fromLocalFile(str(USERSCRIPTS_DIR.parent))))
        add("settings", "⚙ Pengaturan", self.open_settings)
        m.addSeparator()
        m.addAction("Keluar", self.close)
        return m

    def _build_findbar(self):
        self.findbar = QWidget(objectName="findbar")
        h = QHBoxLayout(self.findbar)
        h.setContentsMargins(8, 4, 8, 4)
        self.find_edit = QLineEdit(placeholderText="Cari di halaman…")
        self.find_edit.textChanged.connect(lambda s: self.find(s))
        self.find_edit.returnPressed.connect(lambda: self.find(self.find_edit.text()))
        self.find_lbl = QLabel()
        h.addWidget(self.find_edit, 1)
        h.addWidget(self.find_lbl)
        for text, slot in (("↑", lambda: self.find(self.find_edit.text(), back=True)),
                           ("↓", lambda: self.find(self.find_edit.text())),
                           ("✕", self.hide_find)):
            b = QToolButton(text=text)
            b.clicked.connect(slot)
            h.addWidget(b)
        QShortcut(QKeySequence("Escape"), self.find_edit, self.hide_find)
        self.findbar.hide()
        return self.findbar

    # =========================================================== konfigurasi dinamis
    def apply_config(self):
        cfg = self.config
        self.palette_colors = palette(cfg.get("theme.mode"), cfg.get("theme.accent"))
        QApplication.instance().setStyleSheet(stylesheet(cfg.get("theme.mode"), cfg.get("theme.accent")))
        self._write_newtab()

        vertical = cfg.get("tabs.vertical", True)
        self.tablist.set_vertical(vertical)
        if vertical:
            self.splitter.setOrientation(Qt.Orientation.Horizontal)
            self.side_layout.setDirection(QVBoxLayout.Direction.TopToBottom)
            self.sidebar.setMaximumHeight(16777215)
            self.sidebar.setMinimumWidth(140)
            self.sidebar.setMaximumWidth(480)
            self.splitter.setSizes([cfg.get("tabs.sidebar_width", 230), 1200])
        else:
            self.splitter.setOrientation(Qt.Orientation.Vertical)
            self.side_layout.setDirection(QVBoxLayout.Direction.RightToLeft)
            self.sidebar.setMinimumWidth(0)
            self.sidebar.setMaximumWidth(16777215)
            self.sidebar.setFixedHeight(42)
        self.btn_newtab.setText("Tab baru" if vertical else "")
        self.btn_newtab.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon if vertical
                                           else Qt.ToolButtonStyle.ToolButtonIconOnly)
        self._paint_icons()

        self.container_menu.clear()
        for name in self.profiles.names():
            color = self.profiles.color(name)
            a = self.container_menu.addAction(("● " if color else "○ ") + name,
                                              lambda n=name: self.new_tab(container=n))
            if color:
                a.setIconVisibleInMenu(False)

        self.ai_panel.refresh_providers()
        self.ai_dock.setMinimumWidth(320)
        self._install_shortcuts()
        self.tablist.viewport().update()
        self.update_urlbar()

    def _set_icon(self, btn, name):
        btn.setProperty("icon_name", name)
        btn.setIcon(icons.icon(name, self.palette_colors["text"]))

    def _paint_icons(self):
        for b in self._icon_buttons + self.ai_panel.icon_buttons:
            name = b.property("icon_name")
            if name:
                b.setIcon(icons.icon(name, self.palette_colors["text"]))
                b.setIconSize(ICON_SIZE)

    def _install_shortcuts(self):
        for s in self._shortcuts:
            s.setEnabled(False)
            s.deleteLater()
        self._shortcuts = []
        actions = {
            "new_tab": lambda: self.new_tab(),
            "new_private_tab": lambda: self.new_tab(container=P.PRIVATE),
            "close_tab": lambda: self.close_tab(self.current_tab()),
            "reopen_tab": self.reopen_tab,
            "next_tab": lambda: self.cycle_tab(1),
            "prev_tab": lambda: self.cycle_tab(-1),
            "focus_url": self.focus_url,
            "reload": self.reload_or_stop,
            "back": lambda: self._view_action(QWebEnginePage.WebAction.Back),
            "forward": lambda: self._view_action(QWebEnginePage.WebAction.Forward),
            "find": self.show_find,
            "zoom_in": lambda: self.zoom(0.1),
            "zoom_out": lambda: self.zoom(-0.1),
            "zoom_reset": lambda: self.zoom(0),
            "devtools": self.toggle_devtools,
            "reader": lambda: self.open_reader(),
            "ai_panel": lambda: self.toggle_ai(),
            "ai_send_page": lambda: self.ai_send_page(),
            "fullscreen": self.toggle_fullscreen,
            "settings": self.open_settings,
            "toggle_sidebar": self.toggle_sidebar,
        }
        for key, seq in self.config.get("shortcuts", {}).items():
            if key in actions and seq:
                sc = QShortcut(QKeySequence(seq), self, actions[key])
                sc.setContext(Qt.ShortcutContext.WindowShortcut)
                self._shortcuts.append(sc)
                if key in self._menu_actions:
                    self._menu_actions[key].setShortcut(QKeySequence(seq))
                    self._menu_actions[key].setShortcutVisibleInContextMenu(True)
        for i in range(1, 10):
            sc = QShortcut(QKeySequence(f"Alt+{i}"), self, lambda i=i: self.select_index(i - 1))
            self._shortcuts.append(sc)
        esc = QShortcut(QKeySequence("Escape"), self, self._escape)
        self._shortcuts.append(esc)
        # cadangan F5
        self._shortcuts.append(QShortcut(QKeySequence("F5"), self, self.reload_or_stop))

    def _write_newtab(self):
        try:
            NEWTAB_FILE.write_text(js.newtab_html(self.config), "utf-8")
        except OSError:
            pass

    def newtab_url(self):
        return QUrl.fromLocalFile(str(NEWTAB_FILE))

    def home_url(self):
        h = self.config.get("homepage", "newtab")
        return self.newtab_url() if h in ("", "newtab") else QUrl.fromUserInput(h)

    # =========================================================== tab
    def current_tab(self):
        item = self.tablist.currentItem()
        return item.data(Qt.ItemDataRole.UserRole + 1) if item else None

    def new_tab(self, url=None, container=None, background=False, after=None, html=None,
                title=None, lazy=False, blank=False):
        if isinstance(url, str):
            url = QUrl.fromUserInput(url)
        if url is None and not blank and html is None:
            url = self.home_url()
        tab = Tab(self, container, url, html, title)
        row = None
        if after is not None and after.item is not None:
            row = self.tablist.row(after.item) + 1
        self.tablist.add(tab, row)
        if not lazy:
            tab.ensure_view()
        if not background:
            self.tablist.setCurrentItem(tab.item)
            if url is not None and url == self.newtab_url():
                QTimer.singleShot(0, self.focus_url)
        self.update_stats()
        return tab

    def attach_view(self, tab):
        v = tab.view
        page = v.page()
        self.stack.addWidget(v)
        v.titleChanged.connect(lambda title, t=tab: self._on_title(t, title))
        v.iconChanged.connect(lambda icon, t=tab: (setattr(t, "icon", icon), t.refresh_item()))
        v.urlChanged.connect(lambda url, t=tab: self._on_url(t, url))
        v.loadStarted.connect(lambda t=tab: self._on_load_started(t))
        v.loadProgress.connect(lambda p, t=tab: self._on_progress(t, p))
        v.loadFinished.connect(lambda ok, t=tab: self._on_load_finished(t, ok))
        page.linkHovered.connect(lambda url: self.statusBar().showMessage(url, 3000) if url
                                 else self.statusBar().clearMessage())
        page.fullScreenRequested.connect(self._on_fullscreen_request)
        page.permissionRequested.connect(self._on_permission)
        page.windowCloseRequested.connect(lambda t=tab: self.close_tab(t))
        page.renderProcessTerminated.connect(lambda status, code, t=tab: self._on_crash(t, status))
        page.recentlyAudibleChanged.connect(lambda _a, t=tab: t.refresh_item())
        page.lifecycleStateChanged.connect(lambda _s, t=tab: t.refresh_item())
        page.findTextFinished.connect(self._on_find_result)

    def close_tab(self, tab):
        if tab is None or tab.item is None:
            return
        if not tab.private and tab.html is None:
            url = tab.current_url()
            if not url.isEmpty():
                self.closed_stack.append((QUrl(url), tab.container, tab.title))
                self.closed_stack = self.closed_stack[-30:]
        row = self.tablist.row(tab.item)
        was_current = tab is self.current_tab()
        if was_current and self.tablist.count() > 1:
            nxt = row + 1 if row + 1 < self.tablist.count() else row - 1
            self.tablist.setCurrentRow(nxt)
        self.tablist.takeItem(self.tablist.row(tab.item))
        tab.item = None
        if tab.view is not None:
            if self.dev_view is not None and tab.view.page().devToolsPage() is self.dev_view.page():
                tab.view.page().setDevToolsPage(None)
            self.stack.removeWidget(tab.view)
            tab.view.deleteLater()
            tab.view = None
        tab.deleteLater()
        if self.tablist.count() == 0:
            self.new_tab()
        self.update_stats()

    def reopen_tab(self):
        if self.closed_stack:
            url, container, title = self.closed_stack.pop()
            self.new_tab(url, container=container, title=title)

    def select_index(self, i):
        n = self.tablist.count()
        if n:
            self.tablist.setCurrentRow(n - 1 if i == 8 else min(i, n - 1))

    def cycle_tab(self, d):
        n = self.tablist.count()
        if n:
            self.tablist.setCurrentRow((self.tablist.currentRow() + d) % n)

    def move_to_container(self, tab, name):
        self.new_tab(QUrl(tab.current_url()), container=name, after=tab)
        self.close_tab(tab)

    def sleep_tab(self, tab):
        if tab is None or tab is self.current_tab() or tab.view is None:
            return
        page = tab.view.page()
        if page.lifecycleState() != LS.Discarded and page.recommendedState() != LS.Active:
            page.setLifecycleState(LS.Discarded)
        tab.refresh_item()

    def check_sleep(self):
        cur = self.current_tab()
        now = time.monotonic()
        fz = self.config.get("tabs.freeze_after_minutes", 3) * 60
        sl = self.config.get("tabs.sleep_after_minutes", 15) * 60
        for tab in self.tablist.tabs():
            if tab is cur or tab.view is None:
                continue
            page = tab.view.page()
            if page.recentlyAudible() or page.recommendedState() == LS.Active:
                continue
            idle = now - tab.last_active
            state = page.lifecycleState()
            if sl > 0 and idle >= sl and state != LS.Discarded:
                page.setLifecycleState(LS.Discarded)
            elif fz > 0 and idle >= fz and state == LS.Active:
                page.setLifecycleState(LS.Frozen)

    def _on_current_changed(self, item, prev):
        if prev is not None:
            pt = prev.data(Qt.ItemDataRole.UserRole + 1)
            if pt is not None:
                pt.last_active = time.monotonic()
        if item is None:
            return
        tab = item.data(Qt.ItemDataRole.UserRole + 1)
        view = tab.ensure_view()
        self.stack.setCurrentWidget(view)
        if view.page().lifecycleState() != LS.Active:
            view.page().setLifecycleState(LS.Active)
        tab.last_active = time.monotonic()
        self.update_urlbar()
        self.loadbar.setValue(tab.progress if tab.progress < 100 else 0)
        self.setWindowTitle(f"{tab.title or 'Tab Baru'} — {APP_NAME}")
        if self.dev_dock.isVisible():
            self._link_devtools(tab)
        if self.findbar.isVisible():
            self.find(self.find_edit.text())
        self.update_stats()
        if self.urlbar.text():
            view.setFocus()

    # ---------- sinyal tampilan
    def _on_title(self, tab, title):
        tab.title = title
        tab.refresh_item()
        if tab is self.current_tab():
            self.setWindowTitle(f"{title or 'Tab Baru'} — {APP_NAME}")

    def _on_url(self, tab, url):
        tab.url = url
        tab.refresh_item()
        if tab is self.current_tab():
            self.update_urlbar()

    def _on_load_started(self, tab):
        tab.progress = 0
        self.adblocker.reset_count(tab.current_url().host())
        if tab is self.current_tab():
            self._set_icon(self.btn_reload, "stop")

    def _on_progress(self, tab, p):
        tab.progress = p
        if tab is self.current_tab():
            self.loadbar.setValue(p if p < 100 else 0)

    def _on_load_finished(self, tab, ok):
        tab.progress = 100
        tab.refresh_item()
        if tab is self.current_tab():
            self.loadbar.setValue(0)
            self._set_icon(self.btn_reload, "reload")
            self.update_urlbar()
        url = tab.current_url()
        if ok and not tab.private and tab.html is None and url.scheme() in ("http", "https"):
            self._add_history(url.toString(), tab.title)

    def _on_crash(self, tab, status):
        if status == QWebEnginePage.RenderProcessTerminationStatus.NormalTerminationStatus:
            return
        tab.title = "💥 " + (tab.title or "Halaman crash")
        tab.refresh_item()
        if tab is self.current_tab():
            self.flash("Proses halaman berhenti — memuat ulang…")
            QTimer.singleShot(500, tab.view.reload)

    def update_urlbar(self):
        tab = self.current_tab()
        if tab is None:
            return
        url = tab.current_url()
        if not self.urlbar.hasFocus() or not self.urlbar.isModified():
            text = "" if url == self.newtab_url() else url.toDisplayString()
            if tab.html is not None:
                text = "📖 " + text
            self.urlbar.setText(text)
            self.urlbar.setCursorPosition(0)
        color = self.profiles.color(tab.container)
        self.urlbar.setStyleSheet(
            f"QLineEdit#urlbar{{border-left:4px solid {color};}}" if color else "")
        self.urlbar.setPlaceholderText(f"[{tab.container}] Cari atau ketik alamat"
                                       if tab.container != P.DEFAULT else "Cari atau ketik alamat")
        if tab.view is not None:
            h = tab.view.history()
            self.btn_back.setEnabled(h.canGoBack())
            self.btn_fwd.setEnabled(h.canGoForward())
        self._update_shield()

    # =========================================================== navigasi
    def navigate(self, text):
        if isinstance(text, QUrl):
            url = text
        else:
            text = text.strip()
            if text.startswith("📖 "):
                text = text[2:].strip()
            if not text:
                return
            if _SCHEME.match(text) and not _HOSTLIKE.match(text):
                url = QUrl(text)
            elif " " not in text and _HOSTLIKE.match(text):
                url = QUrl.fromUserInput(text)
            else:
                url = QUrl(self.config.search_url(text))
        tab = self.current_tab()
        if tab is None:
            self.new_tab(url)
            return
        tab.html = None
        view = tab.ensure_view()
        view.load(url)
        view.setFocus()

    def focus_url(self):
        self.urlbar.setFocus()
        self.urlbar.selectAll()

    def _view_action(self, action):
        tab = self.current_tab()
        if tab and tab.view:
            tab.view.page().triggerAction(action)

    def reload_or_stop(self):
        tab = self.current_tab()
        if tab is None:
            return
        if tab.progress < 100:
            tab.view.stop()
        else:
            tab.ensure_view().reload()

    def zoom(self, delta):
        tab = self.current_tab()
        if tab and tab.view:
            z = 1.0 if delta == 0 else max(0.25, min(5.0, tab.view.zoomFactor() + delta))
            tab.view.setZoomFactor(z)
            self.flash(f"Zoom {int(z * 100)}%")

    # =========================================================== cari di halaman
    def show_find(self):
        self.findbar.show()
        self.find_edit.setFocus()
        self.find_edit.selectAll()

    def hide_find(self):
        self.findbar.hide()
        tab = self.current_tab()
        if tab and tab.view:
            tab.view.page().findText("")
            tab.view.setFocus()

    def find(self, text, back=False):
        tab = self.current_tab()
        if tab and tab.view:
            flags = QWebEnginePage.FindFlag.FindBackward if back else QWebEnginePage.FindFlag(0)
            tab.view.page().findText(text, flags)

    def _on_find_result(self, result):
        n = result.numberOfMatches()
        self.find_lbl.setText(f"{result.activeMatch()}/{n}" if n else
                              ("Tidak ditemukan" if self.find_edit.text() else ""))

    # =========================================================== pemblokir
    def _update_shield(self):
        tab = self.current_tab()
        if tab is None:
            return
        host = tab.current_url().host()
        on = self.config.get("adblock.enabled") and not self.adblocker.is_allowlisted(host)
        n = self.adblocker.count_for(host) if host else 0
        self.btn_shield.setText(str(n) if on else "off")
        self._set_icon(self.btn_shield, "shield" if on else "shield-off")

    def shield_menu(self):
        tab = self.current_tab()
        host = tab.current_url().host() if tab else ""
        m = QMenu(self)
        m.addAction(f"Diblokir di halaman ini: {self.adblocker.count_for(host)}").setEnabled(False)
        m.addAction(f"Domain dalam daftar: {len(self.adblocker.domains):,}").setEnabled(False)
        m.addSeparator()
        if host:
            allowed = self.adblocker.is_allowlisted(host)
            a = m.addAction(f"Perlindungan aktif di {host}")
            a.setCheckable(True)
            a.setChecked(not allowed)
            a.triggered.connect(lambda: self._toggle_allow(host))
        g = m.addAction("Pemblokir aktif (global)")
        g.setCheckable(True)
        g.setChecked(bool(self.config.get("adblock.enabled")))
        g.triggered.connect(lambda c: self.config.set("adblock.enabled", c))
        m.addAction("Perbarui daftar blokir", lambda: self.adblocker.maybe_update(force=True))
        m.exec(self.btn_shield.mapToGlobal(self.btn_shield.rect().bottomLeft()))

    def _toggle_allow(self, host):
        allow = list(self.config.get("adblock.allowlist", []))
        allow = [a for a in allow if a != host] if host in allow else allow + [host]
        self.config.set("adblock.allowlist", allow)
        tab = self.current_tab()
        if tab and tab.view:
            tab.view.reload()

    # =========================================================== reader mode
    def open_reader(self, tab=None):
        tab = tab or self.current_tab()
        if tab is None or tab.view is None:
            return
        if tab.html is not None:  # sudah reader: kembali ke halaman asli
            self.navigate(QUrl(tab.url))
            return

        def got(result):
            try:
                data = json.loads(result or "{}")
            except ValueError:
                data = {}
            if len(data.get("text", "")) < 200:
                self.flash("Halaman ini tidak punya artikel yang bisa dibaca dalam reader mode")
                return
            html = js.reader_html(data, self.config.get("theme.mode") == "dark",
                                  self.config.get("theme.accent"))
            self.new_tab(QUrl(data.get("url", "")), container=tab.container, after=tab, html=html,
                         title="📖 " + data.get("title", ""))

        tab.view.page().runJavaScript(js.EXTRACT, 0, got)

    # =========================================================== AI
    def toggle_ai(self, show=None):
        show = (not self.ai_dock.isVisible()) if show is None else show
        if show:
            self.ai_dock.show()
            self.resizeDocks([self.ai_dock], [self.config.get("ai.panel_width", 440)],
                             Qt.Orientation.Horizontal)
        else:
            self.ai_dock.hide()

    def _page_data(self, tab, callback):
        tab = tab or self.current_tab()
        if tab is None or tab.view is None:
            return

        def got(result):
            try:
                data = json.loads(result) if result else {}
            except ValueError:
                data = {}
            data.setdefault("title", tab.title)
            data.setdefault("url", tab.current_url().toString())
            callback(data)

        tab.view.page().runJavaScript(js.EXTRACT, 0, got)

    def ai_send_page(self, tab=None):
        def cb(data):
            limit = int(self.config.get("ai.max_context_chars", 15000))
            content = (data.get("selection") or data.get("text") or "").strip()
            if len(content) > limit:
                content = content[:limit] + "\n…[dipotong]"
            tpl = self.config.get("ai.prompt_template", "{title}\n{url}\n\n{content}\n\n")
            try:
                text = tpl.format(title=data.get("title", ""), url=data.get("url", ""), content=content)
            except (KeyError, IndexError, ValueError):
                text = f"{data.get('title', '')}\n{data.get('url', '')}\n\n{content}\n\n"
            self.toggle_ai(True)
            self.ai_panel.send(text)

        self._page_data(tab, cb)

    def ai_send_selection(self, text=None):
        if text:
            self.toggle_ai(True)
            tab = self.current_tab()
            src = tab.current_url().toString() if tab else ""
            self.ai_panel.send(f"“{text}”\n(sumber: {src})\n\n")
            return

        def cb(data):
            sel = (data.get("selection") or "").strip()
            if not sel:
                self.flash("Pilih (blok) teks di halaman terlebih dahulu")
                return
            self.ai_send_selection(sel)

        self._page_data(None, cb)

    # =========================================================== DevTools
    def toggle_devtools(self):
        if self.dev_dock.isVisible():
            self.dev_dock.hide()
        else:
            self.show_devtools()

    def show_devtools(self):
        if self.dev_view is None:
            self.dev_view = QWebEngineView()
            self.dev_dock.setWidget(self.dev_view)
        self.dev_dock.show()
        self._link_devtools(self.current_tab())

    def _link_devtools(self, tab):
        if tab is None or self.dev_view is None:
            return
        view = tab.ensure_view()
        if view.page().devToolsPage() is not self.dev_view.page():
            self.dev_view.page().setInspectedPage(view.page())

    def _on_devtools_visibility(self, visible):
        if not visible and self.dev_view is not None:
            self.dev_view.page().setInspectedPage(None)

    def inspect(self, tab):
        if self._inspecting:
            return
        if not self.dev_dock.isVisible():
            self.show_devtools()
            self._inspecting = True

            def again():
                if tab.view is not None:
                    tab.view.page().triggerAction(QWebEnginePage.WebAction.InspectElement)
                self._inspecting = False

            QTimer.singleShot(300, again)

    # =========================================================== layar penuh, izin, unduhan
    def toggle_sidebar(self):
        self.sidebar.setVisible(not self.sidebar.isVisible())

    def toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
            self._set_chrome_visible(True)
        else:
            self.showFullScreen()
            self._set_chrome_visible(False)

    def _set_chrome_visible(self, visible):
        self.toolbar.setVisible(visible)
        self.sidebar.setVisible(visible)
        self.statusBar().setVisible(visible)
        self.loadbar.setVisible(visible)
        if not visible:
            self._docks_before = (self.ai_dock.isVisible(), self.dev_dock.isVisible())
            self.ai_dock.hide()
            self.dev_dock.hide()
        else:
            ai, dev = getattr(self, "_docks_before", (False, False))
            if ai:
                self.ai_dock.show()
            if dev:
                self.show_devtools()

    def _on_fullscreen_request(self, req):
        req.accept()
        self._page_fullscreen = req.toggleOn()
        if req.toggleOn():
            self.showFullScreen()
            self._set_chrome_visible(False)
        else:
            self.showNormal()
            self._set_chrome_visible(True)

    def _escape(self):
        if self._page_fullscreen:
            self._view_action(QWebEnginePage.WebAction.ExitFullScreen)
        elif self.findbar.isVisible():
            self.hide_find()
        elif self.urlbar.hasFocus():
            self.urlbar.setModified(False)
            self.update_urlbar()
            tab = self.current_tab()
            if tab and tab.view:
                tab.view.setFocus()
        else:
            tab = self.current_tab()
            if tab and tab.progress < 100 and tab.view:
                tab.view.stop()

    def _on_permission(self, perm):
        kind = PERMISSION_NAMES.get(perm.permissionType().name, perm.permissionType().name)
        origin = perm.origin().host() or perm.origin().toString()
        r = QMessageBox.question(self, "Izin situs", f"{origin} meminta akses {kind}.\nIzinkan?")
        if r == QMessageBox.StandardButton.Yes:
            perm.grant()
        else:
            perm.deny()

    def _hook_profile(self, profile):
        profile.downloadRequested.connect(self._on_download)

    def _on_download(self, req):
        d = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation) \
            or str(Path.home() / "Downloads")
        req.setDownloadDirectory(d)
        req.accept()
        name = req.downloadFileName()
        self.flash(f"⬇ Mengunduh {name}…")

        def done():
            if req.isFinished():
                ok = req.state() == req.DownloadState.DownloadCompleted
                self.flash(f"✔ {name} tersimpan di {d}" if ok else f"✘ Unduhan {name} gagal")

        req.isFinishedChanged.connect(done)

    # =========================================================== status
    def flash(self, msg, ms=5000):
        self.statusBar().showMessage(msg, ms)

    def update_stats(self):
        tabs = self.tablist.tabs()
        awake = sum(1 for t in tabs if t.state() == "active")
        self.lbl_tabs.setText(f"{len(tabs)} tab · {awake} aktif · "
                              f"{len(tabs) - awake} tidur/beku")
        self.lbl_ram.setText(f"RAM {process_tree_rss_mb():.0f} MB")
        self._update_shield()

    # =========================================================== riwayat & sesi
    def _load_history(self):
        try:
            return [tuple(x) for x in json.loads(HISTORY_FILE.read_text("utf-8"))][:3000]
        except (OSError, ValueError, TypeError):
            return []

    def _add_history(self, url, title):
        self.history = [(url, title)] + [h for h in self.history if h[0] != url][:2999]
        self._hist_model.setStringList([u for u, _ in self.history])

    def save_session(self):
        tabs = []
        cur = 0
        for t in self.tablist.tabs():
            if t.private or t.html is not None:
                continue
            url = t.current_url()
            if url.isEmpty():
                continue
            if t is self.current_tab():
                cur = len(tabs)
            tabs.append({"url": url.toString(), "container": t.container, "title": t.title})
        try:
            SESSION_FILE.write_text(json.dumps({"tabs": tabs, "current": cur}, ensure_ascii=False), "utf-8")
            HISTORY_FILE.write_text(json.dumps(self.history, ensure_ascii=False), "utf-8")
        except OSError:
            pass

    def restore_session(self):
        try:
            data = json.loads(SESSION_FILE.read_text("utf-8"))
        except (OSError, ValueError):
            return False
        tabs = data.get("tabs") or []
        if not tabs:
            return False
        names = set(self.profiles.names())
        created = []
        for t in tabs:
            container = t.get("container") if t.get("container") in names else P.DEFAULT
            created.append(self.new_tab(QUrl(t["url"]), container=container, title=t.get("title"),
                                        lazy=True, background=True))
        cur = min(max(0, data.get("current", 0)), len(created) - 1)
        self.tablist.setCurrentItem(created[cur].item)
        return True

    # =========================================================== lain-lain
    def open_settings(self):
        SettingsDialog(self).exec()

    def closeEvent(self, e):
        self.save_session()
        super().closeEvent(e)
