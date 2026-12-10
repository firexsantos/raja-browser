"""Jendela utama Raja Browser."""
import json
import os
import re
import threading
import time

from PySide6.QtCore import QPoint, QSize, QStringListModel, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QCompleter, QDockWidget, QFrame, QGridLayout, QHBoxLayout, QInputDialog, QLabel,
                               QPushButton,
                               QLineEdit, QMainWindow, QMenu, QMessageBox, QProgressBar,
                               QSplitter, QStackedWidget, QToolButton, QVBoxLayout, QWidget)
from PySide6.QtWebEngineCore import QWebEnginePage
from PySide6.QtWebChannel import QWebChannel

from . import icons, js
from .icons import ICON_SIZE
from . import profiles as P
from .ai_panel import AIPanel
from .bookmarks import BookmarkBar, BookmarkDialog, BookmarkManager, Bookmarks
from .downloads import DownloadManager, DownloadsDialog
from . import __version__
from .about import AboutDialog
from .updater import Updater
from .passwords import WORLD, FormBridge, PasswordManager, PasswordStore, fill_js
from .config import APP_NAME, DATA_DIR, USERSCRIPTS_DIR
from .settings_dialog import SettingsDialog
from .tabs import LS, PinnedGrid, Tab, TabList
from .urlbar import Omnibox
from . import capture
from .history_dialog import ClearDataDialog, HistoryDialog
from .passwords import generate_password
from .pip import open_mini_player
from .sync import SyncDialog, SyncManager
from . import screenshot
from .addons import SponsorBlock
from .video_dl import VideoDialog, is_supported as video_supported
from .theme import palette, qpalette, stylesheet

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


def _children(pid):
    """Anak langsung sebuah proses (dari /proc/<pid>/task/*/children); None bila kernel tak mendukung."""
    out = []
    try:
        for tid in os.listdir(f"/proc/{pid}/task"):
            with open(f"/proc/{pid}/task/{tid}/children") as f:
                out.extend(int(x) for x in f.read().split())
    except FileNotFoundError:
        return None if pid == os.getpid() else out
    except (OSError, ValueError):
        pass
    return out


def process_tree_rss_mb():
    """Total RAM (PSS) proses browser + semua proses render Chromium.
    Bisa memakan puluhan ms (smaps_rollup proses besar) — panggil dari thread latar, bukan thread UI."""
    me = os.getpid()
    if _children(me) is not None:            # cepat: telusuri pohon proses sendiri saja
        total, stack = 0, [me]
        while stack:
            p = stack.pop()
            total += _pss_kb(p)
            stack.extend(_children(p) or [])
        return total / 1024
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
    _ram_ready = Signal(float)

    def __init__(self, config, adblocker, profiles):
        super().__init__()
        self.config = config
        self.adblocker = adblocker
        self.profiles = profiles
        self.closed_stack = []
        self.split_tab = None
        self._shortcuts = []
        self._page_fullscreen = False
        self._inspecting = False
        self.palette_colors = palette(config.get("theme.mode"), config.get("theme.accent"))
        self.history = self._load_history()
        self.bookmarks = Bookmarks()
        self.downloads = DownloadManager(config)
        self.passwords = PasswordStore()
        self._pending_pw = None

        self.setWindowTitle(APP_NAME)
        self.resize(1360, 860)
        self._write_newtab()
        self._build_ui()
        self.apply_config()

        profiles.profile_created.connect(self._hook_profile)
        for p in profiles.all().values():
            self._hook_profile(p)
        config.changed.connect(self.apply_config)
        self._setup_updater()
        self.sponsor = SponsorBlock()
        self.sync = SyncManager(self)
        self.sync.status.connect(lambda m: self.flash(m, 6000))
        self.sync.status.connect(lambda _m: self._update_sync_status())
        self.config.changed.connect(self._update_sync_status)
        if self.sync.enabled():
            QTimer.singleShot(5000, self.sync.sync_async)
        self.bookmarks.changed.connect(lambda: (self.update_urlbar(), self._refresh_completer()))
        self.downloads.changed.connect(self._update_dl_button)
        self._refresh_completer()
        self._update_dl_button()
        adblocker.notifier.updated.connect(
            lambda n, ok: self.flash(f"🛡 Daftar blokir diperbarui: {n:,} domain ({ok} daftar)"))

        self._sleep_timer = QTimer(self, interval=20_000, timeout=self.check_sleep)
        self._sleep_timer.start()
        self._ram_busy = False
        self._ram_ready.connect(self._show_ram)
        self._stat_timer = QTimer(self, interval=3000, timeout=self.update_stats)
        self._stat_timer.start()

        if not (config.get("tabs.restore_session") and self.restore_session()):
            self.new_tab()
        self._update_sync_status()
        from .onboarding import maybe_show
        QTimer.singleShot(600, lambda: maybe_show(self))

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

        self.omnibox = Omnibox(lambda: self.palette_colors)
        self.urlbar = self.omnibox.edit
        self.omnibox.lock.clicked.connect(self.site_info)
        self.urlbar.setPlaceholderText("Cari atau ketik alamat")
        self.urlbar.returnPressed.connect(lambda: self.navigate(self.urlbar.text()))
        self._hist_model = QStringListModel([h[0] for h in self.history])
        comp = QCompleter(self._hist_model, self)
        comp.setFilterMode(Qt.MatchFlag.MatchContains)
        comp.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        comp.setMaxVisibleItems(10)
        comp.activated.connect(self.navigate)
        self.urlbar.setCompleter(comp)
        t.addSpacing(8)
        t.addWidget(self.omnibox, 1)
        t.addSpacing(8)

        def ib(icon_name, tip, slot, text=""):
            """Tombol kecil di dalam bilah alamat."""
            b = QToolButton(text=text, toolTip=tip)
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon if text
                                 else Qt.ToolButtonStyle.ToolButtonIconOnly)
            b.setProperty("icon_name", icon_name)
            self._icon_buttons.append(b)
            b.clicked.connect(slot)
            return self.omnibox.add_button(b)

        self.btn_key = ib("key", "Isi password tersimpan (Ctrl+Shift+L)", lambda: self.autofill(menu=True))
        self.btn_key.hide()
        self.btn_video = ib("film", "Unduh video dari halaman ini (Ctrl+Shift+D)", lambda: self.download_video())
        self.btn_video.hide()
        self.btn_shot = ib("camera", "Ambil screenshot (Ctrl+Shift+X)", lambda: screenshot.start(self, self.current_tab()))
        self.btn_reader = ib("book", "Reader mode (Ctrl+Alt+R)", lambda: self.open_reader())
        self.btn_star = ib("star", "Bookmark halaman ini (Ctrl+D)", self.bookmark_page)
        self.btn_shield = ib("shield", "Pemblokir iklan dan pelacak", self.shield_menu, text="0")
        self.btn_dl = tb("download", "Unduhan (Ctrl+J)", self.open_downloads, text="")
        self.btn_dl.hide()
        self.btn_ai = tb("sparkles", "Panel AI (Claude / ChatGPT / Gemini)", lambda: self.toggle_ai(), True, text="AI")
        self.btn_menu = QToolButton(toolTip="Menu")
        self.btn_menu.setProperty("icon_name", "more")
        self._icon_buttons.append(self.btn_menu)
        self.btn_menu.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.btn_menu.setMenu(self._build_menu())
        t.addWidget(self.btn_menu)
        v.addWidget(self.toolbar)

        self.bookmark_bar = BookmarkBar(self)
        v.addWidget(self.bookmark_bar)

        # bilah tawaran simpan password
        self.promptbar = QFrame(objectName="promptbar")
        pb = QHBoxLayout(self.promptbar)
        pb.setContentsMargins(14, 8, 10, 8)
        pb.setSpacing(10)
        self.prompt_icon = QLabel(objectName="prompticon")
        self.prompt_icon.setFixedSize(34, 34)
        self.prompt_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pb.addWidget(self.prompt_icon)
        self.prompt_lbl = QLabel()
        self.prompt_lbl.setTextFormat(Qt.TextFormat.RichText)
        pb.addWidget(self.prompt_lbl, 1)
        for text, slot, obj in (("Jangan untuk situs ini", lambda: self._answer_pw("never"), "ghost"),
                                ("Tidak sekarang", lambda: self._answer_pw("no"), "ghost"),
                                ("Simpan", lambda: self._answer_pw("save"), "primary")):
            b = QPushButton(text, objectName=obj)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(slot)
            pb.addWidget(b)
        self.promptbar.hide()
        v.addWidget(self.promptbar)

        # bilah notifikasi update
        self.updatebar = QWidget(objectName="findbar")
        ub = QHBoxLayout(self.updatebar)
        ub.setContentsMargins(12, 6, 12, 6)
        self.update_lbl = QLabel()
        ub.addWidget(self.update_lbl, 1)
        self.btn_upd_notes = QToolButton(text="Apa yang baru?")
        self.btn_upd_notes.clicked.connect(self.open_about)
        self.btn_upd_install = QToolButton(text="Pasang sekarang")
        self.btn_upd_install.clicked.connect(self.install_update)
        self.btn_upd_later = QToolButton(text="Nanti")
        self.btn_upd_later.clicked.connect(self.updatebar.hide)
        self.btn_upd_skip = QToolButton(text="Lewati versi ini")
        self.btn_upd_skip.clicked.connect(self._skip_update)
        for b in (self.btn_upd_notes, self.btn_upd_install, self.btn_upd_later, self.btn_upd_skip):
            ub.addWidget(b)
        self.updatebar.hide()
        v.addWidget(self.updatebar)

        self.loadbar = QProgressBar(objectName="loadbar", textVisible=False, maximumHeight=2)
        self.loadbar.setRange(0, 100)

        # --- sidebar + konten
        self.splitter = QSplitter()
        self.splitter.setChildrenCollapsible(False)
        self.sidebar = QWidget(objectName="sidebar")
        self.side_layout = QVBoxLayout(self.sidebar)
        self.side_layout.setContentsMargins(6, 4, 2, 6)
        self.side_layout.setSpacing(4)
        self.btn_newtab = QPushButton("Tab baru", objectName="newtab", flat=True)
        self.btn_newtab.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_newtab.setProperty("icon_name", "plus")
        self._icon_buttons.append(self.btn_newtab)
        self.btn_newtab.clicked.connect(lambda: self.new_tab())
        self.container_menu = QMenu(self)
        self.btn_container = QToolButton(toolTip="Tab baru di container…", objectName="newtab")
        self.btn_container.setProperty("icon_name", "layers")
        self._icon_buttons.append(self.btn_container)
        self.btn_container.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.btn_container.setMenu(self.container_menu)
        self.tablist = TabList(self)
        self.tablist.currentItemChanged.connect(self._on_current_changed)
        self.pinned_grid = PinnedGrid(self, self.tablist)
        self.tablist.currentItemChanged.connect(lambda *_: self.pinned_grid.update())
        self.tablist._tick.timeout.connect(self.pinned_grid.update)
        self.btn_workspace = QPushButton(objectName="workspace", flat=True)
        self.btn_workspace.setCursor(Qt.CursorShape.PointingHandCursor)
        self.workspace_menu = QMenu(self)
        self.workspace_menu.aboutToShow.connect(self._fill_workspace_menu)
        self.btn_workspace.setMenu(self.workspace_menu)
        self.side_layout.addWidget(self.btn_workspace)
        self.tab_search = QLineEdit(objectName="tabsearch", placeholderText="Cari tab…", clearButtonEnabled=True)
        self.tab_search.textChanged.connect(lambda _t: self.apply_tab_filter())
        self.tab_search.returnPressed.connect(self._tab_search_enter)
        self.side_layout.addWidget(self.tab_search)
        newrow = QHBoxLayout()
        newrow.setSpacing(2)
        newrow.addWidget(self.btn_newtab, 1)
        newrow.addWidget(self.btn_container)
        self.side_layout.addWidget(self.pinned_grid)      # tab sematan: kisi ikon di atas (ala Firefox)
        self.side_layout.addLayout(newrow)
        self.side_layout.addWidget(self.tablist, 1)
        # alat di dasar sidebar (ala Firefox): pengganti bilah status
        self.side_tools = QWidget(objectName="sidetools")
        self._side_grid = QGridLayout(self.side_tools)
        self._side_grid.setContentsMargins(2, 6, 2, 0)
        self._side_grid.setSpacing(2)
        self._side_btns = {}
        for key, icon_name, tip in (
                ("sync", "devices", "Sinkronisasi"), ("passwords", "key", "Kata sandi"),
                ("settings", "settings", "Pengaturan"), ("downloads", "download", "Unduhan"),
                ("screenshot", "camera", "Screenshot"), ("split_view", "columns", "Split view"),
                ("bookmarks", "star", "Bookmark"), ("ai_panel", "sparkles", "Panel AI"),
                ("history", "clock", "Riwayat"), ("wa_privacy", "eye-off", "Privasi WhatsApp Web (Alt+X)"),
                ("new_private_tab", "incognito", "Tab privat"), ("download_video", "film", "Unduh video")):
            b = QToolButton(objectName="sidetool", toolTip=tip, autoRaise=True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setProperty("icon_name", icon_name)
            b.clicked.connect(lambda _c=False, k=key: self.commands()[k][1]())
            self._icon_buttons.append(b)
            self._side_btns[key] = b
        self._side_cols = 0
        self.side_tools.installEventFilter(self)
        self._layout_side_tools()
        self.side_layout.addWidget(self.side_tools)

        # halaman web tampil sebagai "kartu" dengan tepi membulat
        content = QWidget(objectName="contentwrap")
        self.content_layout = cv = QVBoxLayout(content)
        cv.setContentsMargins(0, 0, 0, 0)
        cv.setSpacing(0)
        self.card = QFrame(objectName="card")
        cl = QVBoxLayout(self.card)
        self.card_layout = cl
        cl.setContentsMargins(1, 1, 0, 0)   # hanya garis kiri & atas: halaman menempel ke tepi kanan/bawah
        cl.setSpacing(0)
        self.stack = QStackedWidget()
        cl.addWidget(self.loadbar)
        self.content_split = QSplitter(Qt.Orientation.Horizontal)
        self.content_split.setChildrenCollapsible(False)
        self.content_split.addWidget(self.stack)
        self.split_pane = QWidget(objectName="splitpane")
        sp = QVBoxLayout(self.split_pane)
        sp.setContentsMargins(0, 0, 0, 0)
        sp.setSpacing(0)
        head = QWidget(objectName="findbar")
        hh = QHBoxLayout(head)
        hh.setContentsMargins(8, 2, 4, 2)
        self.split_title = QLabel()
        hh.addWidget(self.split_title, 1)
        for text, tip, slot in (("⇄", "Tukar posisi", self.swap_split), ("✕", "Tutup split view", self.close_split)):
            b = QToolButton(text=text, toolTip=tip)
            b.clicked.connect(slot)
            hh.addWidget(b)
        sp.addWidget(head)
        self.split_holder = QStackedWidget()
        sp.addWidget(self.split_holder, 1)
        self.content_split.addWidget(self.split_pane)
        self.split_pane.hide()
        cl.addWidget(self.content_split, 1)
        cl.addWidget(self._build_findbar())
        cv.addWidget(self.card)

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

        from .devtools import DevTools
        self.devtools = DevTools(self)
        self.dev_dock = self.devtools.dock

        # --- status bar
        # tanpa bilah status: halaman penuh sampai bawah. URL tautan & pesan singkat tampil melayang
        # di pojok kiri bawah halaman (ala Firefox); info tab/RAM ada di tooltip alat sidebar.
        self.statusBar().hide()
        self.status_tip = QLabel(self.card, objectName="statustip")
        self.status_tip.hide()
        self._status_timer = QTimer(self, singleShot=True, timeout=self.status_tip.hide)
        self._stats_tabs = self._stats_ram = ""
        self._tip_link = False

    def _build_menu(self):
        m = QMenu(self)
        self._menu_actions = {}

        def add(key, text, slot):
            a = m.addAction(text, slot)
            self._menu_actions[key] = a
            return a

        add("new_tab", "Tab baru", lambda: self.new_tab())
        add("home", "Beranda", lambda: self.navigate(self.home_url()))
        add("new_private_tab", "🕶 Tab privat", lambda: self.new_tab(container=P.PRIVATE))
        add("reopen_tab", "Buka lagi tab yang ditutup", self.reopen_tab)
        m.addSeparator()
        add("split_view", "◫ Split view", self.toggle_split)
        add("ai_panel", "✨ Panel AI", lambda: self.toggle_ai())
        m.addSeparator()

        def sub(title, entries):
            sm = m.addMenu(title)
            for key, text, slot in entries:
                if key == "-":
                    sm.addSeparator()
                    continue
                a = sm.addAction(text, slot)
                if key:
                    self._menu_actions[key] = a
            return sm

        sub("Halaman", [
            ("find", "Cari di halaman", self.show_find),
            ("reader", "📖 Reader mode", lambda: self.open_reader()),
            ("translate", "🌐 Terjemahkan halaman", lambda: self.translate_page()),
            ("mini_player", "▶ Video mengambang (mini player)", lambda: open_mini_player(self, self.current_tab())),
            ("-", "", None),
            ("save_pdf", "📄 Simpan sebagai PDF…", lambda: capture.save_pdf(self, self.current_tab())),
            ("print", "🖨 Cetak…", lambda: capture.print_page(self, self.current_tab())),
            ("screenshot", "📸 Ambil screenshot (pilih area)…", lambda: screenshot.start(self, self.current_tab())),
            ("screenshot_full", "📸 Screenshot seluruh halaman", lambda: capture.screenshot_full(self, self.current_tab())),
            ("download_video", "🎬 Unduh video…", lambda: self.download_video()),
            ("play_external", "▶ Putar video di Pemutar Raja", lambda: self.play_external()),
            ("-", "", None),
            ("zoom_in", "Perbesar", lambda: self.zoom(0.1)),
            ("zoom_out", "Perkecil", lambda: self.zoom(-0.1)),
            ("zoom_reset", "Reset zoom", lambda: self.zoom(0)),
            ("fullscreen", "Layar penuh", self.toggle_fullscreen),
        ])
        sub("Pengembang", [
            ("devtools", "🛠 DevTools", self.toggle_devtools),
            ("inspect", "Pilih elemen untuk diperiksa", lambda: self.devtools.pick_element()),
            ("console", "Console JavaScript", lambda: self.devtools.show_panel("console")),
            ("", "Network (lalu lintas jaringan)", lambda: self.devtools.show_panel("network")),
            ("", "Application (cookie, storage)", lambda: self.devtools.show_panel("resources")),
            ("-", "", None),
            ("view_source", "Lihat sumber halaman", lambda: self.devtools.view_source(self.current_tab())),
            ("responsive", "📱 Mode responsif (ukuran perangkat)", lambda: self.devtools.toggle_responsive()),
            ("hard_reload", "Muat ulang tanpa cache", lambda: self.devtools.hard_reload(self.current_tab())),
            ("toggle_js", "Matikan / nyalakan JavaScript (tab ini)", lambda: self.devtools.toggle_js(self.current_tab())),
            ("toggle_cache", "Matikan / nyalakan cache HTTP", lambda: self.devtools.toggle_cache(self.current_tab())),
            ("", "Salin URL halaman", lambda: QApplication.clipboard().setText(
                self.current_tab().current_url().toString()) if self.current_tab() else None),
        ])
        sub("Tab dan workspace", [
            ("pin_tab", "📌 Sematkan / lepas tab ini", lambda: self.toggle_pin(self.current_tab())),
            ("tab_search", "Cari tab", self.focus_tab_search),
            ("new_workspace", "Workspace baru…", self.new_workspace),
            ("", "Tidurkan semua tab latar", lambda: [self.sleep_tab(t) for t in self.tablist.tabs()]),
        ])
        sub("Alat", [
            ("history", "🕘 Riwayat", self.open_history),
            ("downloads", "⬇ Unduhan", self.open_downloads),
            ("bookmarks", "★ Pengelola bookmark", self.open_bookmarks),
            ("bookmark_page", "Bookmark halaman ini", self.bookmark_page),
            ("bookmarks_bar", "Tampilkan/sembunyikan bilah bookmark", self.toggle_bookmarks_bar),
            ("-", "", None),
            ("passwords", "🔑 Password", self.open_passwords),
            ("generate_password", "Buat password kuat", self.generate_password),
            ("sync", "☁ Sinkronisasi", self.open_sync),
            ("import", "Impor dari Chrome/Firefox…", self.open_import),
            ("clear_data", "🧹 Hapus data penjelajahan…", self.open_clear_data),
            ("wa_privacy", "🔒 Privasi WhatsApp Web (nyala/mati)", self.toggle_wa_privacy),
            ("-", "", None),
            ("ai_send_page", "🤖 Kirim halaman ke AI", lambda: self.ai_send_page()),
            ("", "Perbarui daftar blokir", lambda: (self.adblocker.maybe_update(force=True),
                                                   self.flash("Mengunduh daftar blokir…"))),
            ("", "Folder userscript", lambda: self.new_tab(QUrl.fromLocalFile(str(USERSCRIPTS_DIR.parent)))),
        ])
        m.addSeparator()
        add("command_palette", "Command palette", self.open_palette)
        add("settings", "⚙ Pengaturan", self.open_settings)
        add("about", f"Tentang dan update (v{__version__})", self.open_about)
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
        app = QApplication.instance()
        app.setPalette(qpalette(cfg.get("theme.mode"), cfg.get("theme.accent")))
        app.setStyleSheet(stylesheet(cfg.get("theme.mode"), cfg.get("theme.accent")))
        self._write_newtab()

        vertical = cfg.get("tabs.vertical", True)
        self.tablist.set_vertical(vertical)
        if vertical:
            self.splitter.setOrientation(Qt.Orientation.Horizontal)
            self.side_layout.setDirection(QVBoxLayout.Direction.TopToBottom)
            self.side_tools.show()
            self.sidebar.setMinimumHeight(0)
            self.sidebar.setMaximumHeight(16777215)
            self.sidebar.setMinimumWidth(140)
            self.sidebar.setMaximumWidth(480)
            self.splitter.setSizes([cfg.get("tabs.sidebar_width", 230), 1200])
            self.card.setProperty("horizontal", False)
            self.card_layout.setContentsMargins(1, 1, 0, 0)
        else:
            self.splitter.setOrientation(Qt.Orientation.Vertical)
            self.side_layout.setDirection(QVBoxLayout.Direction.RightToLeft)
            self.side_tools.hide()
            self.sidebar.setMinimumWidth(0)
            self.sidebar.setMaximumWidth(16777215)
            self.sidebar.setFixedHeight(42)
            self.splitter.setSizes([42, 100000])
            self.card.setProperty("horizontal", True)
            self.card_layout.setContentsMargins(0, 1, 0, 0)
        self.card.style().unpolish(self.card)
        self.card.style().polish(self.card)
        self.btn_newtab.setText("Tab baru" if vertical else "")
        self._paint_icons()

        self.container_menu.clear()
        for name in self.profiles.names():
            color = self.profiles.color(name)
            a = self.container_menu.addAction(("● " if color else "○ ") + name,
                                              lambda n=name: self.new_tab(container=n))
            if color:
                a.setIconVisibleInMenu(False)

        self.ai_panel.refresh_providers()
        self.tab_search.setVisible(vertical)
        self.apply_tab_filter()
        self.bookmark_bar.setVisible(bool(cfg.get("bookmarks.show_bar", True)))
        self.bookmark_bar.rebuild()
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
                b.setIconSize(QSize(16, 16) if b.objectName() == "inbox" else ICON_SIZE)

    def eventFilter(self, obj, ev):
        if obj is getattr(self, "side_tools", None) and ev.type() == ev.Type.Resize:
            self._layout_side_tools()
        return super().eventFilter(obj, ev)

    def _layout_side_tools(self):
        """Susun ikon alat sidebar: 6 kolom × 2 baris bila muat, selain itu 3 kolom × 4 baris."""
        btns = list(self._side_btns.values())
        bw, sp = max(b.sizeHint().width() for b in btns), self._side_grid.spacing()
        m = self._side_grid.contentsMargins()
        cols = 6 if self.side_tools.width() >= bw * 6 + sp * 5 + m.left() + m.right() else 3
        if cols == self._side_cols:
            return
        self._side_cols = cols
        for b in btns:
            self._side_grid.removeWidget(b)
        # urutan dibuat agar baris pertama 6-kolom = dua baris pertama 3-kolom (ikon utama tetap di atas)
        order = btns if cols == 6 else [btns[i] for i in (0, 1, 2, 6, 7, 8, 3, 4, 5, 9, 10, 11)]
        for i, b in enumerate(order):
            self._side_grid.addWidget(b, i // cols, i % cols, Qt.AlignmentFlag.AlignLeft)
        for c in range(7):
            self._side_grid.setColumnStretch(c, 1 if c == cols else 0)

    def _install_shortcuts(self):
        for s in self._shortcuts:
            s.setEnabled(False)
            s.deleteLater()
        self._shortcuts = []
        actions = {k: fn for k, (_label, fn, _seq) in self.commands().items()}
        for key, seq in self.config.get("shortcuts", {}).items():
            if key in actions and seq:
                sc = QShortcut(QKeySequence(seq), self, actions[key])
                sc.setContext(Qt.ShortcutContext.WindowShortcut)
                self._shortcuts.append(sc)
        # Item menu hanya MENAMPILKAN pintasannya (teks setelah \t). Bila QAction menu juga diberi
        # setShortcut, Qt melihat dua pemilik tombol yang sama ("Ambiguous shortcut overload") dan tidak
        # menjalankan keduanya — penyebab Ctrl+T dkk. tidak berfungsi.
        sc_cfg = self.config.get("shortcuts", {})
        for key, act in self._menu_actions.items():
            base = act.property("raja_label") or act.text().split("\t")[0]
            act.setProperty("raja_label", base)
            seq = sc_cfg.get(key) if key in actions else ""
            nice = QKeySequence(seq).toString(QKeySequence.SequenceFormat.NativeText) if seq else ""
            act.setText(f"{base}\t{nice}" if nice else base)
        for i in range(1, 10):
            sc = QShortcut(QKeySequence(f"Alt+{i}"), self, lambda i=i: self.select_index(i - 1))
            self._shortcuts.append(sc)
        esc = QShortcut(QKeySequence("Escape"), self, self._escape)
        self._shortcuts.append(esc)
        # cadangan F5
        self._shortcuts.append(QShortcut(QKeySequence("F5"), self, self.reload_or_stop))

    COMMAND_LABELS = {
        "new_tab": "Tab baru", "new_private_tab": "Tab privat baru", "close_tab": "Tutup tab",
        "reopen_tab": "Buka lagi tab yang ditutup", "next_tab": "Tab berikutnya", "prev_tab": "Tab sebelumnya",
        "focus_url": "Fokus ke bilah alamat", "reload": "Muat ulang halaman", "back": "Kembali",
        "forward": "Maju", "find": "Cari di halaman", "zoom_in": "Perbesar", "zoom_out": "Perkecil",
        "zoom_reset": "Reset zoom", "devtools": "DevTools", "reader": "Reader mode",
        "ai_panel": "Panel AI", "ai_send_page": "Kirim halaman ke AI", "fullscreen": "Layar penuh",
        "settings": "Pengaturan", "toggle_sidebar": "Sembunyikan/tampilkan sidebar tab",
        "home": "Beranda", "site_info": "Info situs & izin", "devtools_alt": "DevTools",
        "inspect": "Pilih elemen (Inspect)", "console": "Console JavaScript", "network": "Panel Network",
        "view_source": "Lihat sumber halaman", "responsive": "Mode responsif", "hard_reload": "Muat ulang tanpa cache",
        "hard_reload_alt": "Muat ulang tanpa cache", "toggle_js": "Matikan/nyalakan JavaScript",
        "toggle_cache": "Matikan/nyalakan cache HTTP", "history": "Riwayat",
        "clear_data": "Hapus data penjelajahan", "save_pdf": "Simpan sebagai PDF", "print": "Cetak",
        "screenshot": "Ambil screenshot (pilih area)", "screenshot_full": "Screenshot seluruh halaman",
        "screenshot_visible": "Screenshot area terlihat", "download_video": "Unduh video", "play_external": "Putar video di Pemutar Raja",
        "translate": "Terjemahkan halaman (Google)", "translate_ai": "Terjemahkan dengan AI",
        "mini_player": "Video mengambang (mini player)", "split_view": "Split view (berdampingan)",
        "pin_tab": "Sematkan / lepas tab", "wa_privacy": "Privasi WhatsApp Web (nyala/mati)", "tab_search": "Cari tab", "new_workspace": "Workspace baru",
        "next_workspace": "Workspace berikutnya", "generate_password": "Buat password kuat",
        "sync": "Sinkronisasi", "sync_now": "Sinkronkan sekarang",
        "command_palette": "Command palette", "bookmark_page": "Bookmark halaman ini",
        "bookmarks_bar": "Tampilkan/sembunyikan bilah bookmark", "bookmarks": "Pengelola bookmark",
        "downloads": "Unduhan", "autofill": "Isi password tersimpan", "passwords": "Pengelola password",
        "import": "Impor dari Chrome/Firefox", "about": "Tentang Raja Browser",
        "check_update": "Periksa update", "sleep_all": "Tidurkan semua tab latar",
        "update_adblock": "Perbarui daftar blokir", "toggle_dark_web": "Paksa mode gelap situs (on/off)",
        "toggle_theme": "Ganti tema terang/gelap", "toggle_tab_layout": "Ganti tab vertikal/horizontal",
    }

    def commands(self):
        """Semua perintah: key -> (label, fungsi, shortcut). Dipakai shortcut & command palette."""
        fns = {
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
            "home": lambda: self.navigate(self.home_url()),
            "devtools_alt": self.toggle_devtools,
            "inspect": lambda: self.devtools.pick_element(),
            "console": lambda: self.devtools.show_panel("console"),
            "network": lambda: self.devtools.show_panel("network"),
            "view_source": lambda: self.devtools.view_source(self.current_tab()),
            "responsive": lambda: self.devtools.toggle_responsive(),
            "hard_reload": lambda: self.devtools.hard_reload(self.current_tab()),
            "hard_reload_alt": lambda: self.devtools.hard_reload(self.current_tab()),
            "toggle_js": lambda: self.devtools.toggle_js(self.current_tab()),
            "toggle_cache": lambda: self.devtools.toggle_cache(self.current_tab()),
            "history": self.open_history,
            "clear_data": self.open_clear_data,
            "save_pdf": lambda: capture.save_pdf(self, self.current_tab()),
            "print": lambda: capture.print_page(self, self.current_tab()),
            "screenshot": lambda: screenshot.start(self, self.current_tab()),
            "screenshot_full": lambda: capture.screenshot_full(self, self.current_tab()),
            "download_video": lambda: self.download_video(),
            "play_external": lambda: self.play_external(),
            "screenshot_visible": lambda: capture.screenshot_visible(self, self.current_tab()),
            "translate": lambda: self.translate_page(),
            "translate_ai": lambda: self.translate_page(ai=True),
            "mini_player": lambda: open_mini_player(self, self.current_tab()),
            "split_view": self.toggle_split,
            "pin_tab": lambda: self.toggle_pin(self.current_tab()),
            "wa_privacy": self.toggle_wa_privacy,
            "tab_search": self.focus_tab_search,
            "new_workspace": self.new_workspace,
            "next_workspace": lambda: self.cycle_workspace(1),
            "generate_password": self.generate_password,
            "sync": self.open_sync,
            "sync_now": lambda: self.sync.sync_async() if self.sync.enabled() else self.open_sync(),
            "site_info": self.site_info,
            "command_palette": self.open_palette,
            "bookmark_page": self.bookmark_page,
            "bookmarks_bar": self.toggle_bookmarks_bar,
            "bookmarks": self.open_bookmarks,
            "downloads": self.open_downloads,
            "autofill": lambda: self.autofill(menu=True),
            "passwords": self.open_passwords,
            "import": self.open_import,
            "about": self.open_about,
            "check_update": lambda: self.updater.check(manual=True),
            "sleep_all": lambda: [self.sleep_tab(t) for t in self.tablist.tabs()],
            "update_adblock": lambda: (self.adblocker.maybe_update(force=True),
                                       self.flash("Mengunduh daftar blokir…")),
            "toggle_dark_web": lambda: self.config.set("theme.force_dark_web",
                                                       not self.config.get("theme.force_dark_web")),
            "toggle_theme": lambda: self.config.set("theme.mode", "light" if self.config.get("theme.mode")
                                                    == "dark" else "dark"),
            "toggle_tab_layout": lambda: self.config.set("tabs.vertical", not self.config.get("tabs.vertical")),
        }
        sc = self.config.get("shortcuts", {})
        return {k: (self.COMMAND_LABELS.get(k, k), fn, sc.get(k, "")) for k, fn in fns.items()}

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
                title=None, lazy=False, blank=False, workspace=None):
        if isinstance(url, str):
            url = QUrl.fromUserInput(url)
        if url is None and not blank and html is None:
            url = self.home_url()
        tab = Tab(self, container, url, html, title)
        tab.workspace = workspace or self.current_workspace()
        row = None
        if after is not None and after.item is not None:
            row = self.tablist.row(after.item) + 1
        self.tablist.add(tab, row)
        self.apply_tab_filter()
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
        page.linkHovered.connect(self._link_hovered)
        page.fullScreenRequested.connect(self._on_fullscreen_request)
        page.permissionRequested.connect(self._on_permission)
        page.windowCloseRequested.connect(lambda t=tab: self.close_tab(t))
        page.renderProcessTerminated.connect(lambda status, code, t=tab: self._on_crash(t, status))
        page.recentlyAudibleChanged.connect(lambda _a, t=tab: t.refresh_item())
        page.lifecycleStateChanged.connect(lambda _s, t=tab: t.refresh_item())
        page.findTextFinished.connect(self._on_find_result)
        if tab.container != P.AI:
            channel = QWebChannel(page)
            channel.registerObject("raja", FormBridge(tab))
            page.setWebChannel(channel, WORLD)

    def close_tab(self, tab):
        if tab is None or tab.item is None:
            return
        if not tab.private and tab.html is None:
            url = tab.current_url()
            if not url.isEmpty():
                self.closed_stack.append((QUrl(url), tab.container, tab.title))
                self.closed_stack = self.closed_stack[-30:]
        if tab is self.split_tab:
            self.close_split()
        was_current = tab is self.current_tab()
        if was_current and self.split_tab is not None:
            self.close_split()
        if was_current:
            vis = self.tablist.visible_tabs()
            i = vis.index(tab) if tab in vis else -1
            others = vis[i + 1:] + list(reversed(vis[:i])) if i >= 0 else []
            if others:
                self.tablist.setCurrentItem(others[0].item)
        self.tablist.takeItem(self.tablist.row(tab.item))
        tab.item = None
        if tab.pinned:
            self.pinned_grid.refresh()
        if tab.view is not None:
            self.devtools.unlink_page(tab.view.page())
            self.stack.removeWidget(tab.view)
            tab.view.deleteLater()
            tab.view = None
        tab.deleteLater()
        if not self.tablist.visible_tabs():
            if self.tab_search.text():
                self.tab_search.clear()
            if not self.tablist.visible_tabs():
                self.new_tab()
        self.update_stats()

    def reopen_tab(self):
        if self.closed_stack:
            url, container, title = self.closed_stack.pop()
            self.new_tab(url, container=container, title=title)

    def select_index(self, i):
        vis = self.tablist.visible_tabs()
        if vis:
            self.tablist.setCurrentItem(vis[-1 if i == 8 else min(i, len(vis) - 1)].item)

    def cycle_tab(self, d):
        vis = self.tablist.visible_tabs()
        if vis:
            cur = self.current_tab()
            i = vis.index(cur) if cur in vis else 0
            self.tablist.setCurrentItem(vis[(i + d) % len(vis)].item)

    def move_to_container(self, tab, name):
        self.new_tab(QUrl(tab.current_url()), container=name, after=tab)
        self.close_tab(tab)

    def sleep_tab(self, tab):
        # Catatan: recommendedState() di Qt WebEngine selalu Active untuk tab latar, jadi TIDAK dipakai
        # sebagai syarat. Tab latar tersembunyi (tidak terlihat) aman untuk di-Discard; ini melepas RAM.
        if tab is None or tab is self.current_tab() or tab is self.split_tab or tab.view is None:
            return
        page = tab.view.page()
        if page.lifecycleState() != LS.Discarded:
            page.setLifecycleState(LS.Discarded)
        tab.refresh_item()

    def check_sleep(self):
        cur = self.current_tab()
        now = time.monotonic()
        fz = self.config.get("tabs.freeze_after_minutes", 3) * 60
        sl = self.config.get("tabs.sleep_after_minutes", 15) * 60
        for tab in self.tablist.tabs():
            if tab is cur or tab is self.split_tab or tab.view is None:
                continue
            page = tab.view.page()
            if page.recentlyAudible():
                continue
            idle = now - tab.last_active
            state = page.lifecycleState()
            if sl > 0 and idle >= sl and state != LS.Discarded:
                page.setLifecycleState(LS.Discarded)   # lepas RAM
                tab.refresh_item()
            elif fz > 0 and idle >= fz and state == LS.Active:
                page.setLifecycleState(LS.Frozen)      # hentikan JS (hemat CPU)
                tab.refresh_item()

    def _on_current_changed(self, item, prev):
        if prev is not None:
            pt = prev.data(Qt.ItemDataRole.UserRole + 1)
            if pt is not None:
                pt.last_active = time.monotonic()
        if item is None:
            return
        tab = item.data(Qt.ItemDataRole.UserRole + 1)
        if (tab.workspace or self.current_workspace()) != self.current_workspace():
            self.config.data.setdefault("workspaces", {})["current"] = tab.workspace  # ikut pindah workspace
            self.config.save()
            self.apply_tab_filter()
        if tab is self.split_tab:
            # tab di panel kanan dipilih: tukar posisi dengan tab sebelumnya
            prev_tab = prev.data(Qt.ItemDataRole.UserRole + 1) if prev is not None else None
            self.close_split()
            if prev_tab is not None and prev_tab.item is not None:
                QTimer.singleShot(0, lambda: self.open_split(prev_tab))
        view = tab.ensure_view()
        self.stack.setCurrentWidget(view)
        if view.page().lifecycleState() != LS.Active:
            view.page().setLifecycleState(LS.Active)
        tab.last_active = time.monotonic()
        self.update_urlbar()
        self.loadbar.setValue(tab.progress if tab.progress < 100 else 0)
        self.setWindowTitle(f"{tab.title or 'Tab Baru'} — {APP_NAME}")
        if self.devtools.is_visible():
            self.devtools.link(tab)
        if self.devtools.responsive is not None:
            QTimer.singleShot(0, self.devtools.responsive.apply)
        if self.findbar.isVisible():
            self.find(self.find_edit.text())
        self.update_stats()
        if self.urlbar.text():
            view.setFocus()

    # ---------- sinyal tampilan
    def _on_title(self, tab, title):
        tab.title = title
        tab.refresh_item()
        if tab is self.split_tab:
            self.split_title.setText(title)
        if tab is self.current_tab():
            self.setWindowTitle(f"{title or 'Tab Baru'} — {APP_NAME}")

    def _on_url(self, tab, url):
        # pengaman: bila halaman tab baru terkirim sebagai formulir (?q=…), alihkan ke mesin pencari
        if url.isLocalFile() and url.path().endswith("/newtab.html") and url.hasQuery():
            from urllib.parse import parse_qs
            q = (parse_qs(url.query()).get("q") or [""])[0].strip()
            if q and tab.view is not None:
                QTimer.singleShot(0, lambda: tab.view.load(QUrl(self.config.search_url(q))))
                return
        tab.url = url
        tab.refresh_item()
        if tab is self.current_tab():
            self.update_urlbar()

    def _on_load_started(self, tab):
        tab.progress = 0
        tab.has_password_form = False
        self.adblocker.reset_count(tab.current_url().host())
        if tab is self.current_tab():
            self._set_icon(self.btn_reload, "stop")

    def _on_progress(self, tab, p):
        tab.progress = p
        if tab is self.current_tab():
            self.loadbar.setValue(p if p < 100 else 0)

    def _on_load_finished(self, tab, ok):
        tab.progress = 100
        self._check_video(tab)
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
        url_s = tab.current_url().toString()
        marked = bool(url_s) and self.bookmarks.find(url_s) is not None
        self.btn_star.setIcon(icons.icon("star", self.palette_colors["accent"] if marked
                                         else self.palette_colors["text"],
                                         fill=self.palette_colors["accent"] if marked else "none"))
        self.btn_star.setToolTip("Edit bookmark (Ctrl+D)" if marked else "Bookmark halaman ini (Ctrl+D)")
        self.btn_key.setVisible(tab.has_password_form)
        self.btn_video.setVisible(bool(getattr(tab, "has_video", False))
                                  and self.config.get("addons.video_downloader", True))
        url = tab.current_url()
        if not self.urlbar.hasFocus() or not self.urlbar.isModified():
            text = "" if url == self.newtab_url() else url.toDisplayString()
            if tab.html is not None:
                text = "📖 " + text
            self.urlbar.setText(text)
            self.urlbar.setCursorPosition(0)
        color = self.profiles.color(tab.container)
        self.omnibox.set_container(tab.container if tab.container != P.DEFAULT else "", color)
        self._update_lock(tab, url)
        self.urlbar.setPlaceholderText(f"[{tab.container}] Cari atau ketik alamat"
                                       if tab.container != P.DEFAULT else "Cari atau ketik alamat")
        if tab.view is not None:
            h = tab.view.history()
            self.btn_back.setEnabled(h.canGoBack())
            self.btn_fwd.setEnabled(h.canGoForward())
        self._update_shield()

    # =========================================================== video
    def _check_video(self, tab):
        """Tampilkan tombol unduh video bila situs didukung atau halaman berisi video."""
        tab.has_video = False
        if not self.config.get("addons.video_downloader", True) or tab.view is None or tab.html is not None:
            if tab is self.current_tab():
                self.btn_video.hide()
            return
        url = tab.current_url()
        if url.scheme() not in ("http", "https"):
            if tab is self.current_tab():
                self.btn_video.hide()
            return
        if video_supported(url):
            tab.has_video = True
            if tab is self.current_tab():
                self.btn_video.show()
            return

        def got(res, t=tab):
            t.has_video = bool(res)
            if t is self.current_tab():
                self.btn_video.setVisible(t.has_video)
        tab.view.page().runJavaScript(
            "!![...document.querySelectorAll('video')].find(v => v.currentSrc && !v.currentSrc.startsWith('blob:') "
            "|| v.clientWidth > 200)", 0, got)

    def play_external(self, url=None, tab=None):
        """Putar video di Pemutar Raja (QtMultimedia) — untuk video H.264 yang gagal di mesin browser."""
        tab = tab or self.current_tab()
        if url is None:
            if tab is None:
                return
            url = tab.current_url().toString()
        if not url.startswith(("http://", "https://")):
            self.flash("Buka halaman video terlebih dahulu")
            return
        from .extplayer import open_player
        open_player(self, url, self.profiles.get(tab.container if tab else P.DEFAULT))

    def download_video(self, url=None):
        tab = self.current_tab()
        if url is None:
            if tab is None:
                return
            url = tab.current_url().toString()
        if not url.startswith(("http://", "https://")):
            self.flash("Buka halaman video terlebih dahulu")
            return
        dlg = VideoDialog(self, url)
        self._video_dialogs = [d for d in getattr(self, "_video_dialogs", []) if d.isVisible()] + [dlg]
        dlg.show()

    # =========================================================== workspace
    def workspaces(self):
        ws = [w for w in self.config.get("workspaces.list", ["Umum"]) if w] or ["Umum"]
        return ws

    def current_workspace(self):
        cur = self.config.get("workspaces.current")
        return cur if cur in self.workspaces() else self.workspaces()[0]

    def apply_tab_filter(self):
        if not hasattr(self, "tab_search"):
            return
        self.tablist.apply_filter(self.current_workspace(), self.tab_search.text())
        self._update_workspace_ui()

    def _update_workspace_ui(self):
        ws = self.workspaces()
        cur = self.current_workspace()
        n = sum(1 for t in self.tablist.tabs() if (t.workspace or cur) == cur)
        self.btn_workspace.setText(f"  {cur}  ·  {n} tab")
        self.btn_workspace.setIcon(icons.icon("grid", self.palette_colors["muted"], 16))
        self.btn_workspace.setVisible(len(ws) > 1 or bool(self.config.get("workspaces.always_show")))

    def _fill_workspace_menu(self):
        m = self.workspace_menu
        m.clear()
        cur = self.current_workspace()
        for name in self.workspaces():
            a = m.addAction(name, lambda n=name: self.switch_workspace(n))
            a.setCheckable(True)
            a.setChecked(name == cur)
        m.addSeparator()
        m.addAction("Workspace baru…", self.new_workspace)
        m.addAction(f"Ganti nama “{cur}”…", self.rename_workspace)
        if len(self.workspaces()) > 1:
            m.addAction(f"Hapus “{cur}” (tab pindah ke workspace lain)", self.delete_workspace)

    def switch_workspace(self, name):
        if name == self.current_workspace():
            return
        if self.split_tab is not None:
            self.close_split()
        self.config.set("workspaces.current", name)
        self.tab_search.clear()
        self.apply_tab_filter()
        vis = self.tablist.visible_tabs()
        if vis:
            self.tablist.setCurrentItem(max(vis, key=lambda t: t.last_active).item)
        else:
            self.new_tab()
        self.flash(f"Workspace: {name}")

    def cycle_workspace(self, d):
        ws = self.workspaces()
        i = ws.index(self.current_workspace())
        self.switch_workspace(ws[(i + d) % len(ws)])

    def new_workspace(self, move_tab=None):
        name, ok = QInputDialog.getText(self, "Workspace baru", "Nama workspace (mis. Kuliah, Kerja, Hiburan):")
        name = name.strip()
        if not ok or not name:
            return
        ws = self.workspaces()
        if name not in ws:
            self.config.set("workspaces.list", ws + [name])
        if move_tab is not None:
            self.move_to_workspace(move_tab, name)
        else:
            self.switch_workspace(name)

    def rename_workspace(self):
        cur = self.current_workspace()
        name, ok = QInputDialog.getText(self, "Ganti nama workspace", "Nama baru:", text=cur)
        name = name.strip()
        if not ok or not name or name == cur or name in self.workspaces():
            return
        for t in self.tablist.tabs():
            if t.workspace == cur:
                t.workspace = name
        self.config.data.setdefault("workspaces", {})
        self.config.data["workspaces"]["list"] = [name if w == cur else w for w in self.workspaces()]
        self.config.data["workspaces"]["current"] = name
        self.config.save()
        self.config.changed.emit()

    def delete_workspace(self):
        cur = self.current_workspace()
        rest = [w for w in self.workspaces() if w != cur]
        if not rest:
            return
        for t in self.tablist.tabs():
            if (t.workspace or cur) == cur:
                t.workspace = rest[0]
        self.config.data.setdefault("workspaces", {})
        self.config.data["workspaces"]["list"] = rest
        self.config.data["workspaces"]["current"] = rest[0]
        self.config.save()
        self.config.changed.emit()
        self.apply_tab_filter()

    def move_to_workspace(self, tab, name):
        if tab is self.split_tab:
            self.close_split()
        was_current = tab is self.current_tab()
        tab.workspace = name
        self.apply_tab_filter()
        if was_current:
            vis = self.tablist.visible_tabs()
            if vis:
                self.tablist.setCurrentItem(vis[0].item)
            else:
                self.new_tab()
        self.flash(f"Tab dipindah ke workspace “{name}”")

    # =========================================================== cari & sematkan tab
    def focus_tab_search(self):
        if not self.sidebar.isVisible():
            self.sidebar.show()
        self.tab_search.show()
        self.tab_search.setFocus()
        self.tab_search.selectAll()

    def _tab_search_enter(self):
        vis = self.tablist.visible_tabs()
        if vis:
            self.tablist.setCurrentItem(vis[0].item)
            self.tab_search.clear()

    def toggle_wa_privacy(self):
        """Nyalakan/matikan blur privasi di tab WhatsApp Web (sama dengan Alt+X di halaman)."""
        from .addons import enabled
        if not enabled(self.config, "whatsapp_privacy"):
            self.flash("Privasi WhatsApp Web mati — aktifkan di Pengaturan → Fitur")
            return
        tabs = [t for t in self.tablist.tabs() if t.view is not None
                and t.current_url().host() == "web.whatsapp.com"]
        cur = self.current_tab()
        if cur in tabs:
            tabs = [cur]                     # tab aktif WhatsApp didahulukan
        if not tabs:
            self.flash("Buka web.whatsapp.com dulu")
            return
        for t in tabs[:1]:
            t.view.page().runJavaScript("window.__rajaWAToggle && window.__rajaWAToggle()", WORLD)

    def toggle_pin(self, tab):
        if tab is None or tab.item is None:
            return
        tab.pinned = not tab.pinned
        cur = self.current_tab()
        row = self.tablist.row(tab.item)
        item = self.tablist.takeItem(row)
        n_pinned = sum(1 for t in self.tablist.tabs() if t.pinned)
        target = n_pinned if tab.pinned else n_pinned  # sematan di atas, lepas -> tepat di bawah sematan
        self.tablist.insertItem(target, item)
        self.apply_tab_filter()
        if cur is not None and cur.item is not None:
            self.tablist.setCurrentItem(cur.item)
        tab.refresh_item()

    # =========================================================== split view
    def toggle_split(self):
        if self.split_tab is not None:
            self.close_split()
            return
        cur = self.current_tab()
        vis = [t for t in self.tablist.visible_tabs() if t is not cur]
        if vis:
            self.open_split(max(vis, key=lambda t: t.last_active))
        else:
            other = self.new_tab(background=True)
            self.open_split(other)

    def open_split(self, tab):
        if tab is None or tab.item is None or tab is self.current_tab():
            return
        if self.split_tab is not None:
            self.close_split()
        view = tab.ensure_view()
        self.stack.removeWidget(view)
        self.split_holder.addWidget(view)
        self.split_holder.setCurrentWidget(view)
        if view.page().lifecycleState() != LS.Active:
            view.page().setLifecycleState(LS.Active)
        self.split_tab = tab
        self.split_title.setText(tab.title or tab.current_url().toDisplayString())
        self.split_pane.show()
        w = self.content_split.width()
        self.content_split.setSizes([w // 2, w - w // 2])
        tab.refresh_item()

    def close_split(self):
        tab = self.split_tab
        if tab is None:
            return
        self.split_tab = None
        if tab.view is not None:
            self.split_holder.removeWidget(tab.view)
            self.stack.addWidget(tab.view)
            cur = self.current_tab()
            if cur is not None and cur.view is not None:
                self.stack.setCurrentWidget(cur.view)
        self.split_pane.hide()
        tab.refresh_item()

    def swap_split(self):
        other, cur = self.split_tab, self.current_tab()
        if other is None or cur is None:
            return
        self.close_split()
        self.tablist.setCurrentItem(other.item)
        self.open_split(cur)

    # =========================================================== terjemahan, password, dialog
    def translate_page(self, tab=None, ai=False, text=None):
        tab = tab or self.current_tab()
        lang = self.config.get("translate.target", "id")
        names = {"id": "Bahasa Indonesia", "en": "Bahasa Inggris", "ms": "Bahasa Melayu", "ar": "Bahasa Arab",
                 "ja": "Bahasa Jepang", "zh-CN": "Bahasa Mandarin", "ko": "Bahasa Korea", "jv": "Bahasa Jawa",
                 "su": "Bahasa Sunda", "fr": "Bahasa Prancis", "de": "Bahasa Jerman", "es": "Bahasa Spanyol"}
        target = names.get(lang, lang)
        if ai or text:
            if text:
                self.toggle_ai(True)
                self.ai_panel.send(f"Terjemahkan ke {target} dengan natural:\n\n{text}\n")
                return

            def cb(data):
                content = (data.get("selection") or data.get("text") or "")[:int(self.config.get("ai.max_context_chars", 15000))]
                self.toggle_ai(True)
                self.ai_panel.send(f"Terjemahkan isi halaman berikut ke {target} dengan natural, pertahankan "
                                   f"struktur judul dan poin.\nJudul: {data.get('title', '')}\n\n{content}\n")
            self._page_data(tab, cb)
            return
        if tab is None:
            return
        url = tab.current_url()
        if url.scheme() not in ("http", "https"):
            self.flash("Halaman ini tidak bisa diterjemahkan lewat Google Translate")
            return
        from urllib.parse import quote
        t = QUrl(f"https://translate.google.com/translate?sl=auto&tl={lang}&u={quote(url.toString(), safe='')}")
        self.new_tab(t, container=tab.container, after=tab)

    def generate_password(self):
        pw = generate_password(int(self.config.get("passwords.generate_length", 20)))
        QApplication.clipboard().setText(pw)
        tab = self.current_tab()
        if tab is not None and tab.view is not None and tab.has_password_form:
            from .passwords import fill_new_js
            tab.view.page().runJavaScript(fill_new_js(pw), WORLD)
            self.flash("🎲 Password kuat dibuat, diisi, dan disalin. Raja Browser akan menawarkan untuk "
                       "menyimpannya saat Anda mendaftar.", 9000)
        else:
            self.flash("🎲 Password kuat dibuat dan disalin ke clipboard", 6000)

    def open_history(self):
        HistoryDialog(self).exec()

    def open_clear_data(self):
        ClearDataDialog(self).exec()

    def schedule_storage_wipe(self, names):
        self.profiles.schedule_wipe(names)

    def open_sync(self):
        SyncDialog(self).exec()

    # =========================================================== keamanan & info situs
    def _update_lock(self, tab, url):
        pal = self.palette_colors
        if tab.html is not None:
            name, color, tip = "book", pal["accent"], "Reader mode"
        elif url.scheme() == "https":
            name, color, tip = "lock", pal["muted"], "Koneksi aman (HTTPS) — klik untuk info situs"
        elif url.scheme() == "http" and url.host() not in ("localhost", "127.0.0.1"):
            name, color, tip = "alert", "#e8a33d", "Koneksi TIDAK aman (HTTP) — jangan masukkan password"
        elif url.isEmpty() or url == self.newtab_url():
            name, color, tip = "search", pal["muted"], "Cari atau ketik alamat"
        else:
            name, color, tip = "globe", pal["muted"], url.scheme()
        self.omnibox.lock.setIcon(icons.icon(name, color, 16))
        self.omnibox.lock.setIconSize(QSize(16, 16))
        self.omnibox.lock.setToolTip(tip)

    def site_info(self):
        tab = self.current_tab()
        if tab is None or tab.view is None:
            return
        url = tab.current_url()
        host = url.host()
        m = QMenu(self)
        if not host:
            m.addAction("Halaman lokal").setEnabled(False)
        else:
            m.addAction(host).setEnabled(False)
            secure = url.scheme() == "https"
            m.addAction("🔒 Koneksi aman (HTTPS)" if secure else "⚠ Koneksi tidak aman (HTTP)").setEnabled(False)
            if tab.container != P.DEFAULT:
                m.addAction(f"Container: {tab.container}").setEnabled(False)
            m.addSeparator()
            allowed = self.adblocker.is_allowlisted(host)
            a = m.addAction(f"Perlindungan pelacak ({self.adblocker.count_for(host)} diblokir)")
            a.setCheckable(True)
            a.setChecked(self.config.get("adblock.enabled") and not allowed)
            a.triggered.connect(lambda: self._toggle_allow(host))
            origin = QUrl(f"{url.scheme()}://{url.authority()}")
            perms = [pm for pm in tab.view.page().profile().listPermissionsForOrigin(origin)
                     if pm.state().name != "Ask"]
            if perms:
                sub = m.addMenu("Izin situs")
                for pm in perms:
                    kind = PERMISSION_NAMES.get(pm.permissionType().name, pm.permissionType().name)
                    state = "diizinkan" if pm.state().name == "Granted" else "ditolak"
                    sub.addAction(f"Cabut: {kind} ({state})", lambda pm=pm: (pm.reset(),
                                  self.flash("Izin dicabut — muat ulang halaman")))
            else:
                m.addAction("Belum ada izin khusus untuk situs ini").setEnabled(False)
        z = tab.view.zoomFactor()
        if abs(z - 1.0) > 0.01:
            m.addAction(f"Reset zoom ({int(z * 100)}%)", lambda: self.zoom(0))
        m.addSeparator()
        m.addAction("Salin alamat", lambda: QApplication.clipboard().setText(url.toString()))
        m.exec(self.omnibox.lock.mapToGlobal(self.omnibox.lock.rect().bottomLeft()))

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
        self.devtools.toggle()

    def show_devtools(self):
        self.devtools.show()

    def inspect(self, tab):
        self.devtools.inspect(tab)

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
        self.downloads.handle(req, self)
        if req.state() == req.DownloadState.DownloadCancelled:
            return
        name = req.downloadFileName()
        self.flash(f"⬇ Mengunduh {name}… (Ctrl+J untuk melihat)")
        self._update_dl_button()

        def done():
            if req.isFinished():
                ok = req.state() == req.DownloadState.DownloadCompleted
                self.flash(f"✔ {name} tersimpan di {req.downloadDirectory()}" if ok
                           else f"✘ Unduhan {name} gagal")
                self._update_dl_button()

        req.isFinishedChanged.connect(done)

    def _update_dl_button(self):
        n = len(self.downloads.running())
        self.btn_dl.setVisible(bool(n or self.downloads.history))
        self.btn_dl.setText(str(n) if n else "")
        self.btn_dl.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon if n
                                       else Qt.ToolButtonStyle.ToolButtonIconOnly)

    def open_downloads(self):
        if getattr(self, "_dl_dialog", None) is None:
            self._dl_dialog = DownloadsDialog(self)
        self._dl_dialog.show()
        self._dl_dialog.raise_()

    # =========================================================== bookmark
    def bookmark_page(self):
        tab = self.current_tab()
        if tab is None:
            return
        url = tab.current_url()
        if url.isEmpty() or url == self.newtab_url() or tab.html is not None:
            self.flash("Halaman ini tidak bisa di-bookmark")
            return
        b = self.bookmarks.find(url.toString())
        if b is None:
            b = self.bookmarks.add(url.toString(), tab.title)
            self.flash("★ Disimpan ke Bilah bookmark")
        dlg = BookmarkDialog(self, b)
        dlg.adjustSize()
        anchor = self.btn_star.mapToGlobal(self.btn_star.rect().bottomRight())
        dlg.move(anchor.x() - dlg.width(), anchor.y() + 4)
        dlg.exec()
        self.update_urlbar()

    def toggle_bookmarks_bar(self):
        self.config.set("bookmarks.show_bar", not self.config.get("bookmarks.show_bar", True))

    def open_bookmarks(self):
        BookmarkManager(self).exec()
        self.update_urlbar()

    # =========================================================== password
    def _safe_has_pw(self, host):
        try:
            return self.passwords.has_any(host)
        except Exception:
            return False

    def on_password_field(self, tab):
        tab.has_password_form = True
        host = tab.current_url().host()
        if tab is self.current_tab():
            self.update_urlbar()
        if not self.config.get("passwords.enabled", True) or not self._safe_has_pw(host):
            return
        creds = self.passwords.for_host(host)
        secure = tab.current_url().scheme() == "https" or host in ("localhost", "127.0.0.1")
        if self.config.get("passwords.autofill", True) and len(creds) == 1 and secure:
            self._fill(tab, creds[0])

    def show_password_suggestions(self, tab, x, y, w, h, is_new=False):
        """Kartu saran tepat di bawah kolom login/daftar: akun tersimpan, akun dari domain yang sama,
        dan (di formulir pendaftaran) usulan password kuat."""
        if tab is not self.current_tab() or tab.view is None or not self.config.get("passwords.enabled", True):
            return
        host = tab.current_url().host()
        try:
            exact = self.passwords.for_host(host)
            related = self.passwords.related(host) if self.config.get("passwords.suggest_related") else []
        except Exception:
            exact, related = [], []
        if not exact and not related and not is_new:
            return
        now = time.monotonic()
        if now - getattr(tab, "_pw_menu_at", 0) < 1.0:
            return
        tab._pw_menu_at = now
        from .pw_popup import PasswordPopup
        m = PasswordPopup(self, self.palette_colors, host)
        if is_new:
            pw = generate_password(int(self.config.get("passwords.generate_length", 20)))
            m.header("Password baru")
            m.strong_password(pw, lambda: self._use_generated(tab, pw))
        if exact:
            m.header(f"Password tersimpan · {host}")
            for c in exact[:6]:
                m.account(c["username"], c["host"], lambda c=c: self._fill(tab, c))
        if related:
            m.header(f"Dari subdomain lain di {self._base(host)}")
            for c in sorted(related, key=lambda e: (e["host"], e["username"]))[:4]:
                m.account(c["username"], c["host"], lambda c=c: self._fill(tab, c))
        m.addSeparator()
        total = len(exact) + len(related)
        if total > len(exact[:6]) + len(related[:4]):
            m.addAction(f"Tampilkan semua ({total} akun)…", lambda: self.open_passwords(search=host))
        m.addAction("Kelola password…", self.open_passwords)
        z = tab.view.zoomFactor()
        pos = tab.view.mapToGlobal(QPoint(int(x * z), int((y + h) * z) + 4))
        m.setMinimumWidth(max(300, int(w * z)))
        self._pw_menu = m
        m.popup(pos)

    def _use_generated(self, tab, pw):
        QApplication.clipboard().setText(pw)
        if tab.view is not None:
            from .passwords import fill_new_js
            tab.view.page().runJavaScript(fill_new_js(pw), WORLD)
        self.flash("🎲 Password kuat diisi dan disalin. Raja Browser akan menawarkan untuk menyimpannya.", 8000)

    @staticmethod
    def _base(host):
        from .passwords import base_domain
        return base_domain(host)

    def _fill(self, tab, cred):
        if tab.view is not None:
            tab.view.page().runJavaScript(fill_js(cred["username"], cred["password"]), WORLD)

    def autofill(self, menu=False):
        tab = self.current_tab()
        if tab is None or tab.view is None:
            return
        host = tab.current_url().host()
        try:
            creds = self.passwords.for_host(host)
            related = self.passwords.related(host) if self.config.get("passwords.suggest_related") else []
        except Exception as e:
            self.flash(f"Password tidak bisa dibuka: {e}")
            creds, related = [], []
        if creds and not menu:
            self._fill(tab, creds[0])
            return
        m = QMenu(self)
        for c in creds:
            m.addAction(f"Isi: {c['username'] or '(tanpa username)'}", lambda c=c: self._fill(tab, c))
        if related:
            if creds:
                m.addSeparator()
            m.addAction(f"Dari situs lain di {self._base(host)}").setEnabled(False)
            for c in sorted(related, key=lambda e: (e["host"], e["username"]))[:25]:
                m.addAction(f"Isi: {c['username'] or '(tanpa username)'}  —  {c['host']}",
                            lambda c=c: self._fill(tab, c))
        if creds or related:
            m.addSeparator()
        m.addAction("🎲 Buat password kuat dan isi", self.generate_password)
        m.addAction("Kelola password…", self.open_passwords)
        m.exec(self.btn_key.mapToGlobal(self.btn_key.rect().bottomLeft()))

    def offer_save_password(self, tab, username, password):
        if tab.private or not password or not self.config.get("passwords.enabled", True):
            return
        host = tab.current_url().host()
        if not host or host in self.config.get("passwords.never", []):
            return
        try:
            existing = self.passwords.find(host, username)
        except Exception:
            return
        if existing and existing["password"] == password:
            return
        self._pending_pw = (host, username, password)
        verb = "Perbarui" if existing else "Simpan"
        muted = self.palette_colors["muted"]
        self.prompt_icon.setPixmap(icons.pixmap("key", "white", 18))
        self.prompt_icon.setStyleSheet(f"background:{self.palette_colors['accent']};border-radius:17px;")
        self.prompt_lbl.setText(
            f"<b>{verb} password untuk {host}?</b><br>"
            f"<span style='color:{muted}'>{username or '(tanpa username)'} · "
            f"{'•' * min(len(password), 12)} · tersimpan terenkripsi</span>")
        self.promptbar.show()

    def _answer_pw(self, answer):
        self.promptbar.hide()
        pending, self._pending_pw = self._pending_pw, None
        if not pending:
            return
        host, user, pw = pending
        if answer == "save":
            try:
                self.passwords.put(host, user, pw)
                self.flash(f"🔑 Password disimpan untuk {host}")
            except Exception as e:
                self.flash(f"Gagal menyimpan password: {e}")
        elif answer == "never":
            self.config.set("passwords.never", list(self.config.get("passwords.never", [])) + [host])

    def open_passwords(self, search=""):
        try:
            PasswordManager(self, search=search if isinstance(search, str) else "").exec()
        except Exception as e:
            QMessageBox.warning(self, "Password", str(e))

    def open_import(self):
        from .importer import ImportDialog
        ImportDialog(self).exec()
        self.update_urlbar()

    def open_palette(self):
        from .palette import CommandPalette
        p = CommandPalette(self)
        p.show()
        p.edit.setFocus()

    # =========================================================== status
    def flash(self, msg, ms=5000):
        self._status(msg, ms)

    def _link_hovered(self, url):
        if url:
            self._status(url, 3000, link=True)
        elif self._tip_link:                     # kursor keluar dari tautan; pesan biasa tetap tampil
            self.status_tip.hide()

    def _status(self, msg, ms, link=False):
        self._tip_link = link
        lbl, card = self.status_tip, self.card
        width = max(160, min(card.width() - 12, max(card.width() // 2, 420)))
        lbl.setText(lbl.fontMetrics().elidedText(msg, Qt.TextElideMode.ElideMiddle, width - 20))
        lbl.adjustSize()
        lbl.move(6, card.height() - lbl.height() - 6)
        lbl.raise_()
        lbl.show()
        self._status_timer.start(ms)

    def _update_sync_status(self):
        from .config import CLOUD_NAME
        btn = self._side_btns["sync"]
        if not self.sync.enabled():
            btn.setToolTip("Sinkronisasi (belum aktif)")
            return
        mode = self.sync.mode()
        if mode == "cloud":
            label = CLOUD_NAME
        elif mode == "server":
            label = "server"
        else:
            label = "folder"
        btn.setToolTip(f"Sinkronisasi — tersinkron ke {label}")

    def update_stats(self):
        tabs = self.tablist.tabs()
        awake = sum(1 for t in tabs if t.state() == "active")
        self._stats_tabs = f"{len(tabs)} tab · {awake} aktif · {len(tabs) - awake} tidur/beku"
        self._show_stats()
        # pengukuran RAM di thread latar: di thread UI ini membuat jendela tersendat ±0,1 dtk tiap 3 dtk
        if not self._ram_busy and self.side_tools.isVisible() and not self.isMinimized():
            self._ram_busy = True
            threading.Thread(target=self._measure_ram, daemon=True).start()
        self._update_shield()

    def _measure_ram(self):
        ram = 0.0
        try:
            ram = process_tree_rss_mb()
        finally:
            try:
                self._ram_ready.emit(ram)
            except (RuntimeError, TypeError):    # jendela sudah ditutup
                pass

    def _show_ram(self, ram):
        self._ram_busy = False
        self._stats_ram = f"RAM {ram:.0f} MB" if ram > 0 else ""
        self._show_stats()

    def _show_stats(self):
        self.side_tools.setToolTip(" · ".join(x for x in (self._stats_tabs, self._stats_ram) if x))

    # =========================================================== riwayat & sesi
    def _load_history(self):
        """Riwayat: list (url, judul, waktu_unix). Entri lama tanpa waktu diberi waktu 0."""
        try:
            raw = json.loads(HISTORY_FILE.read_text("utf-8"))
            return [(x[0], x[1] if len(x) > 1 else "", int(x[2]) if len(x) > 2 else 0) for x in raw][:5000]
        except (OSError, ValueError, TypeError, IndexError):
            return []

    def _add_history(self, url, title):
        self.history = [(url, title, int(time.time()))] + [h for h in self.history if h[0] != url][:4999]
        self._refresh_completer()

    def _refresh_completer(self):
        urls = [b["url"] for b in self.bookmarks.items]
        seen = set(urls)
        urls += [h[0] for h in self.history if h[0] not in seen]
        self._hist_model.setStringList(urls)

    def import_history(self, entries):
        known = {h[0] for h in self.history}
        new = [(u, t, 0) for u, t in entries if u not in known]
        self.history = (self.history + new)[:5000]
        self._refresh_completer()
        return len(new)

    def import_cookies(self, cookies, container=None):
        """Pasang cookie (dari browser lain) ke cookie store container Default — membawa sesi login."""
        from PySide6.QtCore import QByteArray, QDateTime
        from PySide6.QtNetwork import QNetworkCookie
        from . import profiles as P
        store = self.profiles.get(container or P.DEFAULT).cookieStore()
        store.loadAllCookies()   # pastikan store aktif sebelum menulis
        SS = QNetworkCookie.SameSite
        samesite_map = {-1: SS.Default, 0: SS.None_, 1: SS.Lax, 2: SS.Strict}
        n = 0
        for c in cookies:
            try:
                ck = QNetworkCookie(QByteArray(c["name"].encode()), QByteArray((c["value"] or "").encode()))
                ck.setDomain(c["host"])
                ck.setPath(c["path"] or "/")
                ck.setSecure(bool(c["secure"]))
                ck.setHttpOnly(bool(c["httponly"]))
                try:
                    ck.setSameSitePolicy(samesite_map.get(c.get("samesite", -1), SS.Default))
                except Exception:
                    pass
                if c.get("expires"):
                    ck.setExpirationDate(QDateTime.fromSecsSinceEpoch(int(c["expires"])))
                host = c["host"].lstrip(".")
                origin = QUrl(f"https://{host}{c['path'] or '/'}")
                store.setCookie(ck, origin)
                n += 1
            except Exception:
                continue
        return n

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
            tabs.append({"url": url.toString(), "container": t.container, "title": t.title,
                         "pinned": t.pinned, "workspace": t.workspace})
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
            url = QUrl(t["url"])
            if url.isLocalFile() and url.path().endswith("/newtab.html"):
                url = self.newtab_url()   # mis. dari folder lama sebelum ganti nama
            ws = t.get("workspace") if t.get("workspace") in self.workspaces() else self.workspaces()[0]
            nt = self.new_tab(url, container=container, title=t.get("title"), lazy=True, background=True,
                              workspace=ws)
            nt.pinned = bool(t.get("pinned"))
            created.append(nt)
        cur = min(max(0, data.get("current", 0)), len(created) - 1)
        self.tablist.setCurrentItem(created[cur].item)
        self.apply_tab_filter()
        return True

    # =========================================================== lain-lain
    def open_settings(self):
        SettingsDialog(self).exec()

    def closeEvent(self, e):
        self.save_session()
        try:
            self.sync.sync_now_blocking()
        except Exception:
            pass
        if self.updater.prepared and self.config.get("update.install_on_exit", True) \
                and not getattr(self, "_installing", False):
            self.updater.install_on_exit()
        super().closeEvent(e)

    # =========================================================== update
    def _setup_updater(self):
        u = self.updater = Updater(self.config)
        u.available.connect(self._on_update_available)
        u.ready.connect(self._on_update_ready)
        u.progress.connect(lambda m: self.flash(m, 4000))
        u.failed.connect(lambda m: self.flash("⚠ " + m, 8000))
        u.up_to_date.connect(lambda m: self.flash("✔ " + m, 6000))
        u.restart_required.connect(self._on_update_installed)
        if self.config.get("update.check", True):
            QTimer.singleShot(15_000, u.check)
            self._update_timer = QTimer(self, interval=6 * 3600 * 1000, timeout=u.check)
            self._update_timer.start()

    def _on_update_available(self, info):
        self.update_lbl.setText(f"👑 <b>Raja Browser v{info['version']}</b> tersedia "
                                f"(Anda memakai v{__version__}).")
        can_auto = self.updater.kind in ("windows", "deb", "git")
        self.btn_upd_install.setVisible(True)
        self.btn_upd_install.setText("Mengunduh…" if can_auto and
                                     self.config.get("update.auto_download", True) else
                                     ("Unduh & pasang" if can_auto else "Buka halaman unduhan"))
        self.btn_upd_install.setEnabled(not (can_auto and self.config.get("update.auto_download", True)))
        self.updatebar.show()

    def _on_update_ready(self, info):
        self.btn_upd_install.setEnabled(True)
        self.btn_upd_install.setText("Mulai ulang dan pasang")
        extra = " Akan dipasang otomatis saat Raja Browser ditutup." if \
            self.config.get("update.install_on_exit", True) and self.updater.kind in ("windows", "git") else ""
        self.update_lbl.setText(f"👑 Update <b>v{info['version']}</b> siap dipasang.{extra}")
        self.updatebar.show()

    def install_update(self):
        u = self.updater
        if u.kind in ("portable", "source", "mac") or not u.latest:
            if u.latest:
                self.new_tab(QUrl(u.latest["url"]))
            return
        if not u.prepared:
            self.btn_upd_install.setEnabled(False)
            self.btn_upd_install.setText("Mengunduh…")
            u.download(u.latest)
            return
        self.save_session()
        self._installing = True
        if u.install():
            QApplication.instance().quit()   # installer Windows mengambil alih & menjalankan ulang

    def _on_update_installed(self):
        self._installing = False
        self.update_lbl.setText("✔ Update terpasang. Mulai ulang untuk memakai versi baru.")
        self.btn_upd_install.setText("Mulai ulang sekarang")
        self.btn_upd_install.setEnabled(True)
        try:
            self.btn_upd_install.clicked.disconnect()
        except (RuntimeError, TypeError):
            pass
        self.btn_upd_install.clicked.connect(self._restart)
        self.btn_upd_skip.hide()
        self.updatebar.show()

    def _restart(self):
        self.save_session()
        self.updater.relaunch()
        QApplication.instance().quit()

    def _skip_update(self):
        if self.updater.latest:
            self.config.set("update.skip_version", self.updater.latest["version"])
        self.updatebar.hide()

    def open_about(self):
        AboutDialog(self).exec()
