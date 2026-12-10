# Catatan Perubahan

Semua perubahan penting Raja Browser dicatat di sini. Format versi: `MAYOR.MINOR.PATCH`.

## [0.9.25] - 2026-12-10

### Ditambahkan
- **Versi macOS (.dmg)** untuk Mac Apple Silicon (M1/M2/M3/M4), macOS 12 ke atas: buka .dmg lalu seret Raja
  Browser ke Applications. Aplikasi belum ditandatangani sertifikat Apple, jadi pembukaan pertama perlu
  System Settings → Privacy & Security → **Open Anyway** (lihat README). Update di macOS berupa notifikasi +
  tautan unduhan .dmg baru.

## [0.9.24] - 2026-12-08

### Diperbaiki
- **Paket .deb/.exe kini menyertakan QtMultimedia + FFmpeg** yang dibutuhkan Pemutar Raja (di v0.9.23 modul ini
  masih dibuang dari paket, sehingga tombol "Putar di Pemutar Raja" hanya berfungsi saat dijalankan dari source).

## [0.9.23] - 2026-12-08

### Diperbaiki (desktop)
- **Video Instagram/Facebook/Threads gagal diputar** ("Maaf, kami mengalami kesulitan memutar video ini"):
  mesin Qt WebEngine dari PyPI tidak menyertakan codec H.264/AAC (lisensi paten), sedangkan banyak video di situs
  itu hanya tersedia dalam H.264. Kini muncul tombol **▶ Putar di Pemutar Raja** di atas video yang gagal: video
  diambil lewat yt-dlp (memakai login Anda di Raja bila perlu) dan diputar di jendela pemutar bawaan yang
  mendukung H.264 (bisa selalu-di-atas, Spasi = jeda, ←/→ = mundur/maju 5 detik). Juga tersedia di menu ☰ dan
  palet perintah: "Putar video di Pemutar Raja".

### Diubah (desktop)
- **Chat Asisten Raja lebih interaktif**: gelembung chat, jawaban muncul bertahap saat diketik (streaming),
  indikator "sedang berpikir", setiap langkah tampil dengan status ⏳ → ✓/✗, tombol **Salin** pada jawaban,
  saran cepat (Ringkas, Isi formulir, Cari, Rapikan tab), tombol **＋ Chat baru**, dan tautan di jawaban bisa
  diklik untuk dibuka di tab baru.

## [0.9.22] - 2026-12-07

### Ditambahkan (desktop)
- **Asisten Raja tahap 2 — berinteraksi dengan halaman**: melihat tombol/tautan/kolom di halaman, mengisi kolom
  teks, memilih opsi, mencentang, mengklik, dan menggulir. Contoh: "isi formulir ini: nama Budi, kota Bandung".
  Tindakan berisiko (mengirim formulir, beli/bayar, hapus, posting, setuju syarat, dll.) selalu meminta izin
  lewat bilah **Izinkan / Tolak** sambil elemennya ditandai ungu di halaman. Kolom kata sandi tidak pernah diisi
  asisten (kata sandi tidak pernah terkirim ke server AI), dan tab privat tidak disentuh.

## [0.9.21] - 2026-12-07

### Ditambahkan (desktop)
- **Asisten Raja** (tab "Asisten" di panel AI): AI yang menjalankan perintah browser dengan bahasa biasa, mis.
  "buka tab baru ke google.com", "cari resep rendang di tab baru", "tutup semua tab YouTube", "ringkas halaman
  ini". Tahap 1: buka/tutup/pindah tab, buka alamat/pencarian, kembali/maju/muat ulang, membaca isi halaman.
  Memakai API berformat OpenAI — DeepSeek (bawaan), Gemini, OpenAI, OpenRouter, atau alamat lain — dengan kunci
  API Anda sendiri (tombol **Atur**). Kunci disimpan terpisah (izin 600), tidak ikut sinkronisasi. Tab privat
  tidak pernah dibaca, isi halaman diperlakukan sebagai data (bukan perintah), dan ada tombol **Stop**.

## [0.9.20] - 2026-12-07

### Diubah (desktop)
- **Panel AI memakai login yang sama dengan tab biasa**: sebelumnya panel memakai profil terpisah sehingga harus
  login Claude/ChatGPT/Gemini lagi. Bisa dikembalikan ke login terpisah di Pengaturan → Container dan AI.

## [0.9.19] - 2026-12-07

### Ditambahkan (desktop)
- **6 ikon baru di dasar sidebar**: Unduhan, Screenshot, Split view, Privasi WhatsApp Web, Tab privat, Unduh video.
  Tampil 6 kolom × 2 baris bila sidebar cukup lebar, 3 kolom × 4 baris bila sempit.

### Diperbaiki (desktop)
- **Tab tidak bisa diseret ke bookmark bar**: kini tab (termasuk tab sematan) dan tautan dari halaman bisa
  dijatuhkan ke bookmark bar untuk langsung jadi bookmark, dengan judul tab sebagai namanya.

## [0.9.18] - 2026-12-07

### Diperbaiki (desktop)
- **Hasil screenshot tampak pecah di editor**: gambar latar kanvas diskalakan dengan mode cepat (nearest-neighbor)
  dan, pada skala layar pecahan (mis. 125% di Wayland), selalu diperbesar 1,25×. Kini diskalakan halus dan
  ditampilkan maksimal 1:1 piksel layar. File yang disimpan/disalin tetap beresolusi penuh.

## [0.9.17] - 2026-12-07

### Diperbaiki (desktop)
- **Ctrl+T (dan pintasan lain yang juga ada di menu ☰) tidak berfungsi**: tombolnya terdaftar dua kali (pintasan
  jendela + item menu) sehingga Qt menolak keduanya. Kini item menu hanya menampilkan teks pintasannya.
- **Tersendat tiap 3 detik**: pengukuran RAM untuk bilah status berjalan di thread tampilan (±90 ms sekali jalan,
  memindai semua proses di sistem). Kini berjalan di thread latar dan hanya menelusuri proses milik Raja.

### Diubah (desktop)
- **Bilah status bawah dihapus** — halaman penuh sampai bawah. URL tautan dan pesan singkat tampil melayang di
  pojok kiri bawah halaman (ala Firefox).
- **Alat di dasar sidebar** (ala Firefox): Sinkronisasi, Kata sandi, Pengaturan, Bookmark, Panel AI, Riwayat.
  Jumlah tab & pemakaian RAM ada di tooltip area tersebut.

## [0.9.16] - 2026-12-07

### Ditambahkan (desktop)
- **Privasi WhatsApp Web** (mirip "Privacy Extension for WhatsApp Web"): pesan, pratinjau di daftar chat, foto
  profil, serta foto/video/stiker di chat dikaburkan sampai kursor diarahkan ke atasnya. Nama kontak/grup dan
  kolom ketik bisa ikut dikaburkan. **Alt+X** di WhatsApp Web (atau menu Alat → Privasi WhatsApp Web) untuk
  menyalakan/mematikan; pilihan bagian dan kekuatan blur ada di Pengaturan → Fitur. Semua berjalan lokal di
  halaman — tidak ada data yang dikirim ke mana pun.

## [0.9.15] - 2026-12-07

### Diubah (desktop)
- **Tab sematan bergaya Firefox**: di sidebar vertikal, tab yang disematkan tampil sebagai kisi ikon di bagian atas
  (tanpa judul), dengan titik notifikasi bila judul memuat jumlah belum dibaca (mis. "(47)"), tanda suara/bisu,
  warna container, dan bingkai aksen untuk tab aktif. Seret untuk mengurutkan, klik kanan untuk menu tab.
- Di bilah tab atas (mode horizontal), tab sematan kini hanya ikon.

## [0.9.14] - 2026-12-05

### Diperbaiki (Android)
- **Riwayat pencarian Google muncul di tab privat.** Profil privat dihapus saat WebView-nya belum benar-benar
  dilepas, sehingga penghapusan gagal diam-diam dan cookie/penyimpanan situs (termasuk riwayat pencarian Google)
  terbawa ke sesi privat berikutnya. Kini setiap sesi privat memakai profil baru, isinya (cookie, localStorage,
  IndexedDB, izin lokasi) dikosongkan begitu tab privat terakhir ditutup, lalu profilnya dihapus dengan percobaan ulang.
  Sisa profil privat lama juga dibersihkan saat aplikasi dibuka.
- **Tab privat tidak lagi menampilkan riwayat**: dari tab privat, menu hanya membuka "Bookmark" (riwayat tab biasa
  disembunyikan). Tab privat sendiri memang tidak pernah dicatat ke riwayat.
- Keyboard (Gboard dll.) diminta tidak mengingat ketikan di bilah alamat tab privat.
- Bila Android System WebView terlalu lama untuk memisahkan cookie/login tab privat, kini muncul pemberitahuan
  dan tautan untuk memperbaruinya (sebelumnya diam-diam bercampur dengan tab biasa).

## [0.9.13] - 2026-12-05

### Diperbaiki (Android)
- **Iklan popup tidak lagi terbuka.** Sebelumnya setiap `window.open` langsung dibuka sebagai tab baru, termasuk
  yang tanpa ketukan. Kini popup tanpa ketukan diblokir; popup dari ketukan hanya diizinkan bila Anda mengetuk
  tautan atau tujuannya situs yang sama (mis. jendela login). Ketukan di sembarang tempat yang membuka situs lain
  (pola iklan popup/popunder) diblokir, dengan pemberitahuan "Popup diblokir · Buka" bila Anda tetap ingin membukanya.
- Pengalihan halaman ke domain iklan yang ada di daftar blokir dibatalkan.
- Pemblokir popup bisa dimatikan di Pengaturan → Pemblokiran.

## [0.9.12] - 2026-12-05

### Diubah (Android)
- **Tampilan baru bergaya Firefox Android**: bilah alamat di bawah yang hanya menampilkan domain (alamat lengkap
  muncul saat diketuk, dengan tombol ×), menu berupa lembar bawah dengan baris ikon Kembali · Maju · Bagikan ·
  Bookmark · Muat ulang dan daftar menu berikon, serta daftar tab berupa kisi pratinjau dengan segmen Tab | Privat.
- **Beranda baru** dengan logo Raja, kotak pencarian, dan pintasan situs yang sering dibuka.
- **Mode privat jauh lebih jelas**: bilah, menu, daftar tab, dan beranda berwarna ungu tua dengan ikon privat.
- **Tombol update terlihat**: titik emas di tombol menu dan item "Update ke vX" saat ada versi baru; item
  "Periksa update" selalu ada di menu.
- Pilihan mesin pencari di Pengaturan → Pencarian (bawaan **Google**; juga Bing, DuckDuckGo, Brave, Ecosia).

## [0.9.11] - 2026-12-05

### Diperbaiki (Android)
- **Halaman ter-reload saat menggulir ke atas padahal belum di paling atas.** Tarik-untuk-muat-ulang kini memeriksa
  WebView aktif dan kotak gulir di dalam halaman (banyak situs menggulir di dalam elemen), serta tidak aktif pada
  elemen yang menangani geser sendiri (peta, galeri) atau yang memakai `overscroll-behavior`.
- Tarik-untuk-muat-ulang bisa dimatikan di Pengaturan → Tampilan.

## [0.9.10] - 2026-12-05

### Ditambahkan (Android)
- **Update otomatis**: saat dibuka (maks. tiap 12 jam) aplikasi mengecek GitHub Releases; bila ada versi baru,
  APK diunduh, diverifikasi dengan SHA256SUMS dan tanda tangannya dicocokkan dengan aplikasi terpasang, lalu
  layar pemasangan Android dibuka (Android mewajibkan satu ketukan "Instal"). Bisa dimatikan / dicek manual di Pengaturan.

### Diperbaiki (Android)
- **APK kini ditandatangani kunci rilis permanen.** Sebelumnya setiap rilis memakai kunci debug acak dari CI,
  sehingga APK baru tidak bisa dipasang di atas versi lama. CI kini menolak merilis APK yang sertifikatnya
  bukan kunci rilis Raja Browser.

### Perlu dilakukan sekali (pengguna Android v0.9.6–v0.9.9)
- Karena kuncinya berubah, **sinkronkan data lalu uninstall** versi lama sebelum memasang v0.9.10.
  Setelah itu update berikutnya cukup dipasang di atasnya (atau lewat update otomatis).

## [0.9.9] - 2026-12-04

### Diubah
- **Mesin pencari bawaan kini Google** (desktop dan Android). Instalasi desktop yang masih memakai DuckDuckGo
  (bawaan lama) dipindah ke Google satu kali; pilihan mesin lain tidak diubah. Android: halaman awal juga Google.

### Ditambahkan (Android)
- **Tab privat berwarna ungu gelap** (bilah bawah, kotak alamat, status bar) dengan ikon incognito, supaya langsung
  terlihat bedanya dari tab biasa.

## [0.9.8] - 2026-12-04

### Ditambahkan (Android)
- **Pengelola password** terenkripsi (AES-256-GCM, kunci Android Keystore): tawaran simpan saat login, pilih akun
  untuk mengisi, pembuat password kuat; layar password dikunci biometrik/kunci layar dan diblokir dari screenshot.
- **Sinkronisasi end-to-end** ke server Raja (VPS sendiri / Raja Cloud) — bookmark, password, riwayat. Format dan
  protokol identik dengan desktop (diuji end-to-end melawan server dan kode sinkronisasi desktop).
- Pemblokir iklan YouTube, **SponsorBlock**, penghilang banner cookie, pengatur kecepatan video.
- **Mode baca**, **screenshot dengan editor** (pena, stabilo, panah, kotak, teks), **panel AI** + kirim halaman ke AI.
- **Container** (cookie terpisah per container), lihat sumber halaman, debug jarak jauh (DevTools lewat chrome://inspect).
- Layar Pengaturan; unggah file dan video layar penuh kini berfungsi.

### Diperbaiki (Android)
- **Tab privat kini benar-benar terisolasi**: sebelumnya tab privat berbagi cookie/login dengan tab biasa (WebView
  memakai satu penyimpanan cookie). Kini memakai profil terpisah yang dihapus saat tab privat terakhir ditutup.

### Diubah (Android)
- Versi Android minimum naik dari 7.0 ke **8.0**.

## [0.9.7] - 2026-12-04

### Ditambahkan (Android)
- **Bookmark dan riwayat** di versi Android: simpan halaman ke bookmark (menu ☆/★), riwayat otomatis
  (kecuali tab privat), layar "Bookmark & Riwayat" dengan tab, pencarian, buka, dan hapus per entri.
  Tersimpan lokal di perangkat.

## [0.9.6] - 2026-12-04

### Ditambahkan
- **Versi Android (APK)** — aplikasi terpisah berbasis Kotlin + WebView (karena Qt WebEngine tidak ada
  di Android), berbagi merek dan ikon Raja Browser. Fitur v1: penjelajahan, bilah alamat, multi-tab,
  tab privat, pemblokir iklan (±125 rb domain dibundel), unduhan, mode desktop, tema gelap. Dibangun
  otomatis oleh GitHub Actions dan dilampirkan ke setiap rilis (`raja-browser-<versi>-android.apk`).
  Kode di `android/`.

## [0.9.5] - 2026-12-04

### Ditambahkan
- **Impor cookie / sesi login** dari Chrome, Brave, Edge, Vivaldi, Opera, dan Firefox
  (Menu ⋮ → Alat → Impor → "Cookie dan sesi login"). Karena Google memblokir login di mesin Qt WebEngine,
  cara andal untuk masuk ke akun Google adalah: login di browser asli, lalu impor cookie sesinya ke Raja
  Browser. Ada opsi "Hanya cookie Google" agar yang diimpor terbatas. Cookie Chrome didekripsi dengan
  kunci keyring (sama seperti impor password); cookie Firefox dibaca langsung.

### Catatan
- Login Google langsung di dalam Raja Browser tetap diblokir Google (batasan mesin Qt yang tidak bisa
  diatasi: header Sec-CH-UA dan sidik jari TLS selalu menandai "Chromium"). Impor cookie adalah solusinya.

## [0.9.4] - 2026-12-04

### Ditambahkan
- **Mode kompatibilitas login** (Pengaturan → Privasi → Identitas browser). Google/Microsoft sering
  menolak login di browser berbasis Chromium tertanam ("browser mungkin tidak aman"). Pilihan "Firefox"
  mengganti User-Agent ke Firefox dan menyembunyikan jejak Chromium (`navigator.userAgentData`, `vendor`)
  agar penyamaran konsisten. Sering berhasil, tetapi tidak dijamin: mesin Qt tetap mengirim header
  `Sec-CH-UA: Chromium` yang tidak bisa diubah, dan Google bisa memakainya.

## [0.9.3] - 2026-12-02

### Diperbaiki
- **Tidur tab tidak melepas RAM.** Fitur penghemat memori praktis tidak pernah aktif karena memakai
  `recommendedState()` Qt (yang selalu "Active" untuk tab latar) sebagai syarat. Kini tab latar yang
  menganggur benar-benar di-*discard* — melepas ~70–85 MB per tab (contoh: 4 tab 564 MB → 304 MB).
- **Daftar blokir diproses di thread latar** saat start-up (±190 ms untuk 125 ribu domain tidak lagi
  menahan tampilan jendela).

## [0.9.2] - 2026-12-02

### Diperbaiki
- Dialog Sinkronisasi berantakan: teks penjelasan terpotong dan menimpa baris pilihan mode, tombol
  utama terpotong. Tata letak dirombak: penjelasan membungkus penuh, ada pemisah, pilihan data dua
  kolom, dan tombol "Aktifkan sekarang" tampil utuh.

## [0.9.1] - 2026-12-02

### Diperbaiki
- Dialog Pengelola Password dan Unduhan tidak punya tombol Tutup. Keduanya kini punya tombol "Tutup".

## [0.9.0] - 2026-12-02

### Ditambahkan
- **Raja Cloud** — layanan backup & sinkronisasi resmi (server VPS Anda), opt-in dan transparan:
  - Layar sambutan saat pertama dibuka menawarkan daftar/masuk Raja Cloud, atau "Nanti saja".
  - Mode "Raja Cloud" di dialog Sinkronisasi dengan alamat server sudah terisi (pengguna hanya isi
    username & password), di samping pilihan server/folder sendiri.
  - Indikator "☁ Raja Cloud" di status bar; klik untuk pengaturan sinkronisasi.
  - Tombol "Hapus akun dan data" untuk menghapus seluruh data pengguna di server.
  - Tetap end-to-end terenkripsi: data dienkripsi di perangkat dengan password akun, server tidak bisa membacanya.
  - Pemilik browser cukup mengisi `CLOUD_SERVER` di `raja/config.py`; bila kosong, fitur Raja Cloud disembunyikan
    dan pengguna tetap bisa memakai server/folder sendiri.

## [0.8.0] - 2026-12-02

### Ditambahkan
- **Sinkronisasi lewat server sendiri (VPS)** dengan akun yang didaftarkan dari browser (Daftar / Masuk /
  Keluar). Enkripsi end-to-end: server hanya menyimpan data terenkripsi dan tidak pernah menerima password.
- **Server sinkronisasi** (`server/raja_sync_server.py`): satu file Python tanpa dependensi, SQLite, hash scrypt,
  token sesi, batas percobaan login, kode undangan, deteksi bentrokan versi. Termasuk `install.sh` untuk VPS
  Ubuntu/Debian (systemd + Caddy HTTPS otomatis) dan panduan di `server/README.md`.

### Diperbaiki
- Sinkronisasi bisa menghapus item yang baru diterima bila aplikasi tertutup tepat setelah sinkronisasi
  di latar selesai. Status sinkron kini disimpan setelah data benar-benar diterapkan.
- Label "Pengaturan & tema" dan tombol "Aktifkan & sinkronkan" di dialog sinkronisasi menampilkan garis bawah.

## [0.7.1] - 2026-12-02

### Diperbaiki
- Pencarian dari halaman tab baru membuka `newtab.html?q=…` alih-alih mesin pencari. Alamat mesin
  pencari merusak atribut HTML formulir; kode pencarian kini berada di skrip tersendiri, plus pengaman
  yang mengalihkan `?q=` ke mesin pencari.

## [0.7.0] - 2026-12-02

### Ditambahkan
- **Fitur pengembang** (menu ⋮ → Pengembang):
  - Lihat sumber halaman `Ctrl+U`, pilih elemen `Ctrl+Shift+C`, Console `Ctrl+Shift+J`,
    DevTools `F12` / `Ctrl+Shift+I`; panel Network dan Application langsung dari menu.
  - DevTools bisa ditempel di bawah, di kanan, atau dibuka sebagai jendela terpisah, dengan tombol
    cepat Elements / Console / Network / Sources / Application.
  - **Mode responsif** `Ctrl+Shift+M`: pratinjau ukuran iPhone, Samsung, Pixel, iPad, laptop, atau ukuran
    bebas, dengan tombol putar potret/lanskap.
  - Muat ulang tanpa cache `Ctrl+Shift+R` / `Ctrl+F5`, matikan JavaScript per tab, matikan cache HTTP.
  - **Penampil JSON**: file JSON tampil sebagai pohon berwarna (Pohon / Rapi / Mentah, salin, saring kunci).
  - Port remote debugging (Pengaturan → Performa) untuk Chrome DevTools eksternal, Playwright, atau Puppeteer.

### Diperbaiki
- Tombol tutup (✕) tab kini selalu terlihat. Pada tab yang disematkan, tombol muncul saat kursor di atasnya.

## [0.6.0] - 2026-12-02

### Ditambahkan
- **Fitur bawaan pengganti ekstensi** (tanpa kode pihak ketiga, bisa diatur di Pengaturan → Fitur):
  - **Pengunduh video** (yt-dlp): YouTube, Instagram, TikTok, Facebook, X, Vimeo, dan 1.700+ situs lain.
    Pilihan MP4 kompatibel (H.264) hingga 1080p, kualitas tertinggi hingga 4K, atau audio MP3/M4A.
    Tombol film di bilah alamat, klik kanan "Unduh video ini", atau `Ctrl+Shift+D`.
  - **Pemblokir iklan YouTube**: data iklan dihapus dari respons pemutar, iklan yang lolos dilewati,
    banner/iklan feed disembunyikan, popup anti-adblock ditutup.
  - **Lewati sponsor YouTube** memakai data SponsorBlock (privat: hanya awalan hash ID video yang dikirim).
  - **Penghilang banner cookie**: menolak atau menutup popup persetujuan cookie otomatis.
  - **Pengatur kecepatan video** di semua situs: S lebih lambat, D lebih cepat, R normal.
- **Screenshot ala Firefox** (`Ctrl+Shift+X` atau ikon kamera): pilih area, area terlihat, atau seluruh
  halaman, lalu **edit** dengan panah, kotak, elips, garis, pena, stabilo, teks, nomor urut,
  sensor/pikselasi, dan potong. Undo/redo, salin, atau simpan.
- Mode `--selftest` untuk memeriksa kelengkapan paket.

## [0.5.5] - 2026-12-02

### Diubah
- Semua kontrol dibuat elegan dan seragam: dropdown berbentuk kapsul dengan chevron, daftar pilihan
  berupa kartu, spinbox, kotak centang bertanda centang, radio, tombol, kolom teks, scrollbar, tooltip.
- Pemilih AI di panel samping kini berupa tombol segmen (Claude | ChatGPT | Gemini).
- Tombol "Sinkronisasi…" ditambahkan di Pengelola Password dan dialog Pengaturan.

## [0.5.4] - 2026-12-02

### Diperbaiki
- Scrollbar halaman tidak menempel ke tepi kanan jendela karena ada jarak dan garis di sekeliling
  halaman. Kini halaman menempel penuh ke tepi kanan dan bawah; garis pemisah hanya di kiri-atas.

## [0.5.3] - 2026-12-02

### Diperbaiki
- Ikon di dock/launcher Linux tampil sebagai ikon gerigi bawaan saat Raja Browser dijalankan dari
  source. Kini entri menu aplikasi dan ikon (16–512 px) dipasang dan diperbarui otomatis.

## [0.5.2] - 2026-12-02

### Ditambahkan
- Identitas visual baru: ikon mahkota emas di atas ungu kerajaan, dan logo dengan wordmark serif.
  Dipakai di jendela, halaman tab baru, installer Windows, dan paket .deb (ikon 16–512 px).
- README baru dengan logo dan screenshot (mengikuti tema terang/gelap GitHub).

### Diubah
- Saran password kini hanya untuk domain yang persis sama dengan halaman yang dibuka. Saran dari
  subdomain lain bisa diaktifkan di Pengaturan → Privasi. Kartu dibatasi 6 akun, dengan
  "Tampilkan semua" untuk sisanya.

## [0.5.1] - 2026-12-02

### Ditambahkan
- Kartu saran password saat kolom login/daftar diklik: avatar, username, dan situs asal.
- Akun dari situs lain di domain yang sama ikut ditawarkan (mis. akun `siakad.rokania.ac.id` di
  `portal.rokania.ac.id`). Pengisian otomatis tanpa klik tetap hanya untuk akun yang cocok persis.
- Saran "Gunakan password kuat" di formulir pendaftaran.

### Diubah
- Bilah "Simpan password?" didesain ulang (ikon, ringkasan akun, tombol Simpan berwarna aksen).

### Diperbaiki
- Password yang diimpor tidak pernah ditawarkan jika situs punya lebih dari satu akun atau jika
  akun tersimpan untuk subdomain lain.

## [0.5.0] - 2026-12-02

### Ditambahkan
- **Split view** (`Ctrl+Shift+E`): dua tab berdampingan dengan tombol tukar dan tutup.
- **Workspace**: kumpulan tab terpisah, bisa dibuat, diganti nama, dan dihapus; tab bisa dipindah antar-workspace.
- **Sematkan tab** dan **cari tab** (`Ctrl+Shift+F`).
- **Halaman riwayat** (`Ctrl+H`) yang dikelompokkan per hari. Riwayat kini menyimpan waktu kunjungan.
- **Hapus data penjelajahan** (`Ctrl+Shift+Delete`) per rentang waktu dan per container.
- **Simpan sebagai PDF** (`Ctrl+S`), **cetak** (`Ctrl+P`), **screenshot halaman penuh** (`Ctrl+Alt+S`).
- **Terjemahkan halaman** lewat Google Translate atau panel AI; bahasa tujuan bisa diatur.
- **Video mengambang** (mini player yang selalu di atas).
- **Generator password** untuk formulir pendaftaran.
- **DNS terenkripsi** (DNS-over-HTTPS) dengan pilihan penyedia.
- **Sinkronisasi** bookmark, password, pengaturan, dan riwayat lewat file terenkripsi di folder cloud pilihan.
- Menu utama ditata ulang menjadi submenu Halaman, Tab dan workspace, dan Alat.

### Catatan
- Ekstensi Chrome belum disertakan: mengaktifkan ekstensi memicu crash di Qt/PySide6 6.12.1.

## [0.4.0] - 2026-12-02

### Diubah
- Tampilan bagian atas dirombak: bilah alamat menyatu (kapsul) dengan ikon keamanan, domain
  ditebalkan, label container, serta tombol reader, bookmark, dan perisai di dalamnya.
- Halaman web tampil sebagai kartu dengan tepi membulat; garis progres pindah ke atas kartu.
- Tombol "Tab baru" di sidebar rata kiri; pilihan container lewat tombol terpisah.
- Tombol Beranda pindah ke menu (shortcut `Alt+Home`).

### Ditambahkan
- Info situs (klik ikon gembok): status HTTPS, jumlah pelacak diblokir, perlindungan per situs,
  daftar izin situs yang bisa dicabut, reset zoom, salin alamat.
- Peringatan visual untuk situs HTTP yang tidak aman.

## [0.3.1] - 2026-12-02

### Diperbaiki
- Teks di dialog Pengaturan, Bookmark, Password, Unduhan, Impor, dan Tentang tidak terlihat saat
  tema Raja Browser gelap tapi tema sistem terang. Semua dialog kini mengikuti tema Raja Browser.
- Label "Container & AI" dan "Tentang & update" tampil dengan garis bawah yang salah.

## [0.3.0] - 2026-12-02

### Ditambahkan
- Notifikasi update di dalam aplikasi, unduh otomatis di latar belakang dengan verifikasi SHA-256,
  dan pasang dengan satu klik (atau otomatis saat aplikasi ditutup).
- Dialog "Tentang & update" berisi versi dan catatan perubahan.
- Paket instalasi: installer Windows (`.exe`) dan paket Debian/Ubuntu (`.deb`), dibangun otomatis
  oleh GitHub Actions untuk setiap rilis.
- Ikon aplikasi (mahkota).

### Diubah
- Nama aplikasi menjadi **Raja Browser**. Data dari `~/.config/fusi` dan `~/.local/share/fusi`
  dipindahkan otomatis.

## [0.2.0] - 2026-12-02

### Ditambahkan
- Bookmark: bilah bookmark dengan folder, dialog `Ctrl+D`, pengelola bookmark.
- Pengelola unduhan (`Ctrl+J`).
- Pengelola password terenkripsi dengan tawaran simpan dan isi otomatis.
- Impor bookmark, riwayat, dan password dari Chrome-family dan Firefox.
- Command palette (`Ctrl+K`).

## [0.1.0] - 2026-12-02

### Ditambahkan
- Prototipe awal (nama lama: Fusi): mesin Chromium, pemblokir iklan & pelacak, container tabs,
  tab vertikal & tidur tab, reader mode, DevTools, panel AI, pengaturan dinamis.
