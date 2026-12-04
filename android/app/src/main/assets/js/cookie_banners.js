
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
