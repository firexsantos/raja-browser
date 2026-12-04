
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
