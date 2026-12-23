"""Settings › Internet per App: which apps may go online, each with its own switch.

Three kinds of apps, three ways to keep them off the internet, and all of them hold without trusting the app:
  * App Store apps: the sandbox gets no network (the same switch as in App Permissions).
  * .doodle apps and Windows/Mac programs: the permission they were given.
  * Programs from Debian: their start button starts them in a network of their own with nothing in it (Linux network namespaces)."""
import re
import shlex
import subprocess
from pathlib import Path

import apps
import appperms
import perms
import sdk
import store

OFFLINE = "/usr/lib/doodle/offline"
MINE = store.HOME / ".local/share/applications"
_dev = set()

def wrap(text):
    """A .desktop file whose programs all start without internet. Desktop bus starts would go around it, so they are off."""
    out = []
    for line in text.splitlines():
        if line.startswith("Exec=") and OFFLINE not in line:
            line = "Exec=" + OFFLINE + " " + line[5:]
        if line.startswith("DBusActivatable="):
            continue
        out.append(line)
        if line.strip() == "[Desktop Entry]":
            out += ["DBusActivatable=false", "X-Doodle-Offline=true"]
    return "\n".join(out) + "\n"

def unwrap(text):
    return "\n".join(l.replace(OFFLINE + " ", "", 1) if l.startswith("Exec=") else l for l in text.splitlines() if not l.startswith(("X-Doodle-Offline=", "X-Doodle-From="))) + "\n"

def is_off(app_id):
    if store.DEV:
        return app_id in _dev
    try:
        return "X-Doodle-Offline=true" in (MINE / app_id).read_text()
    except OSError:
        return False

def _switch(a, on):
    if store.DEV:
        _dev.discard(a["id"]) if on else _dev.add(a["id"])
        return
    f = MINE / a["id"]
    if on:
        t = f.read_text() if f.exists() else ""
        if "X-Doodle-From=" in t:                          # our copy of the system's file: the original shows through again
            f.unlink()
        elif t:
            f.write_text(unwrap(t))                        # the person's own file, as it was
    else:
        src = Path(a["path"])
        t = wrap(src.read_text())
        if src != f:
            t = t.replace("X-Doodle-Offline=true", f"X-Doodle-Offline=true\nX-Doodle-From={src}", 1)
        MINE.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(".tmp")
        tmp.write_text(t)
        tmp.replace(f)
    subprocess.run(["update-desktop-database", "-q", str(MINE)], capture_output=True, timeout=20, check=False)
    apps.scan()

def refresh():
    """At login: an update may have changed the original (a new program name, a new icon)."""
    for f in MINE.glob("*.desktop") if MINE.is_dir() else []:
        try:
            t = f.read_text()
            m = re.search(r"^X-Doodle-From=(.+)$", t, re.M)
            if m and Path(m[1]).exists():
                new = wrap(Path(m[1]).read_text()).replace("X-Doodle-Offline=true", f"X-Doodle-Offline=true\nX-Doodle-From={m[1]}", 1)
                if new != t:
                    f.write_text(new)
            elif m:
                f.unlink()                                 # the app was removed
        except (OSError, UnicodeDecodeError):
            pass

def _native():
    """Programs from Debian with a start button. DoodleOS's own windows only talk to this computer, so they aren't listed."""
    for a in apps.all_apps():
        p = a.get("path") or ""
        if "/flatpak/" in p or a["id"].startswith(("doodle-", "org.doodleos.")) or "doodle-run" in _exec(p):
            continue
        yield a

def _exec(path):
    try:
        return next((l for l in open(path, encoding="utf-8", errors="replace") if l.startswith("Exec=")), "")
    except OSError:
        return ""

def running(a):
    aid = a["id"].removesuffix(".desktop")
    return any((w.get("app") or "").removesuffix(".desktop") == aid for w in apps.windows())

def listing(_q=None):
    out = []
    for a in appperms.listing()["apps"]:
        n = next((i for i in a["items"] if i["kind"] in ("network", "net")), None)
        if n:
            out.append({"id": a["id"], "name": a["name"], "icon": a["icon"], "kind": a["kind"], "on": n["on"], "running": running(a)})
        elif a["kind"] != "program":
            out.append({"id": a["id"], "name": a["name"], "icon": a["icon"], "kind": a["kind"], "on": False, "never": True, "running": running(a)})
    out += [{"id": a["id"], "name": a["name"], "icon": a["icon"], "kind": "native", "on": not is_off(a["id"]), "running": running(a)} for a in _native()]
    return {"apps": sorted(out, key=lambda a: a["name"].lower())}

def act(_a, b):
    i, on = str(b.get("app", "")), bool(b.get("on"))
    a = apps.get(i)
    if i.endswith(".desktop"):
        if not a or a not in list(_native()):
            raise ValueError("No such app.")
        _switch(a, on)
    else:
        kind = "net" if re.fullmatch(r"[0-9a-f]{24}", i) else "network"
        appperms.change({"app": i, "kind": kind, "on": on})
    return listing()

SECTION = {"netapps": (listing, act)}
