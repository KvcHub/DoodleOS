"""Doodle Pad: pages to draw on and to write by hand. Every page is one small file with the strokes, so a line stays a line:
it can be taken back, and looks sharp at any size. Pictures go to Pictures/Doodle Pad."""
import gzip
import json
import re
import time
import uuid

import store

ID = re.compile(r"[0-9a-f]{12}")

def _dir():
    d = store.DATA / "pad"
    d.mkdir(parents=True, exist_ok=True)
    return d

def _file(i):
    if not ID.fullmatch(str(i)):
        raise ValueError("There's no such page.")
    return _dir() / f"{i}.json.gz"

def listing(_q=None):
    out = []
    for p in _dir().glob("*.json.gz"):
        try:
            head = json.loads((_dir() / (p.name[:12] + ".head")).read_text())
            out.append({"id": p.name[:12], **head})
        except (OSError, ValueError):
            out.append({"id": p.name[:12], "name": "Page", "at": p.stat().st_mtime, "thumb": ""})
    return {"pages": sorted(out, key=lambda x: -x["at"])}

def page(q):
    try:
        return json.loads(gzip.decompress(_file(q.get("id")).read_bytes()))
    except (OSError, ValueError, EOFError):
        raise ValueError("That page can't be opened.")

def save(name, data, q):
    """The page arrives as JSON: {"id", "name", "paper", "strokes": […], "thumb"}."""
    d = json.loads(data)
    if not isinstance(d, dict) or not isinstance(d.get("strokes"), list):
        raise ValueError("That isn't a page.")
    i = d.get("id") if ID.fullmatch(str(d.get("id") or "")) else uuid.uuid4().hex[:12]
    f = _file(i)
    name = " ".join(str(d.get("name") or "Page").split())[:80]
    thumb = d.pop("thumb", "")
    tmp = f.with_suffix(".tmp")
    tmp.write_bytes(gzip.compress(json.dumps({**d, "id": i, "name": name}, separators=(",", ":")).encode(), 5))
    tmp.replace(f)
    (_dir() / f"{i}.head").write_text(json.dumps({"name": name, "at": time.time(), "thumb": thumb if isinstance(thumb, str) and thumb.startswith("data:image/") and len(thumb) < 200_000 else ""}))
    return {"id": i, "name": name}

def picture(name, data, q):
    """The page as a PNG."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("That isn't a picture.")
    d = store.HOME / "Pictures" / "Doodle Pad"
    d.mkdir(parents=True, exist_ok=True)
    stem = re.sub(r"[/\x00-\x1f]", " ", name).strip(" .")[:60] or "Page"
    p, n = d / f"{stem}.png", 2
    while p.exists():
        p, n = d / f"{stem} ({n}).png", n + 1
    p.write_bytes(data)
    return {"path": str(p), "name": p.name}

def remove(b):
    _file(b.get("id")).unlink(missing_ok=True)
    (_dir() / f"{b['id']}.head").unlink(missing_ok=True)
    return listing()

GET = {"pad": listing, "pad/page": page}
POST = {"pad/remove": remove}
UPLOAD = {"pad": save, "pad-picture": picture}
