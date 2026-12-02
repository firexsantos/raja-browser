#!/usr/bin/env bash
# Pasang (ulang) Raja Browser ke menu aplikasi beserta ikonnya.
# Catatan: Raja Browser juga melakukan ini otomatis setiap kali dijalankan dari source.
cd "$(dirname "$(readlink -f "$0")")"
PY=.venv/bin/python; [ -x "$PY" ] || PY=python3
"$PY" -m raja.desktop_integration && echo "Raja Browser terpasang di menu aplikasi."
