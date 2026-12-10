"""Pemeriksa & pemasang update Raja Browser.

Cara memasang dipilih otomatis sesuai cara aplikasi dijalankan:
  - "windows" : versi terkompilasi di Windows  -> unduh *-setup.exe, pasang diam-diam, jalankan ulang
  - "deb"     : dipasang dari .deb di /opt       -> unduh .deb, pasang lewat pkexec (minta password)
  - "git"     : dijalankan dari clone git        -> git pull + pip install, jalankan ulang
  - "portable": biner Linux di luar /opt         -> hanya notifikasi + tautan unduhan
  - "mac"     : aplikasi macOS (.app dari .dmg)  -> hanya notifikasi + tautan unduhan .dmg

Rilis diambil dari GitHub Releases. Setiap file diverifikasi dengan SHA256SUMS sebelum dipasang.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from . import APP_REPO, ROOT, __version__
from .config import DATA_DIR

UPDATE_DIR = DATA_DIR / "updates"
API = "https://api.github.com/repos/{repo}/releases/latest"


def parse_version(s):
    nums = [int(x) for x in re.findall(r"\d+", (s or "").lstrip("vV"))[:3]]
    return tuple(nums + [0] * (3 - len(nums)))


def install_kind():
    if getattr(sys, "frozen", False):
        if sys.platform == "win32":
            return "windows"
        if sys.platform == "darwin":
            return "mac"
        if str(Path(sys.executable).resolve()).startswith("/opt/raja-browser"):
            return "deb"
        return "portable"
    if (ROOT / ".git").exists() and shutil.which("git"):
        return "git"
    return "source"


KIND_LABEL = {"windows": "Installer Windows", "deb": "Paket .deb", "git": "Source (git)",
              "portable": "Portabel", "source": "Source", "mac": "macOS (.dmg)"}


def changelog_section(text, version):
    """Ambil bagian '## [versi]' dari CHANGELOG."""
    m = re.search(r"^## \[%s\][^\n]*\n(.*?)(?=^## \[|\Z)" % re.escape(version.lstrip("v")),
                  text, re.S | re.M)
    return m.group(1).strip() if m else ""


def _run(cmd, **kw):
    kw.setdefault("capture_output", True)
    kw.setdefault("text", True)
    kw.setdefault("timeout", 120)
    if sys.platform == "win32":
        kw.setdefault("creationflags", 0x08000000)  # CREATE_NO_WINDOW
    return subprocess.run(cmd, **kw)


class Updater(QObject):
    available = Signal(dict)     # ada versi baru
    progress = Signal(str)       # pesan status unduhan/pemasangan
    ready = Signal(dict)         # file sudah diunduh & terverifikasi, siap dipasang
    up_to_date = Signal(str)
    failed = Signal(str)
    restart_required = Signal()  # pemasangan selesai, aplikasi perlu dijalankan ulang

    def __init__(self, config):
        super().__init__()
        self.config = config
        self.kind = install_kind()
        self.latest = None
        self.prepared = None
        self._busy = False

    # ------------------------------------------------------------ pemeriksaan
    def repo(self):
        return self.config.get("update.repo") or APP_REPO

    def check(self, manual=False):
        if self._busy:
            return
        threading.Thread(target=self._check, args=(manual,), daemon=True).start()

    def _check(self, manual):
        self._busy = True
        try:
            info = self._latest_git() if self.kind == "git" else self._latest_release()
        except Exception as e:
            if manual:
                self.failed.emit(f"Gagal memeriksa update: {e}")
            return
        finally:
            self._busy = False
        if not info or parse_version(info["version"]) <= parse_version(__version__):
            if manual:
                self.up_to_date.emit(f"Raja Browser sudah versi terbaru (v{__version__}).")
            return
        if not manual and info["version"] == self.config.get("update.skip_version"):
            return
        self.latest = info
        self.available.emit(info)
        if self.config.get("update.auto_download", True):
            self.download(info)

    def _token(self):
        tok = os.environ.get("GITHUB_TOKEN")
        if not tok and shutil.which("gh"):
            try:
                r = _run(["gh", "auth", "token"], timeout=10)
                tok = r.stdout.strip() if r.returncode == 0 else None
            except (OSError, subprocess.SubprocessError):
                tok = None
        return tok

    def _get(self, url, accept="application/vnd.github+json", token=None):
        headers = {"Accept": accept, "User-Agent": f"RajaBrowser/{__version__}"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30)

    def _latest_release(self):
        url = API.format(repo=self.repo())
        token = None
        try:
            r = self._get(url)
        except urllib.error.HTTPError as e:
            if e.code not in (401, 403, 404):
                raise
            # repo privat: coba dengan token milik pengguna (env GITHUB_TOKEN atau `gh auth token`)
            token = self._token()
            if not token:
                if e.code == 404:
                    raise RuntimeError("belum ada rilis, atau repo bersifat privat")
                raise
            r = self._get(url, token=token)
        data = json.loads(r.read().decode())
        self._auth = token
        return {
            "version": data["tag_name"].lstrip("v"),
            "notes": data.get("body") or "",
            "url": data.get("html_url", ""),
            "assets": {a["name"]: a["url"] for a in data.get("assets", [])},
        }

    def _latest_git(self):
        r = _run(["git", "-C", str(ROOT), "fetch", "--tags", "--quiet", "origin"], timeout=60)
        if r.returncode != 0:
            raise RuntimeError(r.stderr.strip() or "git fetch gagal")
        r = _run(["git", "-C", str(ROOT), "tag", "--list", "v*", "--sort=-v:refname"])
        tags = [t for t in r.stdout.split() if t]
        if not tags:
            return None
        tag = tags[0]
        cl = _run(["git", "-C", str(ROOT), "show", f"{tag}:CHANGELOG.md"])
        return {"version": tag.lstrip("v"), "tag": tag, "notes": changelog_section(cl.stdout, tag),
                "url": f"https://github.com/{self.repo()}/releases/tag/{tag}", "assets": {}}

    # ------------------------------------------------------------ unduh
    def asset_for(self, info):
        names = list(info.get("assets", {}))
        if self.kind == "windows":
            return next((n for n in names if n.endswith("-setup.exe")), None)
        if self.kind == "deb":
            return next((n for n in names if n.endswith("_amd64.deb")), None)
        return None

    def download(self, info):
        if self.kind == "git":
            self.prepared = info
            self.ready.emit(info)
            return
        if self.kind in ("portable", "source", "mac"):
            return  # tidak bisa dipasang otomatis; notifikasi saja (macOS: unduh .dmg baru)
        threading.Thread(target=self._download, args=(info,), daemon=True).start()

    def _download(self, info):
        name = self.asset_for(info)
        if not name:
            self.failed.emit("Rilis ini tidak punya file untuk sistem Anda")
            return
        try:
            UPDATE_DIR.mkdir(parents=True, exist_ok=True)
            dest = UPDATE_DIR / name
            sums = self._fetch_sums(info)
            expected = sums.get(name)
            if not expected:
                raise RuntimeError("SHA256SUMS tidak memuat file ini")
            if not (dest.exists() and _sha256(dest) == expected):
                self._fetch_asset(info["assets"][name], dest, name)
                if _sha256(dest) != expected:
                    dest.unlink(missing_ok=True)
                    raise RuntimeError("checksum tidak cocok, file dibuang")
            info = dict(info, file=str(dest))
            self.prepared = info
            self.ready.emit(info)
        except Exception as e:
            self.failed.emit(f"Gagal mengunduh update: {e}")

    def _fetch_sums(self, info):
        url = info["assets"].get("SHA256SUMS")
        if not url:
            return {}
        text = self._get(url, accept="application/octet-stream", token=getattr(self, "_auth", None)) \
            .read().decode()
        out = {}
        for line in text.splitlines():
            parts = line.split()
            if len(parts) == 2:
                out[parts[1].lstrip("*")] = parts[0].lower()
        return out

    def _fetch_asset(self, url, dest, name):
        r = self._get(url, accept="application/octet-stream", token=getattr(self, "_auth", None))
        total = int(r.headers.get("Content-Length") or 0)
        tmp = dest.with_suffix(dest.suffix + ".part")
        got, last = 0, 0.0
        with open(tmp, "wb") as f:
            while True:
                chunk = r.read(1 << 16)
                if not chunk:
                    break
                f.write(chunk)
                got += len(chunk)
                if time.monotonic() - last > 1:
                    last = time.monotonic()
                    pct = f" {got * 100 // total}%" if total else ""
                    self.progress.emit(f"Mengunduh update {name}{pct}…")
        tmp.replace(dest)

    # ------------------------------------------------------------ pasang
    def install(self, info=None, relaunch=True):
        """Mulai pemasangan. Mengembalikan True jika aplikasi harus ditutup sekarang."""
        info = info or self.prepared
        if not info:
            return False
        if self.kind == "windows":
            return self._install_windows(info, relaunch)
        if self.kind == "deb":
            threading.Thread(target=self._install_deb, args=(info,), daemon=True).start()
            return False
        if self.kind == "git":
            threading.Thread(target=self._install_git, args=(info, relaunch), daemon=True).start()
            return False
        return False

    def install_on_exit(self):
        """Dipanggil saat aplikasi ditutup: pasang diam-diam tanpa menjalankan ulang.
        Paket .deb dilewati karena butuh password admin (ditawarkan lagi saat dibuka)."""
        info = self.prepared
        if not info:
            return
        if self.kind == "windows":
            self._install_windows(info, relaunch=False)
        elif self.kind == "git":
            cmd = (f'git -C "{ROOT}" pull --ff-only --quiet && '
                   f'"{sys.executable}" -m pip install -q -r "{ROOT / "requirements.txt"}"')
            subprocess.Popen(["sh", "-c", cmd], start_new_session=True, close_fds=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _install_windows(self, info, relaunch):
        exe = sys.executable
        script = Path(tempfile.gettempdir()) / "raja-browser-update.cmd"
        lines = ["@echo off", "timeout /t 2 /nobreak >nul",
                 f'"{info["file"]}" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS']
        if relaunch:
            lines.append(f'start "" "{exe}"')
        script.write_text("\r\n".join(lines) + "\r\n", "utf-8")
        subprocess.Popen(["cmd", "/c", str(script)], creationflags=0x00000008 | 0x08000000,
                         close_fds=True)  # DETACHED_PROCESS | CREATE_NO_WINDOW
        return True

    def _install_deb(self, info):
        f = info["file"]
        if shutil.which("pkexec"):
            self.progress.emit("Memasang update… (masukkan password jika diminta)")
            r = _run(["pkexec", "apt-get", "install", "-y", "--allow-downgrades", f], timeout=900)
            if r.returncode == 0:
                self.restart_required.emit()
                return
            self.failed.emit("Pemasangan dibatalkan atau gagal: " + (r.stderr.strip()[-300:] or str(r.returncode)))
        else:
            _run(["xdg-open", f], timeout=10)
            self.progress.emit("Membuka pemasang paket…")

    def _install_git(self, info, relaunch):
        self.progress.emit("Memperbarui source (git pull)…")
        r = _run(["git", "-C", str(ROOT), "pull", "--ff-only", "--quiet"], timeout=300)
        if r.returncode != 0:
            self.failed.emit("git pull gagal: " + r.stderr.strip()[-300:])
            return
        self.progress.emit("Memasang dependensi…")
        r = _run([sys.executable, "-m", "pip", "install", "-q", "-r", str(ROOT / "requirements.txt")],
                 timeout=900)
        if r.returncode != 0:
            self.failed.emit("pip install gagal: " + r.stderr.strip()[-300:])
            return
        if relaunch:
            self.restart_required.emit()

    @staticmethod
    def relaunch():
        """Jalankan ulang aplikasi (proses baru) — pemanggil lalu menutup aplikasi."""
        if getattr(sys, "frozen", False):
            exe = "/opt/raja-browser/raja-browser" if install_kind() == "deb" else sys.executable
            subprocess.Popen([exe], close_fds=True, start_new_session=True)
        else:
            subprocess.Popen([sys.executable, str(ROOT / "main.py")], close_fds=True,
                             start_new_session=True, cwd=str(ROOT))


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()
