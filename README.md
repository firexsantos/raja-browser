<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg">
    <img src="assets/logo.svg" alt="Raja Browser" width="380">
  </picture>
</p>

<p align="center">
  Browser desktop yang ringan: <b>mesin Chromium</b> untuk kompatibilitas, <b>privasi dan kustomisasi ala Firefox</b>,
  ditambah <b>panel AI</b> (Claude, ChatGPT, Gemini) di sampingnya.
</p>

<p align="center">
  <a href="https://github.com/firexsantos/raja-browser/releases/latest"><img alt="Rilis terbaru" src="https://img.shields.io/github/v/release/firexsantos/raja-browser?label=rilis&color=6b4fd8"></a>
  <img alt="Platform" src="https://img.shields.io/badge/platform-Linux%20%7C%20Windows-c9963f">
  <img alt="Mesin" src="https://img.shields.io/badge/mesin-Chromium%20(Qt%20WebEngine)-2b1c63">
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/screenshot-dark.png">
    <img src="assets/screenshot-light.png" alt="Tampilan Raja Browser" width="900">
  </picture>
</p>

## Memasang

Unduh dari halaman **[Releases](https://github.com/firexsantos/raja-browser/releases/latest)**. Setiap versi disimpan di sana.

| Sistem | File | Cara pasang |
|---|---|---|
| Windows 10/11 | `raja-browser-<versi>-setup.exe` | Jalankan installer. Tidak butuh hak admin. |
| Debian / Ubuntu | `raja-browser_<versi>_amd64.deb` | `sudo apt install ./raja-browser_<versi>_amd64.deb` |
| macOS 12+ (Apple Silicon M1/M2/M3/M4) | `raja-browser-<versi>-macos-arm64.dmg` | Buka .dmg, seret **Raja Browser** ke **Applications**. Pembukaan pertama: lihat catatan macOS di bawah. |
| Dari source (Linux) | — | `./run.sh` (lalu opsional `./install-desktop.sh` untuk menu aplikasi) |
| Android 8.0+ | `raja-browser-<versi>-android.apk` | Pasang di HP (aktifkan "sumber tidak dikenal"). Aplikasi terpisah berbasis WebView dengan password, sinkronisasi, pemblokir iklan, panel AI — lihat [android/](android/) |

Keaslian file bisa dicek dengan `SHA256SUMS` di halaman rilis.

**Catatan macOS:** aplikasi belum ditandatangani sertifikat Apple Developer, jadi macOS menolak membukanya pada
percobaan pertama ("tidak dapat dibuka" / "rusak"). Cara membukanya: klik **Done/OK**, buka **System Settings →
Privacy & Security**, gulir ke bawah, klik **Open Anyway** untuk Raja Browser. Atau lewat Terminal:
`xattr -dr com.apple.quarantine "/Applications/Raja Browser.app"`. Cukup sekali; setelah itu bisa dibuka biasa.
Update di macOS: Raja memberi tahu bila ada versi baru, lalu unduh dan pasang .dmg baru dengan cara yang sama.

## Fitur

### Menjelajah
- **Tab vertikal** yang bisa diubah horizontal, **sematkan tab**, **cari tab** (`Ctrl+Shift+F`)
- **Workspace**: kumpulan tab terpisah, misalnya Kuliah, Kerja, Hiburan
- **Split view** (`Ctrl+Shift+E`): dua tab berdampingan
- **Tidur tab otomatis**: tab yang tidak dipakai dibekukan lalu dilepas dari RAM
- **Command palette** (`Ctrl+K`): satu kotak untuk tab, bookmark, riwayat, dan semua perintah
- **Reader mode** dengan baca suara, **video mengambang**, **terjemahkan halaman**
- **Simpan PDF** (`Ctrl+S`), **cetak** (`Ctrl+P`)
- **Bookmark** dengan bilah dan folder, **riwayat** per hari (`Ctrl+H`), **pengelola unduhan** (`Ctrl+J`)

### Fitur bawaan (pengganti ekstensi, tanpa kode pihak ketiga)
- **Pengunduh video**: YouTube, Instagram, TikTok, Facebook, X, Vimeo, dan 1.700+ situs lain
  (`Ctrl+Shift+D` atau ikon film di bilah alamat). MP4 hingga 4K atau audio MP3/M4A.
- **Pemblokir iklan YouTube** dan **lewati sponsor** (SponsorBlock)
- **Penghilang banner cookie** otomatis
- **Pengatur kecepatan video** di semua situs: `S` lebih lambat, `D` lebih cepat, `R` normal
- **Screenshot ala Firefox** (`Ctrl+Shift+X`): pilih area atau seluruh halaman, lalu beri panah,
  kotak, stabilo, teks, nomor, atau sensor sebelum disalin/disimpan

Semuanya bisa dinyalakan atau dimatikan di Pengaturan → Fitur. Unduh hanya konten yang boleh Anda unduh.

### Untuk pengembang
- **DevTools** (`F12`), **pilih elemen** (`Ctrl+Shift+C`), **Console** (`Ctrl+Shift+J`), **lihat sumber** (`Ctrl+U`)
- DevTools bisa ditempel di bawah, di kanan, atau di jendela terpisah
- **Mode responsif** (`Ctrl+Shift+M`): pratinjau ukuran HP, tablet, dan laptop
- Muat ulang tanpa cache (`Ctrl+Shift+R`), matikan JavaScript atau cache, **penampil JSON** bawaan
- Port remote debugging untuk Playwright / Puppeteer / Chrome DevTools eksternal

### Privasi & keamanan
- **Pemblokir iklan dan pelacak** bawaan (StevenBlack + EasyPrivacy), bisa dimatikan per situs
- **Container tabs**: login terpisah per container (Pribadi, Kerja, Belanja, Bank) dan **tab privat**
- Hapus parameter pelacak dari URL, blokir cookie pihak ketiga, Do-Not-Track dan GPC
- **DNS terenkripsi** (DNS-over-HTTPS): Cloudflare, Google, Quad9, AdGuard, atau kustom
- **Info situs** lewat ikon gembok: status HTTPS, pelacak yang diblokir, izin situs yang bisa dicabut
- **Hapus data penjelajahan** (`Ctrl+Shift+Delete`) per rentang waktu dan per container

### Password
- **Pengelola password** terenkripsi AES, kuncinya di keyring sistem
- **Kartu saran akun** saat kolom login diklik, khusus untuk domain yang dibuka
- **Generator password kuat** di formulir pendaftaran, plus tawaran simpan setelah login
- **Impor** bookmark, riwayat, dan password dari Chrome, Chromium, Brave, Edge, Vivaldi, Opera, dan Firefox

### AI & sinkronisasi
- **Panel AI** (`Ctrl+Shift+A`) memakai akun Claude, ChatGPT, atau Gemini Anda sendiri, tanpa API key
- **Kirim halaman ke AI** (`Ctrl+Shift+S`) sebagai konteks, atau blok teks lalu klik kanan → "Tanya AI"
- **Sinkronisasi** bookmark, password, pengaturan, dan riwayat dengan enkripsi end-to-end, lewat:
  - **Raja Cloud / server sendiri di VPS** dengan akun yang didaftarkan dari browser (opt-in, lihat [server/README.md](server/README.md)), atau
  - satu file terenkripsi di folder Google Drive, Dropbox, OneDrive, atau Syncthing Anda.

### Serba dinamis
Semua pengaturan ada di `~/.config/raja-browser/settings.json`. File ini dipantau, jadi perubahannya
langsung diterapkan tanpa restart: tema, warna aksen, tata letak, mesin pencari, container, penyedia AI,
dan **semua shortcut keyboard**. Userscript dan userstyle cukup ditaruh di
`~/.config/raja-browser/userscripts` dan `userstyles` (contoh di [examples/](examples/)).

## Update

Raja Browser memeriksa versi baru saat dibuka dan setiap 6 jam. Kalau ada versi baru, muncul notifikasi.
Update diunduh di latar belakang, dicek dengan SHA-256, lalu dipasang dengan satu klik, atau otomatis
saat aplikasi ditutup.

| Cara pasang | Cara update |
|---|---|
| Installer Windows | Installer baru dijalankan diam-diam, lalu aplikasi dibuka ulang |
| Paket .deb | `apt` lewat `pkexec` (minta password sekali) |
| macOS (.dmg) | Notifikasi + tautan unduhan .dmg baru |
| Source (git) | `git pull` + `pip install -r requirements.txt` |

Pengaturannya ada di menu ⋮ → **Tentang dan update**.

## Shortcut utama

| Aksi | Shortcut | Aksi | Shortcut |
|---|---|---|---|
| Tab baru / privat | `Ctrl+T` / `Ctrl+Shift+N` | Command palette | `Ctrl+K` |
| Tutup / buka lagi tab | `Ctrl+W` / `Ctrl+Shift+T` | Panel AI | `Ctrl+Shift+A` |
| Bilah alamat | `Ctrl+L` | Split view | `Ctrl+Shift+E` |
| Pilih tab | `Alt+1..9` | Cari tab | `Ctrl+Shift+F` |
| Bookmark | `Ctrl+D` | Riwayat / unduhan | `Ctrl+H` / `Ctrl+J` |
| Reader mode | `Ctrl+Alt+R` | Isi password | `Ctrl+Shift+L` |
| Simpan PDF / cetak | `Ctrl+S` / `Ctrl+P` | Pengaturan | `Ctrl+,` |
| Screenshot | `Ctrl+Shift+X` | Unduh video | `Ctrl+Shift+D` |
| DevTools / pilih elemen | `F12` / `Ctrl+Shift+C` | Lihat sumber | `Ctrl+U` |
| Console | `Ctrl+Shift+J` | Mode responsif | `Ctrl+Shift+M` |

## Untuk pengembang

```
main.py                 titik masuk
raja/window.py          jendela utama, navigasi, sesi, split view, workspace
raja/tabs.py            tab (lazy), sidebar tab, menu konteks
raja/urlbar.py          bilah alamat menyatu
raja/profiles.py        container = profil Chromium terpisah, userscript
raja/adblock.py         pemblokir iklan & pelacak
raja/passwords.py       penyimpanan password + jembatan isi otomatis (QWebChannel)
raja/pw_popup.py        kartu saran password
raja/importer.py        impor dari browser lain (ff_decrypt.py untuk Firefox)
raja/sync.py            sinkronisasi terenkripsi
raja/addons.py          fitur bawaan: iklan YouTube, SponsorBlock, banner cookie, kecepatan video
raja/video_dl.py        pengunduh video (yt-dlp)
raja/screenshot.py      screenshot ala Firefox + editor anotasi
raja/devtools.py        DevTools, mode responsif, penampil JSON
raja/updater.py         pemeriksa & pemasang update
raja/…                  bookmark, unduhan, riwayat, capture, mini player, palette, tema, ikon
packaging/              PyInstaller, pembuat .deb, installer Inno Setup
raja/onboarding.py      layar sambutan + pendaftaran Raja Cloud (opt-in)
server/                 server sinkronisasi untuk VPS (Python murni) + install.sh
scripts/make_brand.py   membuat ikon dan logo
scripts/release.sh      menerbitkan versi baru
```

- Uji: `.venv/bin/python tests/test_importer.py`
- Build `.deb` lokal: `PYTHON=.venv/bin/python bash packaging/linux/build_deb.sh`
- Rilis: catat perubahan di `CHANGELOG.md` di bawah `## [Belum dirilis]`, lalu `bash scripts/release.sh X.Y.Z`.
  GitHub Actions membangun `.deb`, `.exe`, `.dmg` (macOS arm64), dan `.apk` lalu menerbitkan Release.
- **Raja Cloud:** pasang server dari `server/` di VPS, lalu isi `CLOUD_SERVER` (dan `CLOUD_INVITE` bila perlu)
  di `raja/config.py` dengan alamat server Anda. Browser lalu menawarkan backup opt-in ke server itu,
  tetap end-to-end terenkripsi. Kosongkan `CLOUD_SERVER` untuk mematikan tawaran ini.

## Catatan

- **Ekstensi Chrome belum tersedia.** Qt WebEngine 6.12 bisa memuat ekstensi, tetapi mengaktifkannya
  membuat aplikasi crash (bug di Qt/PySide6 6.12.1). Fitur ini menunggu perbaikan dari PySide6.
- **Video mengambang** memakai jendela sendiri karena Picture-in-Picture bawaan Chromium belum
  didukung Qt WebEngine.
- Login Google/Microsoft kadang diblokir ("browser mungkin tidak aman") karena mesin Chromium tertanam.
  Coba Pengaturan → Privasi → Identitas browser → "Firefox" (sering berhasil, tidak dijamin), atau login lewat email.
- Data disimpan di `~/.local/share/raja-browser/`, pengaturan di `~/.config/raja-browser/`.
