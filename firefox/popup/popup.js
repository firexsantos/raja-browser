const DEF = { adblock: true, ytAdblock: true, sponsorBlock: true, cookieBanners: true, videoSpeed: true, theme: true };
const ITEMS = [
  ["adblock", "Pemblokir iklan & pelacak", "±125 rb domain iklan/pelacak"],
  ["ytAdblock", "Iklan YouTube", "Hapus iklan video dan banner YouTube"],
  ["sponsorBlock", "SponsorBlock", "Lewati sponsor, intro, ajakan subscribe"],
  ["cookieBanners", "Penghilang banner cookie", "Tolak/tutup pop-up persetujuan cookie"],
  ["videoSpeed", "Pengatur kecepatan video", "Tombol D/S/R, diingat per situs"],
  ["theme", "Tema ungu Raja", "Jendela privat berwarna ungu lebih pekat"],
];

document.getElementById("ver").textContent = "versi " + browser.runtime.getManifest().version;

browser.storage.local.get(DEF).then(s => {
  const box = document.getElementById("toggles");
  for (const [key, title, sub] of ITEMS) {
    const row = document.createElement("div");
    row.className = "row" + (s[key] ? " on" : "");
    const t = document.createElement("div"); t.className = "t";
    const a = document.createElement("div"); a.textContent = title;
    const b = document.createElement("small"); b.textContent = sub;
    t.append(a, b);
    const sw = document.createElement("div"); sw.className = "sw";
    row.append(t, sw);
    row.addEventListener("click", () => {
      s[key] = !s[key]; row.classList.toggle("on", s[key]);
      browser.storage.local.set({ [key]: s[key] });
    });
    box.append(row);
  }
});

const rates = document.getElementById("rates");
for (const r of [0.75, 1, 1.25, 1.5, 2, 3]) {
  const b = document.createElement("button"); b.textContent = r + "×";
  b.addEventListener("click", async () => {
    const [tab] = await browser.tabs.query({ active: true, currentWindow: true });
    if (tab) browser.tabs.sendMessage(tab.id, { t: "speed", rate: r }).catch(() => {});
  });
  rates.append(b);
}

document.getElementById("private").addEventListener("click", () => {
  browser.windows.create({ incognito: true }); window.close();
});
