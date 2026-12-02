# Server Sinkronisasi Raja Browser

Server kecil untuk menyinkronkan bookmark, password, pengaturan, dan riwayat Raja Browser antar-perangkat
lewat VPS Anda sendiri. Akun didaftarkan langsung dari browser.

## Keamanan

- **Enkripsi end-to-end.** Data dienkripsi di browser (AES/Fernet, kunci PBKDF2-SHA256 600.000 iterasi
  dari password Anda) sebelum dikirim. Server hanya menyimpan blob terenkripsi. Kalau VPS dibobol, isinya
  tetap tidak terbaca.
- **Password tidak pernah dikirim ke server.** Browser mengirim `auth_key` (turunan PBKDF2 dengan salt
  berbeda dari kunci enkripsi), lalu server meng-hash-nya lagi dengan scrypt.
- Token sesi disimpan di server dalam bentuk hash SHA-256, berlaku 180 hari.
- Batas 10 percobaan login/daftar gagal per IP per 10 menit.
- Pendaftaran bisa dikunci dengan **kode undangan** atau ditutup sama sekali.
- **Jangan lupa password akun.** Tanpa password, data tidak bisa dibuka, termasuk oleh admin server.

## Memasang di VPS (Ubuntu/Debian)

Syarat: VPS dengan Python 3.9+, dan subdomain (mis. `sync.domainanda.com`) yang record DNS A-nya
mengarah ke IP VPS. Port 80 dan 443 harus terbuka.

```bash
# di komputer Anda: salin folder server ke VPS
scp -r server/ user@IP-VPS:~/raja-sync-server
# di VPS:
cd ~/raja-sync-server
sudo bash install.sh sync.domainanda.com KODE-UNDANGAN-ANDA
```

Skrip itu membuat pengguna sistem `raja-sync`, memasang layanan systemd `raja-sync` (data di
`/var/lib/raja-sync`), lalu memasang **Caddy** sebagai reverse proxy dengan **HTTPS otomatis**.

Setelah itu, di Raja Browser:
1. Menu ⋮ → Alat → **☁ Sinkronisasi** (atau tombol Sinkronisasi di Pengelola Password)
2. Pilih **Server sendiri (VPS) dengan akun**
3. Alamat server: `https://sync.domainanda.com`, isi username, password, dan kode undangan,
   lalu klik **Daftar akun baru**
4. Di perangkat lain: alamat dan username yang sama, isi password, lalu klik **Masuk**

## Perintah berguna

```bash
sudo systemctl status raja-sync          # status layanan
sudo journalctl -u raja-sync -f          # log
sudo systemctl edit raja-sync            # ubah RAJA_SYNC_INVITE / RAJA_SYNC_REGISTER=0 (tutup pendaftaran)
sudo cp /var/lib/raja-sync/raja-sync.db ~/backup-raja-sync.db   # cadangan (isinya terenkripsi)
```

## Menjalankan manual / pengembangan

```bash
RAJA_SYNC_INVITE=kode python3 raja_sync_server.py --host 127.0.0.1 --port 8787 --data ./data
```

| Variabel | Arti | Bawaan |
|---|---|---|
| `RAJA_SYNC_REGISTER` | `1` pendaftaran dibuka, `0` ditutup | `1` |
| `RAJA_SYNC_INVITE` | kode undangan wajib saat daftar (kosong = tanpa kode) | kosong |
| `RAJA_SYNC_MAX_MB` | batas ukuran data per akun | `25` |
