"""Settings › Reset: DoodleOS as it was new, keeping the files or erasing everything. doodle-admin only writes down what was
asked; services/keeper does it at the next start, before the login screen (doodle-reset.service)."""
import json
import os
import pwd
import grp
import time
from pathlib import Path

import store
import system

PLAN, DONE = Path("/var/lib/doodle/reset.json"), Path("/var/lib/doodle/reset-done.json")
hooks = {"notify": lambda *a, **k: None}

def _read(p):
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return None

def _apps():
    """The App Store apps that would go (programs installed by hand go too, but have no names people know)."""
    out = []
    for scope in ("--system", "--user"):
        for l in system.quiet("flatpak", "list", scope, "--app", "--columns=application,name").splitlines():
            a, _, n = l.partition("\t")
            if a:
                out.append(n or a)
    try:
        out += [v.get("name") or k for k, v in json.loads((store.DATA / "apps.json").read_text()).items() if isinstance(v, dict)]
    except (OSError, ValueError, AttributeError):
        pass
    return sorted(set(out), key=str.lower)

def _others(me):
    out = []
    for p in pwd.getpwall():
        if 1000 <= p.pw_uid < 60000 and p.pw_dir.startswith("/home/") and p.pw_name != me and os.path.isdir(p.pw_dir) and not Path(f"/etc/doodleos/{p.pw_name}.account").exists():
            out.append((p.pw_gecos.split(",")[0] or p.pw_name))
    return out

def state(_q=None):
    me = os.environ.get("USER") or pwd.getpwuid(os.getuid()).pw_name
    if store.DEV:
        return {"works": True, "admin": True, "planned": None, "job": system._jobs.get("reset"), "apps": ["GIMP", "Steam", "VLC"], "others": ["Sam"], "goback": True}
    try:
        admin = me in grp.getgrnam("sudo").gr_mem
    except KeyError:
        admin = False
    plan = _read(PLAN)
    return {"works": os.path.ismount("/.snapshots") and not store.is_live(), "admin": admin, "planned": plan.get("mode") if plan else None,
            "job": system._jobs.get("reset"), "apps": _apps(), "others": _others(me), "goback": os.path.isdir("/.snapshots/home")}

def act(a, b):
    if a == "go":
        mode = b.get("mode")
        if mode not in ("keep", "erase"):
            raise ValueError("Choose what happens to your files first.")
        system.job("reset", lambda: store.DEV or system.admin("reset", mode, timeout=900) and True)
    elif a == "cancel":
        if not store.DEV:
            system.admin("reset", "cancel")
        system._jobs.pop("reset", None)
    return state()

def at_login():
    """After a reset: says once what happened, and which apps to get again."""
    d = _read(DONE)
    if not d or store.DEV or (store.settings().get("reset") or {}).get("seen") == d.get("at"):
        return
    store.update("reset", {"seen": d["at"]})
    if time.time() - d["at"] > 14 * 86400:
        return
    apps = d.get("apps") or []
    more = f" The apps that were removed: {', '.join(apps[:8])}{' and more' if len(apps) > 8 else ''}. Get them again in the App Store." if apps else ""
    if d.get("mode") == "keep":
        hooks["notify"]("DoodleOS is like new", "Your files are all still here; settings and apps start fresh." + more + " To undo it: Settings › Go Back.")
    else:
        hooks["notify"]("DoodleOS is like new", "Everything from before was erased. Welcome!")

SECTION = {"reset": (state, act)}
