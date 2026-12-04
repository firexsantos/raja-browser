(function(){
  if (window.__rajaForms || typeof __rajaPw === 'undefined') return;
  window.__rajaForms = true;
  function visible(e){ return !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length); }
  function pwFields(){ return [...document.querySelectorAll('input[type=password]')].filter(visible); }
  function userFieldFor(pw){
    const scope = pw.form || document;
    const inputs = [...scope.querySelectorAll('input')].filter(i => visible(i) && /^(text|email|tel|)$/i.test(i.type));
    let best = null;
    for (const i of inputs){ if (i.compareDocumentPosition(pw) & Node.DOCUMENT_POSITION_FOLLOWING) best = i; }
    return best || inputs[0] || null;
  }
  function send(o){ try { __rajaPw.postMessage(JSON.stringify(o)); } catch (e) {} }
  let lastSent = '';
  function report(){
    const pw = pwFields().find(p => p.value);
    if (!pw) return;
    const u = userFieldFor(pw);
    const key = (u ? u.value : '') + '\u0000' + pw.value;
    if (key === lastSent) return; lastSent = key;
    send({t: 'submit', u: u ? u.value : '', p: pw.value});
  }
  document.addEventListener('submit', report, true);
  document.addEventListener('click', e => {
    if (e.target.closest && e.target.closest('button, input[type=submit], [role=button]')) report();
  }, true);
  document.addEventListener('keydown', e => {
    if (e.key === 'Enter' && e.target && e.target.tagName === 'INPUT') report();
  }, true);
  document.addEventListener('focusin', e => {
    const el = e.target;
    if (!el || el.tagName !== 'INPUT') return;
    const pws = pwFields(); if (!pws.length) return;
    const isPw = el.type === 'password';
    const isUser = !isPw && pws.some(p => userFieldFor(p) === el);
    if (!isPw && !isUser) return;
    const formText = ((el.form && el.form.innerText) || '').slice(0, 2000);
    const isNew = isPw && (el.autocomplete === 'new-password' || pws.length >= 2 ||
      /regist|signup|sign-up|daftar|create.?account|buat.?akun/i.test(location.href + ' ' + formText));
    send({t: 'focus', isNew: isNew});
  }, true);
})();
