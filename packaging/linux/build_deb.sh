#!/usr/bin/env bash
# Bangun paket Debian/Ubuntu: dist/raja-browser_<versi>_amd64.deb
#   bash packaging/linux/build_deb.sh            (versi diambil dari raja/__init__.py)
set -euo pipefail
cd "$(dirname "$0")/../.."
PY=${PYTHON:-python3}
VERSION=${1:-$($PY -c "import raja; print(raja.__version__)")}
PKG=packaging/pkg

echo ">> PyInstaller (versi $VERSION)"
$PY -m PyInstaller packaging/raja.spec --noconfirm --clean --distpath dist --workpath build

echo ">> Menyusun paket"
rm -rf "$PKG"
mkdir -p "$PKG/DEBIAN" "$PKG/opt" "$PKG/usr/bin" "$PKG/usr/share/applications" \
         "$PKG/usr/share/icons/hicolor/scalable/apps" \
         "$PKG/etc/apparmor.d"
cp -a dist/raja-browser "$PKG/opt/raja-browser"
ln -s /opt/raja-browser/raja-browser "$PKG/usr/bin/raja-browser"
for s in 16 24 32 48 64 128 256 512; do
  mkdir -p "$PKG/usr/share/icons/hicolor/${s}x${s}/apps"
  cp "assets/icons/raja-$s.png" "$PKG/usr/share/icons/hicolor/${s}x${s}/apps/raja-browser.png"
done
cp assets/raja.svg "$PKG/usr/share/icons/hicolor/scalable/apps/raja-browser.svg"
cp packaging/linux/raja-browser.desktop "$PKG/usr/share/applications/"
cp packaging/linux/apparmor-raja-browser "$PKG/etc/apparmor.d/raja-browser"
SIZE=$(du -sk "$PKG" | cut -f1)

cat > "$PKG/DEBIAN/control" <<CTRL
Package: raja-browser
Version: $VERSION
Section: web
Priority: optional
Architecture: amd64
Installed-Size: $SIZE
Depends: libnss3, libxkbcommon-x11-0, libxcb-cursor0, libegl1, libfontconfig1, libdbus-1-3, libxcomposite1, libxdamage1, libxrandr2, libxtst6
Maintainer: firexsantos <firexsantos@users.noreply.github.com>
Homepage: https://github.com/firexsantos/raja-browser
Description: Raja Browser - browser ringan berbasis Chromium
 Browser dengan pemblokir iklan & pelacak, container tabs, tab vertikal yang
 bisa tidur, reader mode, pengelola password, dan panel AI (Claude/ChatGPT/Gemini).
CTRL
cp packaging/linux/postinst packaging/linux/postrm "$PKG/DEBIAN/"
chmod 755 "$PKG/DEBIAN/postinst" "$PKG/DEBIAN/postrm"

mkdir -p dist
OUT="dist/raja-browser_${VERSION}_amd64.deb"
dpkg-deb --root-owner-group -Zxz --build "$PKG" "$OUT"
echo ">> Selesai: $OUT ($(du -h "$OUT" | cut -f1))"
