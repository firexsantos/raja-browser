// Contoh userscript: salin ke ~/.config/raja-browser/userscripts/ — berjalan di setiap halaman
(() => {
  const sel = '#onetrust-banner-sdk, .cc-window, #cookie-banner, [aria-label*="cookie" i][role="dialog"]';
  const kill = () => document.querySelectorAll(sel).forEach(e => e.remove());
  kill(); new MutationObserver(kill).observe(document.documentElement, {childList: true, subtree: true});
})();
