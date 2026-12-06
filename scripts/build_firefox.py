#!/usr/bin/env python3
"""Bangun ekstensi Firefox "Raja: Blokir Iklan & Privasi" dari folder firefox/ + aset bersama Raja Browser Android.

Hasil:
  dist/firefox-ext/              folder siap dimuat (about:debugging → Muat Pengaya Sementara → manifest.json)
  dist/raja-firefox-<versi>.xpi  paket untuk ditandatangani di addons.mozilla.org

Skrip fitur (iklan YouTube, SponsorBlock, banner cookie, kecepatan video), daftar blokir, beranda, dan ikon
diambil dari sumber yang sama dengan aplikasi Android agar tidak ada salinan ganda di repo.
"""
import json
import re
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "firefox"
ASSETS = ROOT / "android/app/src/main/assets"
OUT = ROOT / "dist/firefox-ext"
SHARED_JS = ["youtube_adblock", "sponsorblock", "cookie_banners", "video_speed"]
CHUNK = 10000                      # domain per aturan declarativeNetRequest
HOST_RE = re.compile(r"(?:[a-z0-9](?:[a-z0-9_-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{1,62}")


def domains():
    seen, out = set(), []
    for line in (ASSETS / "adblock_hosts.txt").read_text("utf-8").splitlines():
        d = line.strip().lower()
        if d and not d.startswith("#") and HOST_RE.fullmatch(d) and d not in seen:
            seen.add(d)
            out.append(d)
    return out


def build():
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(SRC, OUT)

    for name in SHARED_JS:
        shutil.copy(ASSETS / "js" / f"{name}.js", OUT / "content" / f"{name}.js")

    icons = OUT / "icons"
    icons.mkdir(exist_ok=True)
    for size in (16, 32, 48, 128):
        shutil.copy(ROOT / f"assets/icons/raja-{size}.png", icons / f"raja-{size}.png")

    # beranda: home.html Android tanpa skrip inline (dilarang CSP ekstensi) + newtab.js
    html = (ASSETS / "home/home.html").read_text("utf-8")
    html = re.sub(r"<script>.*?</script>", '<script src="newtab.js"></script>', html, flags=re.S)
    (OUT / "newtab/newtab.html").write_text(html, "utf-8")
    shutil.copy(ASSETS / "home/raja.svg", OUT / "newtab/raja.svg")

    # aturan pemblokir: blokir domain pihak ketiga (situs itu sendiri tidak pernah diblokir), kecuali navigasi utama
    doms = domains()
    rules_dir = OUT / "rules"
    rules_dir.mkdir(exist_ok=True)
    resources = []
    for n, i in enumerate(range(0, len(doms), CHUNK), start=1):
        rule = {"id": 1, "priority": 1, "action": {"type": "block"},
                "condition": {"requestDomains": doms[i:i + CHUNK], "domainType": "thirdParty",
                              "excludedResourceTypes": ["main_frame"]}}
        rid = f"adblock{n}"
        (rules_dir / f"{rid}.json").write_text(json.dumps([rule], separators=(",", ":")), "utf-8")
        resources.append({"id": rid, "enabled": True, "path": f"rules/{rid}.json"})

    mf = json.loads((OUT / "manifest.json").read_text("utf-8"))
    mf["declarative_net_request"]["rule_resources"] = resources
    (OUT / "manifest.json").write_text(json.dumps(mf, indent=2, ensure_ascii=False) + "\n", "utf-8")

    xpi = ROOT / f"dist/raja-firefox-{mf['version']}.xpi"
    with zipfile.ZipFile(xpi, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(OUT.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(OUT).as_posix())
    print(f"{len(doms)} domain dalam {len(resources)} aturan")
    print(f"folder : {OUT}")
    print(f"paket  : {xpi} ({xpi.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    sys.exit(build())
