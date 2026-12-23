"""What each app from another system (or downloaded program) is allowed to use.
Decisions are tied to the exact file (path, inode, size, change time), so a changed file asks again.

Nothing is asked when a program opens. The first time it needs something, doodle-open (rust/open/src/guard.rs) stops that one
call and asks here; the person answers one small question, and the answer is kept: "allow" and "deny". What's in neither
hasn't come up yet."""
import hashlib
import json
import os
import threading
import time
from pathlib import Path

import store

FILE = store.CONF / "permissions.json"
KINDS = ("net", "docs", "devices", "mic", "x11")            # devices: the camera
_lock = threading.RLock()

def _key(path):
    """The exact file: where it is, which file that is (device, inode), its size and when it last changed (ns).
    Replacing or editing the program (even within the same second) makes it ask again."""
    p = Path(path)
    st = p.stat()
    return hashlib.sha256(f"{p.resolve()}:{st.st_dev}:{st.st_ino}:{st.st_size}:{st.st_mtime_ns}".encode()).hexdigest()[:24]

def load():
    try:
        return json.loads(FILE.read_text())
    except (OSError, ValueError):
        return {}

def _save(d):
    store.CONF.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = FILE.with_suffix(".tmp")
    with os.fdopen(os.open(tmp, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        f.write(json.dumps(d, indent=1))
    tmp.replace(FILE)

def saved(path):
    try:
        return load().get(_key(path))
    except OSError:
        return None

def save(path, allow, kind):
    with _lock:
        d = load()
        d[_key(path)] = {"path": str(path), "name": Path(path).name, "kind": kind,
                         "allow": [a for a in allow if a in KINDS], "deny": [], "at": int(time.time())}
        _save(d)

def opened(path, kind, fresh=False):
    """The program is about to start: it gets a place in Settings, and what it was allowed before. fresh: every question again."""
    with _lock:
        e = load().get(_key(path))
        if e is None or fresh:
            save(path, [], kind)
            return []
        if "deny" not in e and "devices" in e["allow"] and "mic" not in e["allow"]:     # before 2.0 they were one answer
            decide(_key(path), "mic", True)
            return e["allow"] + ["mic"]
        return [a for a in e["allow"] if a in KINDS]

def decision(key, what):
    """True, False, or None when it hasn't come up yet."""
    e = load().get(key) or {}
    return True if what in e.get("allow", []) else False if what in e.get("deny", []) else None

def decide(key, what, yes):
    if what not in KINDS:
        raise ValueError("No such permission.")
    with _lock:
        d = load()
        if key not in d:
            raise ValueError("No such program.")
        for k, on in (("allow", yes), ("deny", not yes)):
            d[key][k] = [x for x in d[key].get(k, []) if x != what] + ([what] if on else [])
        _save(d)

def forget(key, what):
    with _lock:
        d = load()
        if key in d:
            for k in ("allow", "deny"):
                d[key][k] = [x for x in d[key].get(k, []) if x != what]
            _save(d)

def listing():
    return sorted(load().items(), key=lambda kv: -kv[1]["at"])

def revoke(key):
    with _lock:
        d = load()
        d.pop(key, None)
        _save(d)

# ---------------------------------------------------------------- apps using the on-device AI
# Apps reach the AI through $XDG_RUNTIME_DIR/doodle-ai/socket (see doodlerunner). The first time an app
# asks, the person decides; the answer is kept per app ("flatpak:<app id>" or "exe:<program path>").
AI_FILE = store.CONF / "ai-apps.json"

def _ai_load():
    try:
        return json.loads(AI_FILE.read_text())
    except (OSError, ValueError):
        return {}

def ai_decision(app):
    """True, False, or None when the person hasn't been asked yet."""
    d = _ai_load().get(app)
    return None if d is None else bool(d.get("allow"))

def ai_set(app, name, allow):
    d = _ai_load()
    d[app] = {"name": name, "allow": bool(allow), "at": int(time.time())}
    store.CONF.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = AI_FILE.with_suffix(".tmp")
    with os.fdopen(os.open(tmp, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        f.write(json.dumps(d, indent=1))
    tmp.replace(AI_FILE)

def ai_listing():
    return [{"app": k, **v} for k, v in sorted(_ai_load().items(), key=lambda kv: -kv[1].get("at", 0))]

def ai_revoke(app):
    d = _ai_load()
    if d.pop(app, None) is not None:
        tmp = AI_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, indent=1))
        tmp.replace(AI_FILE)
