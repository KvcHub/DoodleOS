"""Notification history (Super + N): what popped up and went away, also what waited during a focus mode or Do Not Disturb.

mako shows the notifications. This listens on the same line (the session's D-Bus, like a second phone on it) and keeps the last
200 on this computer, for a week. And while somebody sees the screen (a video call, a recording, remote help), new ones wait."""
import json
import os
import re
import subprocess
import threading
import time
import uuid

import apps
import store

MOST, DAYS = 200, 7
SKIP = {"doodle-osd", "osd"}                       # volume and brightness
_lock = threading.Lock()
_items, _unseen = None, 0
hooks = {"sharing": lambda: False}

def _file():
    return store.DATA / "notifications.json"

def _load():
    global _items
    if _items is None:
        try:
            _items = [i for i in json.loads(_file().read_text()) if i.get("at", 0) > time.time() - DAYS * 86400]
        except (OSError, ValueError, AttributeError):
            _items = []
    return _items

def _save():
    store.DATA.mkdir(parents=True, exist_ok=True)
    tmp = _file().with_suffix(".tmp")
    with os.fdopen(os.open(tmp, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "w") as f:
        json.dump(_items, f, ensure_ascii=False)
    os.replace(tmp, _file())

def plain(t):
    """Notification text may have <b>, <i>, <a>: only the words are kept."""
    t = re.sub(r"<(br|p)\b[^>]*>", "\n", str(t))
    t = re.sub(r"</?(b|i|u|a|img|span|font|tt)\b[^>]*>", "", t)
    return t.replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"').replace("&apos;", "'").replace("&#39;", "'").replace("&amp;", "&").strip()

def read(line):
    """One line of `busctl monitor --json=short` -> an entry, or None."""
    try:
        m = json.loads(line)
        if m.get("member") != "Notify" or m.get("type") != "method_call":
            return None
        app, replaces, icon, title, body, _acts, hints = m["payload"]["data"][:7]
    except (ValueError, KeyError, TypeError, AttributeError):
        return None
    hint = lambda k: (hints.get(k) or {}).get("data") if isinstance(hints, dict) else None
    if app in SKIP or hint("transient") or not (title or body):
        return None
    did = str(hint("desktop-entry") or "")
    a = apps.get(did + ".desktop") if did else next((x for x in apps.all_apps() if x["name"].lower() == str(app).lower()), None)
    return {"id": uuid.uuid4().hex[:12], "n": replaces or 0, "app": a["name"] if a else str(app)[:60] or "DoodleOS", "desktop": a["id"] if a else None, "icon": a["icon"] if a else (icon if re.fullmatch(r"[\w.-]+", str(icon)) else ""),
            "title": plain(title)[:300], "body": plain(body)[:1500], "at": time.time()}

def add(e):
    global _unseen
    if not store.get("notifications").get("history", True) or e["app"] in store.get("notifications").get("history_skip", []):
        return
    with _lock:
        ns = _load()
        if ns and ns[0]["app"] == e["app"] and ns[0]["title"] == e["title"] and e["at"] - ns[0]["at"] < 600:     # a download counting up
            ns[0] = {**e, "id": ns[0]["id"]}
        else:
            ns.insert(0, e)
            _unseen += 1
        del ns[MOST:]
        _save()
    store.broadcast({"type": "notifications", "unseen": _unseen})

def watcher():
    while True:
        try:
            p = subprocess.Popen(["busctl", "--user", "--json=short", "--match=interface='org.freedesktop.Notifications',member='Notify'", "monitor"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
            for line in p.stdout:
                e = read(line)
                if e:
                    add(e)
        except OSError:
            pass
        time.sleep(5)

def listing(_q=None):
    global _unseen
    with _lock:
        _unseen = 0
        out = list(_load())
    store.broadcast({"type": "notifications", "unseen": 0})
    n = store.get("notifications")
    return {"items": out, "dnd": n["dnd"], "history": n.get("history", True), "sharing": _quiet[0]}

def act(b):
    a = b.get("action")
    with _lock:
        ns = _load()
        if a == "clear":
            ns.clear()
        elif a == "remove":
            ns[:] = [n for n in ns if n["id"] != b.get("id")]
        elif a == "remove-app":
            ns[:] = [n for n in ns if n["app"] != b.get("app")]
        _save()
    if a == "open":
        e = next((n for n in ns if n["id"] == b.get("id")), None)
        w = next((w for w in apps.windows() if e and w.get("app") == e.get("desktop") and w.get("app")), None)
        if w:
            apps.window_cmd("activate", w["id"])
        elif e and e.get("desktop"):
            apps.launch(e["desktop"])
    return listing()

# ---------------------------------------------------------------- quiet while somebody sees the screen
_quiet, _since = [False], [0.0]

def screen_shared():
    """Is an app getting the screen's picture right now? (The portal makes a video stream for it.)"""
    try:
        if subprocess.run(["pgrep", "-x", "-u", str(os.getuid()), "xdg-desktop-por"], capture_output=True, timeout=3).returncode:
            return False
        d = json.loads(subprocess.run(["pw-dump"], capture_output=True, text=True, timeout=5).stdout or "[]")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return False
    for o in d:
        i = o.get("info") or {}
        p = i.get("props") or {}
        if o.get("type", "").endswith("Node") and "xdg-desktop-portal-wlr" in (p.get("node.name", "") + p.get("application.name", "") + p.get("media.name", "")) and i.get("state") == "running":
            return True
    return False

def look(_=None):
    """From the status loop: the notifications wait while sharing, and are in the bell after that."""
    want = bool(store.get("notifications").get("quiet_sharing", True) and (hooks["sharing"]() or screen_shared()))
    if want != _quiet[0]:
        _quiet[0] = want
        subprocess.run(["makoctl", "mode", "-a" if want else "-r", "sharing"], capture_output=True, timeout=5, check=False)
        if want:
            _since[0] = time.time()
        elif not store.get("notifications")["dnd"]:
            n = sum(i["at"] >= _since[0] and i["app"] != "DoodleOS" for i in list(_load()))
            if n:
                subprocess.run(["notify-send", "-a", "DoodleOS", "-h", "int:transient:1", "1 notification waited" if n == 1 else f"{n} notifications waited",
                                "They came while your screen was seen. Super + N shows them."], timeout=5, check=False)
    return want

GET = {"notifications": listing, "notifications/unseen": lambda q: {"unseen": _unseen}}
POST = {"notifications": act}
