"""Smart folders: folders that fill themselves. "PDFs from this month", "Big files", "Pictures called invoice".

Each one is a real folder in ~/Smart Folders with links to the files that fit, so it works in every app. Throwing a link away
leaves the file alone. The rules only look at names, kinds, sizes and dates; with "contains" also at the words inside (the same
index as file search, if that's on)."""
import fnmatch
import os
import re
import shutil
import threading
import time
import uuid
from pathlib import Path

import store

ROOT = "Smart Folders"
KINDS = {"any": None,
         "documents": "pdf doc docx odt rtf txt md pages tex epub", "pictures": "png jpg jpeg gif webp heic heif svg bmp tif tiff raw avif", "videos": "mp4 mkv mov webm avi m4v mpg mpeg",
         "music": "mp3 flac ogg opus m4a wav aac", "sheets": "xls xlsx ods csv numbers", "slides": "ppt pptx odp key", "archives": "zip tar gz xz 7z rar zst bz2", "code": "py js ts html css c h cpp rs go java sh json yaml toml"}
AGES = {"any": 0, "today": 1, "week": 7, "month": 31, "year": 366}
SKIP = {"node_modules", "__pycache__", "venv", ".venv", ROOT}
MOST = 500
hooks = {"find": lambda q: [], "index": lambda: None}
_wake = threading.Event()

def clean(b, old=None):
    o = old or {}
    name = re.sub(r"[/\x00-\x1f]", " ", str(b.get("name", o.get("name", "")))).strip(" .")[:60]
    if not name:
        raise ValueError("Give the folder a name.")
    pick = lambda k, ok, other: b.get(k, o.get(k, other)) if b.get(k, o.get(k, other)) in ok else other
    where = str(b.get("where", o.get("where", "")) or "").strip("/")
    if where and (".." in where.split("/") or not (store.HOME / where).is_dir()):
        raise ValueError("That folder isn't there.")
    return {"name": name, "kind": pick("kind", KINDS, "any"), "age": pick("age", AGES, "any"), "words": str(b.get("words", o.get("words", ""))).strip()[:100], "inside": str(b.get("inside", o.get("inside", ""))).strip()[:100],
            "bigger": max(0, min(int(b.get("bigger", o.get("bigger", 0)) or 0), 1_000_000)), "where": where}

def fits(path, size, mtime, r, now=None):
    """Does a file belong in this folder? (Everything except the words inside.)"""
    n = os.path.basename(path).lower()
    if KINDS[r["kind"]] and n.rpartition(".")[2] not in KINDS[r["kind"]].split():
        return False
    if AGES[r["age"]] and mtime < (now or time.time()) - AGES[r["age"]] * 86400:
        return False
    if r["bigger"] and size < r["bigger"] * 1_000_000:
        return False
    return all(fnmatch.fnmatch(n, f"*{w}*") for w in r["words"].lower().split())

def collect(r, most=MOST):
    if r["inside"]:
        files = [h["path"] for h in hooks["find"](r["inside"])]
    else:
        files = []
        for d, subs, names in os.walk(store.HOME / r["where"]):
            subs[:] = [s for s in subs if not s.startswith(".") and s not in SKIP]
            files += [os.path.join(d, n) for n in names if not n.startswith(".")]
            if len(files) > 200_000:
                break
    out, base = [], str(store.HOME / r["where"]) if r["where"] else str(store.HOME)
    for p in files:
        try:
            st = os.lstat(p)
        except OSError:
            continue
        if os.path.islink(p) or r["inside"] and not (p + "/").startswith(base.rstrip("/") + "/"):
            continue
        if fits(p, st.st_size, st.st_mtime, r):
            out.append((st.st_mtime, p))
    return [p for _, p in sorted(out, reverse=True)[:most]]

def fill(r):
    """Makes the folder match its rule. Only ever touches links: a file somebody puts in there stays."""
    d = store.HOME / ROOT / r["name"]
    d.mkdir(parents=True, exist_ok=True)
    want = {}
    for p in collect(r):
        n = os.path.basename(p)
        stem, ext = os.path.splitext(n)
        k = 2
        while n in want:
            n, k = f"{stem} ({k}){ext}", k + 1
        want[n] = p
    for e in os.scandir(d):
        if e.is_symlink() and want.get(e.name) != os.readlink(e.path):
            os.unlink(e.path)
    for n, p in want.items():
        if not os.path.lexists(d / n):
            os.symlink(p, d / n)
    return len(want)

_counts = {}

def _empty(name):
    """Takes a smart folder away: the links, and the folder when nothing else is in it."""
    d = store.HOME / ROOT / name
    if d.is_dir() and not d.is_symlink():
        for e in os.scandir(d):
            if e.is_symlink():
                os.unlink(e.path)
        for x in (d, d.parent):
            try:
                x.rmdir()
            except OSError:
                break

def state(_q=None):
    return {"folders": [{**f, "count": _counts.get(f["id"])} for f in store.get("smart")["folders"]], "kinds": list(KINDS), "ages": list(AGES), "path": str(store.HOME / ROOT),
            "places": sorted(p.name for p in store.HOME.iterdir() if p.is_dir() and not p.name.startswith(".") and p.name != ROOT) if store.HOME.is_dir() else [], "inside": bool(store.get("files_ai").get("contents", True))}

def act(a, b):
    fs = store.get("smart")["folders"]
    old = next((f for f in fs if f["id"] == b.get("id")), None)
    if a == "save":
        r = clean(b, old)
        if any(f["name"].lower() == r["name"].lower() and f is not old for f in fs):
            raise ValueError("There is a smart folder with that name already.")
        if old:
            if old["name"] != r["name"]:
                _empty(old["name"])
            old.update(r)
        else:
            if len(fs) >= 30:
                raise ValueError("There's room for 30 smart folders.")
            old = {"id": uuid.uuid4().hex[:8], **r}
            fs.append(old)
        store.update("smart", {"folders": fs})
        _counts[old["id"]] = fill(old)
        if old["inside"]:
            hooks["index"]()                              # what was written a minute ago belongs in it too
    elif a == "remove" and old:
        _empty(old["name"])
        store.update("smart", {"folders": [f for f in fs if f is not old]})
    elif a == "test":
        r = clean({"name": "x", **b})
        hits = collect(r, 2000)
        return {"count": len(hits), "some": [os.path.basename(p) for p in hits[:6]]}
    elif a == "open":
        _wake.set()
    else:
        raise ValueError("unknown action")
    return state()

def watcher():
    """Looks again every two minutes; sooner when asked."""
    time.sleep(8)
    while True:
        for f in store.get("smart")["folders"]:
            try:
                _counts[f["id"]] = fill(f)
            except OSError as e:
                print(f"smart folders: {f['name']}: {e}", flush=True)
        _wake.wait(120)
        _wake.clear()

SECTION = {"smart": (state, act)}
