"""Cetak bagian CHANGELOG untuk satu versi (dipakai sebagai catatan rilis di GitHub)."""
import re
import sys
from pathlib import Path

version = sys.argv[1].lstrip("v")
text = Path(__file__).resolve().parents[1].joinpath("CHANGELOG.md").read_text("utf-8")
m = re.search(r"^## \[%s\][^\n]*\n(.*?)(?=^## \[|\Z)" % re.escape(version), text, re.S | re.M)
print(m.group(1).strip() if m else f"Raja Browser {version}")
