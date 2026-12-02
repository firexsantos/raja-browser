"""Dekripsi password Firefox (logins.json) memakai libnss3. Dijalankan sebagai proses
terpisah, karena Chromium di proses utama sudah memakai NSS dan NSS hanya boleh
diinisialisasi sekali per proses.

Pemakaian: python ff_decrypt.py <folder-profil>   -> JSON di stdout
"""
import base64
import ctypes
import ctypes.util
import json
import sys
from pathlib import Path


class SECItem(ctypes.Structure):
    _fields_ = [("type", ctypes.c_uint), ("data", ctypes.POINTER(ctypes.c_ubyte)), ("len", ctypes.c_uint)]


def load_nss():
    if sys.platform == "win32":
        import os
        for d in (os.environ.get("ProgramFiles", r"C:\Program Files") + r"\Mozilla Firefox",
                  os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)") + r"\Mozilla Firefox"):
            if Path(d, "nss3.dll").exists():
                os.add_dll_directory(d)
                os.environ["PATH"] = d + os.pathsep + os.environ.get("PATH", "")
                return ctypes.CDLL(str(Path(d, "nss3.dll")))
        raise RuntimeError("Firefox (nss3.dll) tidak ditemukan di Program Files")
    names = [ctypes.util.find_library("nss3"), "libnss3.so", "/usr/lib/x86_64-linux-gnu/libnss3.so",
             "/usr/lib64/libnss3.so", "/usr/lib/libnss3.so"]
    for n in names:
        if not n:
            continue
        try:
            return ctypes.CDLL(n)
        except OSError:
            continue
    raise RuntimeError("libnss3 tidak ditemukan (pasang paket libnss3)")


def main(profile):
    profile = Path(profile)
    logins_file = profile / "logins.json"
    if not logins_file.exists():
        print(json.dumps({"logins": [], "error": None}))
        return
    nss = load_nss()
    nss.NSS_Init.argtypes = [ctypes.c_char_p]
    nss.PK11_GetInternalKeySlot.restype = ctypes.c_void_p
    nss.PK11_NeedLogin.argtypes = [ctypes.c_void_p]
    nss.PK11_CheckUserPassword.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    nss.PK11_FreeSlot.argtypes = [ctypes.c_void_p]
    nss.PK11SDR_Decrypt.argtypes = [ctypes.POINTER(SECItem), ctypes.POINTER(SECItem), ctypes.c_void_p]
    nss.SECITEM_ZfreeItem.argtypes = [ctypes.POINTER(SECItem), ctypes.c_int]

    if nss.NSS_Init(b"sql:" + str(profile).encode()) != 0:
        raise RuntimeError("NSS_Init gagal untuk profil ini")
    try:
        slot = nss.PK11_GetInternalKeySlot()
        if slot and nss.PK11_NeedLogin(slot) and nss.PK11_CheckUserPassword(slot, b"") != 0:
            nss.PK11_FreeSlot(slot)
            print(json.dumps({"logins": [], "error": "Profil Firefox ini memakai Primary Password; "
                                                    "nonaktifkan dulu di Firefox lalu coba lagi."}))
            return
        if slot:
            nss.PK11_FreeSlot(slot)

        def dec(b64):
            raw = base64.b64decode(b64)
            buf = (ctypes.c_ubyte * len(raw)).from_buffer_copy(raw)
            inp = SECItem(0, buf, len(raw))
            out = SECItem(0, None, 0)
            if nss.PK11SDR_Decrypt(ctypes.byref(inp), ctypes.byref(out), None) != 0:
                return None
            try:
                return ctypes.string_at(out.data, out.len).decode("utf-8", "replace")
            finally:
                nss.SECITEM_ZfreeItem(ctypes.byref(out), 0)

        data = json.loads(logins_file.read_text("utf-8"))
        out, failed = [], 0
        for lg in data.get("logins", []):
            user, pw = dec(lg.get("encryptedUsername", "")), dec(lg.get("encryptedPassword", ""))
            if pw is None:
                failed += 1
                continue
            out.append({"url": lg.get("hostname", ""), "username": user or "", "password": pw})
        print(json.dumps({"logins": out, "error": f"{failed} gagal didekripsi" if failed else None}))
    finally:
        nss.NSS_Shutdown()


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except Exception as e:  # laporkan sebagai JSON supaya induk bisa menampilkannya
        print(json.dumps({"logins": [], "error": str(e)}))
