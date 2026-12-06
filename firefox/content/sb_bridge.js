// Jembatan untuk sponsorblock.js (skrip yang sama dengan Raja Browser Android): ambil segmen lewat latar belakang.
window.__rajaBridge = {
  sponsorSegments(id) {
    browser.runtime.sendMessage({ t: "sb", id }).then(list => { if (window.__rajaSB) window.__rajaSB(id, list || []); }).catch(() => {});
  }
};
