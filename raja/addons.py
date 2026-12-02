"""Fitur bawaan pengganti ekstensi populer — tanpa kode pihak ketiga.

- youtube_adblock : hapus data iklan dari respons pemutar YouTube (seperti uBlock), lewati iklan
                    yang lolos, sembunyikan banner/iklan feed, tutup popup anti-adblock
- sponsorblock    : lewati segmen sponsor/promosi/ajakan subscribe (data dari SponsorBlock API)
- cookie_banners  : tolak/tutup banner persetujuan cookie otomatis
- video_speed     : atur kecepatan video di semua situs (S = lebih lambat, D = lebih cepat, R = normal)

Setiap fitur adalah QWebEngineScript yang dipasang ke profil dan bisa dimatikan di Pengaturan → Fitur.
"""
import hashlib
import json
import threading
import urllib.request

from PySide6.QtCore import QObject, Signal
from PySide6.QtWebEngineCore import QWebEngineScript

MAIN = QWebEngineScript.ScriptWorldId.MainWorld
APP = QWebEngineScript.ScriptWorldId.ApplicationWorld
DEFAULTS = {"youtube_adblock": True, "sponsorblock": True, "cookie_banners": True, "video_speed": True,
            "video_downloader": True}
SB_CATEGORIES = ["sponsor", "selfpromo", "interaction", "intro", "outro", "preview", "music_offtopic"]
SB_LABELS = {"sponsor": "sponsor", "selfpromo": "promosi", "interaction": "ajakan subscribe", "intro": "intro",
             "outro": "penutup", "preview": "cuplikan", "music_offtopic": "bagian non-musik"}

# ------------------------------------------------------------------ YouTube tanpa iklan
YOUTUBE_ADBLOCK = r"""
(function(){
  if (!/(^|\.)youtube(-nocookie)?\.com$/.test(location.hostname) || window.__rajaYT) return;
  window.__rajaYT = true;
  const KEYS = ['adPlacements', 'adSlots', 'playerAds', 'adBreakHeartbeatParams'];
  function prune(o, d) {
    d = d || 0;
    if (!o || typeof o !== 'object' || d > 6) return o;
    for (const k of KEYS) { if (k in o) { try { delete o[k]; } catch (e) {} } }
    if (Array.isArray(o)) { o.forEach(x => prune(x, d + 1)); return o; }
    for (const k of ['playerResponse', 'response', 'contents']) { if (o[k]) prune(o[k], d + 1); }
    return o;
  }
  const jp = JSON.parse;
  JSON.parse = function () { const r = jp.apply(this, arguments); try { prune(r); } catch (e) {} return r; };
  const rj = Response.prototype.json;
  Response.prototype.json = function () {
    return rj.apply(this, arguments).then(r => { try { prune(r); } catch (e) {} return r; });
  };
  let initial;
  try {
    Object.defineProperty(window, 'ytInitialPlayerResponse', {configurable: true,
      get() { return initial; }, set(v) { initial = prune(v); }});
  } catch (e) {}

  const CSS = `ytd-ad-slot-renderer, ytd-in-feed-ad-layout-renderer, ytd-promoted-sparkles-web-renderer,
    ytd-display-ad-renderer, ytd-banner-promo-renderer, ytd-statement-banner-renderer, ytd-companion-slot-renderer,
    ytd-action-companion-ad-renderer, ytd-player-legacy-desktop-watch-ads-renderer, ytd-merch-shelf-renderer,
    ytd-search-pyv-renderer, ytd-promoted-video-renderer, #player-ads, #masthead-ad, .ytp-ad-overlay-container,
    .ytp-ad-message-container, .ytp-suggested-action, ytd-rich-item-renderer:has(ytd-ad-slot-renderer),
    ytd-rich-section-renderer:has(ytd-statement-banner-renderer), ytd-enforcement-message-view-model,
    tp-yt-paper-dialog:has(ytd-enforcement-message-view-model) { display: none !important; }`;
  (function addCss() {
    const root = document.head || document.documentElement;
    if (!root) return setTimeout(addCss, 30);
    const s = document.createElement('style'); s.textContent = CSS; root.appendChild(s);
  })();

  let wasMuted = null;
  setInterval(() => {
    const p = document.querySelector('.html5-video-player');
    if (!p) return;
    const v = p.querySelector('video');
    const ad = p.classList.contains('ad-showing') || p.classList.contains('ad-interrupting');
    if (ad && v) {
      if (wasMuted === null) wasMuted = v.muted;
      v.muted = true;
      if (isFinite(v.duration) && v.duration > 0) v.currentTime = v.duration;
      document.querySelectorAll('.ytp-ad-skip-button, .ytp-ad-skip-button-modern, .ytp-skip-ad-button, ' +
        'button[id^="skip-button"], .ytp-ad-skip-button-container button').forEach(b => b.click());
    } else if (!ad && wasMuted !== null && v) {
      v.muted = wasMuted; wasMuted = null;
    }
    const enf = document.querySelector('ytd-enforcement-message-view-model');
    if (enf) {
      const dlg = enf.closest('tp-yt-paper-dialog'); if (dlg) dlg.remove();
      document.querySelectorAll('tp-yt-iron-overlay-backdrop').forEach(e => e.remove());
      if (v && v.paused) v.play().catch(() => {});
    }
  }, 250);
})();
"""

# ------------------------------------------------------------------ SponsorBlock
SPONSORBLOCK = r"""
(function(){
  if (!/(^|\.)youtube\.com$/.test(location.hostname) || window.__rajaSBinit) return;
  window.__rajaSBinit = true;
  const LABELS = %s;
  let segs = [], vid = null, skipped = new Set();
  function currentId() {
    const u = new URL(location.href);
    if (u.pathname === '/watch') return u.searchParams.get('v');
    const m = u.pathname.match(/^\/(shorts|live)\/([\w-]{6,})/); return m ? m[2] : null;
  }
  function bridge(cb) {
    if (window.__rajaBridge) cb(window.__rajaBridge);
    else (window.__rajaOnBridge = window.__rajaOnBridge || []).push(cb);
  }
  window.__rajaSB = function (id, list) { if (id === vid) { segs = list || []; skipped.clear(); } };
  function toast(text) {
    let t = document.getElementById('raja-sb-toast');
    if (!t) {
      t = document.createElement('div'); t.id = 'raja-sb-toast';
      Object.assign(t.style, {position: 'fixed', left: '50%%', bottom: '88px', transform: 'translateX(-50%%)',
        background: 'rgba(20,16,40,.92)', color: '#fff', padding: '9px 16px', borderRadius: '999px',
        font: '600 13px system-ui,sans-serif', zIndex: 2147483647, boxShadow: '0 6px 24px #0006',
        transition: 'opacity .3s', pointerEvents: 'none'});
      document.documentElement.appendChild(t);
    }
    t.textContent = text; t.style.opacity = '1';
    clearTimeout(t._h); t._h = setTimeout(() => t.style.opacity = '0', 2200);
  }
  setInterval(() => {
    const id = currentId();
    if (id !== vid) { vid = id; segs = []; skipped.clear(); if (id) bridge(b => b.sponsorSegments(id)); }
    const v = document.querySelector('.html5-video-player video') || document.querySelector('video');
    if (!v || !segs.length || v.paused) return;
    for (const s of segs) {
      const [a, b] = s.segment;
      if (v.currentTime >= a && v.currentTime < b - 0.3 && !skipped.has(s.UUID)) {
        skipped.add(s.UUID); v.currentTime = b;
        toast('⏭  Melewati ' + (LABELS[s.category] || s.category) + ' · Raja Browser');
      }
    }
  }, 300);
})();
""" % json.dumps(SB_LABELS)

# ------------------------------------------------------------------ banner cookie
COOKIE_BANNERS = r"""
(function(){
  if (window.__rajaCookie) return; window.__rajaCookie = true;
  const REJECT = ['#onetrust-reject-all-handler', '.ot-pc-refuse-all-handler', '#CybotCookiebotDialogBodyButtonDecline',
    '#CybotCookiebotDialogBodyLevelButtonLevelOptinDeclineAll', '[data-testid="uc-deny-all-button"]',
    '#didomi-notice-disagree-button', '.didomi-continue-without-agreeing', '.fc-cta-do-not-consent',
    'button.sp_choice_type_REJECT_ALL', '.cky-btn-reject', '.cmplz-deny', '.cc-deny', '#tarteaucitronAllDenied2',
    'button[data-cookiebanner="accept_only_essential_button"]', '.osano-cm-denyAll', '#truste-consent-required',
    '.js-reject-cookies', 'button[data-action="reject"]', '[aria-label="Reject all"]', '[aria-label="Tolak semua"]'];
  const HIDE = `#onetrust-banner-sdk, #onetrust-consent-sdk, #CybotCookiebotDialog, #CybotCookiebotDialogBodyUnderlay,
    .cc-window, .cc-banner, #cookie-banner, .cookie-banner, #cookie-notice, .cookie-notice, #cookieConsent,
    .cookie-consent, .cky-consent-container, .cky-overlay, #usercentrics-root, .qc-cmp2-container, #didomi-host,
    .fc-consent-root, [id^="sp_message_container_"], .osano-cm-window, #cmplz-cookiebanner-container,
    .truste_box_overlay, #truste-consent-track, #gdpr-cookie-message, .gdpr-banner, #cookie-law-info-bar,
    .cli-modal-backdrop, #moove_gdpr_cookie_info_bar { display: none !important; }`;
  const WORDS = /^(reject all|reject|decline( all)?|deny( all)?|refuse( all)?|only (necessary|essential)|necessary only|use necessary cookies only|continue without accepting|tolak( semua)?|hanya (yang )?(diperlukan|penting)|tidak setuju|ablehnen|alle ablehnen|refuser|tout refuser|rechazar( todo)?)$/i;
  let done = false;
  function tryReject() {
    if (done) return;
    for (const s of REJECT) {          // tombol "tolak" yang dikenal: klik walau banner sudah disembunyikan
      const b = document.querySelector(s);
      if (b) { b.click(); done = true; return; }
    }
    const scopes = document.querySelectorAll('[id*="cookie" i], [class*="cookie" i], [id*="consent" i], ' +
      '[class*="consent" i], [id*="gdpr" i], [class*="gdpr" i], [aria-label*="cookie" i], form[action*="consent"]');
    for (const sc of scopes) {
      for (const b of sc.querySelectorAll('button, a[role="button"], input[type="submit"], [role="button"]')) {
        const t = (b.innerText || b.value || '').trim();
        if (t && t.length < 50 && WORDS.test(t) && b.offsetParent !== null) { b.click(); done = true; return; }
      }
    }
  }
  function addCss() {
    const root = document.head || document.documentElement;
    if (!root) return;
    const s = document.createElement('style'); s.textContent = HIDE; root.appendChild(s);
  }
  tryReject(); addCss();
  const mo = new MutationObserver(() => tryReject());
  mo.observe(document.documentElement, {childList: true, subtree: true});
  setTimeout(() => mo.disconnect(), 15000);
  // buka kembali gulir yang dikunci banner
  setTimeout(() => { for (const el of [document.documentElement, document.body]) {
    if (el && getComputedStyle(el).overflow === 'hidden' && !document.querySelector('[role="dialog"]:not([hidden])'))
      el.style.setProperty('overflow', 'auto', 'important'); } }, 2500);
})();
"""

# ------------------------------------------------------------------ kecepatan video
VIDEO_SPEED = r"""
(function(){
  if (window.__rajaSpeed) return; window.__rajaSpeed = true;
  const KEY = 'raja-speed:' + location.hostname;
  function typing(e) {
    const el = e.target;
    return el && (el.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName));
  }
  function vids() { return [...document.querySelectorAll('video')].filter(v => v.readyState > 0); }
  function badge(v, rate) {
    let b = document.getElementById('raja-speed-badge');
    if (!b) {
      b = document.createElement('div'); b.id = 'raja-speed-badge';
      Object.assign(b.style, {position: 'fixed', zIndex: 2147483647, background: 'rgba(20,16,40,.88)',
        color: '#ffe29a', font: '700 15px system-ui,sans-serif', padding: '6px 12px', borderRadius: '10px',
        pointerEvents: 'none', transition: 'opacity .25s'});
      document.documentElement.appendChild(b);
    }
    const r = v.getBoundingClientRect();
    b.style.left = (Math.max(r.left, 0) + 14) + 'px'; b.style.top = (Math.max(r.top, 0) + 14) + 'px';
    b.textContent = rate.toFixed(2).replace(/0$/, '') + '×'; b.style.opacity = '1';
    clearTimeout(b._h); b._h = setTimeout(() => b.style.opacity = '0', 1200);
  }
  function setRate(rate) {
    rate = Math.min(16, Math.max(0.1, Math.round(rate * 100) / 100));
    const vs = vids(); if (!vs.length) return;
    vs.forEach(v => v.playbackRate = rate);
    try { localStorage.setItem(KEY, String(rate)); } catch (e) {}
    badge(vs.sort((a, b) => b.clientWidth - a.clientWidth)[0], rate);
  }
  document.addEventListener('keydown', e => {
    if (e.ctrlKey || e.altKey || e.metaKey || typing(e)) return;
    const vs = vids(); if (!vs.length) return;
    const cur = vs[0].playbackRate || 1;
    const k = e.key.toLowerCase();
    if (k === 'd') { setRate(cur + 0.25); e.stopPropagation(); }
    else if (k === 's') { setRate(cur - 0.25); e.stopPropagation(); }
    else if (k === 'r') { setRate(1); e.stopPropagation(); }
  }, true);
  // terapkan kecepatan tersimpan untuk situs ini
  document.addEventListener('play', e => {
    let saved = 1; try { saved = parseFloat(localStorage.getItem(KEY)) || 1; } catch (e2) {}
    if (e.target.tagName === 'VIDEO' && saved !== 1 && e.target.playbackRate === 1) e.target.playbackRate = saved;
  }, true);
  window.__rajaSetSpeed = setRate;
})();
"""


def _script(name, code, world, point, subframes=False):
    s = QWebEngineScript()
    s.setName("raja-addon:" + name)
    s.setSourceCode(code)
    s.setWorldId(world)
    s.setInjectionPoint(point)
    s.setRunsOnSubFrames(subframes)
    return s


def enabled(config, key):
    return bool(config.get(f"addons.{key}", DEFAULTS.get(key, True)))


def install(profile, config):
    """Pasang ulang skrip fitur bawaan sesuai pengaturan."""
    col = profile.scripts()
    for s in [x for x in col.toList() if x.name().startswith("raja-addon:")]:
        col.remove(s)
    P = QWebEngineScript.InjectionPoint
    if enabled(config, "youtube_adblock"):
        col.insert(_script("youtube", YOUTUBE_ADBLOCK, MAIN, P.DocumentCreation))
    if enabled(config, "sponsorblock"):
        col.insert(_script("sponsorblock", SPONSORBLOCK, APP, P.DocumentReady))
    if enabled(config, "cookie_banners"):
        col.insert(_script("cookies", COOKIE_BANNERS, APP, P.DocumentReady, subframes=True))
    if enabled(config, "video_speed"):
        col.insert(_script("speed", VIDEO_SPEED, APP, P.DocumentReady))
    if config.get("devtools.json_viewer", True):
        from .devtools import json_viewer_script
        col.insert(json_viewer_script())


class SponsorBlock(QObject):
    """Ambil segmen SponsorBlock secara privat: hanya 4 karakter awal hash ID video yang dikirim."""
    _got = Signal(object, str, list)

    def __init__(self):
        super().__init__()
        self._got.connect(self._deliver)
        self._cache = {}

    def request(self, tab, video_id):
        if video_id in self._cache:
            self._deliver(tab, video_id, self._cache[video_id])
            return
        threading.Thread(target=self._fetch, args=(tab, video_id), daemon=True).start()

    def _fetch(self, tab, video_id):
        prefix = hashlib.sha256(video_id.encode()).hexdigest()[:4]
        url = (f"https://sponsor.ajay.app/api/skipSegments/{prefix}?categories="
               + urllib.request.quote(json.dumps(SB_CATEGORIES)))
        segs = []
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "RajaBrowser"})
            with urllib.request.urlopen(req, timeout=10) as r:
                for item in json.loads(r.read().decode()):
                    if item.get("videoID") == video_id:
                        segs = [s for s in item.get("segments", []) if s.get("actionType", "skip") == "skip"]
        except Exception:
            segs = []
        self._cache[video_id] = segs
        self._got.emit(tab, video_id, segs)

    def _deliver(self, tab, video_id, segs):
        if tab is None or tab.view is None:
            return
        tab.view.page().runJavaScript(
            "window.__rajaSB && window.__rajaSB(%s, %s)" % (json.dumps(video_id), json.dumps(segs)), APP)
