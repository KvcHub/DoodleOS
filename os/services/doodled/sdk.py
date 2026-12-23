"""The door for apps made with the DoodleOS SDK: $XDG_RUNTIME_DIR/doodle/apps.sock (JSON, one request per line).

Only doodle-run host processes get answers. doodled tells which app is calling from the process at the other
end of the socket (SO_PEERCRED + a pidfd for that exact process, so a recycled process id can't pass as it),
then reads that app's own doodle.json from where it is installed. An app can't claim another app's identity
or permissions by saying so. Requests:
    {"m": "look"}                         appearance
    {"m": "perm", "name": "camera"}       granted | denied | prompt | undeclared
    {"m": "ask", "name": "camera"}        shows the prompt (once), waits for the answer → {"allow": bool}
    {"m": "open-url", "url": "https://…"} opens it in the person's browser, outside the app's sandbox
    {"m": "notice", "what": "clipboard"}  "Notes pasted from your clipboard"
"""
import json
import os
import re
import signal
import socket
import socketserver
import struct
import sys
import threading
import time
from pathlib import Path

import perms
import store

sys.path[:0] = [os.environ.get("DOODLE_SDK_LIB", "/usr/lib/doodle/sdk"), str(Path(__file__).resolve().parents[2] / "sdk" / "lib")]
import doodlepkg as pkg  # noqa: E402

RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR") or store.DATA) / "doodle"
SOCK = RUNTIME / "apps.sock"
SO_PEERPIDFD = getattr(socket, "SO_PEERPIDFD", 77)          # Linux 6.5+
RUN_BINS = {"/usr/bin/doodle-run", *filter(None, os.environ.get("DOODLE_RUN_BIN", "").split(":"))}
WHO_RE = re.compile(r"doodle(-dev)?:" + pkg.ID_RE.pattern)

AI_ASK = None          # doodled sets these: its AI prompt, and a way to open links
OPEN_URL = None

_waiting = {}
_lock = threading.Lock()
_opened = {}

# ---------------------------------------------------------------- who is calling
def peer(sock):
    pid, uid, _gid = struct.unpack("3i", sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i")))
    try:
        pidfd = sock.getsockopt(socket.SOL_SOCKET, SO_PEERPIDFD)
    except OSError:
        try:
            pidfd = os.pidfd_open(pid)                          # older kernels: nearly as good
        except OSError:
            pidfd = -1
    return pid, uid, pidfd

def same_process(pidfd):
    """Is the process we read /proc/<pid> for still the one that connected? (signal 0 only checks.)"""
    if pidfd < 0:
        return False
    try:
        signal.pidfd_send_signal(pidfd, 0)
        return True
    except OSError:
        return False

def identify(pid, pidfd):
    """The calling app (who, id, manifest, name, dev) for a doodle-run host, else None.
    A host's command line is: python3 /usr/bin/doodle-run --host <id> [--dev <folder>] -- [files]."""
    try:
        argv = [a.decode("utf-8", "replace") for a in Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")[:-1]]
        exe = os.readlink(f"/proc/{pid}/exe")
    except OSError:
        return None
    if not same_process(pidfd):                                 # read first, then check: a recycled pid fails here
        return None
    exe_clean = exe.removesuffix(" (deleted)")
    valid_py = (os.path.dirname(exe_clean) == "/usr/bin" and os.path.basename(exe_clean).startswith("python3")) or exe_clean in (sys.executable, os.path.realpath(sys.executable))
    if len(argv) < 4 or not valid_py or argv[1] not in RUN_BINS or argv[2] != "--host":
        return None
    app_id = argv[3]
    if not pkg.ID_RE.fullmatch(app_id):
        return None
    dev = len(argv) > 5 and argv[4] == "--dev"
    if dev:
        try:
            m = pkg.load_manifest(argv[5])
        except pkg.PackageError:
            return None
        if m.get("id") != app_id:
            return None
    else:
        found = pkg.find_app(app_id)
        if not found:
            return None
        m = found[1]
    return {"who": f"doodle-dev:{app_id}" if dev else f"doodle:{app_id}", "id": app_id, "manifest": m,
            "name": str(m.get("name") or app_id)[:40] + (" (development)" if dev else ""), "dev": dev}

# ---------------------------------------------------------------- permissions
def state(who, m, perm):
    declared = m.get("permissions") or {}
    if perm not in pkg.PERMISSIONS:
        return "undeclared"
    if perm not in declared:
        return "undeclared"
    if perm == "files":
        return "granted"
    if perm == "network":
        return "denied" if pkg.grant(who, "network") is False else "granted"
    if perm == "ai":
        if not store.get("ai").get("apps_may_use_ai", True):
            return "denied"
        d = perms.ai_decision(who)
    else:
        d = pkg.grant(who, perm)
    return "prompt" if d is None else ("granted" if d else "denied")

def ask(ident, perm):
    who, m = ident["who"], ident["manifest"]
    st = state(who, m, perm)
    if st != "prompt":
        return st == "granted"
    if perm == "ai":
        return bool(AI_ASK and AI_ASK(who, ident["name"]).get("allow"))
    key = (who, perm)
    with _lock:
        ev = _waiting.get(key)
        first = ev is None
        if first:
            ev = _waiting[key] = threading.Event()
    if first:
        purpose = pkg._purpose((m.get("permissions") or {}).get(perm)) or ""
        store.broadcast({"type": "shell", "cmd": "sdk-permission",
                         "arg": {"app": who, "name": ident["name"], "perm": perm, "purpose": str(purpose)[:200]}})
    ev.wait(120)
    with _lock:
        if _waiting.get(key) is ev and not ev.is_set():
            _waiting.pop(key, None)                             # nobody answered: ask again next time
    return pkg.grant(who, perm) is True

def answer(who, perm, allow):
    """From the shell's prompt, or Settings."""
    if not WHO_RE.fullmatch(who or "") or perm not in pkg.ASKED + ("network",):
        raise ValueError("bad app or permission")
    pkg.set_grant(who, perm, bool(allow) if perm != "network" or not allow else None, name=app_name(who))
    with _lock:
        ev = _waiting.pop((who, perm), None)
    if ev:
        ev.set()

def app_name(who):
    app_id = who.split(":", 1)[1]
    found = pkg.find_app(app_id)
    return found[1].get("name", app_id) if found else app_id

def listing():
    """Settings › Privacy: every installed app, what it declared and what the person said."""
    out = []
    for a in pkg.installed():
        who, m = f"doodle:{a['id']}", a["manifest"]
        items = []
        for d in pkg.describe_permissions(m):
            if d["name"] == "offline":
                continue
            items.append({**d, "state": state(who, m, d["name"])})
        out.append({"app": who, "id": a["id"], "name": a["name"], "developer": a["developer"], "verified": a["verified"],
                    "where": a["where"], "perms": items, "offline": "network" not in (m.get("permissions") or {})})
    return out

def reset(who):
    if not WHO_RE.fullmatch(who or ""):
        raise ValueError("bad app")
    pkg.forget_grants(who)

# ---------------------------------------------------------------- the socket
def look():
    import session
    lk = store.get("look")
    try:
        dark = session.dark_now()
    except Exception:
        dark = lk.get("theme") == "dark"
    return {"theme": lk.get("theme"), "dark": bool(dark), "text_size": lk.get("text_size", "normal"),
            "high_contrast": bool(lk.get("high_contrast")), "reduce_motion": bool(lk.get("reduce_motion"))}

def handle(ident, req):
    m = req.get("m")
    if m == "look":
        return look()
    if m == "hello":
        return {"app": ident["who"], "name": ident["name"]}
    if m == "perm":
        return {"state": state(ident["who"], ident["manifest"], str(req.get("name")))}
    if m == "ask":
        return {"allow": ask(ident, str(req.get("name")))}
    if m == "open-url":
        url = str(req.get("url", ""))
        if not re.fullmatch(r"(https?://\S+|mailto:\S+)", url) or len(url) > 4000:
            return {"error": "bad address"}
        now = time.time()
        recent = [t for t in _opened.get(ident["who"], []) if now - t < 10]
        if len(recent) >= 5:
            return {"error": "too many"}
        _opened[ident["who"]] = recent + [now]
        if OPEN_URL:
            OPEN_URL(url)
        return {"ok": True}
    if m == "notice" and req.get("what") == "clipboard":
        store.broadcast({"type": "toast", "text": f"{ident['name']} pasted from your clipboard"})
        return {"ok": True}
    return {"error": "unknown request"}

class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        pid, uid, pidfd = peer(self.request)
        try:
            ident = identify(pid, pidfd) if uid == os.getuid() else None
            if not ident:
                self.wfile.write(b'{"error": "not a DoodleOS app"}\n')
                return
            while True:
                line = self.rfile.readline(1 << 16)
                if not line:
                    return
                try:
                    req = json.loads(line)
                    out = handle(ident, req) if isinstance(req, dict) else {"error": "bad request"}
                except ValueError:
                    out = {"error": "bad request"}
                self.wfile.write((json.dumps(out) + "\n").encode())
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            if pidfd >= 0:
                os.close(pidfd)

class Server(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True

def serve():
    RUNTIME.mkdir(parents=True, exist_ok=True)
    SOCK.unlink(missing_ok=True)
    srv = Server(str(SOCK), Handler)
    os.chmod(SOCK, 0o600)
    srv.serve_forever()
