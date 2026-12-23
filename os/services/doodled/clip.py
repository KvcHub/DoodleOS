"""Clipboard history (Super+V). Stored only on this computer. A phone that was paired gets what's copied too (phone.py), straight
over the Wi-Fi, when its Clipboard switch is on; also when the history itself is off.

The session runs `wl-paste --watch doodlectl clip-changed`; every copy pings
/api/clipboard/changed and we read the new content here. Entries marked as
secret by password managers are skipped.

On Wayland, what's copied lives in the app it was copied from: close that app (the Terminal, say) and it's gone.
So the last copy is kept in memory, and when the clipboard turns empty because its app closed, it's put back.
Never for what a password manager marked as secret: that one is allowed to disappear.
"""
import hashlib
import json
import os
import subprocess
import threading
import time

import store

DIR = store.DATA / "clipboard"
INDEX = DIR / "index.json"
SECRET_TYPES = ("x-kde-passwordManagerHint", "application/x-kde-passwordManagerHint")
IMAGE_TYPES = ("image/png", "image/jpeg", "image/webp")
MAX_TEXT = 200_000
_lock = threading.Lock()
_items = None
_ignore_next = [None]
_last = [None]          # the last copy, to put back if its app closes: {"id", "kind", "text"} or {"id", "kind", "mime", "data"}
MOST_KEPT = 20_000_000

def _load():
    global _items
    if _items is None:
        try:
            _items = json.loads(INDEX.read_text())
        except (OSError, ValueError):
            _items = []
    return _items

def _save():
    DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        os.chmod(DIR, 0o700)
    except OSError:
        pass
    tmp = INDEX.with_suffix(".tmp")
    with os.fdopen(os.open(tmp, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        f.write(json.dumps(_items))
    tmp.replace(INDEX)

def _prune(cfg):
    keep = int(cfg.get("keep", 200))
    hours = float(cfg.get("forget_after_hours") or 0)
    now = time.time()
    kept, dropped = [], []
    for it in _items:
        old = hours and now - it["at"] > hours * 3600
        (dropped if (old and not it.get("pinned")) else kept).append(it)
    pinned = [i for i in kept if i.get("pinned")]
    rest = [i for i in kept if not i.get("pinned")][:max(keep - len(pinned), 0)]
    dropped += [i for i in kept if not i.get("pinned") and i not in rest]
    for it in dropped:
        if it.get("file"):
            (DIR / it["file"]).unlink(missing_ok=True)
    _items[:] = sorted(pinned + rest, key=lambda i: -i["at"])

def items():
    with _lock:
        return [dict(i) for i in _load()]

def _run(args, inp=None):
    return subprocess.run(args, input=inp, capture_output=True, timeout=5)

def changed():
    """Called on every copy."""
    cfg = store.get("clipboard")
    if store.DEV:
        return None
    keeps = cfg.get("enabled", True)
    try:
        types = _run(["wl-paste", "--list-types"]).stdout.decode(errors="ignore").split()
    except (OSError, subprocess.TimeoutExpired):
        return None
    if not types:
        _put_back()
        return None
    if any(t in SECRET_TYPES for t in types):
        _last[0] = None                  # a password: when it's gone, it stays gone
        if cfg.get("ignore_secrets", True):
            return None
    entry = None
    img = next((t for t in IMAGE_TYPES if t in types), None)
    if img:
        data = _run(["wl-paste", "--no-newline", "--type", img]).stdout
        if data:
            h = hashlib.sha256(data).hexdigest()[:20]
            ext = img.split("/")[1]
            if keeps:
                DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
                with os.fdopen(os.open(DIR / f"{h}.{ext}", os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "wb") as f:
                    f.write(data)
            entry = {"id": h, "kind": "image", "file": f"{h}.{ext}", "mime": img, "size": len(data)}
    elif any(t.startswith("text/") or t in ("UTF8_STRING", "STRING", "TEXT") for t in types):
        data = _run(["wl-paste", "--no-newline", "--type", "text"]).stdout[:MAX_TEXT]
        text = data.decode(errors="replace")
        if text.strip():
            h = hashlib.sha256(data).hexdigest()[:20]
            entry = {"id": h, "kind": "text", "text": text}
    if entry:
        _last[0] = {"id": entry["id"], "kind": "text", "text": entry["text"]} if entry["kind"] == "text" else \
            {"id": entry["id"], "kind": "image", "mime": entry["mime"], "data": data} if len(data) <= MOST_KEPT else None
    if not entry or entry["id"] == _ignore_next[0]:
        _ignore_next[0] = None
        return None
    if not keeps:
        return {**entry, **({"data": data} if img else {})}
    with _lock:
        _load()
        old = next((i for i in _items if i["id"] == entry["id"]), None)
        if old:
            _items.remove(old)
            entry["pinned"] = old.get("pinned", False)
        entry["at"] = time.time()
        _items.insert(0, entry)
        _prune(cfg)
        _save()
    store.broadcast({"type": "clipboard"})
    return entry

def _put_back():
    """The app that had the clipboard closed: copy the same thing again, so pasting still works."""
    it = _last[0]
    if not it:
        return
    _ignore_next[0] = it["id"]           # it's on top of the history already
    try:
        if it["kind"] == "image":
            subprocess.Popen(["wl-copy", "--type", it["mime"]], stdin=subprocess.PIPE).communicate(it["data"], timeout=5)
        else:
            subprocess.Popen(["wl-copy"], stdin=subprocess.PIPE).communicate(it["text"].encode(), timeout=5)
    except (OSError, subprocess.SubprocessError):
        pass

def use(item_id):
    """Put an old entry back on the clipboard."""
    with _lock:
        it = next((i for i in _load() if i["id"] == item_id), None)
    if not it:
        raise KeyError(item_id)
    if store.DEV:
        return it
    _ignore_next[0] = None   # re-copying moves it to the top, which is what people expect
    if it["kind"] == "image":
        data = (DIR / it["file"]).read_bytes()
        subprocess.Popen(["wl-copy", "--type", it["mime"]], stdin=subprocess.PIPE).communicate(data, timeout=5)
    else:
        subprocess.Popen(["wl-copy"], stdin=subprocess.PIPE).communicate(it["text"].encode(), timeout=5)
    return it

def pin(item_id, on=True):
    with _lock:
        for i in _load():
            if i["id"] == item_id:
                i["pinned"] = bool(on)
        _save()
    store.broadcast({"type": "clipboard"})

def delete(item_id=None, everything=False):
    with _lock:
        _load()
        for it in [i for i in _items if everything and not i.get("pinned") or i["id"] == item_id]:
            if it.get("file"):
                (DIR / it["file"]).unlink(missing_ok=True)
            _items.remove(it)
        _save()
    store.broadcast({"type": "clipboard"})

def image_file(item_id):
    with _lock:
        it = next((i for i in _load() if i["id"] == item_id and i["kind"] == "image"), None)
    return (DIR / it["file"], it["mime"]) if it else (None, None)

def seed_dev():
    """Sample history for development previews."""
    global _items
    now = time.time()
    _items = [
        {"id": "a1", "kind": "text", "text": "Meeting moved to Thursday 3 pm, room 2B.", "at": now - 60},
        {"id": "a2", "kind": "text", "text": "https://example.org/recipes/lemon-cake", "at": now - 600, "pinned": True},
        {"id": "a3", "kind": "text", "text": "def greet(name):\n    return f\"Hello, {name}!\"", "at": now - 3600},
        {"id": "a4", "kind": "text", "text": "Bonjour à tous, merci d'être venus aujourd'hui.", "at": now - 7200},
    ]
