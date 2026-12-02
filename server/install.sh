#!/usr/bin/env bash
# Pasang server sinkronisasi Raja Browser di VPS Ubuntu/Debian.
#   sudo bash install.sh sync.domainanda.com KODE-UNDANGAN
set -euo pipefail
DOMAIN=${1:?pakai: sudo bash install.sh <domain> <kode-undangan>}
INVITE=${2:?kode undangan wajib (supaya orang lain tidak bisa mendaftar)}
cd "$(dirname "$0")"

echo ">> Pengguna & folder"
id raja-sync >/dev/null 2>&1 || useradd --system --home /var/lib/raja-sync --shell /usr/sbin/nologin raja-sync
install -d -o raja-sync -g raja-sync -m 700 /var/lib/raja-sync
install -d /opt/raja-sync
install -m 755 raja_sync_server.py /opt/raja-sync/

echo ">> Layanan systemd"
sed "s/GANTI-KODE-UNDANGAN/${INVITE}/" raja-sync.service > /etc/systemd/system/raja-sync.service
systemctl daemon-reload
systemctl enable --now raja-sync

echo ">> Caddy (HTTPS otomatis)"
if ! command -v caddy >/dev/null; then
  apt-get update -q
  apt-get install -yq debian-keyring debian-archive-keyring apt-transport-https curl gpg
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' > /etc/apt/sources.list.d/caddy-stable.list
  apt-get update -q && apt-get install -yq caddy
fi
sed "s/sync.domainanda.com/${DOMAIN}/" Caddyfile.example > /etc/caddy/Caddyfile
systemctl reload caddy || systemctl restart caddy

echo ">> Selesai. Di Raja Browser: Sinkronisasi → Server sendiri → https://${DOMAIN}"
curl -fsS "http://127.0.0.1:8787/api/info" && echo
