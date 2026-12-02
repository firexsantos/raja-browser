# Raja Browser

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
| Bookmark + bilah bookmark | Keduanya | `Ctrl+D` simpan/edit, `Ctrl+Shift+B` bilah, `Ctrl+Shift+O` pengelola (cari, edit, pindah folder) |
| Pengelola unduhan | Keduanya | `Ctrl+J`: progres, kecepatan, sisa waktu, jeda/lanjut/batal, buka file/folder, riwayat |
| Pengelola password | Keduanya | Tawaran simpan setelah login, isi otomatis (HTTPS), `Ctrl+Shift+L` pilih akun. Terenkripsi AES, kuncinya di keyring sistem |
| Impor dari Chrome/Firefox | — | Bookmark, riwayat, password dari Chrome, Chromium, Brave, Edge, Vivaldi, Opera, Firefox (termasuk snap/flatpak), pilih profil |
| Command palette | VS Code / Arc | `Ctrl+K`: cari tab, bookmark, riwayat, dan semua perintah. Awalan `>` perintah, `@` tab, `*` bookmark, `#` riwayat |
| Userscript & userstyle | Greasemonkey / Stylus | Taruh `.js` / `.css` di `~/.config/raja-browser/userscripts` atau `userstyles` (lihat `examples/`) |
| Pemantau RAM | — | Status bar menampilkan RAM sebenarnya (PSS) & jumlah tab yang tidur |

## Serba dinamis

Semua pengaturan ada di `~/.config/raja-browser/settings.json`. **File ini dipantau**, jadi setiap kali disimpan
perubahan langsung diterapkan tanpa restart: tema, warna aksen, tata letak tab, mesin pencari,
container, penyedia AI, template prompt, dan **semua shortcut keyboard**.
Pengecualian: `performance.chromium_flags` baru berlaku setelah browser dibuka ulang.

Menambah penyedia AI lain cukup dengan satu baris di `ai.providers`, misalnya
`"Perplexity": "https://www.perplexity.ai/"` atau `"DeepSeek": "https://chat.deepseek.com/"`.

## Shortcut utama

`Ctrl+T` tab baru · `Ctrl+W` tutup · `Ctrl+Shift+T` buka lagi tab yang ditutup · `Ctrl+L` bilah alamat ·
`Ctrl+Tab` tab berikutnya · `Alt+1..9` pilih tab · `Ctrl+F` cari · `Ctrl+B` sembunyikan sidebar ·
`F11` layar penuh · `Ctrl+,` pengaturan · `Ctrl+K` command palette · `Ctrl+D` bookmark ·
`Ctrl+J` unduhan · `Ctrl+Shift+L` isi password

## Struktur kode

```
main.py              titik masuk (flag Chromium dipasang sebelum Qt dibuat)
raja/config.py       settings.json + pemantau perubahan
raja/window.py       jendela utama, navigasi, sesi, riwayat, DevTools, unduhan
raja/tabs.py         Tab (lazy view), sidebar tab vertikal
raja/profiles.py     container = profil Chromium terpisah, userscript
raja/adblock.py      interceptor permintaan jaringan
raja/ai_panel.py     panel AI samping + penyuntikan konteks
raja/js.py           JavaScript: ekstraksi artikel, reader, halaman tab baru
raja/bookmarks.py    bookmark, bilah bookmark, pengelola
raja/downloads.py    pengelola unduhan
raja/passwords.py    penyimpanan password terenkripsi + jembatan isi otomatis (QWebChannel)
raja/importer.py     impor dari Chrome-family & Firefox
raja/ff_decrypt.py   dekripsi password Firefox via libnss3 (proses terpisah)
raja/palette.py      command palette
raja/theme.py        stylesheet dari mode + aksen
raja/icons.py        ikon SVG yang mengikuti warna tema
```

## Pengujian

```bash
.venv/bin/python tests/test_importer.py
```

## Catatan

- Login Google di dalam panel AI kadang diblokir Google untuk browser tertanam. Kalau itu terjadi,
  pakai login email atau Apple.
- Password Firefox yang dilindungi *Primary Password* tidak bisa diimpor. Nonaktifkan Primary Password
  di Firefox dulu.
- Password disimpan di `passwords.enc`. Kunci enkripsinya ada di keyring sistem dengan nama "Raja Browser password key".
- Data disimpan di `~/.local/share/raja-browser/` (profil, cache, sesi, riwayat, daftar blokir).
