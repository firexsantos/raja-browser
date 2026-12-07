"""Konfigurasi dinamis: settings.json dipantau dan perubahan diterapkan langsung."""
import copy
import json
import shutil
from pathlib import Path

from PySide6.QtCore import QObject, QFileSystemWatcher, Signal

APP_NAME = "Raja Browser"
APP_ID = "raja-browser"

# ====================================================================================
# Raja Cloud — layanan backup & sinkronisasi resmi Anda (server di VPS sendiri).
# Isi CLOUD_SERVER dengan alamat server Anda (yang dipasang dari folder server/),
# contoh: "https://sync.raja-browser.com". Biarkan kosong untuk menyembunyikan
# tawaran "Raja Cloud" (pengguna tetap bisa pakai server/folder sendiri).
CLOUD_NAME = "Raja Cloud"
CLOUD_SERVER = ""
CLOUD_INVITE = ""   # kode undangan server Anda, bila pendaftaran dibatasi
# ====================================================================================
CONFIG_DIR = Path.home() / ".config" / APP_ID
DATA_DIR = Path.home() / ".local" / "share" / APP_ID

# Nama lama (sebelum berganti nama menjadi Raja Browser) — dipindahkan otomatis.
_OLD_DIRS = [(Path.home() / ".config" / "fusi", CONFIG_DIR),
             (Path.home() / ".local" / "share" / "fusi", DATA_DIR)]


def migrate_old_dirs():
    """Pindahkan data dari ~/.config/fusi dan ~/.local/share/fusi ke folder baru (sekali saja)."""
    for old, new in _OLD_DIRS:
        if old.is_dir() and not new.exists():
            new.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(old), str(new))
SETTINGS_FILE = CONFIG_DIR / "settings.json"
USERSCRIPTS_DIR = CONFIG_DIR / "userscripts"
USERSTYLES_DIR = CONFIG_DIR / "userstyles"

DEFAULTS = {
    "homepage": "newtab",
    "search_engine": "Google",
    "search_engines": {
        "Google": "https://www.google.com/search?q={}",
        "DuckDuckGo": "https://duckduckgo.com/?q={}",
        "Brave": "https://search.brave.com/search?q={}",
        "Bing": "https://www.bing.com/search?q={}",
        "Startpage": "https://www.startpage.com/do/search?q={}",
    },
    "theme": {"mode": "dark", "accent": "#7c5cff", "force_dark_web": False},
    "tabs": {
        "vertical": True,
        "sidebar_width": 230,
        "freeze_after_minutes": 3,
        "sleep_after_minutes": 15,
        "restore_session": True,
    },
    "adblock": {
        "enabled": True,
        "lists": [
            "https://raw.githubusercontent.com/StevenBlack/hosts/master/hosts",
            "https://easylist.to/easylist/easyprivacy.txt",
        ],
        "update_days": 7,
        "allowlist": [],
    },
    "privacy": {
        "user_agent": "auto",
        "dns": "system",
        "dns_custom": "",
        "block_third_party_cookies": True,
        "do_not_track": True,
        "strip_tracking_params": True,
    },
    "containers": {
        "Pribadi": "#4caf50",
        "Kerja": "#2196f3",
        "Belanja": "#ff9800",
        "Bank": "#f44336",
    },
    # Asisten Raja (AI yang menjalankan perintah browser, API berformat OpenAI). Kunci API disimpan terpisah
    # di DATA_DIR/assistant-key, bukan di sini.
    "assistant": {"provider": "DeepSeek", "base_url": "https://api.deepseek.com", "model": "deepseek-chat"},
    "ai": {
        "default": "Claude",
        "panel_width": 440,
        # True: panel AI memakai profil utama → login Claude/ChatGPT/Gemini di tab biasa ikut terbawa.
        # False: profil terpisah khusus panel (login sendiri).
        "shared_login": True,
        "providers": {
            "Claude": "https://claude.ai/new",
            "ChatGPT": "https://chatgpt.com/",
            "Gemini": "https://gemini.google.com/app",
        },
        "max_context_chars": 15000,
        "prompt_template": "Berikut konteks dari halaman yang sedang saya buka.\n"
        "Judul: {title}\nURL: {url}\n\n\"\"\"\n{content}\n\"\"\"\n\n",
    },
    "bookmarks": {"show_bar": True},
    "downloads": {"directory": "", "ask_location": False},
    "passwords": {"enabled": True, "autofill": True, "never": [], "generate_length": 20,
                  "suggest_related": False},
    "devtools": {"dock": "bottom", "json_viewer": True},
    "addons": {"youtube_adblock": True, "sponsorblock": True, "cookie_banners": True, "video_speed": True,
               "video_downloader": True, "whatsapp_privacy": True, "h264_fallback": True},
    "whatsapp_privacy": {"messages": True, "previews": True, "names": False, "photos": True, "media": True,
                         "input": False, "blur": 7},
    "workspaces": {"list": ["Umum"], "current": "Umum", "always_show": False},
    "translate": {"target": "id"},
    "sync": {"enabled": False, "folder": "", "interval_min": 10,
             "items": {"bookmarks": True, "passwords": True, "settings": True, "history": False}},
    "onboarding_done": False,
    "update": {"check": True, "auto_download": True, "install_on_exit": True,
               "repo": "", "skip_version": ""},
    "performance": {
        # Diterapkan saat start-up. --process-per-site menghemat RAM untuk
        # banyak tab dari situs yang sama.
        "chromium_flags": "--process-per-site --enable-gpu-rasterization",
        "remote_debugging_port": 0,
    },
    "shortcuts": {
        "new_tab": "Ctrl+T",
        "new_private_tab": "Ctrl+Shift+N",
        "close_tab": "Ctrl+W",
        "reopen_tab": "Ctrl+Shift+T",
        "next_tab": "Ctrl+Tab",
        "prev_tab": "Ctrl+Shift+Tab",
        "focus_url": "Ctrl+L",
        "reload": "Ctrl+R",
        "back": "Alt+Left",
        "forward": "Alt+Right",
        "find": "Ctrl+F",
        "zoom_in": "Ctrl+=",
        "zoom_out": "Ctrl+-",
        "zoom_reset": "Ctrl+0",
        "devtools": "F12",
        "devtools_alt": "Ctrl+Shift+I",
        "inspect": "Ctrl+Shift+C",
        "console": "Ctrl+Shift+J",
        "network": "",
        "view_source": "Ctrl+U",
        "responsive": "Ctrl+Shift+M",
        "hard_reload": "Ctrl+Shift+R",
        "hard_reload_alt": "Ctrl+F5",
        "toggle_js": "",
        "toggle_cache": "",
        "reader": "Ctrl+Alt+R",
        "ai_panel": "Ctrl+Shift+A",
        "ai_send_page": "Ctrl+Shift+S",
        "fullscreen": "F11",
        "settings": "Ctrl+,",
        "toggle_sidebar": "Ctrl+B",
        "home": "Alt+Home",
        "command_palette": "Ctrl+K",
        "bookmark_page": "Ctrl+D",
        "bookmarks_bar": "Ctrl+Shift+B",
        "bookmarks": "Ctrl+Shift+O",
        "downloads": "Ctrl+J",
        "autofill": "Ctrl+Shift+L",
        "passwords": "",
        "import": "",
        "about": "",
        "history": "Ctrl+H",
        "clear_data": "Ctrl+Shift+Delete",
        "save_pdf": "Ctrl+S",
        "print": "Ctrl+P",
        "screenshot": "Ctrl+Shift+X",
        "screenshot_full": "Ctrl+Alt+S",
        "download_video": "Ctrl+Shift+D",
        "split_view": "Ctrl+Shift+E",
        "tab_search": "Ctrl+Shift+F",
        "pin_tab": "",
        "wa_privacy": "",
        "translate": "",
        "mini_player": "",
        "new_workspace": "",
        "next_workspace": "",
        "generate_password": "",
        "sync": "",
    },
}


def _merge(base, override):
    out = copy.deepcopy(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict) and k not in (
            "search_engines", "containers", "providers", "shortcuts_custom"
        ):
            out[k] = _merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def load_raw():
    """Baca konfigurasi tanpa Qt (dipakai sebelum QApplication dibuat)."""
    migrate_old_dirs()
    try:
        return _merge(DEFAULTS, json.loads(SETTINGS_FILE.read_text("utf-8")))
    except (OSError, ValueError):
        return copy.deepcopy(DEFAULTS)


class Config(QObject):
    changed = Signal()

    def _migrate_search_default(self):
        """Sekali saja: mesin pencari bawaan berganti dari DuckDuckGo ke Google (v0.9.9).
        Hanya yang masih DuckDuckGo (bawaan lama) yang dipindah; pilihan lain tidak diubah."""
        if self.data.get("_search_default") == "google":
            return
        if self.data.get("search_engine") == "DuckDuckGo":
            self.data["search_engine"] = "Google"
        self.data["_search_default"] = "google"
        self.save()
    userscripts_changed = Signal()

    def __init__(self):
        super().__init__()
        migrate_old_dirs()
        for d in (CONFIG_DIR, DATA_DIR, USERSCRIPTS_DIR, USERSTYLES_DIR):
            d.mkdir(parents=True, exist_ok=True)
        if not SETTINGS_FILE.exists():
            self.data = copy.deepcopy(DEFAULTS)
            self.save()
        else:
            self.data = load_raw()
            self._migrate_search_default()
        self._watcher = QFileSystemWatcher(self)
        self._watcher.addPath(str(SETTINGS_FILE))
        self._watcher.addPaths([str(USERSCRIPTS_DIR), str(USERSTYLES_DIR)])
        self._watcher.fileChanged.connect(self._on_file_changed)
        self._watcher.directoryChanged.connect(lambda _: self.userscripts_changed.emit())
        self._last_written = None

    # akses ringkas: cfg["tabs"]["vertical"] atau cfg.get("tabs.vertical")
    def __getitem__(self, key):
        return self.data[key]

    def get(self, dotted, default=None):
        cur = self.data
        for part in dotted.split("."):
            if not isinstance(cur, dict) or part not in cur:
                return default
            cur = cur[part]
        return cur

    def set(self, dotted, value, save=True):
        parts = dotted.split(".")
        cur = self.data
        for part in parts[:-1]:
            cur = cur.setdefault(part, {})
        cur[parts[-1]] = value
        if save:
            self.save()
            self.changed.emit()

    def replace(self, data):
        self.data = _merge(DEFAULTS, data)
        self.save()
        self.changed.emit()

    def save(self):
        text = json.dumps(self.data, indent=2, ensure_ascii=False)
        self._last_written = text
        tmp = SETTINGS_FILE.with_suffix(".tmp")
        tmp.write_text(text, "utf-8")
        tmp.replace(SETTINGS_FILE)

    def search_url(self, query):
        from urllib.parse import quote_plus
        engines = self.data["search_engines"]
        tpl = engines.get(self.data["search_engine"]) or next(iter(engines.values()))
        return tpl.replace("{}", quote_plus(query))

    def _on_file_changed(self, path):
        # penyimpanan atomik menghapus watch; pasang lagi
        if str(SETTINGS_FILE) not in self._watcher.files() and SETTINGS_FILE.exists():
            self._watcher.addPath(str(SETTINGS_FILE))
        try:
            text = SETTINGS_FILE.read_text("utf-8")
        except OSError:
            return
        if text == self._last_written:
            return
        try:
            self.data = _merge(DEFAULTS, json.loads(text))
        except ValueError:
            return  # file sedang diedit / JSON belum valid
        self._last_written = text
        self.changed.emit()
