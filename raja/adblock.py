"""Pemblokir iklan & pelacak tingkat jaringan (gaya uBlock / Firefox ETP)."""
import re
import threading
import time
import urllib.request
from urllib.parse import parse_qsl, urlencode

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtWebEngineCore import QWebEngineUrlRequestInfo, QWebEngineUrlRequestInterceptor

from .config import DATA_DIR

CACHE_DIR = DATA_DIR / "adblock"

# Daftar bawaan supaya tetap bekerja sebelum daftar besar terunduh.
BUILTIN = {
    "doubleclick.net", "googlesyndication.com", "googleadservices.com",
    "google-analytics.com", "googletagmanager.com", "googletagservices.com",
    "adservice.google.com", "pagead2.googlesyndication.com", "analytics.google.com",
    "facebook.net", "connect.facebook.net", "pixel.facebook.com",
    "scorecardresearch.com", "quantserve.com", "taboola.com", "outbrain.com",
    "criteo.com", "criteo.net", "adnxs.com", "rubiconproject.com", "pubmatic.com",
    "openx.net", "amazon-adsystem.com", "hotjar.com", "mixpanel.com",
    "segment.io", "segment.com", "fullstory.com", "mouseflow.com", "crazyegg.com",
    "adsrvr.org", "moatads.com", "yieldmo.com", "zedo.com", "propellerads.com",
    "popads.net", "popcash.net", "adcash.com", "mgid.com", "revcontent.com",
    "bat.bing.com", "ads.linkedin.com", "analytics.tiktok.com", "ads-twitter.com",
    "static.ads-twitter.com", "branch.io", "app-measurement.com", "clarity.ms",
}

TRACKING_PARAMS = re.compile(
    r"^(utm_\w+|fbclid|gclid|dclid|gbraid|wbraid|msclkid|mc_cid|mc_eid|yclid|"
    r"igshid|_hsenc|_hsmi|mkt_tok|oly_anon_id|oly_enc_id|vero_id|rb_clickid|s_cid)$",
    re.I,
)

_HOSTS_LINE = re.compile(r"^(?:0\.0\.0\.0|127\.0\.0\.1)\s+([a-z0-9.\-_]+)", re.I)
_ABP_DOMAIN = re.compile(r"^\|\|([a-z0-9.\-_]+)\^(?:\$third-party)?$", re.I)
_PLAIN = re.compile(r"^([a-z0-9\-_]+\.)+[a-z]{2,}$", re.I)


def parse_list(text):
    out = set()
    for line in text.splitlines():
        line = line.strip()
        if not line or line[0] in "#!":
            continue
        m = _HOSTS_LINE.match(line) or _ABP_DOMAIN.match(line)
        if m:
            d = m.group(1).lower()
        elif _PLAIN.match(line):
            d = line.lower()
        else:
            continue
        if d not in ("localhost", "localhost.localdomain", "0.0.0.0", "broadcasthost"):
            out.add(d)
    return out


class AdBlocker(QWebEngineUrlRequestInterceptor):
    def __init__(self, config):
        super().__init__()
        self.config = config
        self.domains = set(BUILTIN)
        self.blocked = {}  # host halaman -> jumlah diblokir
        self.notifier = _Notifier()
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        # parsing daftar besar (ratusan ribu domain) dilakukan di thread latar supaya start-up cepat;
        # sampai selesai, interceptor memakai BUILTIN. Pemblokiran penuh aktif begitu daftar siap.
        threading.Thread(target=self._load_cache, daemon=True).start()
        self.maybe_update()

    # ---------- daftar ----------
    def _load_cache(self):
        domains = set(BUILTIN)
        for f in CACHE_DIR.glob("*.txt"):
            try:
                domains |= parse_list(f.read_text("utf-8", "ignore"))
            except OSError:
                pass
        self.domains = domains   # penggantian atomik; interceptRequest aman membaca set lama lalu baru

    def maybe_update(self, force=False):
        days = self.config.get("adblock.update_days", 7)
        files = list(CACHE_DIR.glob("*.txt"))
        stale = not files or any(time.time() - f.stat().st_mtime > days * 86400 for f in files)
        if force or stale:
            threading.Thread(target=self._download_all, daemon=True).start()

    def _download_all(self):
        ok = 0
        for i, url in enumerate(self.config.get("adblock.lists", [])):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=30) as r:
                    text = r.read().decode("utf-8", "ignore")
                (CACHE_DIR / f"list{i}.txt").write_text(text, "utf-8")
                ok += 1
            except Exception:
                continue
        self._load_cache()
        self.notifier.updated.emit(len(self.domains), ok)

    # ---------- pemeriksaan ----------
    def is_blocked_host(self, host):
        parts = host.split(".")
        domains = self.domains
        for i in range(len(parts) - 1):
            if ".".join(parts[i:]) in domains:
                return True
        return False

    def is_allowlisted(self, host):
        allow = self.config.get("adblock.allowlist", [])
        return any(host == a or host.endswith("." + a) for a in allow)

    def interceptRequest(self, info):
        cfg = self.config
        if cfg.get("privacy.do_not_track", True):
            info.setHttpHeader(b"DNT", b"1")
            info.setHttpHeader(b"Sec-GPC", b"1")

        url = info.requestUrl()
        rtype = info.resourceType()
        is_main = rtype == QWebEngineUrlRequestInfo.ResourceType.ResourceTypeMainFrame

        if is_main and cfg.get("privacy.strip_tracking_params", True) and url.hasQuery():
            pairs = parse_qsl(url.query(QUrl.ComponentFormattingOption.FullyEncoded),
                              keep_blank_values=True)
            kept = [(k, v) for k, v in pairs if not TRACKING_PARAMS.match(k)]
            if len(kept) != len(pairs):
                new = QUrl(url)
                new.setQuery(urlencode(kept) if kept else None)
                info.redirect(new)
                return

        if is_main or not cfg.get("adblock.enabled", True):
            return
        page_host = info.firstPartyUrl().host().lower()
        if page_host and self.is_allowlisted(page_host):
            return
        host = url.host().lower()
        if host and self.is_blocked_host(host) and not (
            page_host and (host == page_host or page_host.endswith("." + host))
        ):
            info.block(True)
            self.blocked[page_host] = self.blocked.get(page_host, 0) + 1

    def count_for(self, host):
        return self.blocked.get(host.lower(), 0)

    def reset_count(self, host):
        self.blocked.pop(host.lower(), None)


class _Notifier(QObject):
    updated = Signal(int, int)
