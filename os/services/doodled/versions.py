"""Settings › Go Back, and Older Versions of files. The restore points are made by a system service (services/keeper);
this reads them as the person does, shows what changed, and brings files back. Going back itself is done by doodle-admin."""
import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

import store
import system

SNAPS = Path(os.environ.get("DOODLE_SNAPS", "/.snapshots"))
HOMES = SNAPS / "home"
_since, _lock = {}, threading.Lock()
hooks = {"notify": lambda *a, **k: None}
PREVIEW = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif", ".svg": "image/svg+xml"}

def times():
    return sorted(int(p.name) for p in HOMES.glob("*") if p.name.isdigit()) if HOMES.is_dir() else []

def points():
    return sorted(int(p.name[5:]) for p in SNAPS.glob("auto-*") if p.name[5:].isdigit())

# ---------------------------------------------------------------- what changed in the system since then
def _packages(root):
    out, name = {}, ""
    try:
        with open(Path(root) / "var/lib/dpkg/status", encoding="utf-8", errors="replace") as f:
            for l in f:
                if l.startswith("Package: "):
                    name, ok = l[9:-1], False
                elif l.startswith("Status: "):
                    ok = l.endswith("ok installed\n")
                elif l.startswith("Version: ") and name and ok:
                    out[name] = l[9:-1]
    except OSError:
        return None
    return out

def _flat(home):
    out = {}
    d = Path(home) / ".local/share/flatpak/app"
    for a in d.iterdir() if d.is_dir() else []:
        try:
            out[a.name] = os.readlink(next((a / "current").glob("active"), a / "current"))
        except OSError:
            out[a.name] = ""
    return out

def _app_names(root, home=None):
    """{package or app id: the name people know} for things with a place in All apps."""
    out = {}
    for d in [Path(root) / "usr/share/applications"] + ([Path(home) / ".local/share/flatpak/exports/share/applications"] if home else []):
        try:
            for f in d.glob("*.desktop"):
                t = f.read_text(errors="replace")
                m = re.search(r"^Name=(.+)$", t, re.M)
                if m and not re.search(r"^NoDisplay=true", t, re.M):
                    out[f.stem] = m[1]
        except OSError:
            pass
    return out

def since(t):
    """{"new": apps that came, "gone": apps that went, "updated": how many parts are different, "accounts": new accounts}."""
    stamp = (t, int(os.stat("/var/lib/dpkg/status").st_mtime) if os.path.exists("/var/lib/dpkg/status") else 0, len(_flat(store.HOME)))
    if stamp in _since:
        return _since[stamp]
    root = SNAPS / f"auto-{t}"
    old, now = _packages(root), _packages("/")
    h = min(times() or [0], key=lambda x: abs(x - t))
    home = HOMES / str(h) / store.HOME.name
    a, b = _app_names(root, home), _app_names("/", store.HOME)
    fa, fb = _flat(home), _flat(store.HOME)
    out = {"new": sorted({b[x] for x in set(b) - set(a)}), "gone": sorted({a[x] for x in set(a) - set(b)}), "updated": 0, "accounts": []}
    if old is not None and now is not None:
        out["updated"] = sum(1 for n in set(old) | set(now) if old.get(n) != now.get(n))
    out["updated"] += sum(1 for n in fa if n in fb and fa[n] != fb[n])
    try:
        acc = lambda r: {l.split(":")[0] for l in (Path(r) / "etc/passwd").read_text().splitlines() if 1000 <= int(l.split(":")[2]) < 60000}
        out["accounts"] = sorted(acc("/") - acc(root))
    except (OSError, ValueError, IndexError):
        pass
    _since[stamp] = out
    return out

def _done():
    try:
        d = json.loads((HOMES / "done.json").read_text())
        return d if d.get("user") == store.HOME.name else None
    except (OSError, ValueError):
        return None

def _on():
    try:
        return bool(json.loads(Path("/etc/doodleos/keeper.json").read_text()).get("on", True))
    except (OSError, ValueError):
        return True

def state(_q=None):
    if store.DEV and not SNAPS.is_dir():
        now = int(time.time())
        return {"works": True, "on": True, "free": 120 * 10**9, "done": None, "job": None, "files": 40,
                "points": [{"t": now - 3600 * h, "since": {"new": ["GIMP"] if h > 3 else [], "gone": [], "updated": h * 2, "accounts": []}} for h in (1, 2, 5, 26, 50)]}
    ps = points()
    d = _done()
    s = shutil.disk_usage(SNAPS if SNAPS.is_dir() else "/")
    return {"works": os.path.ismount(SNAPS) and (bool(ps) or not system_live()), "on": _on(), "free": s.free, "files": len(times()), "done": {"to": d["to"], "was": d["was"] if d["was"] in ps else None} if d else None,
            "job": system._jobs.get("go-back"), "points": [{"t": t, "since": since(t)} for t in reversed(ps)]}

def system_live():
    return os.path.exists("/run/live/overlay")

def act(a, b):
    if a == "go":
        t = int(b.get("t", 0))
        if t not in points() and not store.DEV:
            raise ValueError("That moment isn't there any more.")
        system.job("go-back", lambda: store.DEV or system.admin("go-back", str(t), "yes" if b.get("settings") else "no", timeout=900) and True)
    elif a in ("on", "off"):
        if not store.DEV:
            system.admin("versions-set", a)
    elif a == "clear":
        if not store.DEV:
            system.admin("versions-clear")
    elif a == "seen":
        store.update("goback", {"seen": int(b.get("at", 0))})
    return state()

def at_login():
    """After going back: says so once, with the way to undo it."""
    d = _done()
    if d and store.settings().get("goback", {}).get("seen") != d["at"]:
        store.update("goback", {"seen": d["at"]})
        hooks["notify"]("Your computer went back", f"The system{' and your settings are' if d['settings'] else ' is'} as {time.strftime('%A at %H:%M', time.localtime(d['to']))}. Your files are still the newest ones. To undo it: Settings › Go Back.")

# ---------------------------------------------------------------- older versions of files
def _path(p):
    """A path in the home folder, and the way there inside an older version of it."""
    home = os.path.realpath(str(store.HOME))
    p = os.path.realpath(os.path.expanduser(str(p or store.HOME)))
    if p != home and not p.startswith(home + "/"):
        raise ValueError("Older versions are kept for the files in your own folder.")
    return Path(p), os.path.relpath(p, home)

def _then(t, rel):
    return HOMES / str(int(t)) / store.HOME.name / rel

def _stat(p):
    try:
        s = os.lstat(p)
        return {"size": s.st_size, "at": s.st_mtime, "dir": os.path.isdir(p), "key": (s.st_mtime_ns, s.st_size)}
    except OSError:
        return None

def listing(q):
    """Every different version of one file, newest first."""
    p, rel = _path((q.get("path") or [""])[0] if isinstance(q.get("path"), list) else q.get("path"))
    now = _stat(p)
    out, last = [], None
    for t in times():
        s = _stat(_then(t, rel))
        if s and not s["dir"] and (not last or s["key"] != last["key"]):
            out.append({"t": t, "at": s["at"], "size": s["size"], "key": s["key"]})
            last = s
        elif not s:
            last = None
    cur = now and now["key"]
    old = [{k: v[k] for k in ("t", "at", "size")} for v in reversed(out) if v["key"] != cur]
    return {"path": str(p), "name": p.name, "dir": bool(now and now["dir"]) or not now and any((_stat(_then(t, rel)) or {}).get("dir") for t in times()), "there": bool(now), "now": now and {"at": now["at"], "size": now["size"]}, "versions": old,
            "first": (times() or [None])[0], "on": _on(), "kind": "picture" if p.suffix.lower() in PREVIEW else "text"}

def folder(q):
    """A folder as it was: what's gone since, what's different, what's the same."""
    one = lambda k: (q.get(k) or [""])[0] if isinstance(q.get(k), list) else q.get(k, "")
    p, rel = _path(one("path"))
    ts = times()
    t = int(one("t") or 0)
    if ts and t not in ts:
        t = ts[-1]
    items = []
    old = _then(t, rel) if ts else None
    try:
        names = [e for e in os.scandir(old) if not e.name.startswith(".")] if old else []
    except OSError:
        names = []
    for e in names:
        a, b = _stat(e.path), _stat(p / e.name)
        if a:
            items.append({"name": e.name, "dir": a["dir"], "size": a["size"], "at": a["at"], "state": "gone" if not b else "same" if a["dir"] or a["key"] == b["key"] else "changed"})
    items.sort(key=lambda i: ({"gone": 0, "changed": 1, "same": 2}[i["state"]], not i["dir"], i["name"].lower()))
    return {"path": str(p), "rel": "" if rel == "." else rel, "t": t, "times": ts, "items": items[:2000], "was_there": bool(old and old.is_dir()), "on": _on()}

def content(q):
    """What an older version looks like, for the preview."""
    one = lambda k: (q.get(k) or [""])[0] if isinstance(q.get(k), list) else q.get(k, "")
    p, rel = _path(one("path"))
    t = int(one("t") or 0)
    f = _then(t, rel) if t else p
    kind = PREVIEW.get(p.suffix.lower())
    if not f.is_file() or f.stat().st_size > (40_000_000 if kind else 2_000_000):
        raise ValueError("Too big to show here.")
    d = f.read_bytes()
    if kind:
        return d, kind
    if b"\0" in d[:4096]:
        raise ValueError("This kind of file can't be shown here. Bring it back as a copy and open it.")
    return d, "text/plain; charset=utf-8"

def _free(p):
    n, q = 2, p
    while os.path.lexists(q):
        q = p.with_name(f"{p.stem} {n}{p.suffix}")
        n += 1
    return q

def back(b):
    p, rel = _path(b.get("path"))
    t = int(b.get("t", 0))
    old = _then(t, rel)
    if t not in times() or not os.path.lexists(old):
        raise ValueError("That version isn't there any more.")
    there = os.path.lexists(p)
    if there and b.get("how") == "replace":
        r = subprocess.run(["gio", "trash", "--", str(p)], capture_output=True, text=True, timeout=120, check=False)
        if r.returncode:
            raise ValueError("The file you have now couldn't go to the Trash, so nothing was changed.")
        to = p
    elif there:
        when = time.strftime("%-d %b %H.%M", time.localtime(os.lstat(old).st_mtime if not old.is_dir() else t))
        to = _free(p.with_name(f"{p.stem} (from {when}){p.suffix}"))
    else:
        to = p
    to.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["cp", "-a", "--reflink=auto", "--", str(old), str(to)], capture_output=True, text=True, timeout=1800, check=False)
    if r.returncode and not to.exists():
        raise ValueError("That didn't work: " + (r.stderr.strip()[-200:] or "the file couldn't be copied"))
    return {"path": str(to), "name": to.name, "replaced": there and to == p}

def post(b):
    a = b.get("action")
    if a == "back":
        return back(b)
    if a == "forget":
        p, _rel = _path(b.get("path"))
        if p == store.HOME:
            raise ValueError("Use Clean Up for everything.")
        system.admin("versions-forget", inp=str(p) + "\n")
        return {"ok": True}
    if a == "show":
        subprocess.Popen(["gdbus", "call", "--session", "--dest", "org.freedesktop.FileManager1", "--object-path", "/org/freedesktop/FileManager1", "--method", "org.freedesktop.FileManager1.ShowItems",
                          json.dumps([_path(b.get("path"))[0].as_uri()]), ""], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"ok": True}
    raise ValueError("unknown action")

def files_menu():
    """Files: right-click › Scripts › Older versions."""
    f = store.HOME / ".local/share/nautilus/scripts/Older versions"
    want = '#!/bin/sh\n[ -n "$1" ] || set -- .\nexec doodle-app versions "$(realpath -s -- "$1")"\n'
    try:
        if not store.DEV and (not f.exists() or f.read_text() != want):
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(want)
            f.chmod(0o755)
    except OSError as e:
        print(f"versions: {e}", flush=True)

def start():
    files_menu()
    at_login()

GET = {"versions": listing, "versions/folder": folder}
POST = {"versions": post}
SECTION = {"goback": (state, act)}
