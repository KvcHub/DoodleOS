"""Nearby Share: files, folders or text straight to another DoodleOS computer in the same network. No account, nothing online.

The line is encrypted (TLS). So that nobody in between can pretend to be one of the two, both screens show the same four digits:
each side adds a random number, and the sender has to commit to its own before it sees the other's. Nothing is saved until the
person there says yes."""
import hashlib
import json
import os
import re
import secrets
import socket
import ssl
import struct
import threading
import time
import uuid
from pathlib import Path

import lan
import phone
import store

PORT = int(os.environ.get("DOODLE_NEARBY_PORT", 17173))
KIND, MOST = "doodle-nearby", 20000
_lock = threading.RLock()
_srv = {"sock": None, "pub": None}
_asks, _jobs = {}, {}                                       # waiting for a yes; files on their way
hooks = {"notify": None}

def _ctx(server):
    c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER if server else ssl.PROTOCOL_TLS_CLIENT)
    if not server:
        c.check_hostname, c.verify_mode = False, ssl.CERT_NONE       # nobody signs these: the four digits say who it is
    c.minimum_version = ssl.TLSVersion.TLSv1_3
    c.load_cert_chain(phone.me()["pem"])
    return c

def _say(s, d):
    b = json.dumps(d).encode()
    s.sendall(struct.pack(">I", len(b)) + b)

def _exact(s, n):
    b = bytearray()
    while len(b) < n:
        x = s.recv(min(n - len(b), 1 << 18))
        if not x:
            raise ConnectionError("The other computer hung up.")
        b += x
    return bytes(b)

def _hear(s, most=4 << 20):
    n = struct.unpack(">I", _exact(s, 4))[0]
    if n > most:
        raise ValueError("bad message")
    d = json.loads(_exact(s, n))
    if not isinstance(d, dict):
        raise ValueError("bad message")
    return d

def digits(cert, a, b):
    return f"{int.from_bytes(hashlib.sha256(b'doodle-nearby|' + hashlib.sha256(cert).digest() + a + b).digest()[:8], 'big') % 10000:04d}"

def _tell(j, **k):
    j.update(k)
    store.broadcast({"type": "nearby", "jobs": jobs()})

def jobs():
    return [{k: v for k, v in j.items() if not k.startswith("_")} for j in _jobs.values()]

# ---------------------------------------------------------------- sending
def collect(paths):
    """Files and whole folders -> [(path, name there, size)]"""
    out = []
    for p in paths:
        p = Path(p)
        if p.is_dir():
            for r, ds, fs in os.walk(p):
                ds[:] = [d for d in ds if not os.path.islink(os.path.join(r, d))]
                out += [(Path(r) / f, str((Path(r) / f).relative_to(p.parent)), (Path(r) / f).stat().st_size) for f in fs if not os.path.islink(os.path.join(r, f))]
        elif p.is_file():
            out.append((p, p.name, p.stat().st_size))
    if len(out) > MOST:
        raise ValueError(f"That's more than {MOST} files. Put them in a .zip first.")
    return out

def send(b):
    to, port = str(b.get("address", "")), int(b.get("port") or PORT)
    text = str(b.get("text") or "")[:1_000_000]
    files = [] if text else collect([str(p) for p in b.get("paths") or []])
    if not files and not text:
        raise ValueError("There's nothing to send.")
    if not re.fullmatch(r"[\d.]{7,15}", to) or not phone.near(to):
        raise ValueError("That computer isn't in your network.")
    i = uuid.uuid4().hex[:8]
    j = _jobs[i] = {"id": i, "out": True, "who": str(b.get("name") or to)[:60], "what": "Text" if text else files[0][1].split("/")[0] + (f" and {len(files) - 1} more" if len(files) > 1 else ""),
                                              "state": "asking", "code": None, "done": 0, "size": len(text) or sum(f[2] for f in files), "at": time.time(), "_s": None}
    threading.Thread(target=_send, args=(j, to, port, files, text), daemon=True).start()
    return {"id": i}

def _send(j, to, port, files, text):
    try:
        raw = socket.create_connection((to, port), timeout=8)
        with _ctx(False).wrap_socket(raw) as s:
            j["_s"] = s
            s.settimeout(130)
            mine = secrets.token_bytes(16)
            _say(s, {"doodle": "nearby", "v": 1, "name": lan.name(), "commit": hashlib.sha256(mine).hexdigest(), "files": [{"n": n, "s": z} for _p, n, z in files], "text": len(text) or 0})
            other = bytes.fromhex(_hear(s)["nonce"])
            _say(s, {"nonce": mine.hex()})
            _tell(j, code=digits(s.getpeercert(True), mine, other))
            if not _hear(s).get("yes"):
                return _tell(j, state="no")
            s.settimeout(30)
            _tell(j, state="busy")
            if text:
                _say(s, {"text": text})
                j["done"] = j["size"]
            shown = 0.0
            for p, _n, z in files:
                left = z
                with open(p, "rb") as f:
                    while left:
                        d = f.read(min(left, 1 << 18))
                        if not d:
                            raise OSError(f"{p.name} changed while it was sent.")
                        s.sendall(d)
                        left -= len(d)
                        j["done"] += len(d)
                        if time.time() - shown > 0.2:
                            shown = time.time()
                            _tell(j)
            _hear(s)                                        # "got it all"
            _tell(j, state="done")
    except (OSError, ValueError, KeyError) as e:
        _tell(j, state="stopped" if j["state"] == "stopped" else "error", error="It isn't reachable. Is Nearby Share on there?" if j["code"] is None else str(e) or "The connection broke.")
    finally:
        j["_s"] = None
        _forget(j)

def _forget(j):
    def later():
        _jobs.pop(j["id"], None)
        _tell({}) 
    t = threading.Timer(60, later)
    t.daemon = True
    t.start()

# ---------------------------------------------------------------- getting
def _safe(rel):
    """A name inside Downloads, whatever the other side says."""
    parts = [re.sub(r"[\x00-\x1f\\]", "_", p).strip()[:200] for p in str(rel).split("/")]
    parts = [p for p in parts if p and p not in (".", "..")]
    if not parts or len(parts) > 40:
        raise ValueError("bad file name")
    return parts

def _get(raw, ip):
    s = None
    try:
        raw.settimeout(20)
        s = _ctx(True).wrap_socket(raw, server_side=True)
        d = _hear(s)
        files, text, who = d.get("files") or [], int(d.get("text") or 0), re.sub(r"[\x00-\x1f<>]", "", str(d.get("name")))[:40] or ip
        if d.get("doodle") != "nearby" or len(files) > MOST or not (files or 0 < text <= 1_000_000):
            return
        files = [(_safe(f["n"]), int(f["s"])) for f in files]
        if any(z < 0 for _n, z in files):
            return
        mine = secrets.token_bytes(16)
        _say(s, {"nonce": mine.hex()})
        his = bytes.fromhex(_hear(s)["nonce"])
        if hashlib.sha256(his).hexdigest() != d.get("commit"):
            return
        size = text or sum(z for _n, z in files)
        with _lock:
            if len(_asks) >= 3:
                return _say(s, {"yes": False})
            i, ev = uuid.uuid4().hex[:8], threading.Event()
            _asks[i] = {"ev": ev, "yes": False}
        tops = list(dict.fromkeys(n[0] for n, _z in files))
        from_cert = _ctx_cert()
        store.broadcast({"type": "shell", "cmd": "nearby-ask", "arg": {"id": i, "who": who, "code": digits(from_cert, his, mine), "text": bool(text), "count": len(files), "size": size, "names": tops[:4], "more": max(0, len(tops) - 4)}})
        ev.wait(120)
        yes = _asks.pop(i)["yes"]
        store.broadcast({"type": "shell", "cmd": "nearby-gone", "arg": {"id": i}})
        if yes and size > _free():
            yes = False
            _notice("There isn't enough space", f"{who} wanted to send {size // 1_000_000} MB.")
        _say(s, {"yes": yes})
        if not yes:
            return
        s.settimeout(30)
        j = _jobs[i] = {"id": i, "out": False, "who": who, "what": "Text" if text else tops[0] + (f" and {len(files) - 1} more" if len(files) > 1 else ""), "state": "busy", "code": None, "done": 0, "size": size, "at": time.time(), "_s": s}
        made = []
        try:
            if text:
                t = str(_hear(s)["text"])
                if not store.DEV:
                    phone._copy(t)
                j["done"] = size
            else:
                base, new, shown = phone.downloads(), {}, 0.0
                for parts, z in files:
                    if parts[0] not in new:
                        new[parts[0]] = phone.free_name(base, parts[0])
                        made.append(new[parts[0]])
                    f = new[parts[0]].joinpath(*parts[1:])
                    f.parent.mkdir(parents=True, exist_ok=True)
                    with open(f, "xb") as o:
                        left = z
                        while left:
                            c = s.recv(min(left, 1 << 18))
                            if not c:
                                raise ConnectionError("The other computer hung up.")
                            o.write(c)
                            left -= len(c)
                            j["done"] += len(c)
                            if time.time() - shown > 0.2:
                                shown = time.time()
                                _tell(j)
            _say(s, {"ok": True})
            _tell(j, state="done")
            _notice(f"From {who}", "Copied: paste it with Ctrl + V." if text else f"{j['what']} {'are' if re.search(r' and [0-9]+ more$', j['what']) else 'is'} in Downloads.", made[0] if made else None)
        except (OSError, ValueError, KeyError):
            import shutil
            for p in made:                                  # half a file helps nobody
                shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)
            _tell(j, state="error", error="The connection broke.")
        finally:
            j["_s"] = None
            _forget(j)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ssl.SSLError) as e:
        print(f"nearby: {type(e).__name__}: {e}", flush=True)
    finally:
        (s or raw).close()

def _ctx_cert():
    return ssl.PEM_cert_to_DER_cert("-----BEGIN CERTIFICATE-----" + Path(phone.me()["pem"]).read_text().split("-----BEGIN CERTIFICATE-----")[1])

def _free():
    st = os.statvfs(phone.downloads())
    return st.f_bavail * st.f_frsize - 200_000_000

def _notice(title, body, path=None):
    if path and not store.DEV:
        import capture
        capture._tell(title, body + " Click to open it.", path)
    elif hooks["notify"]:
        hooks["notify"](title, body)

def answer(b):
    a = _asks.get(str(b.get("id")))
    if a:
        a["yes"] = b.get("yes") is True
        a["ev"].set()
    return state()

def stop(b):
    j = _jobs.get(str(b.get("id")))
    if j and j.get("_s"):
        j["state"] = "stopped"
        try:
            j["_s"].shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
    return state()

# ---------------------------------------------------------------- on and off
def _listen(t):
    while True:
        try:
            s, a = t.accept()
        except OSError:
            return
        if not phone.near(a[0]):
            s.close()
            continue
        threading.Thread(target=_get, args=(s, a[0]), daemon=True).start()

def files_menu():
    """Files: right-click › Scripts › Send nearby."""
    f = store.HOME / ".local" / "share" / "nautilus" / "scripts" / "Send nearby"
    want = '#!/bin/sh\nexec doodlectl nearby-send "$@"\n'
    try:
        if not store.DEV and (not f.exists() or f.read_text() != want):
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(want)
            f.chmod(0o755)
    except OSError as e:
        print(f"nearby: {e}", flush=True)

def start():
    files_menu()
    with _lock:
        if _srv["sock"] or not store.get("nearby")["on"]:
            return
        t = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        t.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            t.bind(("0.0.0.0", PORT))
            t.listen(8)
        except OSError as e:
            t.close()
            print(f"nearby: {e}", flush=True)               # another person's session has the port
            return
        _srv.update(sock=t, pub=lan.publish(KIND, PORT))
        threading.Thread(target=_listen, args=(t,), daemon=True).start()

def finish():
    with _lock:
        t, p = _srv["sock"], _srv["pub"]
        _srv.update(sock=None, pub=None)
        if t:
            try:
                t.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            t.close()
        if p:
            p.terminate()

def switch(on):
    if on != store.get("nearby")["on"]:
        phone._door("nearby" if on else "nearby-close")
        store.update("nearby", {"on": on})
    start() if on else finish()

def state(_q=None):
    return {"on": store.get("nearby")["on"], "name": lan.name(), "jobs": jobs(), "working": bool(_srv["sock"])}

def look(_q=None):
    """Computers that can get something now."""
    if store.DEV:
        return {"computers": [{"name": "Living Room PC", "address": "192.168.1.31", "port": PORT}, {"name": "Sam's Laptop", "address": "192.168.1.44", "port": PORT}]}
    return {"computers": [{k: c[k] for k in ("name", "address", "port")} for c in lan.browse(KIND)]}

def act(a, b):
    if a == "switch":
        switch(bool(b.get("on")))
    else:
        raise ValueError("unknown action")
    return state()

def pick(b=None):
    """The normal window for choosing files; what was picked comes back as an event, so the panel can show it again."""
    def go():
        try:
            ps = ["/home/alex/Documents/Holiday plan.pdf"] if store.DEV else phone.pick("Send nearby", bool((b or {}).get("folder")))
        except Exception as e:
            print(f"nearby: {e}", flush=True)
            ps = []
        store.broadcast({"type": "shell", "cmd": "nearby", "arg": {"paths": ps}})
    threading.Thread(target=go, daemon=True).start()
    return {"ok": True}

SECTION = {"nearby": (state, act)}
GET = {"nearby": state, "nearby/look": look}
POST = {"nearby/send": send, "nearby/answer": answer, "nearby/stop": stop, "nearby/pick": pick}
