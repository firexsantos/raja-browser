// Tombol kecepatan di popup Raja → video_speed.js di halaman (dan iframe).
browser.runtime.onMessage.addListener(m => { if (m && m.t === "speed" && window.__rajaSetSpeed) window.__rajaSetSpeed(m.rate); });
