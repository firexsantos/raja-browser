# Raja Browser untuk Android

Aplikasi Android **terpisah** dari versi desktop. Versi desktop memakai Qt WebEngine (Chromium) yang
**tidak tersedia di Android**, jadi versi Android ditulis ulang dengan **Kotlin + WebView bawaan Android**.
Merek, ikon, format data sinkronisasi, dan sebagian besar fitur sama; tetapi ini basis kode sendiri.

Butuh **Android 8.0 (API 26) atau lebih baru**. Tab privat terisolasi penuh dan container memerlukan
Android System WebView versi baru (fitur *multi-profile*; perbarui lewat Play Store bila perlu).

## Fitur
| Kelompok | Fitur |
|---|---|
| Menjelajah | bilah alamat (cari/URL), multi-tab, tarik untuk muat ulang, mode situs desktop, cari di halaman, bagikan, unggah file, video layar penuh, unduhan |
| Privasi | **tab privat dengan profil terpisah** (cookie & penyimpanan sendiri, dihapus saat tab privat terakhir ditutup), **container** (Pribadi/Kerja/…, cookie terpisah per container), pemblokir iklan & pelacak (±125 rb domain), penghilang banner cookie |
| Video | pemblokir iklan YouTube, **SponsorBlock** (lewati sponsor/intro), pengatur kecepatan video |
| Membaca | mode baca (ukuran huruf, dibacakan), bookmark dan riwayat dengan pencarian |
| Password | **brankas terenkripsi** (AES-256-GCM, kunci di Android Keystore), tawaran simpan saat login, pilih akun untuk mengisi, pembuat password kuat; layar password dikunci biometrik/kunci layar dan diblokir dari screenshot |
| Sinkronisasi | **end-to-end ke server Raja** (VPS sendiri / Raja Cloud) — bookmark, password, riwayat; format & protokol sama dengan desktop |
| Lainnya | screenshot dengan editor (pena, stabilo, panah, kotak, teks), **panel AI** (Claude/ChatGPT/Gemini) + kirim halaman ke AI, lihat sumber halaman, debug jarak jauh (DevTools lewat `chrome://inspect`) |

## Update
Aplikasi mengecek GitHub Releases saat dibuka (maks. tiap 12 jam; bisa dimatikan di Pengaturan). APK baru
diverifikasi dengan `SHA256SUMS` dan tanda tangannya harus sama dengan aplikasi terpasang sebelum layar
pemasangan Android dibuka. Android tidak mengizinkan aplikasi di luar Play Store memasang update tanpa
konfirmasi, jadi pengguna mengetuk "Instal" sekali.

## Kunci tanda tangan rilis
APK rilis ditandatangani satu kunci permanen. Di CI kunci diambil dari GitHub secrets
`ANDROID_KEYSTORE_B64`, `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS`, dan CI menolak merilis APK yang
sertifikatnya bukan kunci itu (SHA-256 `0e3aae9f…0e81952c`). **Simpan cadangan keystore di tempat aman** —
jika hilang, aplikasi tidak bisa diperbarui lagi dan pengguna harus uninstall. Kunci tidak pernah ada di repo.

Build rilis lokal: `RAJA_KEYSTORE=/path/raja-release.jks RAJA_KEYSTORE_PASSWORD=… ./gradlew :app:assembleRelease`.
Build debug memakai ID `com.rajabrowser.app.debug`, jadi bisa terpasang berdampingan dengan versi rilis.

## Tidak ada di Android (dan alasannya)
- **Pengunduh video (yt-dlp)** — yt-dlp adalah program Python; membawanya ke Android perlu runtime Python + ffmpeg yang besar dan rapuh. Tautan video langsung tetap bisa diunduh.
- **DevTools di dalam aplikasi** — WebView tidak menyediakannya; gunakan *debug jarak jauh* (Pengaturan → Pengembang).
- **Impor dari browser lain** — Android tidak mengizinkan aplikasi membaca data browser lain. Impor di desktop, lalu sinkronkan.
- **Split view / workspace / command palette** — kurang relevan di layar ponsel (Android sudah punya layar terpisah).

## Keamanan isi otomatis password
Tidak ada isolated world di WebView, jadi formulir login berkomunikasi lewat `addWebMessageListener`
(origin pengirim dan frame utama diketahui; pesan dari iframe pihak ketiga diabaikan). Password **tidak pernah**
diberikan ke halaman atas permintaan halaman: pengisian hanya terjadi setelah pengguna memilih akun, hanya untuk
domain yang persis sama dan HTTPS, dan domain diperiksa ulang tepat sebelum mengisi.

## Membangun dan menguji

Perlu Android SDK + JDK 17.

```bash
cd android
JAVA_HOME=/path/ke/jdk-17 ./gradlew :app:assembleDebug        # APK debug (ID .debug)
JAVA_HOME=/path/ke/jdk-17 ./gradlew :app:testDebugUnitTest    # uji kompatibilitas sinkronisasi dengan desktop
```

Uji end-to-end sinkronisasi (HP Kotlin ⇄ `server/raja_sync_server.py` ⇄ `raja/sync.py` desktop asli):

```bash
scripts/test_android_sync.sh
```

GitHub Actions menjalankan uji unit dan membangun APK rilis bertanda tangan untuk setiap rilis.
