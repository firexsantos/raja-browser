#!/usr/bin/env python3
"""Tandatangani dist/raja-firefox-<versi>.xpi di addons.mozilla.org (kanal "unlisted": tidak tampil di toko).

Kunci API (https://addons.mozilla.org/developers/addon/api/key/) dibaca dari variabel lingkungan
AMO_JWT_ISSUER / AMO_JWT_SECRET, atau dari file ~/.raja-browser-signing/amo.env berisi:
    AMO_JWT_ISSUER=user:12345:67
    AMO_JWT_SECRET=....
File itu tidak pernah di-commit (simpan dengan chmod 600). Kunci tidak pernah dicetak.

Hasil: dist/raja-firefox-<versi>-signed.xpi — bisa dipasang permanen di Firefox biasa.
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = "https://addons.mozilla.org/api/v5"
KEYFILE = Path.home() / ".raja-browser-signing/amo.env"


def creds():
    env = dict(os.environ)
    if KEYFILE.exists():
        for line in KEYFILE.read_text("utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                env.setdefault(k.strip(), v.strip())
    iss, sec = env.get("AMO_JWT_ISSUER"), env.get("AMO_JWT_SECRET")
    if not iss or not sec:
        sys.exit(f"Kunci API AMO tidak ditemukan. Isi {KEYFILE} (lihat docstring skrip ini).")
    return iss, sec


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def jwt(iss, sec):
    now = int(time.time())
    head = b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    body = b64(json.dumps({"iss": iss, "jti": secrets.token_hex(16), "iat": now, "exp": now + 60}).encode())
    sig = b64(hmac.new(sec.encode(), f"{head}.{body}".encode(), hashlib.sha256).digest())
    return f"{head}.{body}.{sig}"


def call(method, path, key, data=None, files=None, raw=False):
    url = path if path.startswith("http") else API + path
    headers = {"Authorization": f"JWT {jwt(*key)}", "User-Agent": "raja-firefox-sign"}
    payload = None
    if files:
        boundary = secrets.token_hex(12)
        parts = []
        for k, v in (data or {}).items():
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
        for k, p in files.items():
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"; filename="{p.name}"\r\n'
                         f"Content-Type: application/x-xpinstall\r\n\r\n".encode() + p.read_bytes() + b"\r\n")
        payload = b"".join(parts) + f"--{boundary}--\r\n".encode()
        headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
    elif data is not None:
        payload = json.dumps(data).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=payload, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            body = r.read()
            return body if raw else json.loads(body or b"{}")
    except urllib.error.HTTPError as e:
        if e.code == 404 and method == "GET" and not raw:
            return None
        sys.exit(f"AMO menolak ({e.code}) {method} {url}:\n{e.read().decode(errors='replace')[:1500]}")


def wait(fn, done, what, timeout=int(os.environ.get("AMO_WAIT", "900"))):
    start = time.time()
    while True:
        r = fn()
        if done(r):
            return r
        if time.time() - start > timeout:
            sys.exit(f"Waktu habis menunggu {what}")
        print(f"  menunggu {what}…")
        time.sleep(10)


def main():
    key = creds()
    mf = json.loads((ROOT / "dist/firefox-ext/manifest.json").read_text("utf-8"))
    ver, guid = mf["version"], mf["browser_specific_settings"]["gecko"]["id"]
    xpi = ROOT / f"dist/raja-firefox-{ver}.xpi"
    if not xpi.exists():
        sys.exit("Jalankan dulu: python3 scripts/build_firefox.py")

    # versi ini sudah pernah dikirim? lanjutkan saja (menunggu tanda tangan / mengunduh), jangan unggah ulang
    v = None
    if call("GET", f"/addons/addon/{guid}/", key) is not None:
        found = call("GET", f"/addons/addon/{guid}/versions/?filter=all_with_unlisted", key) or {}
        v = next((x for x in found.get("results", []) if x["version"] == ver), None)
        if v:
            print(f"Versi {ver} sudah dikirim (status: {v['file']['status']}), melanjutkan…")

    if v is None:
        print(f"Mengunggah {xpi.name} (kanal unlisted)…")
        up = call("POST", "/addons/upload/", key, data={"channel": "unlisted"}, files={"upload": xpi})
        up = wait(lambda: call("GET", f"/addons/upload/{up['uuid']}/", key), lambda r: r["processed"], "validasi Mozilla")
        if not up["valid"]:
            sys.exit("Validasi gagal:\n" + json.dumps(up.get("validation"), indent=1, ensure_ascii=False)[:3000])
        if call("GET", f"/addons/addon/{guid}/", key) is None:
            print("Mendaftarkan add-on baru…")
            v = call("POST", "/addons/addon/", key, data={"version": {"upload": up["uuid"]}})["version"]
        else:
            print("Menambah versi baru…")
            v = call("POST", f"/addons/addon/{guid}/versions/", key, data={"upload": up["uuid"]})

    if v["file"]["status"] == "disabled":
        sys.exit("Mozilla menolak/menonaktifkan versi ini — cek email dari Mozilla atau halaman Developer Hub.")
    v = wait(lambda: call("GET", f"/addons/addon/{guid}/versions/{v['id']}/", key),
             lambda r: r and r.get("file", {}).get("status") == "public", "tanda tangan Mozilla")
    out = ROOT / f"dist/raja-firefox-{ver}-signed.xpi"
    out.write_bytes(call("GET", v["file"]["url"], key, raw=True))
    print(f"Selesai: {out}")


if __name__ == "__main__":
    main()
