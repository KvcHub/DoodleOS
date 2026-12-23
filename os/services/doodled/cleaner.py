"""Settings › Disk Cleaner: what fills the disk, as a picture you can walk into, and what can go without missing it.

Nothing is deleted behind your back: files go to the Trash, and only the list under "Safe to clear" is erased (caches, the Trash
itself), one by one, when you press the button."""
import os
import re
import shutil
import subprocess
import threading
import time

import store
import system

_lock = threading.Lock()
_sizes = {"at": 0.0, "dirs": {}, "big": [], "old": [], "busy": False}
BIG, OLD = 50_000_000, 90 * 86400

def home():
    return str(store.HOME)

def _walk(root):
    """Sizes of all folders below root (what they take on the disk), the biggest files and old downloads. Other disks and links are left out."""
    dirs, big, old, now = {}, [], [], time.time()
    dl = os.path.join(root, "Downloads") + "/"
    dev = os.lstat(root).st_dev
    seen = set()
    def go(p, depth):
        total = 0
        try:
            es = list(os.scandir(p))
        except OSError:
            return 0
        for e in es:
            try:
                st = e.stat(follow_symlinks=False)
            except OSError:
                continue
            if e.is_symlink() or st.st_dev != dev:
                continue
            if e.is_dir(follow_symlinks=False):
                total += go(e.path, depth + 1)
            else:
                if st.st_nlink > 1:
                    if st.st_ino in seen:
                        continue
                    seen.add(st.st_ino)
                n = st.st_blocks * 512
                total += n
                hidden = "/." in e.path[len(root):]
                if n >= BIG and not hidden:
                    big.append((n, e.path, st.st_mtime))
                if (p + "/").startswith(dl) and now - max(st.st_mtime, st.st_atime) > OLD:
                    old.append((n, e.path, st.st_mtime))
        if depth < 12:
            dirs[p] = total
        return total
    go(root, 0)
    big.sort(reverse=True)
    old.sort(reverse=True)
    return dirs, big[:60], old

def scan(_b=None):
    with _lock:
        if _sizes["busy"]:
            return {"busy": True}
        _sizes["busy"] = True
    def run():
        try:
            import sys
            sys.setrecursionlimit(max(sys.getrecursionlimit(), 4000))
            d, b, o = _walk(home())
            _sizes.update(dirs=d, big=b, old=o, at=time.time())
        except (OSError, RecursionError) as e:
            print(f"cleaner: {e}", flush=True)
        finally:
            _sizes["busy"] = False
            store.broadcast({"type": "sys", "section": "cleaner"})
    threading.Thread(target=run, daemon=True).start()
    return {"busy": True}

NAMES = {".cache": "Saved copies (caches)", ".local": "App data", ".var": "Data of App Store apps", ".config": "App settings", ".mozilla": "Firefox"}

def folder(path=None):
    """One step of the picture: what's in a folder, the biggest first."""
    root = home()
    p = os.path.normpath(os.path.join(root, path or ""))
    if p != root and not p.startswith(root + "/"):
        p = root
    items = []
    try:
        for e in os.scandir(p):
            if e.is_symlink():
                continue
            d = e.is_dir(follow_symlinks=False)
            n = _sizes["dirs"].get(e.path) if d else e.stat(follow_symlinks=False).st_blocks * 512
            if n:
                items.append({"name": NAMES.get(e.name, e.name) if p == root else e.name, "path": os.path.relpath(e.path, root), "bytes": n, "dir": d, "hidden": e.name.startswith(".")})
    except OSError:
        pass
    items.sort(key=lambda i: -i["bytes"])
    rest = items[40:]
    return {"path": "" if p == root else os.path.relpath(p, root), "total": _sizes["dirs"].get(p, sum(i["bytes"] for i in items)), "items": items[:40], "more": {"count": len(rest), "bytes": sum(i["bytes"] for i in rest)} if rest else None}

def _du(*paths):
    return sum(_sizes["dirs"].get(str(p), 0) for p in paths)

def safe():
    """Things that come back by themselves or that you threw away already."""
    h = store.HOME
    out = [{"id": "trash", "name": "Trash", "text": "What you threw away", "bytes": _du(h / ".local/share/Trash")},
           {"id": "cache", "name": "Saved copies of apps", "text": "Made again when they're needed. Web pages load a little slower once.", "bytes": max(0, _du(h / ".cache") - _du(h / ".cache/doodle", h / ".cache/fontconfig"))}]
    fp = sum(v for p, v in _sizes["dirs"].items() if re.fullmatch(re.escape(str(h)) + r"/\.var/app/[^/]+/cache", p))
    out.append({"id": "flatcache", "name": "Saved copies of App Store apps", "text": "The same, for apps from the App Store", "bytes": fp})
    out.append({"id": "old", "name": "Downloads you haven't opened for 3 months", "text": f"{len(_sizes['old'])} files. They go to the Trash, so you can still get them back.", "bytes": sum(n for n, *_ in _sizes["old"])})
    if not store.DEV:
        try:
            pk = sum(e.stat().st_size for e in os.scandir("/var/cache/apt/archives") if e.name.endswith(".deb"))
        except OSError:
            pk = 0
        out.append({"id": "packages", "name": "Old update files and unused parts", "text": "Installed already, or not used by any app. Needs your password.", "bytes": pk})
    return [x for x in out if x["bytes"] > 1_000_000 or x["id"] == "packages"]

def state(q=None):
    st = os.statvfs(home())
    if not _sizes["at"] and not _sizes["busy"]:
        scan()
    return {"busy": _sizes["busy"], "at": _sizes["at"], "size": st.f_blocks * st.f_frsize, "free": st.f_bavail * st.f_frsize, "folder": folder((q or {}).get("path")), "safe": safe() if _sizes["at"] else [],
            "big": [{"name": os.path.basename(p), "path": os.path.relpath(p, home()), "bytes": n, "at": t} for n, p, t in _sizes["big"] if os.path.exists(p)][:30]}

def trash(path):
    p = os.path.normpath(os.path.join(home(), path))
    if not p.startswith(home() + "/") or not os.path.lexists(p) or os.path.relpath(p, home()).split("/")[0].startswith("."):
        raise ValueError("That can't be thrown away here.")
    if store.DEV:
        os.unlink(p) if not os.path.isdir(p) else shutil.rmtree(p)
        return
    r = subprocess.run(["gio", "trash", "--", p], capture_output=True, text=True, timeout=60, check=False)
    if r.returncode:
        raise ValueError("It couldn't be thrown away: " + (r.stderr.strip().split(": ")[-1] or "no reason given"))

def _forget(paths):
    """After something is gone: the sums of every folder above it, without reading the disk again."""
    for p in paths:
        n = _sizes["dirs"].pop(p, None)
        if n is None:
            n = next((x for x, f, _ in _sizes["big"] + _sizes["old"] if f == p), 0)
        for k in [k for k in _sizes["dirs"] if k.startswith(p + "/")]:
            del _sizes["dirs"][k]
        up = os.path.dirname(p)
        while len(up) >= len(home()):
            if up in _sizes["dirs"]:
                _sizes["dirs"][up] -= n
            up = os.path.dirname(up)

def act(a, b):
    if a == "scan":
        scan()
    elif a == "trash":
        p = os.path.normpath(os.path.join(home(), str(b.get("path", ""))))
        trash(p)
        _forget([p])
    elif a == "clear":
        what = [w for w in (b.get("what") or []) if w in ("trash", "cache", "flatcache", "old", "packages")]
        if not what:
            raise ValueError("Tick something first.")
        if "old" in what:
            for _n, p, _t in _sizes["old"]:
                try:
                    trash(p)
                except (ValueError, OSError):
                    pass
        if "trash" in what and "old" not in what:                  # otherwise the downloads would be gone for good right away
            shutil.rmtree(store.HOME / ".local/share/Trash", ignore_errors=True)
        if "cache" in what:
            for p in (store.HOME / ".cache").glob("*"):
                if p.name not in ("doodle", "fontconfig"):
                    shutil.rmtree(p, ignore_errors=True) if p.is_dir() and not p.is_symlink() else p.unlink(missing_ok=True)
        if "flatcache" in what:
            for p in (store.HOME / ".var/app").glob("*/cache/*"):
                shutil.rmtree(p, ignore_errors=True) if p.is_dir() and not p.is_symlink() else p.unlink(missing_ok=True)
        if "packages" in what and not store.DEV:
            system.quiet("flatpak", "uninstall", "--unused", "-y", "--user", timeout=300)
            system.admin("clean-system")
        scan()
    else:
        raise ValueError("unknown action")
    return state({"path": b.get("at")})

GET = {"cleaner": state}
SECTION = {"cleaner": (state, act)}
