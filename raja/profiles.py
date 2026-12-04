"""Container tabs: setiap container = profil Chromium terpisah (cookie, login, cache).

Mirip Firefox Multi-Account Containers. Ada juga container khusus:
  - "Default" : profil utama
  - "Privat"  : off-the-record, tidak menyimpan apa pun ke disk
  - "__ai__"  : profil panel AI (login Claude/ChatGPT/Gemini tersimpan)
"""
import json
import re

from PySide6.QtCore import QObject, Signal
from PySide6.QtWebEngineCore import QWebEngineProfile, QWebEngineScript, QWebEngineSettings

from .config import DATA_DIR, USERSCRIPTS_DIR, USERSTYLES_DIR

WIPE_FILE = DATA_DIR / "wipe-site-data.json"
SITE_DATA_DIRS = ("Local Storage", "Session Storage", "IndexedDB", "Service Worker", "File System",
                  "WebStorage", "databases", "shared_proto_db", "blob_storage")

DEFAULT = "Default"
PRIVATE = "Privat"
AI = "__ai__"


def _slug(name):
    return re.sub(r"[^a-zA-Z0-9_-]+", "_", name).strip("_").lower() or "x"


def clean_user_agent(ua):
    # Beberapa situs (mis. login Google) menolak "QtWebEngine" di User-Agent.
    return re.sub(r"\s*QtWebEngine/\S+", "", ua)


# User-Agent Firefox terkini untuk "mode kompatibilitas login" (Google/Microsoft sering
# memblokir browser tertanam berbasis Chromium, tetapi mengizinkan Firefox).
_FF_VER = "140.0"


def _firefox_ua():
    import sys
    if sys.platform.startswith("win"):
        plat = "Windows NT 10.0; Win64; x64"
    elif sys.platform == "darwin":
        plat = "Macintosh; Intel Mac OS X 10.15"
    else:
        plat = "X11; Linux x86_64"
    return f"Mozilla/5.0 ({plat}; rv:{_FF_VER}) Gecko/20100101 Firefox/{_FF_VER}"


def resolve_user_agent(config, default_ua):
    choice = (config.get("privacy.user_agent") or "auto").strip()
    if choice in ("", "auto", "default", "chrome"):
        return clean_user_agent(default_ua), False
    if choice == "firefox":
        return _firefox_ua(), True
    # string kustom dari pengguna
    return choice, "firefox" in choice.lower()


# Saat UA dipalsukan jadi Firefox, sembunyikan jejak Chromium di JavaScript agar konsisten.
_UA_SPOOF_JS = """(function(){
  try { Object.defineProperty(Navigator.prototype, 'userAgentData', {get:()=>undefined, configurable:true}); } catch(e){}
  try { Object.defineProperty(navigator, 'vendor', {get:()=>'', configurable:true}); } catch(e){}
})();"""


class ProfileManager(QObject):
    profile_created = Signal(object)

    def __init__(self, config, adblocker, parent=None):
        super().__init__(parent)
        self.config = config
        self.adblocker = adblocker
        self._profiles = {}
        config.changed.connect(self.apply_settings)
        config.userscripts_changed.connect(self.reload_userscripts)

    def color(self, name):
        if name == PRIVATE:
            return "#9c27b0"
        return self.config["containers"].get(name)

    def names(self):
        return [DEFAULT, *self.config["containers"].keys(), PRIVATE]

    def get(self, name=None):
        name = name or DEFAULT
        if name in self._profiles:
            return self._profiles[name]
        if name == PRIVATE:
            p = QWebEngineProfile(self)  # off-the-record
        else:
            storage = "default" if name == DEFAULT else ("ai" if name == AI else "c_" + _slug(name))
            p = QWebEngineProfile(storage, self)
            base = DATA_DIR / "profiles" / storage
            self._wipe_if_scheduled(name, base / "storage")
            p.setPersistentStoragePath(str(base / "storage"))
            p.setCachePath(str(base / "cache"))
            p.setPersistentCookiesPolicy(
                QWebEngineProfile.PersistentCookiesPolicy.AllowPersistentCookies)
            p.setHttpCacheType(QWebEngineProfile.HttpCacheType.DiskHttpCache)
            p.setHttpCacheMaximumSize(256 * 1024 * 1024)
        if not getattr(self, "_default_ua", None):
            self._default_ua = clean_user_agent(p.httpUserAgent())   # UA Chrome asli, disimpan sekali
        ua, spoof = resolve_user_agent(self.config, self._default_ua)
        p.setHttpUserAgent(ua)
        self._apply_ua_spoof(p, spoof)
        p.setHttpAcceptLanguage("id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7")
        p.setSpellCheckEnabled(False)
        if name != AI:
            # Panel AI tidak diberi pemblokir supaya alur login tidak rusak.
            p.setUrlRequestInterceptor(self.adblocker)
        s = p.settings()
        A = QWebEngineSettings.WebAttribute
        for attr, val in [
            (A.FullScreenSupportEnabled, True),
            (A.ScrollAnimatorEnabled, True),
            (A.PluginsEnabled, True),          # penampil PDF bawaan
            (A.PdfViewerEnabled, True),
            (A.DnsPrefetchEnabled, True),
            (A.LocalStorageEnabled, True),
            (A.ScreenCaptureEnabled, True),
            (A.PlaybackRequiresUserGesture, True),  # cegah video autoplay bersuara
            (A.FocusOnNavigationEnabled, True),
        ]:
            s.setAttribute(attr, val)
        self._profiles[name] = p
        self._apply_one(name, p)
        self._install_userscripts(p)
        if name != AI:
            from .passwords import form_script
            p.scripts().insert(form_script())
            from . import addons
            addons.install(p, self.config)
        self.profile_created.emit(p)
        return p

    @staticmethod
    def schedule_wipe(names):
        try:
            cur = set(json.loads(WIPE_FILE.read_text("utf-8")))
        except (OSError, ValueError):
            cur = set()
        WIPE_FILE.write_text(json.dumps(sorted(cur | set(names))), "utf-8")

    @staticmethod
    def _wipe_if_scheduled(name, storage):
        try:
            names = set(json.loads(WIPE_FILE.read_text("utf-8")))
        except (OSError, ValueError):
            return
        if name not in names:
            return
        import shutil
        for d in SITE_DATA_DIRS:
            shutil.rmtree(storage / d, ignore_errors=True)
        names.discard(name)
        WIPE_FILE.write_text(json.dumps(sorted(names)), "utf-8")

    def all(self):
        return dict(self._profiles)

    # ---------- pengaturan dinamis ----------
    def apply_settings(self):
        from . import addons
        for name, p in self._profiles.items():
            self._apply_one(name, p)
            if name != AI:
                addons.install(p, self.config)

    def _apply_ua_spoof(self, p, spoof):
        from PySide6.QtWebEngineCore import QWebEngineScript
        col = p.scripts()
        for sc in [x for x in col.toList() if x.name() == "raja-ua-spoof"]:
            col.remove(sc)
        if spoof:
            sc = QWebEngineScript()
            sc.setName("raja-ua-spoof")
            sc.setSourceCode(_UA_SPOOF_JS)
            sc.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
            sc.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
            sc.setRunsOnSubFrames(True)
            col.insert(sc)

    def _apply_one(self, name, p):
        ua, spoof = resolve_user_agent(self.config, getattr(self, "_default_ua", "") or p.httpUserAgent())
        if p.httpUserAgent() != ua:
            p.setHttpUserAgent(ua)
            self._apply_ua_spoof(p, spoof)
        dark = bool(self.config.get("theme.force_dark_web", False))
        p.settings().setAttribute(QWebEngineSettings.WebAttribute.ForceDarkMode, dark)
        block3p = self.config.get("privacy.block_third_party_cookies", True) and name != AI
        store = p.cookieStore()
        if block3p:
            store.setCookieFilter(lambda req: not req.thirdParty)
        else:
            store.setCookieFilter(lambda req: True)

    # ---------- userscript & userstyle (gaya Greasemonkey/Stylus) ----------
    def reload_userscripts(self):
        for p in self._profiles.values():
            self._install_userscripts(p)

    def _install_userscripts(self, p):
        scripts = p.scripts()
        for s in [x for x in scripts.toList() if x.name().startswith("raja-user")]:
            scripts.remove(s)
        items = []
        for f in sorted(USERSCRIPTS_DIR.glob("*.js")):
            try:
                items.append((f.name, f.read_text("utf-8")))
            except OSError:
                pass
        for f in sorted(USERSTYLES_DIR.glob("*.css")):
            try:
                css = f.read_text("utf-8")
            except OSError:
                continue
            items.append((f.name, (
                "(function(){const s=document.createElement('style');s.dataset.raja=%s;"
                "s.textContent=%s;(document.head||document.documentElement).appendChild(s);})();"
            ) % (json.dumps(f.name), json.dumps(css))))
        for fname, code in items:
            sc = QWebEngineScript()
            sc.setName("raja-user:" + fname)
            sc.setSourceCode(code)
            sc.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentReady)
            sc.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
            sc.setRunsOnSubFrames(False)
            scripts.insert(sc)
