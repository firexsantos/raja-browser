# Raja Browser

Browser desktop ringan yang menggabungkan **mesin Chromium** (kompatibilitas & kecepatan ala Chrome)
dengan **fitur privasi & kustomisasi ala Firefox**, plus **panel AI** (Claude / ChatGPT / Gemini).

## Memasang

Unduh dari halaman **[Releases](https://github.com/firexsantos/raja-browser/releases)**. Setiap versi
disimpan di sana:

- **Windows:** `raja-browser-<versi>-setup.exe`. Dipasang per pengguna, tidak butuh hak admin.
- **Debian/Ubuntu:** `sudo apt install ./raja-browser_<versi>_amd64.deb`

Atau jalankan dari source:

```bash
./run.sh                    # atau: ./run.sh https://example.com
./install-desktop.sh        # opsional: tambahkan ke menu aplikasi
```

## Update

Raja Browser memeriksa versi baru saat dibuka dan setiap 6 jam. Kalau ada versi baru, muncul
notifikasi di bawah bilah alamat. Update diunduh di latar belakang dan dicek dengan SHA-256.
Setelah itu Anda bisa klik **Mulai ulang dan pasang**, atau membiarkannya terpasang otomatis
saat aplikasi ditutup.

| Cara pasang | Cara update |
|---|---|
| Installer Windows | Installer baru dijalankan diam-diam, lalu aplikasi dibuka ulang |
| Paket .deb | `apt` lewat `pkexec` (minta password sekali) |
| Source (git) | `git pull` + `pip install -r requirements.txt` |

Pengaturannya ada di menu ⋮ → **Tentang & update**.

## Membuat rilis baru (pengembang)

1. Catat perubahan di `CHANGELOG.md` di bawah judul `## [Belum dirilis]`.
2. Jalankan `bash scripts/release.sh 0.4.0`. Skrip ini mengganti versi, membuat commit dan tag
   `v0.4.0`, lalu push.
3. GitHub Actions membangun `.deb` (Ubuntu) dan `.exe` (Windows), membuat `SHA256SUMS`, lalu
   menerbitkan Release. Pantau dengan `gh run watch`.

Build lokal untuk Linux: `PYTHON=.venv/bin/python bash packaging/linux/build_deb.sh` (hasilnya di `dist/`).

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
| Split view | Edge / Arc / Vivaldi | `Ctrl+Shift+E`: dua tab berdampingan, tukar posisi atau tutup dari kepala panel kanan |
| Workspace | Arc / Opera / Edge | Kumpulan tab terpisah (mis. Kuliah, Kerja, Hiburan), pilih dari tombol di atas sidebar |
| Sematkan & cari tab | Keduanya | Tab yang disematkan selalu di atas dan tidak tertutup tanpa sengaja. `Ctrl+Shift+F` mencari tab |
| Riwayat | Keduanya | `Ctrl+H`: dikelompokkan per hari, bisa dicari dan dihapus |
| Hapus data penjelajahan | Keduanya | `Ctrl+Shift+Delete`: riwayat, unduhan, cookie, cache, data situs, per rentang waktu dan per container |
| PDF, cetak, screenshot | Keduanya | `Ctrl+S` simpan PDF, `Ctrl+P` cetak, `Ctrl+Alt+S` screenshot halaman penuh (disalin dan disimpan ke Pictures) |
| Terjemahkan | Chrome | Halaman lewat Google Translate, atau teks/halaman lewat panel AI |
| Video mengambang | Keduanya | Mini player yang selalu di atas dan melanjutkan dari detik yang sama |
| Generator password | Keduanya | Password kuat diisi ke formulir pendaftaran dan ditawarkan untuk disimpan |
| DNS terenkripsi | Keduanya | DNS-over-HTTPS: Cloudflare, Google, Quad9, AdGuard, atau kustom |
| Sinkronisasi | Keduanya | Bookmark, password, pengaturan, dan riwayat lewat file terenkripsi di folder Google Drive/Dropbox/Syncthing Anda |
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
packaging/           PyInstaller spec, pembuat .deb, installer Inno Setup (Windows)
.github/workflows/   build & rilis otomatis
scripts/release.sh   menerbitkan versi baru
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
raja/updater.py      pemeriksa & pemasang update (GitHub Releases / git)
raja/about.py        dialog Tentang & update
raja/theme.py        stylesheet dari mode + aksen
raja/icons.py        ikon SVG yang mengikuti warna tema
```

## Pengujian

```bash
.venv/bin/python tests/test_importer.py
```

## Catatan

- **Ekstensi Chrome belum tersedia.** Qt WebEngine 6.12 bisa memuat ekstensi, tetapi
  mengaktifkannya membuat aplikasi crash (bug di Qt/PySide6 6.12.1). Fitur ini akan ditambahkan
  setelah versi PySide6 berikutnya memperbaikinya. Sementara itu, userscript dan userstyle bisa
  dipakai untuk banyak kebutuhan yang sama.
- **Video mengambang** memakai jendela kecil sendiri karena Picture-in-Picture bawaan Chromium
  belum didukung Qt WebEngine. Di Wayland, sebagian desktop mengabaikan permintaan "selalu di atas".

- Login Google di dalam panel AI kadang diblokir Google untuk browser tertanam. Kalau itu terjadi,
  pakai login email atau Apple.
- Password Firefox yang dilindungi *Primary Password* tidak bisa diimpor. Nonaktifkan Primary Password
  di Firefox dulu.
- Password disimpan di `passwords.enc`. Kunci enkripsinya ada di keyring sistem dengan nama "Raja Browser password key".
- Data disimpan di `~/.local/share/raja-browser/` (profil, cache, sesi, riwayat, daftar blokir).
