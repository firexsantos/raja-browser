# Raja Browser untuk Android

Aplikasi Android **terpisah** dari versi desktop. Versi desktop memakai Qt WebEngine (Chromium) yang
**tidak tersedia di Android**, jadi versi Android ditulis ulang dengan **Kotlin + WebView bawaan Android**.
Merek, ikon, dan sebagian fitur sama; tetapi ini basis kode sendiri.

## Fitur v1
- Penjelajahan WebView: bilah alamat (cari atau ketik URL), maju/mundur, muat ulang, progres
- **Pemblokir iklan & pelacak** (daftar StevenBlack + EasyPrivacy dibundel, ±125 rb domain)
- Multi-tab sederhana + **tab privat** (incognito)
- Tarik untuk muat ulang, unduhan (lewat Download Manager Android)
- Mode situs desktop, cari di halaman, bagikan, buka di Chrome
- Tema terang/gelap mengikuti sistem, ikon mahkota

## Membangun APK

Perlu Android SDK + JDK 17.

```bash
cd android
JAVA_HOME=/path/ke/jdk-17 ./gradlew :app:assembleDebug
# hasil: app/build/outputs/apk/debug/app-debug.apk
```

APK debug sudah ditandatangani kunci debug Android, jadi bisa langsung dipasang di HP
(aktifkan "Instal dari sumber tidak dikenal"). GitHub Actions juga membangun APK ini untuk setiap rilis.

## Catatan
- Login Google: sama seperti versi desktop, Google bisa memblokir login di WebView. Di Android, gunakan
  akun Google yang sudah masuk di perangkat bila memungkinkan.
- Belum ada: pengelola password, sinkronisasi, DevTools, pengunduh video (fitur desktop).
