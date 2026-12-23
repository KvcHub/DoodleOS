"""Photos: everything in Pictures by date, albums, small edits that can be taken back, and search by what's in the picture.

The pictures stay where they are. This keeps a list of them (photos.db), small previews (~/.cache) and, for edited ones,
the original. "A dog on the beach" is found by a small model on this computer (CLIP, MIT licence): pictures and words become
numbers, and alike things get alike numbers. It's 154 MB, downloaded when the person switches it on.

Looking at pictures happens in a calm process of its own (`python3 photos.py index`); a broken one can only take that down."""
import datetime as dt
import gzip
import hashlib
import json
import mimetypes
import os
import re
import select
import shutil
import sqlite3
import struct
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

import store

PIC = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".heic", ".heif", ".avif", ".bmp", ".tif", ".tiff"}
VID = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".3gp"}
SHOWS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".avif"}           # what the window can draw by itself
THUMB = 420
CACHE = Path(os.environ.get("XDG_CACHE_HOME") or store.HOME / ".cache") / "doodle" / "photos"
MERGES = Path(os.environ.get("DOODLE_PHOTOS", "/usr/share/doodle/photos")) / "merges.txt.gz"
_state = {"running": False, "done": 0, "total": 0, "what": ""}
_lock, _wake, _force = threading.RLock(), threading.Event(), threading.Event()
_vec = {"stamp": None, "ids": [], "m": None}
hooks = {"wallpaper": None}

def _dir():
    d = store.DATA / "photos"
    d.mkdir(parents=True, exist_ok=True, mode=0o700)
    return d

def connect(write=False):
    p = _dir() / "photos.db"
    if not write and not p.exists():
        return None
    c = sqlite3.connect(p if write else f"file:{p}?mode=ro", uri=not write, timeout=20)
    if write:
        os.chmod(p, 0o600)
        c.executescript("""pragma journal_mode=wal; pragma synchronous=normal;
            create table if not exists pics(id integer primary key, path text unique, mtime real, size integer, w integer, h integer, taken real, kind text, bad integer default 0, vec blob);""")
    return c

def folders():
    return [store.HOME / "Pictures"]

def _inside(p):
    r = Path(p).resolve()
    if not any(d.resolve() in r.parents for d in folders()) or any(x.startswith(".") for x in r.relative_to(store.HOME.resolve()).parts):
        raise ValueError("That isn't one of your pictures.")
    return r

# ---------------------------------------------------------------- the calm process
def found():
    """{path: (mtime, size)} of every picture and film."""
    out = {}
    def walk(d, deep):
        if deep > 8 or len(out) > 100_000:
            return
        try:
            for e in os.scandir(d):
                if e.name.startswith(".") or e.is_symlink():
                    continue
                if e.is_dir():
                    walk(e.path, deep + 1)
                elif os.path.splitext(e.name)[1].lower() in PIC | VID:
                    s = e.stat()
                    if s.st_size > 1500:
                        out[e.path] = (round(s.st_mtime, 2), s.st_size)
        except OSError:
            pass
    for d in folders():
        walk(str(d), 0)
    return out

def taken(path, mtime):
    """When: from the camera's data, else from a date in the name, else the file's own."""
    e = os.path.splitext(path)[1].lower()
    try:
        if e in (".jpg", ".jpeg", ".heic", ".heif", ".tif", ".tiff", ".webp", ".png"):
            with open(path, "rb") as f:
                for m in re.finditer(rb"(19[89]\d|20[0-4]\d):([01]\d):([0-3]\d) ([0-2]\d):([0-5]\d):([0-5]\d)", f.read(300_000)):
                    t = dt.datetime(*map(int, m.groups())).timestamp()
                    if t < time.time() + 86400:
                        return t
    except (OSError, ValueError, OverflowError):
        pass
    m = re.search(r"(?<!\d)(20[0-4]\d)[-_.]?([01]\d)[-_.]?([0-3]\d)(?:[-_ T.]+([0-2]\d)[-_.:]?([0-5]\d)[-_.:]?([0-5]\d))?(?!\d)", os.path.basename(path))
    if m:
        try:
            t = dt.datetime(*(int(x or 0) for x in m.groups())).timestamp()
            if t < time.time() + 86400:
                return t
        except (ValueError, OverflowError):
            pass
    return mtime

def thumb_file(path, mtime):
    return CACHE / (hashlib.sha1(f"{path}\0{mtime}".encode()).hexdigest() + ".jpg")

def _pixbuf(path, size=None):
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf
    pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(path), size, size, True) if size else GdkPixbuf.Pixbuf.new_from_file(str(path))
    pb = pb.apply_embedded_orientation()
    if pb.get_has_alpha():
        pb = pb.composite_color_simple(pb.get_width(), pb.get_height(), GdkPixbuf.InterpType.BILINEAR, 255, 64, 0xffffffff, 0xffffffff)
    return pb

def _frame(path):
    """A picture out of a film, about a second in."""
    import gi
    gi.require_version("Gst", "1.0")
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf, GLib, Gst
    Gst.init(None)
    p = Gst.parse_launch("uridecodebin name=d ! videoconvert ! videoscale ! video/x-raw,format=RGB,pixel-aspect-ratio=1/1 ! appsink name=s sync=false max-buffers=1")
    p.get_by_name("d").set_property("uri", Path(path).as_uri())
    try:
        p.set_state(Gst.State.PAUSED)
        if p.get_state(8 * Gst.SECOND)[0] != Gst.StateChangeReturn.SUCCESS:
            raise ValueError("can't be played")
        ok, long = p.query_duration(Gst.Format.TIME)
        if ok and long > 2 * Gst.SECOND:
            p.seek_simple(Gst.Format.TIME, Gst.SeekFlags.FLUSH | Gst.SeekFlags.KEY_UNIT, Gst.SECOND)
            p.get_state(5 * Gst.SECOND)
        s = p.get_by_name("s").emit("pull-preroll")
        c = s.get_caps().to_string()
        w, h = (int(re.search(rf"{k}=\(int\)(\d+)", c)[1]) for k in ("width", "height"))
        b = s.get_buffer()
        data = b.extract_dup(0, b.get_size())
    finally:
        p.set_state(Gst.State.NULL)
    return GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(data), GdkPixbuf.Colorspace.RGB, False, 8, w, h, len(data) // h)

def look(path, mtime, film):
    """(width, height) and the small picture on disk."""
    t = thumb_file(path, mtime)
    if film:
        pb = _frame(path)
        w, h = pb.get_width(), pb.get_height()
        k = min(1, THUMB / min(w, h))
        pb = pb.scale_simple(max(1, int(w * k)), max(1, int(h * k)), 2)
    else:
        import gi
        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import GdkPixbuf
        _f, w, h = GdkPixbuf.Pixbuf.get_file_info(path)
        if not w or w * h > 400_000_000:
            raise ValueError("not a picture")
        pb = _pixbuf(path, int(min(max(w, h), THUMB * max(w, h) / min(w, h), 2400)))
        if (pb.get_width() > pb.get_height()) != (w > h) and w != h:             # taken with the camera on its side
            w, h = h, w
    CACHE.mkdir(parents=True, exist_ok=True, mode=0o700)
    n = t.with_suffix(f".{os.getpid()}")
    pb.savev(str(n), "jpeg", ["quality"], ["82"])
    os.replace(n, t)
    return w, h

def _say(**k):
    print(json.dumps(k), flush=True)

def index(smart):
    os.nice(12)
    c = connect(write=True)
    now, had = found(), {p: (m, s) for p, m, s in c.execute("select path, mtime, size from pics")}
    for p in [p for p in had if p not in now]:
        thumb_file(p, had[p][0]).unlink(missing_ok=True)
        c.execute("delete from pics where path=?", (p,))
    todo = sorted((p for p, v in now.items() if had.get(p) != v), key=lambda p: -now[p][0])
    c.commit()
    for i, p in enumerate(todo):
        m, s = now[p]
        film = os.path.splitext(p)[1].lower() in VID
        if p in had:
            thumb_file(p, had[p][0]).unlink(missing_ok=True)
        # Written down before it's opened: a picture that takes this process down is left out the next time
        c.execute("insert into pics(path, mtime, size, w, h, taken, kind, bad) values (?,?,?,?,?,?,?,1) on conflict(path) do update set mtime=excluded.mtime, size=excluded.size, taken=excluded.taken, bad=1, vec=null",
                  (p, m, s, 4, 3, taken(p, m), "video" if film else "photo"))
        c.commit()
        try:
            w, h = look(p, m, film)
            c.execute("update pics set w=?, h=?, bad=0 where path=?", (w, h, p))
        except Exception as e:
            _say(note=f"{os.path.basename(p)}: {e}"[:200])
        c.commit()
        if i % 12 == 11 or i == len(todo) - 1:
            _say(done=i + 1, total=len(todo), what="look")
    keep = {str(thumb_file(p, v[0])) for p, v in now.items()}
    for f in CACHE.glob("*") if CACHE.is_dir() else []:
        if str(f) not in keep and time.time() - f.stat().st_mtime > 600:
            f.unlink(missing_ok=True)
    if smart:
        rows = c.execute("select id, path, mtime from pics where vec is null and bad=0 order by taken desc").fetchall()
        eye = Eye(smart) if rows else None
        for i, (n, p, m) in enumerate(rows):
            try:
                v = eye.picture(thumb_file(p, m))
                c.execute("update pics set vec=? where id=?", (v.tobytes(), n))
            except Exception as e:
                _say(note=f"{os.path.basename(p)}: {e}"[:200])
            if i % 8 == 7 or i == len(rows) - 1:
                c.commit()
                _say(done=i + 1, total=len(rows), what="know")
            time.sleep(.02)
    c.execute("pragma wal_checkpoint(truncate)")
    c.close()

# ---------------------------------------------------------------- what's in a picture (CLIP)
class Words:
    """CLIP's way to cut words into pieces."""
    def __init__(self):
        chars = list(range(33, 127)) + list(range(161, 173)) + list(range(174, 256))
        self.b = {b: chr(b) for b in chars}
        n = 0
        for b in range(256):
            if b not in self.b:
                self.b[b] = chr(256 + n)
                n += 1
        order = [chr(x) for x in chars] + [self.b[b] for b in range(256) if b not in chars]
        with gzip.open(MERGES, "rt", encoding="utf-8") as f:
            merges = [tuple(l.split()) for l in f.read().split("\n")[1:49152 - 256 - 2 + 1]]
        vocab = order + [x + "</w>" for x in order] + ["".join(m) for m in merges] + ["<|startoftext|>", "<|endoftext|>"]
        self.id, self.rank = {v: i for i, v in enumerate(vocab)}, {m: i for i, m in enumerate(merges)}
    def __call__(self, text):
        out = []
        for w in re.findall(r"'s|'t|'re|'ve|'m|'ll|'d|[^\W\d_]+|\d|[^\s\w]+|_+", re.sub(r"\s+", " ", text.lower()).strip()):
            l = [self.b[b] for b in w.encode()]
            l[-1] += "</w>"
            while len(l) > 1:
                i = min(range(len(l) - 1), key=lambda i: self.rank.get((l[i], l[i + 1]), 1e9))
                if (l[i], l[i + 1]) not in self.rank:
                    break
                l[i:i + 2] = [l[i] + l[i + 1]]
            out += [self.id[x] for x in l if x in self.id]
        return [49406, *out[:75], 49407]

class Eye:
    def __init__(self, paths):
        import onnxruntime as ort
        o = ort.SessionOptions()
        o.intra_op_num_threads = max(1, min(4, (os.cpu_count() or 2) // 2))
        o.log_severity_level = 3
        self.open = lambda i: ort.InferenceSession(paths[i], o, providers=["CPUExecutionProvider"])
        self.see, self.read, self.words = None, None, None
        self.paths = paths
    def picture(self, path):
        import numpy as np
        self.see = self.see or self.open(0)
        pb = _pixbuf(path)
        k = 224 / min(pb.get_width(), pb.get_height())
        pb = pb.scale_simple(max(224, round(pb.get_width() * k)), max(224, round(pb.get_height() * k)), 2)
        w, h = pb.get_width(), pb.get_height()
        a = np.frombuffer(pb.get_pixels(), np.uint8)
        a = np.stack([a[y * pb.get_rowstride():y * pb.get_rowstride() + w * 3] for y in range(h)]).reshape(h, w, 3)
        x, y = (w - 224) // 2, (h - 224) // 2
        a = (a[y:y + 224, x:x + 224].astype(np.float32) / 255 - np.array([.48145466, .4578275, .40821073], np.float32)) / np.array([.26862954, .26130258, .27577711], np.float32)
        v = self.see.run(None, {"pixel_values": a.transpose(2, 0, 1)[None]})[0][0]
        return (v / np.linalg.norm(v)).astype(np.float16)
    def text(self, texts):
        import numpy as np
        self.read, self.words = self.read or self.open(1), self.words or Words()
        out = []
        for t in texts:
            v = self.read.run(None, {"input_ids": np.array([self.words(t)], np.int64)})[0][0]
            out.append(v / np.linalg.norm(v))
        return np.array(out, np.float32)

PLAIN = ["a photo", "a picture of something", "an image", "a blurry photo", "a screenshot"]
def answer(paths):
    """The other calm process: one line with words in, the numbers for them out. Ends by itself when nobody asks."""
    import numpy as np
    eye = Eye(paths)
    plain = eye.text(PLAIN)
    while select.select([sys.stdin], [], [], 120)[0]:
        q = sys.stdin.readline().strip()
        if not q:
            return
        v = eye.text([f"a photo of {q}", f"a photo of a {q}", q]).mean(0)
        print(json.dumps({"v": (v / np.linalg.norm(v)).tolist(), "plain": (plain.mean(0) / np.linalg.norm(plain.mean(0))).tolist()}), flush=True)

# ---------------------------------------------------------------- in doodled
def _smart():
    """The two files of the model, when the person wants it and they are there."""
    import models
    m = models._find("photos")
    return [str(models._path(m, "model")), str(models._path(m, "vision"))] if store.get("photos")["smart"] and models.extra("photos")["installed"] and not store.DEV else None

def _index():
    with _lock:
        if _state["running"]:
            return
        _state.update(running=True, done=0, total=0, what="")
    code, smart = 0, _smart()
    try:
        p = subprocess.Popen([sys.executable, os.path.abspath(__file__), "index", json.dumps(smart)], stdout=subprocess.PIPE, text=True, env={**os.environ, "PYTHONPATH": os.path.dirname(os.path.abspath(__file__))})
        last = 0
        for line in p.stdout:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if "note" in d:
                print("photos:", d["note"], flush=True)
                continue
            _state.update(d)
            if time.time() - last > 1.2 or d["done"] == d["total"]:
                last = time.time()
                store.broadcast({"type": "photos", "state": dict(_state)})
        code = p.wait()
    finally:
        _state.update(running=False)
        store.broadcast({"type": "photos", "state": dict(_state)})
    return code

def watcher():
    """Looks for new pictures when the folder changes (checked calmly) and when the window opens."""
    if store.DEV:
        return
    _wake.wait(40)
    stamp = None
    while True:
        try:
            import energy
            s = (_stamp(), bool(_smart()))
            if s != stamp and (_force.is_set() or not energy.saving()):
                _force.clear()
                for _ in range(5):                       # a picture took it down: go on with the others
                    if not _index():
                        break
                stamp = None if any(time.time() - m < 180 for m, _s in found().values()) else s     # one may still be arriving
        except Exception as e:
            print(f"photos: {type(e).__name__}: {e}", flush=True)
        _wake.wait(10 if store.get("photos")["smart"] and not _smart() else 90)        # soon after the model has arrived
        _wake.clear()
        if _force.is_set():
            stamp = None

def _stamp():
    out = []
    for d in folders():
        for r, ds, _f in os.walk(d):
            ds[:] = [x for x in ds if not x.startswith(".")]
            try:
                out.append((r, os.stat(r).st_mtime))
            except OSError:
                pass
            if len(out) > 3000:
                break
    return hash(tuple(out))

# ---- albums, hearts: a small file of its own, with paths below Home
def _book():
    try:
        b = json.loads((_dir() / "albums.json").read_text())
        return {"albums": list(b.get("albums", [])), "favs": list(b.get("favs", [])), "edits": dict(b.get("edits", {}))}
    except (OSError, ValueError, TypeError):
        return {"albums": [], "favs": [], "edits": {}}

def _keep(b):
    f = _dir() / "albums.json"
    t = f.with_suffix(".new")
    t.write_text(json.dumps(b, ensure_ascii=False))
    os.replace(t, f)
    store.broadcast({"type": "photos-book"})

def _rel(p):
    return str(Path(p).relative_to(store.HOME)) if str(p).startswith(str(store.HOME) + "/") else str(p)

MONTHS = {m: i + 1 for i, l in enumerate((("january", "jan", "januar"), ("february", "feb", "februar"), ("march", "mar", "märz"), ("april", "apr"), ("may", "mai"), ("june", "jun", "juni"), ("july", "jul", "juli"), ("august", "aug"), ("september", "sep", "sept"), ("october", "oct", "oktober"), ("november", "nov"), ("december", "dec", "dezember"))) for m in l}

def when(q):
    """The dates in a search, and the words that are left: "beach august 2025" → ("beach", a test for the time)."""
    left, year, month = [], None, None
    t = dt.date.today()
    for w in q.split():
        l = w.lower().strip(",.")
        if re.fullmatch(r"(19[89]|20[0-4])\d", l):
            year = int(l)
        elif l in MONTHS and (l != "may" or len(q.split()) < 3):
            month = MONTHS[l]
        elif l in ("today", "yesterday"):
            d = t - dt.timedelta(days=l == "yesterday")
            return " ".join(x for x in q.split() if x.lower() != l), lambda s, d=d: dt.date.fromtimestamp(s) == d
        else:
            left.append(w)
    if not year and not month:
        return q, None
    words = [w for w in left if w.lower() not in ("in", "from", "of", "im", "aus", "last")]
    return " ".join(words), lambda s: (not year or dt.date.fromtimestamp(s).year == year) and (not month or dt.date.fromtimestamp(s).month == month)

_asker = [None]
def _ask(q):
    with _lock:
        p = _asker[0]
        if not p or p.poll() is not None:
            p = _asker[0] = subprocess.Popen([sys.executable, os.path.abspath(__file__), "answer", json.dumps(_smart())], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env={**os.environ, "PYTHONPATH": os.path.dirname(os.path.abspath(__file__))})
        try:
            p.stdin.write(re.sub(r"\s+", " ", q)[:200] + "\n")
            p.stdin.flush()
            return json.loads(p.stdout.readline())
        except (OSError, ValueError):
            p.kill()
            _asker[0] = None
            return None

def alike(q):
    """{id: how well it fits} for pictures that show what the words say."""
    import numpy as np
    c = connect()
    if not c or not _smart():
        return {}
    stamp = c.execute("select count(vec), max(id), sum(mtime) from pics where vec is not null").fetchone()
    if _vec["stamp"] != stamp:
        rows = c.execute("select id, vec from pics where vec is not null").fetchall()
        _vec.update(stamp=stamp, ids=[r[0] for r in rows], m=np.array([np.frombuffer(r[1], np.float16) for r in rows], np.float32) if rows else None)
    a = _ask(q) if _vec["m"] is not None else None
    if not a:
        return {}
    s = _vec["m"] @ np.array(a["v"], np.float32)
    s -= .5 * (_vec["m"] @ np.array(a["plain"], np.float32))            # some pictures are a little like everything
    top = float(s.max())
    return {i: float(x) for i, x in zip(_vec["ids"], s) if x > max(LEAST, top - .038)}
LEAST = .14

def listing(q):
    one = lambda k: q.get(k) or ""
    c = connect()
    book, smart = _book(), store.get("photos")["smart"]
    favs = set(book["favs"])
    rows = c.execute("select id, path, w, h, taken, kind, mtime from pics where bad=0 order by taken desc").fetchall() if c else []
    words, album = one("q").strip()[:200], one("album")
    items = [(i, _rel(p), w, h, t, k, m) for i, p, w, h, t, k, m in rows]
    by = {x[1]: x for x in items}
    out = items
    if album == "favs":
        out = [x for x in items if x[1] in favs]
    elif album == "videos":
        out = [x for x in items if x[5] == "video"]
    elif album.startswith("dir:"):
        out = [x for x in items if os.path.dirname(x[1]) == album[4:]]
    elif album:
        a = next((a for a in book["albums"] if a["id"] == album), None)
        out = [by[p] for p in a["paths"] if p in by] if a else []
    fits = None
    if words:
        rest, test = when(words)
        if test:
            out = [x for x in out if test(x[4])]
        if rest:
            low = rest.lower().split()
            named = {x[0] for x in out if all(w in x[1].lower() for w in low)} | {by[p][0] for a in book["albums"] if rest.lower() in a["name"].lower() for p in a["paths"] if p in by}
            fits = alike(rest)
            out = sorted((x for x in out if x[0] in named or x[0] in fits), key=lambda x: (x[0] not in named, -fits.get(x[0], 0)))
    dirs = {}
    for x in items:
        d = os.path.dirname(x[1])
        dirs.setdefault(d, [0, x[0]])[0] += 1
    import models
    return {"items": [[i, p, w, h, int(t), k[0], int(p in favs), int(p in book["edits"]), round(m * 100)] for i, p, w, h, t, k, m in out], "sorted": "fit" if words and fits else "date",
            "all": len(items), "favs": sum(x[1] in favs for x in items), "videos": sum(x[5] == "video" for x in items),
            "albums": [{"id": a["id"], "name": a["name"], "n": sum(p in by for p in a["paths"]), "cover": next((by[p][0] for p in a["paths"] if p in by), None)} for a in book["albums"]],
            "dirs": [{"id": "dir:" + d, "name": os.path.basename(d), "n": n, "cover": i} for d, (n, i) in sorted(dirs.items()) if d != "Pictures"],
            "smart": smart, "model": models.extra("photos"), "state": dict(_state)}

def _row(q):
    c = connect()
    r = c and c.execute("select path, mtime, kind from pics where id=?", (int(q.get("id") or 0),)).fetchone()
    if not r:
        raise ValueError("That picture isn't there any more.")
    _inside(r[0])
    return Path(r[0]), r[1], r[2]

def thumb(q):
    p, m, _k = _row(q)
    return thumb_file(p, m).read_bytes(), "image/jpeg"

def full(q):
    """The whole picture, as the window can draw it."""
    p, m, kind = _row(q)
    if kind == "video":
        return thumb_file(p, m).read_bytes(), "image/jpeg"
    if p.suffix.lower() in SHOWS and p.stat().st_size < 90_000_000:
        return p.read_bytes(), mimetypes.guess_type(p.name)[0] or "image/jpeg"
    pb = _pixbuf(p)
    if max(pb.get_width(), pb.get_height()) > 6000:
        k = 6000 / max(pb.get_width(), pb.get_height())
        pb = pb.scale_simple(int(pb.get_width() * k), int(pb.get_height() * k), 2)
    return bytes(pb.save_to_bufferv("jpeg", ["quality"], ["92"])[1]), "image/jpeg"

def info(q):
    p, m, kind = _row(q)
    s = p.stat()
    cam = ""
    if p.suffix.lower() in (".jpg", ".jpeg"):
        x = exif(p.read_bytes()[:200_000])
        if x:
            cam = " ".join(dict.fromkeys(w for t in (0x10f, 0x110) for w in _text(x, t).split()))
    return {"path": str(p), "name": p.name, "folder": _rel(p.parent), "size": s.st_size, "camera": cam, "albums": [a["name"] for a in _book()["albums"] if _rel(p) in a["paths"]]}

# ---------------------------------------------------------------- the camera's data in a JPEG
def exif(b):
    """The Exif part of a JPEG (without its 4 bytes of head), or None."""
    i = 2
    while b[:2] == b"\xff\xd8" and i + 4 < len(b) and b[i] == 0xff and b[i + 1] not in (0xda, 0xd9):
        n = struct.unpack(">H", b[i + 2:i + 4])[0]
        if b[i + 1] == 0xe1 and b[i + 4:i + 10] == b"Exif\0\0":
            return b[i + 4:i + 2 + n]
        i += 2 + n
    return None

def _ifd(x):
    """(byte order, {tag: where its entry is}, where the pointer to the next list is) of the first list."""
    e = "<" if x[6:8] == b"II" else ">"
    at = 6 + struct.unpack(e + "I", x[10:14])[0]
    n = struct.unpack(e + "H", x[at:at + 2])[0]
    return e, {struct.unpack(e + "H", x[at + 2 + 12 * k:at + 4 + 12 * k])[0]: at + 2 + 12 * k for k in range(min(n, 200))}, at + 2 + 12 * n

def _text(x, tag):
    try:
        e, l, _n = _ifd(x)
        at = l[tag]
        n = struct.unpack(e + "I", x[at + 4:at + 8])[0]
        o = at + 8 if n <= 4 else 6 + struct.unpack(e + "I", x[at + 8:at + 12])[0]
        return x[o:o + min(n, 60)].split(b"\0")[0].decode("ascii", "ignore").strip()
    except (KeyError, struct.error, IndexError):
        return ""

def with_exif(new, old):
    """The new JPEG with what the camera wrote into the old one (when, where, which camera); it stands upright now."""
    x = exif(old)
    if not x or len(x) > 65000 or new[:2] != b"\xff\xd8":
        return new
    try:
        x = bytearray(x)
        e, l, nxt = _ifd(x)
        if 0x112 in l:
            x[l[0x112] + 8:l[0x112] + 10] = struct.pack(e + "H", 1)
        x[nxt:nxt + 4] = b"\0\0\0\0"                                # the tiny picture inside is the old one
    except (struct.error, IndexError):
        return new
    i = 2
    while new[i] == 0xff and new[i + 1] in (0xe0, 0xe1):            # after it comes what the new one brought
        i += 2 + struct.unpack(">H", new[i + 2:i + 4])[0]
    return new[:2] + b"\xff\xe1" + struct.pack(">H", len(x) + 2) + bytes(x) + new[i:]

def save(_name, data, q):
    """An edited picture comes in. The original is kept, so "Back to the original" works for ever."""
    p, m, _k = _row(q)
    if data[:2] != b"\xff\xd8" and data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("That isn't a picture.")
    as_is = p.suffix.lower() in (".jpg", ".jpeg") and data[:2] == b"\xff\xd8" or p.suffix.lower() == ".png" and data[:1] == b"\x89"
    with _lock:
        b = _book()
        if not as_is or q.get("copy"):                  # HEIC and others stay, the edited one lies next to it
            to, n = p.with_name(p.stem + " edited" + (".png" if data[:1] == b"\x89" else ".jpg")), 2
            while to.exists():
                to, n = to.with_name(f"{p.stem} edited {n}{to.suffix}"), n + 1
        else:
            to = p
            if _rel(p) not in b["edits"]:
                o = _dir() / "originals"
                o.mkdir(exist_ok=True, mode=0o700)
                f = o / f"{uuid.uuid4().hex}{p.suffix.lower()}"
                shutil.copy2(p, f)
                b["edits"][_rel(p)] = f.name
        old = p.read_bytes() if p.suffix.lower() in (".jpg", ".jpeg") else b""
        t = to.with_name(f".{to.name}.new")
        t.write_bytes(with_exif(data, old) if old and data[:2] == b"\xff\xd8" else data)
        os.utime(t, (time.time(), m + 1))                            # stays where it is in the order
        os.replace(t, to)
        _keep(b)
    return {"path": _rel(to), **_again(to)}

def _again(p):
    """The list, for one picture that just changed."""
    c = connect(write=True)
    s = os.stat(p)
    m = round(s.st_mtime, 2)
    w, h = look(str(p), m, False)
    c.execute("insert into pics(path, mtime, size, w, h, taken, kind, bad) values (?,?,?,?,?,?,'photo',0) on conflict(path) do update set mtime=excluded.mtime, size=excluded.size, w=excluded.w, h=excluded.h, taken=excluded.taken, vec=null", (str(p), m, s.st_size, w, h, taken(str(p), m)))
    c.commit()
    i = c.execute("select id from pics where path=?", (str(p),)).fetchone()[0]
    c.close()
    _wake.set()
    return {"id": i, "v": round(m * 100)}

def post(b):
    a = b.get("action")
    if a == "smart":
        import models
        store.update("photos", {"smart": bool(b.get("on"))})
        if b.get("on") and not models.extra("photos")["installed"]:
            models.download("photos")
        elif not b.get("on"):
            models.cancel("photos")
        _wake.set()
        return {"ok": True}
    if a == "rescan":
        _force.set()
        _wake.set()
        return {"ok": True}
    paths = [_row({"id": i})[0] for i in (b.get("ids") or [])[:20000]]
    rel = [_rel(p) for p in paths]
    if a == "trash":
        bad = [p.name for p in paths if not store.DEV and subprocess.run(["gio", "trash", "--", str(p)], capture_output=True, timeout=120, check=False).returncode]
        _wake.set()
        c = connect(write=True)
        c.executemany("delete from pics where path=?", [(str(p),) for p in paths if not p.exists()])
        c.commit()
        if bad:
            raise ValueError(f"{bad[0]} couldn't go to the Trash.")
        return {"ok": True}
    if a == "wallpaper":
        w = paths[0]
        if w.suffix.lower() not in SHOWS:                            # the desktop can't draw a HEIC
            data, w = full({"id": b["ids"][0]})[0], _dir() / f"wallpaper-{uuid.uuid4().hex[:8]}.jpg"
            for old in _dir().glob("wallpaper-*.jpg"):
                old.unlink()
            w.write_bytes(data)
        hooks["wallpaper"](str(w))
        return {"ok": True}
    if a == "open":
        subprocess.Popen(["gio", "open", str(paths[0])], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"ok": True}
    if a == "show":
        subprocess.Popen(["gdbus", "call", "--session", "--dest", "org.freedesktop.FileManager1", "--object-path", "/org/freedesktop/FileManager1", "--method", "org.freedesktop.FileManager1.ShowItems", json.dumps([p.as_uri() for p in paths[:50]]), ""], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"ok": True}
    with _lock:
        k = _book()
        al = next((x for x in k["albums"] if x["id"] == b.get("album")), None)
        name = re.sub(r"\s+", " ", str(b.get("name") or "")).strip()[:60]
        if a == "fav":
            k["favs"] = [p for p in k["favs"] if p not in rel] + (rel if b.get("on") else [])
        elif a == "album-new":
            if not name:
                raise ValueError("Give the album a name.")
            al = {"id": uuid.uuid4().hex[:10], "name": name, "paths": rel}
            k["albums"].append(al)
        elif a == "album-add" and al:
            al["paths"] += [p for p in rel if p not in al["paths"]]
        elif a == "album-out" and al:
            al["paths"] = [p for p in al["paths"] if p not in rel]
        elif a == "album-name" and al and name:
            al["name"] = name
        elif a == "album-delete" and al:
            k["albums"].remove(al)                                   # the pictures stay
        elif a == "revert":
            p = paths[0]
            o = _dir() / "originals" / Path(k["edits"].get(_rel(p), "nothing")).name
            if not o.is_file():
                raise ValueError("The original isn't there any more.")
            t = p.with_name(f".{p.name}.new")
            shutil.copy2(o, t)
            os.replace(t, p)
            del k["edits"][_rel(p)]
            _keep(k)
            o.unlink(missing_ok=True)
            return _again(p)
        else:
            raise ValueError("unknown action")
        _keep(k)
    return {"ok": True, "album": al and al["id"]}

GET = {"photos": listing, "photos/info": info}
POST = {"photos": post}
RAW = {"photos/thumb": thumb, "photos/full": full}
UPLOAD = {"photo": save}

if __name__ == "__main__":
    if sys.argv[1] == "index":
        index(json.loads(sys.argv[2]))
    elif sys.argv[1] == "answer":
        answer(json.loads(sys.argv[2]))
