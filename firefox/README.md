# Raja: Blokir Iklan & Privasi (ekstensi Firefox)

Ekstensi Firefox yang membawa fitur Raja Browser ke Firefox asli — jadi login Google dan situs lain tetap normal,
karena yang Anda pakai memang Firefox.

## Fitur
- **Pemblokir iklan & pelacak** — ±125 rb domain (daftar yang sama dengan Raja Browser), lewat
  `declarativeNetRequest`: hanya permintaan pihak ketiga yang diblokir, situs yang Anda buka tidak pernah diblokir.
  Jumlah yang diblokir tampil di ikon Raja.
- **Iklan YouTube**, **SponsorBlock** (hanya awalan hash ID video yang dikirim), **penghilang banner cookie**,
  **pengatur kecepatan video** (tombol D/S/R atau tombol di popup).
- **Beranda Raja** dengan pintasan situs teratas; pencarian memakai mesin pencari bawaan Firefox.
- **Tema ungu Raja** — jendela privat ungu lebih pekat. Bisa dimatikan.

Semua bisa dinyalakan/dimatikan dari ikon Raja di toolbar.

## Membangun
```bash
python3 scripts/build_firefox.py
```
Hasilnya `dist/firefox-ext/` (folder) dan `dist/raja-firefox-<versi>.xpi`.

## Memasang
- **Untuk mencoba (sementara, hilang saat Firefox ditutup):** buka `about:debugging#/runtime/this-firefox` →
  *Muat Pengaya Sementara…* → pilih `dist/firefox-ext/manifest.json`.
- **Permanen:** Firefox rilis hanya memasang ekstensi yang ditandatangani Mozilla. Unggah `.xpi` ke
  [addons.mozilla.org](https://addons.mozilla.org/developers/) sebagai *unlisted* (gratis, tidak tampil di toko),
  lalu pasang file `.xpi` bertanda tangan yang diberikan Mozilla.
- Agar aktif di jendela privat: `about:addons` → Raja: Blokir Iklan & Privasi → *Jalankan di Jendela Privat* → Izinkan.
