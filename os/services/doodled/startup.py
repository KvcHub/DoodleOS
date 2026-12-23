"""Settings › Start-up Apps: what opens by itself when you log in.

The same folder every Linux desktop uses (~/.config/autostart), so apps that add themselves there show up here too. What came with
an app for everybody (/etc/xdg/autostart) is switched off with a copy in your own folder, never changed."""
import configparser
import os
import re
import shlex
import subprocess
import threading
import time
from pathlib import Path

import apps
import store

MINE, ALL = store.HOME / ".config/autostart", Path("/etc/xdg/autostart")
WE_ARE = ("DoodleOS", "labwc", "wlroots")

def read(p):
    c = configparser.RawConfigParser(strict=False, delimiters=("=",), interpolation=None)
    c.optionxform = str
    try:
        c.read(p, encoding="utf-8")
        return dict(c["Desktop Entry"])
    except (OSError, configparser.Error, KeyError, UnicodeDecodeError):
        return None

def entries():
    out = {}
    for d, mine in ((ALL, False), (MINE, True)):
        if d.is_dir():
            for p in sorted(d.glob("*.desktop")):
                e = read(p)
                if e is None:
                    continue
                base = out.get(p.name)
                on = e.get("Hidden", "").lower() != "true" and e.get("X-GNOME-Autostart-enabled", "true").lower() != "false"
                if mine and base and not e.get("Exec"):
                    out[p.name] = {**base, "on": on, "mine": False}
                    continue
                only, never = e.get("OnlyShowIn"), e.get("NotShowIn", "")
                ours = not (only and not any(w in only.split(";") for w in WE_ARE)) and not any(w in never.split(";") for w in WE_ARE)
                a = apps.get(p.name) or {}
                out[p.name] = {"file": p.name, "name": a.get("name") or e.get("Name") or p.stem, "icon": a.get("icon") or e.get("Icon") or "application-x-executable", "exec": e.get("Exec", ""), "on": on, "mine": mine and not base, "ours": ours,
                               "system": e.get("NoDisplay", "").lower() == "true" or not mine and not a, "delay": int(e.get("X-GNOME-Autostart-Delay") or 0) if str(e.get("X-GNOME-Autostart-Delay") or 0).isdigit() else 0}
    return out

def state(_q=None):
    if store.DEV and not MINE.exists():
        MINE.mkdir(parents=True)
        (MINE / "com.spotify.Client.desktop").write_text("[Desktop Entry]\nType=Application\nName=Spotify\nExec=spotify\n")
    e = [x for x in entries().values() if x["ours"]]
    have = {x["file"] for x in e}
    return {"apps": sorted((x for x in e if not x["system"]), key=lambda x: x["name"].lower()), "system": sorted((x for x in e if x["system"]), key=lambda x: x["name"].lower()),
            "more": [{"id": a["id"], "name": a["name"], "icon": a["icon"]} for a in apps.all_apps() if a["id"] not in have]}

def _write(name, text):
    MINE.mkdir(parents=True, exist_ok=True)
    (MINE / name).write_text(text, encoding="utf-8")

def act(a, b):
    f = str(b.get("file") or b.get("id") or "")
    if not re.fullmatch(r"[\w .+()-]{1,200}\.desktop", f):
        raise ValueError("No such app.")
    e = entries().get(f)
    if a == "add":
        app = apps.get(f)
        if not app:
            raise ValueError("That app isn't there any more.")
        text = Path(app["path"]).read_text(encoding="utf-8") if app.get("path") and not store.DEV else f"[Desktop Entry]\nType=Application\nName={app['name']}\nExec=true\n"
        text = re.split(r"(?m)^\[Desktop Action", text)[0]
        text = re.sub(r"(?m)^(Hidden|NoDisplay|X-GNOME-Autostart-enabled|DBusActivatable)=.*\n?", "", text)
        _write(f, text.rstrip() + "\n")
    elif a == "switch" and e:
        on = bool(b.get("on"))
        p = MINE / f
        if not e["mine"]:
            p.unlink(missing_ok=True) if on else _write(f, "[Desktop Entry]\nType=Application\nName=" + e["name"].replace("\n", " ") + "\nHidden=true\n")
        else:
            t = re.sub(r"(?m)^(Hidden|X-GNOME-Autostart-enabled)=.*\n?", "", p.read_text(encoding="utf-8"))
            _write(f, t if on else t.replace("[Desktop Entry]\n", "[Desktop Entry]\nHidden=true\n", 1))
    elif a == "remove" and e and e["mine"]:
        (MINE / f).unlink(missing_ok=True)
    else:
        raise ValueError("That app isn't there any more.")
    return state()

def command(line):
    """Exec= without the parts for files (%f, %U…)."""
    try:
        return [w.replace("%%", "%") for w in shlex.split(line) if not re.fullmatch(r"%[a-zA-Z]", w)]
    except ValueError:
        return []

def run(only=None):
    """At login, once the desktop is there. One at a time, so ten apps don't all load at once."""
    for e in entries().values():
        if only and e["file"] != only or not e["on"] or not e["ours"]:
            continue
        d = read(MINE / e["file"]) or read(ALL / e["file"]) or {}
        if d.get("TryExec") and not __import__("shutil").which(d["TryExec"]):
            continue
        if d.get("X-DBUS-StartupType") or d.get("DBusActivatable") == "true" and not d.get("Exec"):
            continue
        c = command(e["exec"])
        if c:
            try:
                subprocess.Popen(c, start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=str(store.HOME))
            except OSError as x:
                print(f"startup: {e['file']}: {x}", flush=True)
            time.sleep(0.7)

def at_login():
    """Only once per login: doodled may start again in the middle of a session."""
    mark = Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp")) / "doodle" / "started-apps"
    me = f"{os.environ.get('WAYLAND_DISPLAY', '')} {os.environ.get('LABWC_PID', '')}"
    try:
        if mark.read_text() == me:
            return
    except OSError:
        pass
    mark.write_text(me)
    time.sleep(5)
    run()

def start():
    if not store.DEV:
        threading.Thread(target=at_login, daemon=True).start()

SECTION = {"startup": (state, act)}
