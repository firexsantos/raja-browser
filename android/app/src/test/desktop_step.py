"""Pembantu uji E2E: jalankan SATU putaran sinkronisasi memakai kode desktop asli (raja/sync.py).
Dipanggil oleh SyncE2ETest.kt. State disimpan di file sementara (tidak menyentuh data pengguna).
    python desktop_step.py <server> <token> <password> <state.json> <local.json>
local.json: {"bookmarks": [...], "passwords": [...], "settings": {...}|null}
Mencetak JSON hasil gabungan {"bookmarks","passwords","settings"}."""
import json
import os
import pathlib
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = pathlib.Path(__file__).resolve().parents[4]   # .../android/app/src/test -> akar repo
sys.path.insert(0, str(ROOT))
from raja import sync  # noqa: E402

server, token, password, state_path, local_path = sys.argv[1:6]
sync.STATE_FILE = pathlib.Path(state_path)
sync._secret = lambda action, value=None, purpose="sync-passphrase": (
    (password if purpose == "sync-passphrase" else token) if action == "get" else True)


class Stub:
    def backend(self):
        return sync.ServerBackend(server, token)

    def mode(self):
        return "server"


local = json.loads(pathlib.Path(local_path).read_text("utf-8"))
snap = {"bookmarks": local.get("bookmarks"), "passwords": local.get("passwords"),
        "history": None, "settings": local.get("settings")}
res = sync.SyncManager._merge(Stub(), snap, True)
state = res.pop("_state")
sync.STATE_FILE.write_text(json.dumps(state), "utf-8")      # seperti _apply di desktop
print(json.dumps({k: res.get(k) for k in ("bookmarks", "passwords", "settings")}, ensure_ascii=False))
