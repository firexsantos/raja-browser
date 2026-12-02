#!/usr/bin/env bash
# Pasang Raja Browser ke menu aplikasi (launcher desktop).
DIR="$(cd "$(dirname "$0")" && pwd)"
APPS=~/.local/share/applications
mkdir -p "$APPS"
rm -f "$APPS/fusi.desktop"   # launcher dari nama lama
cat > "$APPS/raja-browser.desktop" <<DESK
[Desktop Entry]
Name=Raja Browser
Comment=Browser ringan: Chromium + privasi ala Firefox + panel AI
Exec=$DIR/run.sh %U
Icon=$DIR/assets/raja.png
Terminal=false
Type=Application
Categories=Network;WebBrowser;
MimeType=text/html;x-scheme-handler/http;x-scheme-handler/https;
StartupWMClass=raja-browser
DESK
update-desktop-database "$APPS" 2>/dev/null
echo "Raja Browser terpasang di menu aplikasi."
