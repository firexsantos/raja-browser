
(function(){
  if (!/(^|\.)youtube\.com$/.test(location.hostname) || window.__rajaSBinit) return;
  window.__rajaSBinit = true;
  const LABELS = {"sponsor": "sponsor", "selfpromo": "promosi", "interaction": "ajakan subscribe", "intro": "intro", "outro": "penutup", "preview": "cuplikan", "music_offtopic": "bagian non-musik"};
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
      Object.assign(t.style, {position: 'fixed', left: '50%', bottom: '88px', transform: 'translateX(-50%)',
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
