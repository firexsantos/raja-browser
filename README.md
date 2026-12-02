# Fusi Browser

Browser desktop ringan yang menggabungkan **mesin Chromium** (kompatibilitas & kecepatan ala Chrome)
dengan **fitur privasi & kustomisasi ala Firefox**, plus **panel AI** (Claude / ChatGPT / Gemini).

## Menjalankan

```bash
./run.sh                    # atau: ./run.sh https://example.com
./install-desktop.sh        # opsional: tambahkan ke menu aplikasi
```

## Fitur

| Fitur | Asal ide | Keterangan |
|---|---|---|
| Mesin Chromium (Qt WebEngine) | Chrome | Situs modern, DevTools (F12), penampil PDF |
| Pemblokir iklan & pelacak | uBlock / Firefox ETP | Daftar StevenBlack + EasyPrivacy, diperbarui tiap 7 hari, bisa dimatikan per situs (ikon perisai) |
| Hapus parameter pelacak | Firefox | `utm_*`, `fbclid`, `gclid`, … dihapus dari URL |
| Blokir cookie pihak ketiga, DNT + GPC | Firefox | Bisa diatur di Pengaturan → Privasi |
| Container tabs | Firefox Multi-Account Containers | Pribadi / Kerja / Belanja / Bank, login terpisah, warna di sidebar |
| Tab privat | Keduanya | `Ctrl+Shift+N`, tidak menyimpan apa pun ke disk |
| Tab vertikal | Firefox / Edge | Bisa diubah jadi horizontal; drag untuk menyusun ulang |
| Tidur tab otomatis | Chrome Memory Saver | Dibekukan setelah 3 menit, RAM dilepas setelah 15 menit (bisa diatur) |
| Sesi lazy | — | Tab dari sesi sebelumnya baru dimuat saat dibuka |
| Reader mode + baca suara | Firefox | `Ctrl+Alt+R`, ukuran huruf & lebar bisa diatur |
| Panel AI | — | `Ctrl+Shift+A`. `Ctrl+Shift+S` mengirim isi halaman ke AI sebagai konteks; klik kanan teks lalu pilih "Tanya AI" |
| Userscript & userstyle | Greasemonkey / Stylus | Taruh `.js` / `.css` di `~/.config/fusi/userscripts` atau `userstyles` (lihat `examples/`) |
| Pemantau RAM | — | Status bar menampilkan RAM sebenarnya (PSS) & jumlah tab yang tidur |

## Serba dinamis

Semua pengaturan ada di `~/.config/fusi/settings.json`. **File ini dipantau**, jadi setiap kali disimpan
perubahan langsung diterapkan tanpa restart: tema, warna aksen, tata letak tab, mesin pencari,
container, penyedia AI, template prompt, dan **semua shortcut keyboard**.
Pengecualian: `performance.chromium_flags` baru berlaku setelah browser dibuka ulang.

Menambah penyedia AI lain cukup dengan satu baris di `ai.providers`, misalnya
`"Perplexity": "https://www.perplexity.ai/"` atau `"DeepSeek": "https://chat.deepseek.com/"`.

## Shortcut utama

`Ctrl+T` tab baru · `Ctrl+W` tutup · `Ctrl+Shift+T` buka lagi tab yang ditutup · `Ctrl+L` bilah alamat ·
`Ctrl+Tab` tab berikutnya · `Alt+1..9` pilih tab · `Ctrl+F` cari · `Ctrl+B` sembunyikan sidebar ·
`F11` layar penuh · `Ctrl+,` pengaturan

## Struktur kode

```
main.py              titik masuk (flag Chromium dipasang sebelum Qt dibuat)
fusi/config.py       settings.json + pemantau perubahan
fusi/window.py       jendela utama, navigasi, sesi, riwayat, DevTools, unduhan
fusi/tabs.py         Tab (lazy view), sidebar tab vertikal
fusi/profiles.py     container = profil Chromium terpisah, userscript
fusi/adblock.py      interceptor permintaan jaringan
fusi/ai_panel.py     panel AI samping + penyuntikan konteks
fusi/js.py           JavaScript: ekstraksi artikel, reader, halaman tab baru
fusi/theme.py        stylesheet dari mode + aksen
fusi/icons.py        ikon SVG yang mengikuti warna tema
```

## Catatan

- Login Google di dalam panel AI kadang diblokir Google untuk browser tertanam. Kalau itu terjadi,
  pakai login email atau Apple.
- Data disimpan di `~/.local/share/fusi/` (profil, cache, sesi, riwayat, daftar blokir).
