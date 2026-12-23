"""Bring Your Things: gets what's yours from the computer you used before (Windows, Mac or Linux), over the network, a cable or
a USB drive. The other end is the app SwitchToDoodleOS (os/switch/app), which this computer also hands out itself.

This page shows a code of 12 characters. The first 8 are worked out from this computer's certificate, made new each time, so the app
knows it talks to the right computer; the last 4 are random, so this computer knows the app was told the code. Nothing listens while
the page is closed. On the (TLS) line go frames: one letter (J a message, D a piece of a file), four bytes of length, the contents.

  app → here   hello {v, secret, id, info} · plan {files, bytes, groups} · batch {n, files: [[name, size, time, program?]]}
               file {n, i, o} D… end {ok, s} · done {left} · stop · beat
  here → app   ok {name, free} or no {why} · ready · want {n, from: [where to start, -1: not needed]} · bye {kept, errors} · stop {why} · beat

A file that stops halfway stays in "parts" and goes on from there, also after a restart. What has arrived is noted down per computer, so
doing it again only brings what's new. Nothing of this computer's own is ever replaced: a different file with the same name gets a number."""
import errno
import hashlib
import hmac
import html
import http.server
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import struct
import subprocess
import threading
import time
import unicodedata
from pathlib import Path

import lan
import phone
import store

PORT = int(os.environ.get("DOODLE_MOVER_PORT", 1823))
PAGE = int(os.environ.get("DOODLE_MOVER_PAGE", PORT + 1))
APP = Path(os.environ.get("DOODLE_SWITCH_APP") or "/usr/share/doodleos/switch")
DIR = store.DATA / "mover"
LETTERS = "23456789ABCDEFGHJKMNPQRSTVWXYZ"
FILES = {"windows": ("SwitchToDoodleOS.exe", "application/vnd.microsoft.portable-executable"), "mac": ("SwitchToDoodleOS-mac.zip", "application/zip"), "linux": ("SwitchToDoodleOS-linux.tar.gz", "application/gzip")}
_lock = threading.RLock()
S = {"open": False, "code": None, "tries": 0, "seen": 0, "job": None, "line": None, "srv": [], "stop": False, "door": 0}
hooks = {"notify": lambda *a: None}

class Stop(Exception):
    """The other side is told why, and nobody tries again by itself."""

# ---------------------------------------------------------------- the code
def who(cert):
    k = hashlib.scrypt(hashlib.sha256(cert).digest(), salt=b"doodle-switch|1", n=1 << 15, r=8, p=1, dklen=8, maxmem=1 << 26)
    n, out = int.from_bytes(k, "big"), ""
    for _ in range(8):
        out += LETTERS[n % len(LETTERS)]
        n //= len(LETTERS)
    return out

def _new_code():
    import datetime as dt
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization as ser
    from cryptography.hazmat.primitives.asymmetric import ec
    key, now = ec.generate_private_key(ec.SECP256R1()), dt.datetime.now(dt.timezone.utc)
    n = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "SwitchToDoodleOS")])
    c = x509.CertificateBuilder().subject_name(n).issuer_name(n).public_key(key.public_key()).serial_number(x509.random_serial_number()).not_valid_before(now - dt.timedelta(365)).not_valid_after(now + dt.timedelta(365)).sign(key, hashes.SHA256())
    DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    f = DIR / ".line.pem"
    f.unlink(missing_ok=True)
    f.touch(0o600)
    f.write_bytes(key.private_bytes(ser.Encoding.PEM, ser.PrivateFormat.PKCS8, ser.NoEncryption()) + c.public_bytes(ser.Encoding.PEM))
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.load_cert_chain(f)
    f.unlink()
    S.update(ctx=ctx, code=who(c.public_bytes(ser.Encoding.DER)) + "".join(secrets.choice(LETTERS) for _ in range(4)), tries=0)

# ---------------------------------------------------------------- frames
class Line:
    def __init__(self, s):
        self.s, self.heard = s, time.time()
        self.said = time.time()
        s.settimeout(10)

    def say(self, **m):
        b = json.dumps(m).encode()
        self.s.sendall(b"J" + struct.pack(">I", len(b)) + b)
        self.said = time.time()

    def _exact(self, n):
        out = bytearray()
        while len(out) < n:
            try:
                x = self.s.recv(min(n - len(out), 1 << 18))
            except TimeoutError:
                if S["stop"]:
                    raise Stop("you")
                if time.time() - self.heard > 90:
                    raise ConnectionError("nothing heard")
                self.say(t="beat")                             # one thread reads and writes: TLS here can't do both at once
                continue
            if not x:
                raise ConnectionError("hung up")
            self.heard = time.time()
            out += x
            if self.heard - self.said > 20:                        # a big file only comes in: show that somebody is still here
                self.say(t="beat")
        return bytes(out)

    def frame(self):
        h = self._exact(5)
        n = struct.unpack(">I", h[1:])[0]
        if h[:1] not in b"JD" or n > 8 << 20:
            raise ConnectionError("strange data")
        return h[:1], self._exact(n)

    def hear(self):
        while True:
            k, b = self.frame()
            m = json.loads(b) if k == b"J" else None
            if not isinstance(m, dict):
                raise ConnectionError("strange data")
            if m.get("t") != "beat":
                return m

# ---------------------------------------------------------------- where things go
XDG = {"Documents": "DOCUMENTS", "Pictures": "PICTURES", "Music": "MUSIC", "Videos": "VIDEOS", "Desktop": "DESKTOP", "Downloads": "DOWNLOAD"}

def _folder(name):
    if store.DEV:
        return store.HOME / name
    try:
        p = Path(subprocess.run(["xdg-user-dir", XDG[name]], capture_output=True, text=True, timeout=5, check=False).stdout.strip() or store.HOME / name)
    except (OSError, subprocess.TimeoutExpired):
        p = store.HOME / name
    return store.HOME / name if p == store.HOME else p

class Place:
    """Names from the other computer → places here."""
    def __init__(self, source):
        self.source, self.roots = source, {k: _folder(k) for k in XDG}

    def __call__(self, name):
        """→ (where, may it get a number if something's there?)"""
        parts = [unicodedata.normalize("NFC", p) for p in str(name).split("/")]
        if len(parts) < 2 or any(p in ("", ".", "..") or "\0" in p for p in parts):
            raise ValueError(name)
        parts = [self._short(p) for p in parts]
        top, rest = parts[0], parts[1:]
        if top in self.roots:
            return self.roots[top].joinpath(*rest), True
        if top == "Home" and not rest[0].startswith("."):
            return store.HOME.joinpath(*rest), True
        if top == "@fonts" and re.search(r"\.(ttf|otf|ttc|woff2?)$", rest[-1], re.I):
            return store.HOME / ".local/share/fonts" / "/".join(rest), False
        if top in ("@browser", "@wallpaper"):
            return DIR / self.source / top[1:] / "/".join(rest), None
        if top == "@dev" and rest[0] in (".ssh", ".gitconfig", ".gnupg") and rest[-1] != "authorized_keys" and not rest[-1].startswith("S.gpg"):
            return store.HOME.joinpath(*rest), False
        raise ValueError(name)

    @staticmethod
    def _short(p):
        while len(p.encode()) > 240:                              # names can be longer on Windows
            stem, dot, ext = p.rpartition(".")
            p = f"{stem[:-8]}.{ext}" if dot and len(ext) < 12 and len(stem) > 20 else p[:-8]
        return p

# ---------------------------------------------------------------- one computer's things arriving
class Arrival:
    def __init__(self, source, info):
        self.source, self.place = source, Place(source)
        self.info = info
        (DIR / "parts").mkdir(parents=True, exist_ok=True, mode=0o700)
        (DIR / source).mkdir(parents=True, exist_ok=True, mode=0o700)
        self.notes, self.had = DIR / source / "arrived.jsonl", {}
        try:
            with self.notes.open(encoding="utf-8") as f:
                for l in f:
                    try:
                        n, size, t, at = json.loads(l)
                        self.had[n] = (size, t, at)
                    except ValueError:
                        pass                                          # the computer was switched off while writing this line
        except OSError:
            pass
        self.log = self.notes.open("a", encoding="utf-8")
        self.kept = 0

    def part(self, name, size, t):
        return DIR / "parts" / hashlib.sha256(f"{self.source}|{name}|{size}|{t}".encode()).hexdigest()[:32]

    def start(self, name, size, t):
        """Where a file should start: -1 when it's here already."""
        try:
            to, _ = self.place(name)
        except ValueError:
            return -1
        h = self.had.get(name)
        if h and h[0] == size and abs(h[1] - t) < 2500 and os.path.lexists(h[2]):
            return -1
        if _same(to, size, t):
            self.note(name, size, t, to)
            return -1
        p = self.part(name, size, t)
        try:
            n = p.stat().st_size
        except OSError:
            return 0
        return n if n <= size else 0

    def note(self, name, size, t, at):
        self.had[name] = (size, t, str(at))
        self.log.write(json.dumps([name, size, t, str(at)]) + "\n")

    def finish(self, name, size, t, program, part):
        to, number = self.place(name)
        if name.startswith("@dev"):
            for d in [p for p in reversed(to.parents) if p.is_relative_to(store.HOME) and p != store.HOME]:
                d.mkdir(exist_ok=True, mode=0o700)
        to.parent.mkdir(parents=True, exist_ok=True)
        h = self.had.get(name)
        if h and number and _same(Path(h[2]), h[0], h[1]):
            to = Path(h[2])                                          # it came from there and nobody changed it here: the newer one takes its place
        elif os.path.lexists(to) and number is not None:
            if not number:                                            # fonts, keys: what's here stays
                part.unlink(missing_ok=True)
                self.note(name, size, t, to)
                return
            stem, ext = os.path.splitext(to.name)
            k = 2
            while os.path.lexists(to):
                to = to.with_name(f"{stem} ({k}){ext}")
                k += 1
        private = name.startswith("@")
        os.chmod(part, 0o600 if private else 0o755 if program else 0o644)
        os.utime(part, (t / 1000, t / 1000))
        try:
            os.replace(part, to)
        except OSError as e:
            if e.errno != errno.EXDEV:
                raise
            shutil.move(str(part), str(to))                          # the folder is on another disk
        self.note(name, size, t, to)
        self.kept += 1

    def close(self):
        self.log.flush()
        self.log.close()

def _same(p, size, t):
    try:
        st = p.stat()
        return st.st_size == size and abs(st.st_mtime * 1000 - t) < 2500
    except (OSError, ValueError):
        return False

def _free():
    try:
        s = os.statvfs(store.HOME)
        return s.f_bavail * s.f_frsize
    except OSError:
        return 0

def _checked(f):
    """[name, size, time, program?] as it should be, or an error"""
    n, size, t, x = f[:4]
    if not isinstance(n, str) or not isinstance(size, int) or not isinstance(t, (int, float)) or size < 0 or size > 1 << 46 or len(n) > 8000:
        raise ConnectionError("strange data")
    return n, size, max(0, min(t, 4102444800000)), bool(x)

# ---------------------------------------------------------------- what the page shows
def _job(**k):
    with _lock:
        if S["job"] is None:
            S["job"] = {}
        S["job"].update(k)
    _tell()

_last = [0.0]
def _tell(now=True):
    if now or time.time() - _last[0] > 0.3:
        _last[0] = time.time()
        store.broadcast({"type": "mover"})

def _step(name, n, whole):
    j = S["job"]
    j["now"], j["bytes"] = name, j["bytes"] + n
    j["files"] += whole
    _tell(False)

def _text(v, most=200):
    return re.sub(r"[\x00-\x1f]", " ", str(v if v is not None else ""))[:most].strip()

def _info(d):
    d = d if isinstance(d, dict) else {}
    words = lambda k, most: [_text(x, 120) for x in (d.get(k) if isinstance(d.get(k), list) else [])[:most] if _text(x, 120)]
    return {"os": d.get("os") if d.get("os") in ("windows", "mac", "linux") else "linux", "version": _text(d.get("version"), 60), "name": _text(d.get("name"), 60) or "The other computer", "apps": words("apps", 2000),
            "flatpaks": [x for x in words("flatpaks", 1000) if re.fullmatch(r"[A-Za-z0-9_.-]{5,120}", x)], "dark": d.get("dark") is True, "natural": d.get("natural") is not False}

def _plan(m):
    g = [{"id": _text(x.get("id"), 20), "name": _text(x.get("name"), 60), "files": int(x.get("files") or 0), "bytes": int(x.get("bytes") or 0)} for x in (m.get("groups") or [])[:30] if isinstance(x, dict)]
    return {"groups": g, "total": int(m.get("files") or 0), "all": int(m.get("bytes") or 0)}

# ---------------------------------------------------------------- over the network
def _serve(c, a):
    try:
        if not phone.near(a[0]):
            return c.close()
        c.settimeout(15)
        c.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        s = S["ctx"].wrap_socket(c, server_side=True)
    except (OSError, ValueError, KeyError):
        return c.close()
    l = Line(s)
    try:
        m = l.hear()
        if m.get("t") != "hello":
            return None
        good = isinstance(m.get("secret"), str) and hmac.compare_digest(m["secret"].encode(), S["code"][8:].encode())
        source = str(m.get("id"))
        if not good or not re.fullmatch(r"[0-9a-f]{16}", source):
            with _lock:                                            # counted before they hear the answer
                S["tries"] += 1
                if S["tries"] >= 5 and not S["line"]:              # somebody is guessing
                    _new_code()
            l.say(t="no", why="code")
            _tell()
            return None
        with _lock:
            old, S["line"] = S["line"], (source, l)
            if old and old[0] != source:
                S["line"] = old
                l.say(t="no", why="Another computer is copying to this one.")
                return None
            S["stop"] = False
        if old:                                                    # the same computer again: its first line broke without us noticing
            try:
                old[1].s.close()
            except OSError:
                pass
        info = _info(m.get("info"))
        l.say(t="ok", name=lan.name(), free=_free())
        _job(state="chosen", info=info, files=0, bytes=0, total=0, all=0, groups=[], now="", why="", missed=[], result=None, source=source, drive=False)
        try:
            _receive(l, source, info)
        except Stop as e:
            try:
                l.say(t="stop", why=str(e))
            except OSError:
                pass
            _job(state="failed", why=str(e))
        except (OSError, ValueError, KeyError, TypeError, IndexError) as e:
            with _lock:
                mine = S["line"] and S["line"][1] is l
            if mine:
                print(f"mover: {type(e).__name__}: {e}", flush=True)
                _job(state="waiting" if S["job"].get("total") else "gone")
    except (OSError, ValueError, KeyError, ssl.SSLError):
        pass
    finally:
        with _lock:
            if S["line"] and S["line"][1] is l:
                S["line"] = None
        try:
            s.close()
        except OSError:
            pass
    return None

def _receive(l, source, info):
    while (m := l.hear()).get("t") != "plan":
        if m.get("t") == "stop":
            raise Stop("them")
    _job(state="running", began=time.time(), **_plan(m))
    here = Arrival(source, info)
    try:
        l.say(t="ready")
        batches = {}
        while True:
            m = l.hear()
            t = m.get("t")
            if t == "batch":
                fs = [_checked(f) for f in m["files"][:1000]]
                start = [here.start(n, size, at) for n, size, at, _ in fs]
                if sum(f[1] - max(0, s) for f, s in zip(fs, start) if s >= 0) > _free() - (200 << 20):
                    raise Stop("full")
                batches[m["n"]] = fs
                batches.pop(m["n"] - 3, None)
                for f, s in zip(fs, start):
                    if s < 0:
                        _step(f[0], f[1], 1)
                here.log.flush()
                l.say(t="want", n=m["n"], **{"from": start})
            elif t == "file":
                _one(l, here, *batches[m["n"]][int(m["i"])], int(m["o"]))
            elif t == "done":
                left = [{"p": _text(x.get("p"), 300), "why": _text(x.get("why"), 100)} for x in (m.get("left") or [])[:500] if isinstance(x, dict)]
                here.log.flush()
                _job(state="finishing", now="")
                res = settle(here, info)
                l.say(t="bye", kept=here.kept, errors=[])
                _done(left, res)
                return
            elif t == "stop":
                raise Stop("them")
    finally:
        here.close()

def _one(l, here, name, size, t, program, at):
    """One file off the line. Its part stays when the line breaks."""
    p = here.part(name, size, t)
    try:
        out = open(p, "r+b" if at and p.exists() else "wb")
        out.seek(at)
        out.truncate()
    except OSError as e:
        raise Stop("full" if e.errno in (errno.ENOSPC, errno.EDQUOT) else "disk")
    S["job"]["bytes"] += at
    n = at
    with out:
        while True:
            k, b = l.frame()
            if k == b"J":
                m = json.loads(b)
                if m.get("t") == "end":
                    break
                if m.get("t") == "stop":
                    raise Stop("them")
                continue
            try:
                out.write(b)
            except OSError as e:
                raise Stop("full" if e.errno in (errno.ENOSPC, errno.EDQUOT) else "disk")
            n += len(b)
            _step(name, len(b), 0)
            if S["stop"]:
                raise Stop("you")
    if not m.get("ok") or m.get("s") != n:
        p.unlink(missing_ok=True)
        _step(name, size - n, 1)
        return
    try:
        here.finish(name, n, t, program, p)
    except OSError as e:
        if e.errno in (errno.ENOSPC, errno.EDQUOT):
            raise Stop("full")
        S["job"]["missed"].append({"p": name, "why": e.strerror or "couldn't be saved"})
        p.unlink(missing_ok=True)
    _step(name, 0, 1)

def _done(left, res):
    j = S["job"]
    _job(state="done", missed=(j["missed"] + left)[:500], result=res, took=int(time.time() - j["began"]))
    hooks["notify"]("Your things are here", f"Everything from {j['info']['name']} has been copied." if not j["missed"] else f"{len(j['missed'])} files from {j['info']['name']} couldn't be copied. Bring Your Things shows which.")

# ---------------------------------------------------------------- from a USB drive
def drives():
    out = []
    user = os.environ.get("USER", "")
    places = [Path(os.environ["DOODLE_MOVER_DRIVES"])] if os.environ.get("DOODLE_MOVER_DRIVES") else [Path("/media") / user, Path("/run/media") / user]
    for d in places:
        try:
            for f in d.glob("*/SwitchToDoodleOS */switch.json"):
                m = json.loads(f.read_text(encoding="utf-8"))
                i = _info(m.get("info"))
                out.append({"path": str(f.parent), "name": i["name"], "os": i["os"], "made": int(m.get("made") or 0), "bytes": _plan(m.get("plan") or {})["all"], "drive": f.parent.parent.name})
        except (OSError, ValueError, AttributeError, TypeError):
            continue
    return out

def _from_drive(path):
    d = Path(path)
    m = json.loads((d / "switch.json").read_text(encoding="utf-8"))
    source, info = str(m.get("id")), _info(m.get("info"))
    if not re.fullmatch(r"[0-9a-f]{16}", source):
        raise ValueError("This folder wasn't made by SwitchToDoodleOS.")
    left = [{"p": _text(x.get("p"), 300), "why": _text(x.get("why"), 100)} for x in (m.get("left") or [])[:500] if isinstance(x, dict)]
    _job(state="running", began=time.time(), info=info, files=0, bytes=0, now="", why="", missed=[], result=None, source=source, drive=True, **_plan(m.get("plan") or {}))
    S["stop"] = False
    def run():
        here = Arrival(source, info)
        root = (d / "files").resolve()
        try:
            for l in (d / "list.jsonl").read_text(encoding="utf-8").splitlines():
                if S["stop"]:
                    raise Stop("you")
                try:
                    f = json.loads(l)
                    name, size, t, program = _checked(f)
                    src = root / f[4]
                except (ValueError, ConnectionError, IndexError, TypeError):
                    continue
                if here.start(name, size, t) < 0:
                    _step(name, size, 1)
                    continue
                p = here.part(name, size, t)
                try:
                    if not src.resolve().is_relative_to(root):
                        continue
                    with src.open("rb") as i, p.open("wb") as o:
                        while b := i.read(1 << 20):
                            o.write(b)
                            _step(name, len(b), 0)
                            if S["stop"]:
                                raise Stop("you")
                    here.finish(name, size, t, program, p)
                except OSError as e:
                    if e.errno in (errno.ENOSPC, errno.EDQUOT):
                        raise Stop("full")
                    if not d.is_dir():
                        raise Stop("drive")
                    S["job"]["missed"].append({"p": name, "why": e.strerror or "couldn't be copied"})
                    p.unlink(missing_ok=True)
                _step(name, 0, 1)
            here.log.flush()
            _job(state="finishing", now="")
            _done(left, settle(here, info))
        except Stop as e:
            _job(state="failed", why=str(e))
        except Exception as e:
            print(f"mover: {type(e).__name__}: {e}", flush=True)
            _job(state="failed", why="drive")
        finally:
            here.close()
    threading.Thread(target=run, daemon=True).start()

# ---------------------------------------------------------------- what isn't a file: bookmarks, wallpaper, look, fonts, apps
def settle(here, info):
    import moverplus
    res = {}
    for k, f in (("bookmarks", lambda: moverplus.bookmarks(DIR / here.source, info)), ("look", lambda: moverplus.look(DIR / here.source, info)), ("apps", lambda: moverplus.apps_for(info))):
        try:
            res[k] = f()
        except Exception as e:                                       # none of these is worth losing the rest for
            print(f"mover: {k}: {type(e).__name__}: {e}", flush=True)
            res[k] = None
    if any(n.startswith("@fonts") for n in here.had) and shutil.which("fc-cache"):
        subprocess.Popen(["fc-cache"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return res

# ---------------------------------------------------------------- the page for the other computer, with the app on it
class _Page(http.server.BaseHTTPRequestHandler):
    timeout = 60
    def do_GET(self):
        if not phone.near(self.client_address[0]):
            return self.send_error(403)
        for f, kind in FILES.values():
            if self.path == "/" + f and (APP / f).is_file():
                self.send_response(200)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str((APP / f).stat().st_size))
                self.send_header("Content-Disposition", f'attachment; filename="{f}"')
                self.end_headers()
                with (APP / f).open("rb") as h:
                    shutil.copyfileobj(h, self.wfile)
                return None
        if self.path != "/":
            return self.send_error(404)
        b = _page(self.headers.get("User-Agent") or "").encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(b)
        return None
    def log_message(self, *_a):
        pass

HOW = {"windows": ("Windows", ["Open the file you downloaded.", "Windows may say it protected your PC, because the app is new. Choose <b>More info</b>, then <b>Run anyway</b>."]),
       "mac": ("Mac", ["Open the downloaded file, then open <b>SwitchToDoodleOS</b>.", "The Mac says it can’t check the app. Choose <b>Done</b>, open <b>System Settings › Privacy &amp; Security</b>, scroll down and choose <b>Open Anyway</b>.", "Allow it to see your folders when the Mac asks: those are what it copies."]),
       "linux": ("Linux", ["Unpack the downloaded file.", "Open <b>SwitchToDoodleOS</b> in it. (If nothing happens: right-click, and allow it to run as a program.)"])}

def _page(agent):
    k = "windows" if "Windows" in agent else "mac" if "Mac OS" in agent else "linux"
    part = lambda x, big: f'<section{" class=big" if big else ""}><h2>{HOW[x][0]}</h2><a class="btn" href="/{FILES[x][0]}">Download for {HOW[x][0]}</a><ol>{"".join(f"<li>{t}</li>" for t in HOW[x][1])}<li>Type the code from your DoodleOS computer.</li></ol></section>' if (APP / FILES[x][0]).is_file() else ""
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>SwitchToDoodleOS</title><style>
body{{font:16px/1.55 system-ui,sans-serif;background:#F2F1E6;color:#403A1B;margin:0;padding:40px 20px}}main{{max-width:640px;margin:auto}}h1{{font-size:32px;margin:0 0 8px}}section{{background:#fff;border-radius:18px;padding:20px 24px;margin:18px 0}}
h2{{margin:0 0 12px;font-size:19px}}.btn{{display:inline-block;background:#F5E636;color:#403A1B;font-weight:650;text-decoration:none;padding:12px 20px;border-radius:12px}}ol{{padding-left:20px;margin:14px 0 0}}details{{margin-top:22px}}summary{{cursor:pointer}}</style>
<main><h1>Move to DoodleOS</h1><p>The app copies your files, pictures, music, bookmarks and more to <b>{html.escape(lan.name())}</b>. It changes nothing here, and nothing goes over the internet.</p>
{part(k, True)}<details><summary>For another system</summary>{"".join(part(x, False) for x in HOW if x != k)}</details></main>"""

# ---------------------------------------------------------------- opening and closing
def _listen():
    srv = []
    s = socket.create_server(("", PORT), family=socket.AF_INET6, dualstack_ipv6=True) if socket.has_dualstack_ipv6() else socket.create_server(("", PORT))
    srv.append(s)
    def take():
        while True:
            try:
                c, a = s.accept()
            except OSError:
                return
            threading.Thread(target=_serve, args=(c, a), daemon=True).start()
    threading.Thread(target=take, daemon=True).start()
    u = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM)               # "is anybody there?", also over a bare cable, where only IPv6 works at once
    u.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
    u.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    u.bind(("", PORT))
    srv.append(u)
    def answer():
        while True:
            try:
                b, a = u.recvfrom(200)
                if b == b"doodle-switch?1" and phone.near(a[0]):
                    u.sendto(json.dumps({"t": "here", "port": PORT, "name": lan.name()}).encode(), a)
            except OSError:
                if u.fileno() < 0:
                    return
                time.sleep(0.2)
    threading.Thread(target=answer, daemon=True).start()
    class V6(http.server.ThreadingHTTPServer):
        address_family = socket.AF_INET6
        daemon_threads = True
        def server_bind(self):
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
            super().server_bind()
    w = V6(("", PAGE), _Page)
    srv.append(w)
    threading.Thread(target=w.serve_forever, daemon=True).start()
    return srv

def _door():
    """The firewall's door closes by itself after twelve hours. While this page is closed nothing listens behind it."""
    if store.DEV or not Path("/etc/doodleos/firewall.nft").exists() or time.time() - S["door"] < 8 * 3600:
        return True
    import system
    try:
        system.admin("door", "mover")
        S["door"] = time.time()
        return True
    except system.Fail:
        return False

def open_(_b=None):
    with _lock:
        S["seen"] = time.time()
        if S["open"]:
            return state()
        if not _door():
            raise ValueError("The firewall has to let the other computer in, and that needs an administrator's password.")
        _new_code()
        try:
            S["srv"] = _listen()
        except OSError:
            close()
            raise ValueError("Something else on this computer uses the same door. Restart, then try again.")
        S["open"] = True
        S["says"] = lan.publish("doodle-switch", PORT)
    threading.Thread(target=_watch, daemon=True).start()
    _tell()
    return state()

def busy():
    return bool(S["job"]) and S["job"].get("state") in ("chosen", "running", "waiting", "finishing")

def _watch():
    """The page went away and nothing is going on: nobody has to be able to come in any more."""
    while S["open"]:
        time.sleep(3)
        _cable()
        if S["line"]:
            S["seen"] = max(S["seen"], time.time() - 60)
        elif time.time() - S["seen"] > (1200 if busy() else 90):
            close()
    _cable(False)

def close(_b=None):
    with _lock:
        for s in S["srv"]:
            try:
                if isinstance(s, socket.socket):
                    try:
                        s.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass
                    s.close()
                else:
                    s.shutdown()
                    s.server_close()
            except OSError:
                pass
        if S.get("says"):
            S["says"].terminate()
            S["says"].wait(5)
        S["says"] = None
        was = S["open"]
        S.update(open=False, srv=[], code=None)
    if was:
        _tell()
    return {}

_cables, CABLE = {}, "Direct cable"
def _cable(on=True):
    """Two computers joined by one cable have nobody who hands out addresses, and NetworkManager gives up. A cable that stays
    without an answer for a few seconds gets an address of its own choosing (169.254.…), as on Windows and macOS, until the page closes."""
    if store.DEV:
        return
    nm = lambda *a: subprocess.run(["nmcli", *a], capture_output=True, text=True, timeout=30, check=False, env={**os.environ, "LC_ALL": "C"})
    try:
        if not on:
            if _cables:
                nm("con", "delete", *(f"{CABLE} {d}" for d, t in _cables.items() if t is True))
                _cables.clear()
            return
        for l in nm("-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "dev").stdout.splitlines():
            d, kind, st, con = (l.split(":") + ["", "", ""])[:4]
            if con == f"{CABLE} {d}":
                _cables[d] = True                                     # also one from before this service was restarted
            try:
                plugged = kind == "ethernet" and Path(f"/sys/class/net/{d}/carrier").read_text().strip() == "1"
            except OSError:
                plugged = False
            if _cables.get(d) is True:
                if not plugged:
                    nm("con", "delete", f"{CABLE} {d}")
                    del _cables[d]
            elif not plugged or st.startswith("connected"):
                _cables.pop(d, None)
            elif time.time() - _cables.setdefault(d, time.time()) > 8:
                nm("con", "add", "save", "no", "type", "ethernet", "ifname", d, "con-name", f"{CABLE} {d}", "connection.autoconnect", "no", "ipv4.method", "link-local", "ipv6.method", "link-local")
                r = nm("con", "up", f"{CABLE} {d}")
                _cables[d] = True
                if r.returncode:
                    print(f"mover: cable: {r.stderr.strip()}", flush=True)
                _tell()
    except (OSError, subprocess.TimeoutExpired) as e:
        print(f"mover: cable: {e}", flush=True)

def addresses():
    """This computer's own addresses, the one towards the internet first. A cable between two computers has one too (169.254.…)."""
    out = []
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))                           # sends nothing: only asks which address would be used
            out.append(s.getsockname()[0])
        except OSError:
            pass
    try:
        for i in json.loads(subprocess.run(["ip", "-j", "-4", "addr", "show", "up"], capture_output=True, text=True, timeout=5, check=False).stdout or "[]"):
            if not re.match(r"lo$|docker|podman|veth|virbr|br-|waydroid|tun|wg", i.get("ifname", "lo")):
                out += [a["local"] for a in i.get("addr_info", []) if a.get("local") and a["local"] not in out]
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
    return out

def state(_q=None):
    S["seen"] = time.time()
    j = S["job"]
    l = addresses() if S["open"] else []
    ip = l[0] if l else ""
    c = S["code"]
    return {"open": S["open"], "code": f"{c[:4]}-{c[4:8]}-{c[8:]}" if c else None, "name": lan.name(), "address": ip, "link": f"http://{ip}:{PAGE}" if ip else "", "links": [f"http://{a}:{PAGE}" for a in l], "app": (APP / FILES["windows"][0]).is_file(),
            "drives": [] if busy() else drives(), "job": {k: v for k, v in j.items() if k != "missed"} | {"missed": j.get("missed", [])[:200], "lost": len(j.get("missed", []))} if j else None}

def act(b):
    what = b.get("do")
    if what == "drive":
        if busy():
            raise ValueError("It's copying already.")
        if not any(d["path"] == b.get("path") for d in drives()):
            raise ValueError("That drive isn't there any more.")
        _from_drive(b["path"])
    elif what == "stop":
        S["stop"] = True
        if S["job"] and S["job"].get("state") in ("waiting", "chosen"):
            _job(state="failed", why="you")
        with _lock:
            l = S["line"]
        if l and S["job"].get("state") == "failed":
            try:
                l[1].s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
    elif what == "again":
        if not busy():
            S["job"] = None
            _tell()
    elif what == "bookmarks":
        import moverplus
        S["job"]["result"]["bookmarks"] = moverplus.bookmarks(DIR / S["job"]["source"], S["job"]["info"])
        _tell()
    else:
        raise ValueError("unknown action")
    return state()

GET = {"mover": state}
POST = {"mover/open": open_, "mover/close": close, "mover/act": act}
