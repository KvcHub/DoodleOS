"""Maps without the internet: pick a town once, and it stays on this computer with its streets, houses and places.

The map is OpenStreetMap's, as vector tiles made by Protomaps: one big file on the internet of which only the needed pieces are
fetched (a "PMTiles" archive). They go into one SQLite file, together with a list of names for the search. Where you look and
what you search never leaves the computer; only fetching a new area asks for it."""
import gzip
import math
import re
import sqlite3
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import store

SOURCE = "https://build.protomaps.com/%s.pmtiles"
WORLD_Z, TOP_Z = 5, 15
MOST = 1_500_000_000
AGENT = {"User-Agent": "DoodleOS-Maps/2.0"}
_lock = threading.Lock()
_job = {"name": None, "done": 0, "total": 0, "error": "", "stop": False, "step": ""}

# ---------------------------------------------------------------- the archive on the internet
def varints(b):
    out, n, shift = [], 0, 0
    for c in b:
        n |= (c & 127) << shift
        if c & 128:
            shift += 7
        else:
            out.append(n)
            n = shift = 0
    return out

def directory(b):
    """[(tile id, how many in a row, offset, length)]; none in a row means: a further directory."""
    v = varints(gzip.decompress(b))
    n = v[0]
    ids, runs, lens, offs = v[1:n + 1], v[n + 1:2 * n + 1], v[2 * n + 1:3 * n + 1], v[3 * n + 1:4 * n + 1]
    out, tid, at = [], 0, 0
    for i in range(n):
        tid += ids[i]
        at = out[-1][2] + out[-1][3] if offs[i] == 0 and i else offs[i] - 1
        out.append((tid, runs[i], at, lens[i]))
    return out

def tile_id(z, x, y):
    """The tile's place on PMTiles' line through the world (a Hilbert curve)."""
    acc, n, d = ((1 << (2 * z)) - 1) // 3, 1 << z, 0
    s = n >> 1
    while s:
        rx, ry = int(bool(x & s)), int(bool(y & s))
        d += s * s * ((3 * rx) ^ ry)
        if not ry:
            if rx:
                x, y = n - 1 - x, n - 1 - y
            x, y = y, x
        s >>= 1
    return acc + d

class Archive:
    def __init__(self, url):
        self.url, self.leaves = url, {}
        h = self.read(0, 16384)
        if h[:7] != b"PMTiles" or h[7] != 3:
            raise ValueError("The map service sent something else.")
        u = [int.from_bytes(h[8 + i * 8:16 + i * 8], "little") for i in range(11)]
        self.leaf, self.data = u[4], u[6]
        self.root = directory(h[u[0]:u[0] + u[1]])

    def read(self, at, n):
        for tries in range(4):
            try:
                r = urllib.request.urlopen(urllib.request.Request(self.url, headers={**AGENT, "Range": f"bytes={at}-{at + n - 1}"}), timeout=40)
                with r:
                    if r.status != 206:
                        raise ValueError("The map service can't send parts right now.")
                    d = r.read()
                if len(d) == n:
                    return d
            except OSError:
                if tries == 3 or _job["stop"]:
                    raise
            time.sleep(1 + tries * 2)
        raise OSError("the connection broke off")

    def find(self, ids):
        """{tile id: (offset, length)} for the ids that exist (water and deserts have fewer)."""
        out = {}
        def go(entries, want):
            i, below = 0, {}
            for t in want:
                while i + 1 < len(entries) and entries[i + 1][0] <= t:
                    i += 1
                tid, run, at, n = entries[i]
                if t < tid:
                    continue
                if run == 0:
                    below.setdefault((at, n), []).append(t)
                elif t < tid + run:
                    out[t] = (at, n)
            return below
        todo = list(go(self.root, sorted(ids)).items())
        while todo:
            def leaf(x):
                (at, n), want = x
                if at not in self.leaves:
                    self.leaves[at] = directory(self.read(self.leaf + at, n))
                return self.leaves[at], want
            with ThreadPoolExecutor(6) as ex:
                todo = [x for e, want in ex.map(leaf, todo) for x in go(e, want).items()]
        return out

def newest():
    for back in range(0, 8):
        u = SOURCE % time.strftime("%Y%m%d", time.gmtime(time.time() - back * 86400))
        try:
            return Archive(u)
        except (OSError, ValueError) as e:
            last = e
    raise ValueError("The map service can't be reached. Check the internet connection." if isinstance(last, OSError) else str(last))

# ---------------------------------------------------------------- which tiles
def square(lat, lon, km):
    dy = km / 111.32
    dx = km / (111.32 * max(math.cos(math.radians(lat)), 0.05))
    return max(lat - dy, -85), max(lon - dx, -180), min(lat + dy, 85), min(lon + dx, 180)

def xy(lat, lon, z):
    n = 1 << z
    s = math.sin(math.radians(lat))
    return min(n - 1, max(0, int((lon + 180) / 360 * n))), min(n - 1, max(0, int((0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * n)))

def tiles(box):
    for z in range(WORLD_Z + 1, TOP_Z + 1):
        x0, y0 = xy(box[2], box[1], z)
        x1, y1 = xy(box[0], box[3], z)
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                yield z, x, y

def world():
    for z in range(WORLD_Z + 1):
        for x in range(1 << z):
            for y in range(1 << z):
                yield z, x, y

# ---------------------------------------------------------------- on this computer
def db():
    store.DATA.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(store.DATA / "maps.db", timeout=30)
    c.executescript("""PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS tiles (z INT, x INT, y INT, data BLOB, PRIMARY KEY (z, x, y)) WITHOUT ROWID;
        CREATE TABLE IF NOT EXISTS areas (id INTEGER PRIMARY KEY, name TEXT, lat REAL, lon REAL, km INT, size INT, made TEXT);
        CREATE TABLE IF NOT EXISTS names (low TEXT, name TEXT, kind TEXT, lat REAL, lon REAL, rank INT, area INT);
        CREATE INDEX IF NOT EXISTS names_low ON names (low);""")
    return c

def areas():
    with db() as c:
        return [dict(zip(("id", "name", "lat", "lon", "km", "size", "made"), r)) for r in c.execute("SELECT * FROM areas ORDER BY name")]

def tile(q):
    if not all(re.fullmatch(r"\d{1,6}", str(q.get(k, ""))) for k in "zxy"):
        raise ValueError("no such tile")
    with db() as c:
        r = c.execute("SELECT data FROM tiles WHERE z=? AND x=? AND y=?", tuple(int(q[k]) for k in "zxy")).fetchone()
    return gzip.decompress(r[0]) if r else b""

# ---------------------------------------------------------------- what's written in a tile
def fields(b):
    """A protobuf message: (number, value) one after the other; bytes for what has a length."""
    i, n = 0, len(b)
    def num():
        nonlocal i
        v = s = 0
        while True:
            c = b[i]
            i += 1
            v |= (c & 127) << s
            if c < 128:
                return v
            s += 7
    while i < n:
        k = num()
        w = k & 7
        if w == 0:
            yield k >> 3, num()
        elif w == 2:
            m = num()
            yield k >> 3, b[i:i + m]
            i += m
        elif w == 5:
            yield k >> 3, b[i:i + 4]
            i += 4
        elif w == 1:
            yield k >> 3, b[i:i + 8]
            i += 8
        else:
            return

def names(data, z, x, y):
    """Named places, shops and streets of a tile: (name, kind, lat, lon, rank)."""
    n = 1 << z
    for k, layer in fields(data):
        if k != 3:
            continue
        lf = list(fields(layer))
        lname = next((v for k, v in lf if k == 1), b"").decode()
        if lname not in ("places", "pois", "roads", "water"):
            continue
        keys = [v.decode() for k, v in lf if k == 3]
        vals = [next(((v.decode("utf-8", "replace") if isinstance(v, bytes) and t == 1 else v) for t, v in fields(v)), "") for k, v in lf if k == 4]
        ext = next((v for k, v in lf if k == 5), 4096)
        for k, f in lf:
            if k != 2:
                continue
            ff = dict(fields(f))
            t = varints(ff.get(2, b""))
            p = {keys[a]: vals[b] for a, b in zip(t[::2], t[1::2]) if a < len(keys) and b < len(vals)}
            name = p.get("name:en") or p.get("name")
            if not isinstance(name, str) or not name:
                continue
            g = varints(ff.get(4, b"")[:24])
            if len(g) < 3:
                continue
            px, py = ((g[1] >> 1) ^ -(g[1] & 1)) / ext, ((g[2] >> 1) ^ -(g[2] & 1)) / ext
            if not (0 <= px <= 1 and 0 <= py <= 1) and lname != "roads":
                continue
            lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (y + py) / n))))
            kind = str(p.get("kind_detail") or p.get("kind") or lname)
            yield name, kind if lname != "roads" else "street", lat, (x + px) / n * 360 - 180, {"places": 0, "pois": 1, "water": 2, "roads": 2}[lname], p.get("name") if isinstance(p.get("name"), str) else name

def index(c, area, box):
    """The list for the search. A street is in many tiles: once per name and neighbourhood is enough."""
    x0, y0 = xy(box[2], box[1], TOP_Z)
    x1, y1 = xy(box[0], box[3], TOP_Z)
    seen, rows = set(), []
    for x, y, d in c.execute("SELECT x, y, data FROM tiles WHERE z=? AND x BETWEEN ? AND ? AND y BETWEEN ? AND ?", (TOP_Z, x0, x1, y0, y1)).fetchall():
        for name, kind, lat, lon, rank, local in names(gzip.decompress(d), TOP_Z, x, y):
            key = (name, kind, round(lat, 2), round(lon, 2)) if rank else (name, kind)
            if key not in seen:
                seen.add(key)
                rows.append((plain(name + " " + local if local != name else name), name if local == name else f"{name} ({local})"[:120], kind, lat, lon, rank, area))
        if _job["stop"]:
            raise InterruptedError
    c.executemany("INSERT INTO names VALUES (?,?,?,?,?,?,?)", rows)
    return len(rows)

def plain(t):
    import unicodedata
    return "".join(ch for ch in unicodedata.normalize("NFKD", t.replace("ı", "i").replace("ß", "ss")) if not unicodedata.combining(ch)).lower()

def search(q):
    ws = [w for w in re.findall(r"\w+", plain(str(q.get("q", ""))))][:6]
    if not ws:
        return {"hits": []}
    try:
        lat, lon = float(q.get("lat", "")), float(q.get("lon", ""))
    except ValueError:
        lat = lon = None
    with db() as c:
        rows = c.execute("SELECT low, name, kind, lat, lon, rank FROM names WHERE " + " AND ".join(["low LIKE ?"] * len(ws)) + " LIMIT 3000", [f"%{w}%" for w in ws]).fetchall()
    whole = " ".join(ws)
    def key(r):
        far = math.hypot(r[3] - lat, (r[4] - lon) * math.cos(math.radians(lat))) * 111 if lat is not None else 0
        return (r[0] != whole, not r[0].startswith(whole), r[5] if r[0].startswith(whole) else 3, far)
    out, seen = [], set()
    for r in sorted(rows, key=key):
        k = (r[1], r[2], round(r[3], 2), round(r[4], 2))
        if k not in seen:
            seen.add(k)
            out.append({"name": r[1], "kind": r[2].replace("_", " "), "lat": r[3], "lon": r[4], "km": round(math.hypot(r[3] - lat, (r[4] - lon) * math.cos(math.radians(lat))) * 111, 1) if lat is not None else None})
        if len(out) >= 12:
            break
    return {"hits": out}

# ---------------------------------------------------------------- fetching an area
_plan = {}

def plan(b):
    """How big is it? {"name", "lat", "lon", "km"} -> {"size", "tiles"}; add() then fetches exactly that."""
    lat, lon, km = float(b.get("lat")), float(b.get("lon")), int(b.get("km", 10))
    if not (-85 < lat < 85 and -180 <= lon <= 180 and 1 <= km <= 80):
        raise ValueError("That isn't a place on the map.")
    if store.DEV and not b.get("real"):
        return {"size": km * km * 180_000, "tiles": km * km * 6}
    a = newest()
    with db() as c:
        have = {(z, x, y) for z, x, y in c.execute("SELECT z, x, y FROM tiles WHERE z<=?", (WORLD_Z,))}
        box = square(lat, lon, km)
        want = [t for t in [*world(), *tiles(box)] if t not in have and (t[0] <= WORLD_Z or not c.execute("SELECT 1 FROM tiles WHERE z=? AND x=? AND y=?", t).fetchone())]
    found = a.find([tile_id(*t) for t in want])
    _plan.clear()
    _plan.update(archive=a, box=box, want=want, found=found, lat=lat, lon=lon, km=km, name=" ".join(str(b.get("name", "")).split())[:80] or "Map")
    size = sum(n for _o, n in set(found.values()))
    return {"size": size, "tiles": len(found)}

def add(b):
    import shutil
    with _lock:
        if _job["name"]:
            raise ValueError("One area is being fetched already.")
        if store.DEV and not _plan:
            raise ValueError("The preview can't fetch maps.")
        if not _plan:
            raise ValueError("Pick a place first.")
        p = dict(_plan)
        size = sum(n for _o, n in set(p["found"].values()))
        if size > MOST:
            raise ValueError("That area is too big. Pick a smaller one.")
        if shutil.disk_usage(store.DATA).free < size * 1.4 + 1_000_000_000:
            raise ValueError("There isn't enough room on the disk for it.")
        _job.update(name=p["name"], done=0, total=size, error="", stop=False, step="Fetching the map")
    threading.Thread(target=_fetch, args=(p, size), daemon=True).start()
    return state()

def parts(found):
    """The pieces to ask for: neighbours together, so a town is a few hundred requests and not thousands."""
    out = []
    for o, n in sorted(set(found.values())):
        if out and o - (out[-1][0] + out[-1][1]) < 20_000 and o + n - out[-1][0] < 3_000_000:
            out[-1][1] = max(out[-1][1], o + n - out[-1][0])
            out[-1][2].append((o, n))
        else:
            out.append([o, n, [(o, n)]])
    return out

def _fetch(p, size):
    told = 0
    c = db()
    try:
        by = {}
        for t in p["want"]:
            f = p["found"].get(tile_id(*t))
            if f:
                by.setdefault(f, []).append(t)
        def get(part):
            if _job["stop"]:
                raise InterruptedError
            return part, p["archive"].read(p["archive"].data + part[0], part[1])
        with ThreadPoolExecutor(5) as ex:
            for part, d in ex.map(get, parts(p["found"])):
                for o, n in part[2]:
                    blob = d[o - part[0]:o - part[0] + n]
                    c.executemany("INSERT OR REPLACE INTO tiles VALUES (?,?,?,?)", [(*t, blob) for t in by.get((o, n), [])])
                    _job["done"] += n
                if _job["stop"]:
                    raise InterruptedError
                if time.time() - told > .7:
                    told = time.time()
                    c.commit()
                    store.broadcast({"type": "maps", "job": _tell()})
        _job["step"] = "Making the list of places"
        store.broadcast({"type": "maps", "job": _tell()})
        cur = c.execute("INSERT INTO areas (name, lat, lon, km, size, made) VALUES (?,?,?,?,?,?)", (p["name"], p["lat"], p["lon"], p["km"], size, time.strftime("%Y-%m-%d")))
        index(c, cur.lastrowid, p["box"])
        c.commit()
    except InterruptedError:
        c.rollback()
        _tidy(c)
    except Exception as e:
        c.rollback()
        _tidy(c)
        _job["error"] = "The connection broke off. Try again." if isinstance(e, OSError) else f"It didn't work: {e}"
    finally:
        c.close()
        _plan.clear()
        _job.update(name=None, step="")
        store.broadcast({"type": "maps", "job": _tell()})

def _tidy(c):
    """Throws away tiles that no area needs (the small map of the world stays)."""
    boxes = [square(a["lat"], a["lon"], a["km"]) for a in areas()]
    for z in range(WORLD_Z + 1, TOP_Z + 1):
        keep = [(*xy(b[2], b[1], z), *xy(b[0], b[3], z)) for b in boxes]
        gone = [(z, x, y) for x, y in c.execute("SELECT x, y FROM tiles WHERE z=?", (z,)) if not any(x0 <= x <= x1 and y0 <= y <= y1 for x0, y0, x1, y1 in keep)]
        c.executemany("DELETE FROM tiles WHERE z=? AND x=? AND y=?", gone)
    c.commit()
    c.execute("VACUUM")

def remove(b):
    if _job["name"]:
        raise ValueError("Wait until the other area is there.")
    c = db()
    c.execute("DELETE FROM areas WHERE id=?", (int(b["id"]),))
    c.execute("DELETE FROM names WHERE area=?", (int(b["id"]),))
    c.commit()
    _tidy(c)
    c.close()
    return state()

def cancel(_b=None):
    _job["stop"] = True
    return {"ok": True}

_world = {"busy": False}

def get_world(_b=None):
    """Fetches the small map of the whole world (zoom 0-5, a few MB) when there isn't one yet, so Maps doesn't
    open on an empty sea before the first town is saved. Without the internet it quietly does nothing."""
    if store.DEV:
        return {"started": False}
    with _lock:
        if _world["busy"]:
            return {"started": False}
        with db() as c:
            if c.execute("SELECT 1 FROM tiles WHERE z<=? LIMIT 1", (WORLD_Z,)).fetchone():
                return {"started": False}
        _world["busy"] = True
    threading.Thread(target=_fetch_world, daemon=True).start()
    return {"started": True}

def _fetch_world():
    c = db()
    try:
        a = newest()
        want = list(world())
        found = a.find([tile_id(*t) for t in want])
        by = {}
        for t in want:
            f = found.get(tile_id(*t))
            if f:
                by.setdefault(f, []).append(t)
        for part in parts(found):
            d = a.read(a.data + part[0], part[1])
            for o, n in part[2]:
                blob = d[o - part[0]:o - part[0] + n]
                c.executemany("INSERT OR REPLACE INTO tiles VALUES (?,?,?,?)", [(*t, blob) for t in by.get((o, n), [])])
        c.commit()
        store.broadcast({"type": "maps", "job": _tell(), "world": True})
    except Exception:
        c.rollback()
    finally:
        c.close()
        _world["busy"] = False

def _tell():
    return {k: _job[k] for k in ("name", "done", "total", "error", "step")}

def state(_q=None):
    p = store.get("weather")["place"]
    return {"areas": areas(), "job": _tell(), "start": {"lat": p["lat"], "lon": p["lon"], "name": p.get("name", "")} if p else None, "top": TOP_Z}

GET = {"maps": state, "maps/search": search}
POST = {"maps/plan": plan, "maps/add": add, "maps/remove": remove, "maps/cancel": cancel, "maps/world": get_world}
