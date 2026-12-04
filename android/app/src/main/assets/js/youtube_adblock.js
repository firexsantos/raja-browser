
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
