"""Sync: makes another computer the same as this one, straight from one to the other over the network. Nothing goes online.

A backup here is a small recipe (settings, look, app list), up to three of them, made when somebody asks for one. Its key is
the start of the SHA-256 of the recipe. The other computer gets the key typed in, uses it to find and unlock the recipe, and
checks that what arrived has exactly that SHA. Files are copied as they are at that moment.

On the network: both sides prove that they know the key and then encrypt every message with it (AES-GCM, a new key for each
connection, counted so nothing can be repeated or swapped). The port is only open while somebody has Sync open.
Deleting a backup never changes a computer that was made from it; while one is still copying, it can't be deleted."""
import copy
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import socket
import socketserver
import struct
import threading
import time
from pathlib import Path

import appstore
import dstore
import lan
import store
import system

PORT = int(os.environ.get("DOODLE_SYNC_PORT", 17171))
MOST, CHUNK, AWAY, OPEN = 3, 1 << 20, 60, 45 * 60          # backups; bytes per message; seconds until a silent computer counts as gone; how long Sync stays open
LETTERS = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"                # no I, L, O, U: they get mixed up
# What a computer is made of. Not in here: screens, AI models and what's asked again on every computer.
GROUPS = ["look", "dock", "theme", "widgets", "weather", "notifications", "tiling", "input", "focus", "capture", "clipboard", "writer", "actions", "access", "files_ai"]
SKIP = {"files_ai": ["enabled", "skip"], "focus": ["active", "until", "auto"], "notifications": ["dnd"]}
FOLDERS = ["Desktop", "Documents", "Pictures", "Music", "Videos", "Downloads"]
APPDATA = ".var/app"
hooks = {"apply": lambda: None, "apps": lambda: [], "made": lambda: []}
_lock = threading.RLock()
_server = {"s": None, "until": 0, "udp": None}
_busy = {}                                                  # id of a backup -> {computer: last heard of it}
_join = {"state": "idle"}
_stop = threading.Event()

def _dir():
    return store.DATA / "builds"

def _job_file():
    return store.CONF / "sync-job.json"

def name():
    return os.environ.get("DOODLE_NAME") or (socket.gethostname().split(".")[0] or "A computer")[:60]

# ---------------------------------------------------------------- keys
def key_of(raw):
    n = int.from_bytes(hashlib.sha256(raw).digest()[:10], "big")
    return "".join(LETTERS[n >> 5 * i & 31] for i in range(15, -1, -1))

def plain(k):
    """A key the way it's used: small letters, dashes, an O for a 0 or an I for a 1 are fine."""
    k = re.sub(r"[^A-Z0-9]", "", str(k or "").upper()).replace("O", "0").replace("I", "1").replace("L", "1")
    if len(k) != 16 or any(c not in LETTERS for c in k):
        raise ValueError("A key has 16 letters and digits, like 4F7K-9QXM-2B8T-HN3C.")
    return k

def pretty(k):
    return "-".join(k[i:i + 4] for i in range(0, 16, 4))

def _id(k):
    return hashlib.sha256(b"doodle-build|" + k.encode()).hexdigest()[:32]

# ---------------------------------------------------------------- the backups on this computer
def _all():
    out = []
    for f in _dir().glob("*.json") if _dir().exists() else []:
        try:
            raw = f.read_bytes()
            r = json.loads(raw)
            out.append({"key": key_of(raw), "raw": raw, "file": f, "recipe": r})
        except (OSError, ValueError, KeyError):
            continue
    return sorted(out, key=lambda b: -b["recipe"].get("made", 0))

def _write(p, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    with os.fdopen(os.open(tmp, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "wb") as f:
        f.write(data)
    os.replace(tmp, p)

def _settings():
    s, out = store.settings(), {}
    for k in GROUPS:
        if k in s:
            out[k] = {x: y for x, y in copy.deepcopy(s[k]).items() if x not in SKIP.get(k, [])}
    w = str(out["look"].get("wallpaper", ""))
    if w.startswith(str(store.HOME) + "/"):
        out["look"]["wallpaper"] = "~/" + w[len(str(store.HOME)) + 1:]
    elif w.startswith("/"):
        out["look"].pop("wallpaper")
    return out

def make(_b=None):
    with _lock:
        if len(_all()) >= MOST:
            raise ValueError("You have three backups, and three is the most. Delete one to make space for a new one.")
        r = {"v": 1, "made": int(time.time()), "from": name(), "salt": secrets.token_hex(16), "settings": _settings(),
             "apps": [{"id": a["id"], "name": a["name"]} for a in hooks["apps"]()], "made_for": hooks["made"]()}
        raw = json.dumps(r, sort_keys=True).encode()
        k = key_of(raw)
        _write(_dir() / f"{_id(k)[:12]}.json", raw)
    store.broadcast({"type": "builds"})
    return {**state(), "key": pretty(k)}

def _copying(k):
    now = time.time()
    return [c for c, t in _busy.get(_id(k), {}).items() if now - t < AWAY]

def delete(b):
    k = plain(b.get("key"))
    with _lock:
        x = next((x for x in _all() if x["key"] == k), None)
        if not x:
            raise ValueError("That backup is gone already.")
        c = _copying(k)
        if c:
            raise ValueError(f"{c[0]} is still copying from this backup. You can delete it when that's finished.")
        x["file"].unlink(missing_ok=True)
    store.broadcast({"type": "builds"})
    return state()

# ---------------------------------------------------------------- messages
class _Wire:
    """Encrypted messages over one connection. Each side counts its own, so a message can't be repeated, dropped or swapped."""
    def __init__(self, sock, key, salt, client):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        d = lambda w: AESGCM(hmac.new(key.encode(), b"doodle-sync|" + w + salt, hashlib.sha256).digest())
        self.s, self.me, self.you = sock, d(b"client" if client else b"server"), d(b"server" if client else b"client")
        self.out = self.inn = 0

    def send(self, data):
        c = self.me.encrypt(self.out.to_bytes(12, "big"), data, b"")
        self.out += 1
        self.s.sendall(struct.pack(">I", len(c)) + c)

    def recv(self):
        from cryptography.exceptions import InvalidTag
        n = struct.unpack(">I", _exact(self.s, 4))[0]
        if n > CHUNK * 33:
            raise ValueError("bad message")
        try:
            d = self.you.decrypt(self.inn.to_bytes(12, "big"), _exact(self.s, n), b"")
        except InvalidTag:
            raise ValueError("The two computers don't have the same key.")
        self.inn += 1
        return d

    def say(self, d):
        self.send(json.dumps(d).encode())

    def hear(self):
        return json.loads(self.recv())

def _exact(s, n):
    b = bytearray()
    while len(b) < n:
        x = s.recv(min(n - len(b), 1 << 18))
        if not x:
            raise ConnectionError("closed")
        b += x
    return bytes(b)

# ---------------------------------------------------------------- this computer gives
def _files(recipe, appdata):
    """Everything to copy: path, size, time, may it run. Links and other computers' folders are left out."""
    out, home = [], store.HOME
    tops = [home / f for f in FOLDERS] + ([home / APPDATA] if appdata else [])
    for top in tops:
        if top.is_symlink():
            continue
        for d, dirs, names in os.walk(top):
            if appdata and d.startswith(str(home / APPDATA)):
                rel = Path(d).relative_to(home / APPDATA).parts
                dirs[:] = [x for x in dirs if not (len(rel) == 1 and x in ("cache", ".ld.so", "tmp"))]
            dirs[:] = [x for x in dirs if not os.path.ismount(os.path.join(d, x)) and not os.path.islink(os.path.join(d, x))]
            for n in names:
                p = os.path.join(d, n)
                try:
                    st = os.lstat(p)
                except OSError:
                    continue
                if st.st_mode & 0o170000 == 0o100000:
                    out.append([os.path.relpath(p, home), st.st_size, int(st.st_mtime), bool(st.st_mode & 0o100)])
    w = str(recipe["settings"].get("look", {}).get("wallpaper", ""))
    if w.startswith("~/") and not any(x[0] == w[2:] for x in out):
        try:
            st = os.stat(home / w[2:])
            out.append([w[2:], st.st_size, int(st.st_mtime), False])
        except OSError:
            pass
    return out

class _Give(socketserver.BaseRequestHandler):
    def handle(self):
        s = self.request
        s.settimeout(AWAY)
        try:
            head = _exact(s, 37)                                # "DOOD1", which backup, and the other side's random bytes
            if head[:5] != b"DOOD1":
                return
            want, mine = head[5:21].hex(), os.urandom(16)
            b = next((x for x in _all() if hmac.compare_digest(_id(x["key"]), want)), None)
            if not b:
                s.sendall(b"N" + mine)
                return
            s.sendall(b"Y" + mine)
            w, bid = _Wire(s, b["key"], head[21:37] + mine, False), _id(b["key"])
            who, allowed = str(w.hear().get("name", "A computer"))[:60], None
            alive = lambda: _busy.setdefault(bid, {}).__setitem__(who, time.time())
            alive()
            store.broadcast({"type": "builds"})
            while True:
                q = w.hear()
                alive()
                _server["until"] = max(_server["until"], time.time() + 10 * 60)
                if q["op"] == "recipe":
                    w.send(b["raw"])
                elif q["op"] == "list":
                    l = _files(b["recipe"], bool(q.get("appdata")))
                    allowed = {f[0] for f in l}
                    for i in range(0, len(l), 2000):
                        w.say(l[i:i + 2000])
                    w.say([])
                elif q["op"] == "file":
                    self.file(w, q["path"] if allowed and q.get("path") in allowed else None, alive)
                elif q["op"] == "alive":
                    w.say({})
                elif q["op"] in ("done", "bye"):                # finished, or stopped over there
                    _busy.get(bid, {}).pop(who, None)
                    if q["op"] == "done":
                        _log(b["key"], who)
                    w.say({})
                    return
                else:
                    return
        except (OSError, ValueError, KeyError, struct.error):
            pass                                                # gone; it counts as copying for another minute, in case it comes back
        finally:
            store.broadcast({"type": "builds"})

    @staticmethod
    def file(w, path, alive):
        """Pieces, then an empty one. "!" in front: it can't be read (any more), and the other side goes on with the next."""
        try:
            if path is None:
                raise OSError
            with os.fdopen(os.open(store.HOME / path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)), "rb") as f:
                while True:
                    d = f.read(CHUNK)
                    w.send(b"+" + d)
                    alive()
                    if not d:
                        return
        except OSError as e:
            if isinstance(e, (ConnectionError, socket.timeout)):
                raise
            w.send(b"!")

def _log(k, who):
    """Which computers were made from which backup, for the list in Settings."""
    f = _dir() / "devices"
    try:
        d = json.loads(f.read_text())
    except (OSError, ValueError):
        d = {}
    keep = {_id(x["key"]) for x in _all()}
    d = {i: v for i, v in d.items() if i in keep}
    d[_id(k)] = ([x for x in d.get(_id(k), []) if x["name"] != who] + [{"name": who, "at": int(time.time())}])[-10:]
    _write(f, json.dumps(d).encode())

class _Tcp(socketserver.ThreadingTCPServer):
    allow_reuse_address = daemon_threads = True

def _door(how):
    """The firewall lets nobody in, so it has to open this one port. It closes by itself."""
    if not store.DEV and Path("/etc/doodleos/firewall.nft").exists() and not os.environ.get("DOODLE_SYNC_PORT"):
        system.admin("door", how)

def open_(b=None):
    """Sync on this computer: makes a backup (or takes the one that was picked) and waits for the other computer."""
    k = plain(b["key"]) if b and b.get("key") else None
    if k and k not in [x["key"] for x in _all()]:
        raise ValueError("That backup is gone already.")
    if not k:
        k = plain(make()["key"])
    with _lock:
        if not _server["s"]:
            _door("sync")
            try:
                s = _Tcp(("0.0.0.0", PORT), _Give)
            except OSError:
                raise ValueError("Sync can't start: another program is using its port.")
            u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            u.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            u.bind(("", PORT))
            _server["pub"] = lan.publish("doodle-sync", PORT)
            _server.update(s=s, udp=u, until=time.time() + OPEN)
            threading.Thread(target=s.serve_forever, daemon=True).start()
            threading.Thread(target=_answer, args=(u,), daemon=True).start()
            threading.Thread(target=_timer, args=(s,), daemon=True).start()
        _server["until"] = time.time() + OPEN
    store.broadcast({"type": "builds"})
    return {**state(), "key": pretty(k)}

def _answer(u):
    """"Is there a DoodleOS computer with Sync open?" Only the name goes out, never a key."""
    while True:
        try:
            d, a = u.recvfrom(64)
            if d == b"doodle-sync?":
                u.sendto(json.dumps({"doodle": "sync", "name": name()}).encode(), a)
        except OSError:
            return

def _timer(s):
    while _server["s"] is s:
        if time.time() > _server["until"]:
            close()
            return
        time.sleep(2)

def close(_b=None):
    if any(_copying(x["key"]) for x in _all()):
        raise ValueError("A computer is still copying. Wait until it's finished, or stop it there.")
    with _lock:
        s, u, _pub = _server["s"], _server["udp"], _server.get("pub")
        _server.update(s=None, udp=None, until=0)
        if s:
            s.shutdown()
            s.server_close()
            u.close()
            if _server.pop("pub", None):
                _pub.terminate()
            try:
                _door("close")
            except (system.Fail, ValueError, OSError):
                pass                                            # it closes by itself in a while
    store.broadcast({"type": "builds"})
    return state()

# ---------------------------------------------------------------- this computer gets
def look(_q=None):
    """Computers nearby that have Sync open."""
    found, u = {}, socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    u.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    u.settimeout(0.25)
    for _ in range(4):
        for to in ["255.255.255.255", *_broadcasts()]:
            try:
                u.sendto(b"doodle-sync?", (to, PORT))
            except OSError:
                pass
        end = time.time() + 0.5
        while time.time() < end:
            try:
                d, a = u.recvfrom(400)
                r = json.loads(d)
                if r.get("doodle") == "sync":
                    found[a[0]] = str(r.get("name"))[:60]
            except (OSError, ValueError, AttributeError):
                continue
    u.close()
    found.update({c["address"]: c["name"] for c in lan.browse("doodle-sync", 1.5)})      # the firewall here drops the answers above
    own = set(_own())
    return {"computers": [{"address": a, "name": n} for a, n in found.items() if a not in own or os.environ.get("DOODLE_SYNC_PORT")]}

def _ifaces():
    try:
        return [a for i in json.loads(system.sh("ip", "-j", "-4", "addr")) for a in i.get("addr_info", []) if a.get("scope") == "global"]
    except (system.Fail, OSError, ValueError, TypeError):
        return []

def _broadcasts():
    return [a["broadcast"] for a in _ifaces() if a.get("broadcast")] + (["127.0.0.1"] if os.environ.get("DOODLE_SYNC_PORT") else [])

def _own():
    return [a["local"] for a in _ifaces()]

def _connect(address, k):
    try:
        s = socket.create_connection((address, PORT), timeout=10)
    except OSError:
        raise ConnectionError("The other computer doesn't answer. Is Sync open there, and are both on the same network?")
    s.settimeout(AWAY)
    mine = os.urandom(16)
    s.sendall(b"DOOD1" + bytes.fromhex(_id(k)) + mine)
    a = _exact(s, 17)
    if a[:1] != b"Y":
        s.close()
        raise ValueError("The other computer has no backup with this key. Check the key, or if it was deleted there.")
    w = _Wire(s, k, mine + a[1:], True)
    w.say({"name": name()})
    return w

def join(b):
    """Make this computer like the one the key is from."""
    if _join["state"] == "running":
        raise ValueError("This computer is already copying.")
    k, address = plain(b.get("key")), str(b.get("address", "")).strip()
    if not re.fullmatch(r"[\w.:-]{1,253}", address):
        raise ValueError("Pick the other computer first.")
    w = _connect(address, k)                                    # a wrong key or computer is said right away
    job = {"key": k, "address": address, "files": b.get("files", True) is not False, "appdata": b.get("appdata", True) is not False, "step": "settings"}
    _write(_job_file(), json.dumps(job).encode())
    _stop.clear()
    _say(state="running", what="Connecting…", pct=0)
    threading.Thread(target=_run, args=(job, w), daemon=True).start()
    return state()

def _say(**k):
    global _join
    _join = {**k} if "state" in k else {**_join, **k}
    store.broadcast({"type": "builds", "join": _join})

def _step(job, **k):
    job.update(k)
    _write(_job_file(), json.dumps(job).encode())

def _run(job, w=None):
    """Settings, files, apps, in this order. Each step is written down, so a restart goes on where it was."""
    try:
        for attempt in range(6):
            try:
                if not w:
                    try:
                        w = _connect(job["address"], job["key"])
                    except (ConnectionError, socket.timeout, ValueError):
                        if job["step"] != "apps":
                            raise                               # only the apps are missing: they come from the stores, not from there
                _work(job, w)
                break
            except (ConnectionError, socket.timeout, struct.error) as e:
                w = None
                if _stop.is_set():
                    raise ValueError("stopped")
                if attempt == 5:
                    raise ValueError(str(e) if "answer" in str(e) else "The connection to the other computer was lost.")
                _say(what="Waiting for the other computer…")
                _stop.wait(2 if os.environ.get("DOODLE_SYNC_PORT") else 10)
        _job_file().unlink(missing_ok=True)
        _say(state="done", what="", pct=100, files=job.get("copied", 0), kept=job.get("kept", 0), failed=job.get("failed", []), missing=job.get("missing", []), source=job.get("from", ""))
    except Exception as e:
        if _stop.is_set():
            _job_file().unlink(missing_ok=True)
            try:                                                # so the backup there isn't locked any longer than it has to be
                w and w.s.close()
                w = _connect(job["address"], job["key"])
                _ask(w, {"op": "bye"}).hear()
                w.s.close()
            except (OSError, ValueError):
                pass
            _say(state="idle")
        else:
            _say(state="error", error=str(e) if isinstance(e, (ValueError, ConnectionError)) else f"Copying stopped: {e}", again=_job_file().exists())

def _ask(w, d):
    w.say(d)
    return w

def _work(job, w):
    if job["step"] == "apps":
        _get_apps(job, w)
        return
    raw = _ask(w, {"op": "recipe"}).recv()
    if key_of(raw) != job["key"]:
        raise ValueError("What arrived isn't the backup this key is from.")
    r = json.loads(raw)
    job["from"] = str(r.get("from"))[:60]
    if job["step"] == "settings":
        _say(what="Settings and look", pct=1)
        take(r["settings"])
        _step(job, step="files")
    if job["step"] == "files":
        _get_files(job, w, r)
        hooks["apply"]()                                        # the wallpaper may be one of the files
        _step(job, step="apps", apps=r["apps"], made_for=r.get("made_for", []))
    _get_apps(job, w)

def _fits(new, old):
    num = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool)
    return new is None or old is None or type(new) is type(old) or (num(new) and num(old))

def take(settings):
    """Only known settings with the right kind of value: a text where a number belongs would break things later."""
    for k, v in settings.items():
        if k in GROUPS and isinstance(v, dict):
            base = store.DEFAULTS[k]
            v = {x: y for x, y in v.items() if x in base and x not in SKIP.get(k, []) and _fits(y, base[x])}
            if k == "look" and str(v.get("wallpaper", "")).startswith("~/"):
                v["wallpaper"] = str(_inside(v["wallpaper"][2:]))
            store.replace(k, {**store.get(k), **v})
    hooks["apply"]()

def _inside(rel):
    """Where a file goes: always in this person's home, whatever the other side says."""
    p = Path(rel)
    if p.is_absolute() or ".." in p.parts or not p.parts or "\0" in str(rel) or (p.parts[0].startswith(".") and not str(p).startswith(APPDATA + "/") and p.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp", ".avif", ".svg")):   # a picture: the wallpaper
        raise ValueError("The other computer sent a file name that isn't allowed.")
    t = store.HOME / p
    if store.HOME.resolve() not in t.parent.resolve().parents and t.parent.resolve() != store.HOME.resolve():
        raise ValueError("The other computer sent a file name that isn't allowed.")
    return t

def _get_files(job, w, r):
    l = []
    if job["files"]:
        _say(what="Looking at the files…", pct=2)
        _ask(w, {"op": "list", "appdata": job["appdata"]})
        while True:
            part = w.hear()
            if not part:
                break
            l += part
        todo = []
        for rel, size, at, run in l:
            t = _inside(rel)
            try:
                st = os.lstat(t)
                if st.st_size == size and int(st.st_mtime) == at:
                    continue                                    # there already
                if int(st.st_mtime) > at:
                    job["kept"] = job.get("kept", 0) + 1        # changed here later: stays
                    continue
            except OSError:
                pass
            todo.append((rel, t, size, at, run))
        total, done, last = sum(x[2] for x in todo) or 1, 0, 0
        free = shutil.disk_usage(store.HOME).free
        if total > free - 2 * 10**9 and not store.DEV and not os.environ.get("DOODLE_SYNC_PORT"):
            raise ValueError(f"Not enough space here: the files need {total / 1e9:.1f} GB, and {free / 1e9:.1f} GB is free.")
        for rel, t, size, at, run in todo:
            if _stop.is_set():
                raise ValueError("stopped")
            _ask(w, {"op": "file", "path": rel})
            part, good = None, False
            try:
                t.parent.mkdir(parents=True, exist_ok=True)
                part = open(t.with_name("." + t.name[:200] + ".doodle-part"), "wb")
            except OSError:
                pass                                            # can't be written here: still has to be heard to the end
            try:
                while True:
                    d = w.recv()
                    if d == b"+":
                        good = True
                        break
                    if d[:1] != b"+":
                        break
                    if part:
                        part.write(d[1:])
                    done += len(d) - 1
                    if time.time() - last > 0.5:
                        last = time.time()
                        _say(what=rel.split("/")[-1], pct=min(70, 2 + int(68 * done / total)), done=done, total=total)
                if part and good:
                    part.close()
                    os.chmod(part.name, 0o700 if run else 0o600) if rel.startswith(".") else os.chmod(part.name, 0o755 if run else 0o644)
                    os.utime(part.name, (at, at))
                    os.replace(part.name, t)
                    job["copied"] = job.get("copied", 0) + 1
                else:
                    job.setdefault("failed", []).append(rel)
            except OSError as e:
                if isinstance(e, (ConnectionError, socket.timeout)):
                    raise
                if e.errno == 28:
                    raise ValueError("This computer is full. Free some space, then try again.")
                job.setdefault("failed", []).append(rel)
            finally:
                if part:
                    part.close()
                    Path(part.name).unlink(missing_ok=True)

def _get_apps(job, w):
    """One after the other from the stores. The other computer hears from us all the time, so the backup stays locked there;
    if it's switched off meanwhile, the apps come anyway."""
    def tell(op):
        nonlocal w
        try:
            if w:
                _ask(w, {"op": op}).hear()
        except (OSError, ValueError, struct.error):
            w = None
    here = {a["id"] for a in hooks["apps"]()}
    made = {a["id"] for a in hooks["made"]()}
    todo = [(a, appstore) for a in job["apps"] if a["id"] not in here and appstore.ID_RE.fullmatch(str(a["id"]))] + [(a, dstore) for a in job.get("made_for", []) if a["id"] not in made and dstore.APP.match(str(a["id"]))]
    for n, (a, shop) in enumerate(todo):
        _say(what=f"{str(a['name'])[:60]} ({n + 1} of {len(todo)} apps)", pct=70 + int(29 * n / len(todo)))
        shop._jobs.pop(a["id"], None)
        ok = False
        try:
            shop.install(a["id"]) if shop is appstore else shop.install({"id": a["id"]})
            quiet = 0
            for _ in range(60 * 60):
                if _stop.wait(1):
                    raise ValueError("stopped")
                quiet += 1
                if quiet % 10 == 0:
                    tell("alive")
                j = shop._jobs.get(a["id"]) or {}
                if quiet % 3 == 0 and j.get("pct"):
                    _say(what=f"{str(a['name'])[:60]}: {j['pct']}% ({n + 1} of {len(todo)} apps)", pct=70 + int(29 * (n + j["pct"] / 100) / len(todo)))
                if j.get("state") in ("done", "error"):
                    ok = j["state"] == "done"
                    break
        except KeyError:
            pass
        if not ok and a["name"] not in job.get("missing", []):
            job.setdefault("missing", []).append(str(a["name"])[:60])
    tell("done")
    if w:
        w.s.close()

def stop(_b=None):
    _stop.set()
    if _join["state"] != "running":
        _job_file().unlink(missing_ok=True)
        _say(state="idle")
    return state()

def again(_b=None):
    try:
        job = json.loads(_job_file().read_text())
    except (OSError, ValueError):
        raise ValueError("There's nothing to go on with.")
    if _join["state"] != "running":
        _stop.clear()
        _say(state="running", what="Connecting…", pct=0)
        threading.Thread(target=_run, args=(job,), daemon=True).start()
    return state()

def watcher():
    """The computer was restarted in the middle: goes on by itself."""
    time.sleep(8 if not store.DEV else 1)
    if _job_file().exists():
        again()

# ---------------------------------------------------------------- Settings
def state(_q=None):
    try:
        dev = json.loads((_dir() / "devices").read_text())
    except (OSError, ValueError):
        dev = {}
    return {"name": name(), "open": bool(_server["s"]), "until": int(_server["until"]), "addresses": _own() if _server["s"] else [], "most": MOST, "join": _join,
            "builds": [{"key": pretty(x["key"]), "made": x["recipe"]["made"], "apps": len(x["recipe"]["apps"]) + len(x["recipe"].get("made_for", [])), "copying": _copying(x["key"]), "devices": dev.get(_id(x["key"]), [])} for x in _all()]}

def act(a, b):
    fn = {"make": make, "delete": delete, "open": open_, "close": close, "join": join, "stop": stop, "again": again}.get(a)
    if not fn:
        raise ValueError("Unknown")
    return fn(b)

GET = {"builds/look": look}
SECTION = {"builds": (state, act)}
