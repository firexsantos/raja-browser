#!/usr/bin/env bash
# Jalankan Fusi Browser. Opsi: ./run.sh [url...]
cd "$(dirname "$(readlink -f "$0")")"
if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
fi
exec .venv/bin/python main.py "$@"
