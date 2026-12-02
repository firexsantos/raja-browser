#!/usr/bin/env bash
# Pasang Fusi ke menu aplikasi (launcher desktop).
DIR="$(cd "$(dirname "$0")" && pwd)"
mkdir -p ~/.local/share/applications
cat > ~/.local/share/applications/fusi.desktop <<DESK
[Desktop Entry]
Name=Fusi Browser
Comment=Browser ringan: Chromium + privasi ala Firefox + panel AI
Exec=$DIR/run.sh %U
Icon=web-browser
Terminal=false
Type=Application
Categories=Network;WebBrowser;
MimeType=text/html;x-scheme-handler/http;x-scheme-handler/https;
StartupWMClass=fusi
DESK
update-desktop-database ~/.local/share/applications 2>/dev/null
echo "Fusi terpasang di menu aplikasi."
