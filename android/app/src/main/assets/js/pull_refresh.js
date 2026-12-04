(function(){
  // Lapor ke Raja Browser: apakah area yang disentuh sudah di paling atas (boleh tarik-untuk-muat-ulang)?
  if (window.__rajaPTR || typeof __rajaPtr === 'undefined') return;
  window.__rajaPTR = true;
  function atTop(el){
    for (let e = el; e && e.nodeType === 1 && e !== document.documentElement && e !== document.body; e = e.parentElement) {
      const s = getComputedStyle(e);
      if (/(auto|scroll)/.test(s.overflowY) && e.scrollHeight > e.clientHeight + 1) {
        if (e.scrollTop > 0) return false;
        if (/(contain|none)/.test(s.overscrollBehaviorY)) return false;   // situs menolak tarik-muat-ulang
      }
    }
    const se = document.scrollingElement || document.documentElement;
    if (/(contain|none)/.test(getComputedStyle(se).overscrollBehaviorY || '')) return false;
    return se.scrollTop <= 0;
  }
  let last = null;
  function send(v){ if (v !== last) { last = v; try { __rajaPtr.postMessage(v ? '1' : '0'); } catch (e) {} } }
  document.addEventListener('touchstart', e => send(atTop(e.target)), {passive: true, capture: true});
  document.addEventListener('scroll', e => send(atTop(e.target && e.target.nodeType === 1 ? e.target : document.body)), {passive: true, capture: true});
  // elemen yang menangani geser sendiri (peta, galeri, game) memanggil preventDefault
  document.addEventListener('touchmove', e => { if (e.defaultPrevented) send(false); }, {passive: true});
  send(atTop(document.body || document.documentElement));
})();
