# Catatan Perubahan

Semua perubahan penting Raja Browser dicatat di sini. Format versi: `MAYOR.MINOR.PATCH`.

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
