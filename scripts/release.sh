#!/usr/bin/env bash
# Terbitkan versi baru:  bash scripts/release.sh 0.4.0
# 1) ganti versi di raja/__init__.py  2) pastikan CHANGELOG punya bagian "## [0.4.0]"
# 3) commit + tag v0.4.0 + push  ->  GitHub Actions membangun .exe & .deb lalu membuat Release.
set -euo pipefail
cd "$(dirname "$0")/.."
V=${1:?pakai: scripts/release.sh MAYOR.MINOR.PATCH}
[[ $V =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "format versi harus X.Y.Z"; exit 1; }
git diff --quiet && git diff --cached --quiet || { echo "masih ada perubahan yang belum di-commit"; exit 1; }
git rev-parse "v$V" >/dev/null 2>&1 && { echo "tag v$V sudah ada"; exit 1; }
grep -q "^## \[$V\]" CHANGELOG.md || {
  # ubah "## [Belum dirilis]" menjadi versi ini, atau minta diisi dulu
  if grep -q "^## \[Belum dirilis\]" CHANGELOG.md; then
    sed -i "s/^## \[Belum dirilis\].*/## [$V] - $(date +%F)/" CHANGELOG.md
  else
    echo "tambahkan dulu bagian '## [$V]' (atau '## [Belum dirilis]') di CHANGELOG.md"; exit 1
  fi
}
sed -i "s/^__version__ = \".*\"/__version__ = \"$V\"/" raja/__init__.py
git add raja/__init__.py CHANGELOG.md
git commit -q -m "Rilis v$V"
git tag -a "v$V" -m "Raja Browser v$V"
git push -q origin HEAD "v$V"
echo "v$V dipush. Pantau build: gh run watch  |  hasil: gh release view v$V"
