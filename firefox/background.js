/* Raja: Blokir Iklan & Privasi (ekstensi Firefox) — latar belakang.
 * Pemblokir memakai declarativeNetRequest (aturan statis dari daftar domain Raja), jadi tidak perlu
 * membaca setiap permintaan di JavaScript. Skrip konten didaftarkan sesuai pengaturan. */
const DEF = { adblock: true, ytAdblock: true, sponsorBlock: true, cookieBanners: true, videoSpeed: true, theme: true };
const RULESETS = (browser.runtime.getManifest().declarative_net_request?.rule_resources || []).map(r => r.id);
const SB_CATS = ["sponsor", "selfpromo", "interaction", "intro", "outro", "preview", "music_offtopic"];

// ---------------------------------------------------------------- tema
const THEME = {
  colors: {
    frame: "#1E1347", frame_inactive: "#1A1040", tab_background_text: "#E9E3FF",
    tab_selected: "#3A2A7A", tab_text: "#FFFFFF", tab_line: "#E6C46E", tab_loading: "#E6C46E",
    toolbar: "#3A2A7A", toolbar_text: "#FFFFFF", toolbar_field: "#2A1C5E", toolbar_field_text: "#FFFFFF",
    toolbar_field_focus: "#1E1347", toolbar_field_border_focus: "#E6C46E", toolbar_bottom_separator: "#1E1347",
    popup: "#2A1C5E", popup_text: "#FFFFFF", popup_highlight: "#4B3A94", popup_highlight_text: "#FFFFFF",
    icons_attention: "#E6C46E", button_background_hover: "#ffffff22", button_background_active: "#ffffff33",
    sidebar: "#21154F", sidebar_text: "#FFFFFF", ntp_background: "#1C1B22", ntp_text: "#FBFBFE"
  }
};
// jendela privat: ungu lebih pekat agar langsung terlihat bedanya
const PRIVATE_THEME = {
  colors: Object.assign({}, THEME.colors, {
    frame: "#12062E", frame_inactive: "#0E0526", tab_selected: "#4A2596", toolbar: "#4A2596",
    toolbar_field: "#2A1556", toolbar_field_focus: "#160833", popup: "#21104A", popup_highlight: "#5B33B0"
  })
};

async function applyTheme(on) {
  const wins = await browser.windows.getAll();
  if (!on) { await browser.theme.reset(); return; }
  await browser.theme.update(THEME);
  for (const w of wins) if (w.incognito) await browser.theme.update(w.id, PRIVATE_THEME);
}
browser.windows.onCreated.addListener(async w => {
  const s = await browser.storage.local.get(DEF);
  if (s.theme && w.incognito) browser.theme.update(w.id, PRIVATE_THEME);
});

// ---------------------------------------------------------------- terapkan pengaturan
async function apply() {
  const s = await browser.storage.local.get(DEF);
  if (RULESETS.length) {
    await browser.declarativeNetRequest.updateEnabledRulesets(
      s.adblock ? { enableRulesetIds: RULESETS } : { disableRulesetIds: RULESETS });
  }
  try { await browser.declarativeNetRequest.setExtensionActionOptions({ displayActionCountAsBadgeText: s.adblock }); } catch (e) {}

  await browser.scripting.unregisterContentScripts().catch(() => {});
  const cs = [];
  if (s.ytAdblock) cs.push({ id: "yt", matches: ["*://*.youtube.com/*", "*://*.youtube-nocookie.com/*"],
    js: ["content/youtube_adblock.js"], runAt: "document_start", world: "MAIN", allFrames: true });
  if (s.sponsorBlock) cs.push({ id: "sb", matches: ["*://*.youtube.com/*"],
    js: ["content/sb_bridge.js", "content/sponsorblock.js"], runAt: "document_idle" });
  if (s.cookieBanners) cs.push({ id: "cookie", matches: ["<all_urls>"], js: ["content/cookie_banners.js"], runAt: "document_idle" });
  if (s.videoSpeed) cs.push({ id: "speed", matches: ["<all_urls>"], allFrames: true,
    js: ["content/video_speed.js", "content/speed_bridge.js"], runAt: "document_idle" });
  if (cs.length) await browser.scripting.registerContentScripts(cs);
  await applyTheme(s.theme);
}

browser.runtime.onInstalled.addListener(apply);
browser.runtime.onStartup.addListener(apply);
browser.storage.onChanged.addListener((ch, area) => { if (area === "local") apply(); });

// ---------------------------------------------------------------- SponsorBlock
// Hanya awalan hash SHA-256 (4 karakter) yang dikirim, jadi ID video tidak dibocorkan utuh.
const sbCache = new Map();
async function sponsorSegments(id) {
  if (!/^[\w-]{6,20}$/.test(id)) return [];
  if (sbCache.has(id)) return sbCache.get(id);
  let out = [];
  try {
    const h = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(id));
    const prefix = [...new Uint8Array(h)].map(b => b.toString(16).padStart(2, "0")).join("").slice(0, 4);
    const r = await fetch(`https://sponsor.ajay.app/api/skipSegments/${prefix}?categories=${encodeURIComponent(JSON.stringify(SB_CATS))}`,
      { credentials: "omit" });
    if (r.ok) {
      const item = (await r.json()).find(x => x.videoID === id);
      out = (item?.segments || []).filter(s => (s.actionType || "skip") === "skip");
    }
  } catch (e) {}
  sbCache.set(id, out);
  if (sbCache.size > 200) sbCache.delete(sbCache.keys().next().value);
  return out;
}

browser.runtime.onMessage.addListener((m, sender) => {
  if (m && m.t === "sb") return browser.storage.local.get(DEF).then(s => s.sponsorBlock ? sponsorSegments(String(m.id)) : []);
});
