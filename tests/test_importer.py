"""Uji importer dengan profil Chrome & Firefox sintetis (tanpa data asli).

Jalankan:  .venv/bin/python tests/test_importer.py
"""
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cryptography.hazmat.primitives import hashes, padding  # noqa: E402
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes  # noqa: E402
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC  # noqa: E402

from fusi import importer as I  # noqa: E402


def chrome_encrypt(text, secret, prefix=b"v11", domain_hash=False):
    key = PBKDF2HMAC(algorithm=hashes.SHA1(), length=16, salt=b"saltysalt", iterations=1).derive(secret)
    data = (b"H" * 32 if domain_hash else b"") + text.encode()
    p = padding.PKCS7(128).padder()
    data = p.update(data) + p.finalize()
    e = Cipher(algorithms.AES(key), modes.CBC(b" " * 16)).encryptor()
    return prefix + e.update(data) + e.finalize()


def test_chrome_decrypt():
    assert I.chrome_decrypt(chrome_encrypt("a", b"peanuts", b"v10"), []) == "a"
    assert I.chrome_decrypt(chrome_encrypt("b", b"KEY"), [b"KEY"]) == "b"
    assert I.chrome_decrypt(chrome_encrypt("c", b"KEY", domain_hash=True), [b"KEY"], 24) == "c"
    assert I.chrome_decrypt(chrome_encrypt("d", b"KEY"), [b"wrong"]) is None


def test_chrome_profile(tmp):
    cp = tmp / "chrome" / "Default"
    cp.mkdir(parents=True)
    (cp / "Bookmarks").write_text(json.dumps({"roots": {
        "bookmark_bar": {"type": "folder", "name": "Bar", "children": [
            {"type": "url", "name": "GitHub", "url": "https://github.com/"},
            {"type": "folder", "name": "Kerja", "children": [
                {"type": "url", "name": "Jira", "url": "https://jira.example.com/"}]}]},
        "other": {"type": "folder", "name": "Other", "children": []}}}))
    con = sqlite3.connect(cp / "History")
    con.execute("CREATE TABLE urls(url, title, last_visit_time)")
    con.executemany("INSERT INTO urls VALUES(?,?,?)", [("https://a.com/", "A", 2), ("chrome://x", "X", 1)])
    con.commit()
    con.close()
    con = sqlite3.connect(cp / "Login Data")
    con.execute("CREATE TABLE meta(key, value)")
    con.execute("INSERT INTO meta VALUES('version','24')")
    con.execute("CREATE TABLE logins(origin_url, username_value, password_value, blacklisted_by_user)")
    con.execute("INSERT INTO logins VALUES(?,?,?,0)",
                ("https://login.example.com/", "budi", chrome_encrypt("pw", b"peanuts", b"v10", True)))
    con.commit()
    con.close()
    src = I.Source("chromium", "Google Chrome", "Default", cp, "fusi-test-no-keyring")
    assert I.import_bookmarks(src) == [
        ("GitHub", "https://github.com/", "Dari Google Chrome / Bilah bookmark"),
        ("Jira", "https://jira.example.com/", "Dari Google Chrome / Bilah bookmark / Kerja")]
    assert I.import_history(src) == [("https://a.com/", "A")]
    assert I.import_passwords(src) == ([("login.example.com", "budi", "pw")], None)


def test_firefox_places(tmp):
    fp = tmp / "ff"
    fp.mkdir()
    con = sqlite3.connect(fp / "places.sqlite")
    con.execute("CREATE TABLE moz_places(id INTEGER PRIMARY KEY, url, title, last_visit_date, hidden)")
    con.execute("CREATE TABLE moz_bookmarks(id INTEGER PRIMARY KEY, parent, type, title, fk, guid)")
    con.executemany("INSERT INTO moz_places VALUES(?,?,?,?,?)",
                    [(1, "https://mozilla.org/", "Mozilla", 5, 0), (2, "place:x", "q", None, 0)])
    con.executemany("INSERT INTO moz_bookmarks VALUES(?,?,?,?,?,?)", [
        (1, 0, 2, "", None, "root________"), (2, 1, 2, "toolbar", None, "toolbar_____"),
        (10, 2, 1, "Mozilla", 1, "a"), (11, 2, 1, "Query", 2, "b")])
    con.commit()
    con.close()
    src = I.Source("firefox", "Firefox", "t", fp)
    assert I.import_bookmarks(src) == [("Mozilla", "https://mozilla.org/", "Dari Firefox / Bilah bookmark")]
    assert I.import_history(src) == [("https://mozilla.org/", "Mozilla")]
    assert I.import_passwords(src) == ([], None)   # tanpa logins.json


if __name__ == "__main__":
    test_chrome_decrypt()
    with tempfile.TemporaryDirectory() as d:
        test_chrome_profile(Path(d))
        test_firefox_places(Path(d))
    print("Semua uji importer lulus.")
