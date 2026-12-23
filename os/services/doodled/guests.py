"""Settings › Users: the guest account (nothing stays after logging out), and kiosk mode (one page or app, full screen, for a shop
counter, a school or a wall). The accounts themselves are made by doodle-admin; doodle-kiosk runs the kiosk."""
import json
import os
import re
from pathlib import Path

import apps
import store
import system

CONF = Path("/etc/doodleos")
_dev = {"guest": False, "kiosk": None}
KEYS = "Ctrl + Alt + Shift + Q"
hooks = {"children": lambda: 0}

def me_guest():
    return os.environ.get("USER") == "guest" and (CONF / "guest.account").exists()

def state(_q=None):
    if store.DEV:
        k = _dev["kiosk"]
    else:
        try:
            k = json.loads((CONF / "kiosk.json").read_text())
        except (OSError, ValueError):
            k = None
    return {"guest": _dev["guest"] if store.DEV else (CONF / "guest.account").exists(), "am_guest": me_guest(), "kiosk": k, "keys": KEYS, "children": hooks["children"](),
            "apps": [{"id": a["id"], "name": a["name"]} for a in apps.all_apps() if not a["id"].startswith(("doodle-", "org.doodleos."))]}

def clean(b):
    """What the kiosk shows, checked."""
    out = {"kind": "app" if b.get("kind") == "app" else "web", "reset": max(0, min(int(b.get("reset") or 0), 120)), "bars": False}
    if out["kind"] == "web":
        u = str(b.get("url", "")).strip()
        u = u if re.match(r"https?://", u) else "https://" + u
        if not re.fullmatch(r"https?://[\w.-]+(:\d{1,5})?(/[^\s\"'<>\\]*)?", u) or len(u) > 1000:
            raise ValueError("That isn't a web address. Try something like example.com/menu.")
        out["url"] = u
    else:
        a = apps.get(str(b.get("app", "")))
        if not a or "/home/" in (a.get("path") or ""):
            raise ValueError("Choose an app that's installed for everyone.")
        out.update(app=a["id"], name=a["name"])
    return out

def act(a, b):
    if a == "guest":
        if store.DEV:
            _dev["guest"] = bool(b.get("on"))
        else:
            system.admin("guest", "on" if b.get("on") else "off")
    elif a == "kiosk":
        k = clean(b)
        if store.DEV:
            _dev["kiosk"] = k
        else:
            system.admin("kiosk", "on", inp=json.dumps(k) + "\n")
    elif a == "kiosk-off":
        if store.DEV:
            _dev["kiosk"] = None
        else:
            system.admin("kiosk", "off")
    else:
        raise ValueError("unknown action")
    return state()

SECTION = {"guests": (state, act)}
