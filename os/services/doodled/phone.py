"""Doodle Phone Connect: this computer and a phone. The phone opens a web page (phone/web) that sits on its Home Screen; there's no app.

phoneweb.py is the straight line in the same network, phonerelay.py the way through the cloud from anywhere else, and the one that adds
a phone: with a code on this screen. From then on only the phone with that very key is let in.

What's here is the same for both lines: one message is one line of JSON, {"type": "doodle.KIND", "body": {…}}. phoneplus.py has what goes
on top of it, phonepush.py tells a phone whose page isn't open. The TLS line with its broadcast (port 1816) is for clients that aren't a browser."""
import base64
import hashlib
import html
import io
import ipaddress
import json
import math
import os
import queue
import re
import select
import shutil
import socket
import ssl
import struct
import subprocess
import tempfile
import threading
import time
import uuid
import wave
from pathlib import Path

import apps
import lan
import store

PORT = int(os.environ.get("DOODLE_PHONE_PORT", 1816))
FILE_PORTS = range(1839, 1845)                               # for files
ANY = bool(os.environ.get("DOODLE_PHONE_ANY"))               # tests: also computers, not only phones and tablets
MOST = 4 << 20                                               # the longest line that's read
PICTURE = 25 << 20                                           # the biggest picture that goes over the clipboard
VERSION = 1
KIND = "doodle."
IN = ["ask", "answer", "event", "stream", "battery", "notification", "clipboard", "clipboard.image", "share.request", "share.request.update", "telephony", "ping", "findmyphone.request",
      "mousepad.request", "mpris.request"]
OUT = ["ask", "answer", "event", "notification.request", "notification.reply", "notification.action", "clipboard", "share.request", "share.request.update", "findmyphone.request",
       "telephony.request_mute", "ping", "mpris", "mousepad.keyboardstate"]
DIR = store.DATA / "phone"                                   # this computer's own identity: never in a backup's settings or a sync
SWITCHES = ("notifications", "clipboard", "files", "media", "input", "messages", "photos", "control", "ai", "browse", "walk", "pickup", "away")
_lock = threading.RLock()
_links, _pairing, _seen, _notes, _bat, _files = {}, {}, {}, {}, {}, {}
_srv = {"udp": None, "tcp": None, "until": 0, "wake": threading.Event()}
_me, _icons, _last_copy = {}, threading.Semaphore(4), {"text": None, "pic": None, "by": None, "at": 0, "what": None}
hooks = {"open": lambda pane: None, "status": lambda: None, "copied_at": lambda: 0, "clip": lambda: "", "got": lambda x, kind, b, p: None, "hello": lambda x: None, "left": lambda x: None, "datagram": lambda u, d, a: None, "state": lambda i: {}, "invite": lambda: None, "calls": lambda: None, "nudge": lambda i, title, body, kind: False}

# ---------------------------------------------------------------- who we are, and who we know
def _state():
    try:
        return json.loads((DIR / "phones.json").read_text())
    except (OSError, ValueError):
        return {"phones": {}}

def _save(s):
    DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    t = DIR / ".phones.tmp"
    t.write_text(json.dumps(s))
    t.chmod(0o600)
    t.replace(DIR / "phones.json")

def paired(i=None):
    p = _state()["phones"]
    return p if i is None else p.get(i)

def me():
    """Our name on the line and the certificate, made once."""
    with _lock:
        if _me:
            return _me
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization as ser
        from cryptography.hazmat.primitives.asymmetric import ec
        DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
        f = DIR / "identity.pem"
        try:
            c = x509.load_pem_x509_certificate(f.read_bytes())
            i = c.subject.get_attributes_for_oid(x509.NameOID.COMMON_NAME)[0].value
        except (OSError, ValueError, IndexError):
            import datetime as dt
            i, key, now = uuid.uuid4().hex, ec.generate_private_key(ec.SECP256R1()), dt.datetime.now(dt.timezone.utc)
            n = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, i), x509.NameAttribute(x509.NameOID.ORGANIZATIONAL_UNIT_NAME, "Doodle Phone Connect"), x509.NameAttribute(x509.NameOID.ORGANIZATION_NAME, "DoodleOS")])
            c = x509.CertificateBuilder().subject_name(n).issuer_name(n).public_key(key.public_key()).serial_number(10).not_valid_before(now - dt.timedelta(365)).not_valid_after(now + dt.timedelta(3650)).sign(key, hashes.SHA256())
            t = DIR / ".identity.tmp"
            t.touch(0o600)
            t.write_bytes(key.private_bytes(ser.Encoding.PEM, ser.PrivateFormat.PKCS8, ser.NoEncryption()) + c.public_bytes(ser.Encoding.PEM))
            t.replace(f)
        _me.update(id=i, pem=str(f), pub=_pub(c))
        return _me

def _pub(cert):
    from cryptography.hazmat.primitives import serialization as ser
    return cert.public_key().public_bytes(ser.Encoding.DER, ser.PublicFormat.SubjectPublicKeyInfo)

def pub_of(der):
    from cryptography import x509
    c = x509.load_der_x509_certificate(der)
    return _pub(c), c.subject.get_attributes_for_oid(x509.NameOID.COMMON_NAME)[0].value

def key_for(a, b, stamp):
    """What both show while pairing. The same on both sides only if nobody sits in between."""
    return hashlib.sha256(max(a, b) + min(a, b) + str(stamp).encode()).hexdigest()[:8].upper()

def name():
    return re.sub(r"[\"',;:.!?()\[\]<>]", "", os.environ.get("DOODLE_NAME") or socket.gethostname().split(".")[0]).strip()[:32] or "DoodleOS"

def packet(kind, body, **more):
    return (json.dumps({"id": int(time.time() * 1000), "type": KIND + kind, "body": body, **more}, ensure_ascii=False) + "\n").encode()

def identity(**more):
    return packet("identity", {"deviceId": me()["id"], "deviceName": name(), "protocolVersion": VERSION, "deviceType": "desktop", "tcpPort": _srv.get("port", PORT),
                               "incomingCapabilities": IN, "outgoingCapabilities": OUT, **more})

def read_identity(raw):
    p = json.loads(raw)
    b = p["body"]
    if p.get("type") != KIND + "identity" or not re.fullmatch(r"[A-Za-z0-9_-]{32,38}", str(b.get("deviceId"))):
        raise ValueError("not an identity")
    if int(b.get("protocolVersion", 0)) < 1:
        raise ValueError("too old")
    return {"id": b["deviceId"], "name": re.sub(r"[\x00-\x1f<>]", "", str(b.get("deviceName") or "Phone"))[:40] or "Phone", "type": str(b.get("deviceType") or "phone"), "version": int(b["protocolVersion"]),
            "port": int(b.get("tcpPort") or 1816), "can": [str(x)[:40] for x in (b.get("incomingCapabilities") or [])][:80],
            "os": "ios" if b.get("os") == "ios" else "android", "asks": [str(x)[:40] for x in b["asks"]][:40] if isinstance(b.get("asks"), list) else None}   # asks: what it can do, when that isn't everything

def near(ip):
    a = ipaddress.ip_address(ip.split("%")[0])
    a = getattr(a, "ipv4_mapped", None) or a
    return a.is_private or a.is_link_local or a.is_loopback

# ---------------------------------------------------------------- TLS
def _client_ctx():
    c = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    c.check_hostname, c.verify_mode = False, ssl.CERT_NONE    # there are no authorities: the certificate itself is compared below
    c.load_cert_chain(me()["pem"])
    return c

def _server_ctx(der):
    c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    c.load_cert_chain(me()["pem"])
    c.load_verify_locations(cadata=der)                      # only this phone
    c.verify_mode = ssl.CERT_REQUIRED
    return c

class Link:
    """One phone that's connected. One thread reads; a lock keeps reading and writing apart (OpenSSL needs that)."""
    def __init__(self, sock, info, der, ip):
        self.s, self.info, self.der, self.ip, self.id = sock, info, der, ip, info["id"]
        self.ours, self.pub, self.lock, self.dead = me()["pub"], pub_of(der)[0], threading.Lock(), threading.Event()
        self.keys = queue.Queue(200)
        sock.setblocking(False)

    def wait(self, write=False, t=30):
        r, w, _ = select.select([] if write else [self.s], [self.s] if write else [], [], t)
        return bool(r or w)

    def send(self, kind, body, **more):
        self.raw(packet(kind, body, **more))

    def raw(self, b):
        v, end = memoryview(b), time.time() + 15
        with self.lock:
            while v:
                try:
                    v = v[self.s.send(v):]
                except (ssl.SSLWantWriteError, ssl.SSLWantReadError) as e:
                    if time.time() > end or not self.wait(isinstance(e, ssl.SSLWantWriteError), 5):
                        raise OSError("the phone doesn't answer")

    def lines(self):
        buf = bytearray()
        while not self.dead.is_set():
            with self.lock:
                try:
                    b = self.s.recv(65536)
                except (ssl.SSLWantReadError, ssl.SSLWantWriteError):
                    b = None
            if b is None:
                self.wait()
                continue
            if not b:
                return
            buf += b
            while (i := buf.find(b"\n")) >= 0:
                yield bytes(buf[:i])
                del buf[:i + 1]
            if len(buf) > MOST:
                return

    def close(self):
        self.dead.set()
        try:
            self.s.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.s.close()

def _line(s, most=8192 * 4):
    """The first line, byte by byte: what comes after it belongs to TLS."""
    b = bytearray()
    while not b.endswith(b"\n"):
        c = s.recv(1)
        if not c or len(b) > most:
            raise ValueError("no identity")
        b += c
    return bytes(b)

def _incoming(s, ip):
    try:
        s.settimeout(10)
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        for k, v in (("TCP_KEEPIDLE", 15), ("TCP_KEEPINTVL", 5), ("TCP_KEEPCNT", 3)):
            if hasattr(socket, k):
                s.setsockopt(socket.IPPROTO_TCP, getattr(socket, k), v)
        d = read_identity(_line(s))
        known = paired(d["id"])
        if d["id"] == me()["id"] or not (known or wanted(d)) or known and known["version"] > d["version"]:
            return s.close()
        s = _client_ctx().wrap_socket(s)
        der = s.getpeercert(True)
        pub, cn = pub_of(der)
        if cn != d["id"] or known and base64.b64decode(known["cert"]) != der:
            print(f"phone: {d['name']} came with another certificate, not let in", flush=True)
            return s.close()
        s.sendall(identity())                                 # again, now that nobody can change it on the way
        e = read_identity(_line(s))
        if (e["id"], e["version"]) != (d["id"], d["version"]):
            return s.close()
        d = e
        link = Link(s, d, der, ip)
        run(link, known)
    except (OSError, ValueError, KeyError, TypeError) as e:
        if not isinstance(e, (TimeoutError, ConnectionError)):
            print(f"phone: {type(e).__name__}: {e}", flush=True)
    finally:
        try:
            s.close()
        except OSError:
            pass

def run(link, known):
    """From hello to goodbye, for the app and for the browser (phoneweb.py)."""
    try:
        with _lock:
            old = _links.get(link.id)
            if not known and len([x for x in _links if not paired(x)]) > 8 or old and old.der != link.der:
                return
            _links[link.id] = link
        if old:
            old.close()
        if known:
            _hello(link)
        changed()
        threading.Thread(target=_keyboard, args=(link,), daemon=True).start()
        for raw in link.lines():
            try:
                p = json.loads(raw)
                _got(link, str(p.get("type", ""))[len(KIND):], p.get("body") or {}, p)
            except (ValueError, KeyError, TypeError, AttributeError) as e:
                print(f"phone: skipped a message ({type(e).__name__}: {e})", flush=True)
    finally:
        link.dead.set()
        with _lock:
            mine = _links.get(link.id) is link
            if mine:
                _links.pop(link.id)
        if mine:
            threading.Timer(3, _left, [link]).start()         # phones often just swap the connection for a new one

def _left(x):
    if x.id not in _links:
        _pairing.pop(x.id, None)
        _gone(x)
        hooks["left"](x)
        changed()

# ---------------------------------------------------------------- finding each other
def wanted(d):
    """Strangers are only looked at while the page that adds a phone is open."""
    return time.time() < _srv["until"] and (ANY or d["type"] in ("phone", "tablet"))

def _addresses():
    """Where to call into: the broadcast address, and the ones of each network (some routers drop the general one)."""
    out = ["255.255.255.255"]
    try:
        for i in json.loads(subprocess.run(["ip", "-j", "-4", "addr"], capture_output=True, text=True, timeout=5, check=False).stdout or "[]"):
            out += [a["broadcast"] for a in i.get("addr_info", []) if a.get("broadcast") and not i["ifname"].startswith(("docker", "virbr", "lxc"))]
    except (OSError, ValueError):
        pass
    return dict.fromkeys(out)

def call_out(to=None):
    u = _srv["udp"]
    if u:
        m = identity()
        for a in [to] if to else _addresses():
            try:
                u.sendto(m, (a, 1816))
            except OSError:
                pass

def _udp(u):
    last = {}
    while _srv["udp"] is u:
        try:
            raw, (ip, port) = u.recvfrom(65535)
            if raw[:1] != b"{":
                hooks["datagram"](u, raw, (ip, port))         # a browser: phoneweb.py
                continue
            d = read_identity(raw)
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
        except OSError:
            return
        if d["id"] == me()["id"] or not near(ip) or not (paired(d["id"]) or wanted(d)) or d["id"] in _links or time.time() - last.get(d["id"], 0) < 2:
            continue
        last[d["id"]] = time.time()
        if len(last) > 200:
            last.clear()
        threading.Timer(0.3, call_out, [ip]).start()          # "I'm here": the phone calls back

def _tcp(t):
    n = threading.Semaphore(12)
    def one(s, ip):
        try:
            _incoming(s, ip)
        finally:
            n.release()
    while _srv["tcp"] is t:
        try:
            s, a = t.accept()
        except OSError:
            return
        if not near(a[0]) or not n.acquire(blocking=False):
            s.close()
            continue
        threading.Thread(target=one, args=(s, a[0]), daemon=True).start()

def _open():
    with _lock:
        if _srv["udp"]:
            return
        u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        u.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        u.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        t = None
        try:
            u.bind(("", PORT))
            for port in range(PORT, PORT + 20):               # the port is part of the identity, so any of these will do
                t = socket.socket()
                t.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                try:
                    t.bind(("", port))
                    break
                except OSError:
                    t.close()
            t.listen(8)
        except OSError:
            u.close()
            raise ValueError("Another program is using the port of Doodle Phone Connect (1816).")
        _srv.update(udp=u, tcp=t, port=t.getsockname()[1])
        _srv["said"] = lan.publish("doodle-phone", _srv["port"], id=me()["id"])      # iPhones don't let apps hear broadcasts, only this
    threading.Thread(target=_udp, args=(u,), daemon=True).start()
    threading.Thread(target=_tcp, args=(t,), daemon=True).start()

def _close():
    with _lock:
        u, t = _srv["udp"], _srv["tcp"]
        _srv.update(udp=None, tcp=None)
        said = _srv.pop("said", None)
        if said:
            said.terminate()
            threading.Thread(target=said.wait, daemon=True).start()
        links = list(_links.values())
    for s in (u, t):
        if s:
            try:
                s.shutdown(socket.SHUT_RDWR)                  # wakes the thread that waits in it
            except OSError:
                pass
            s.close()
    for x in links:
        x.close()

def watcher():
    """Keeps calling until a phone is there: often while one is being added, else once a minute."""
    while True:
        adding, p = time.time() < _srv["until"], paired()
        try:
            if adding or (p and store.get("phone")["on"]):
                _open()
                if not _pairing and (adding or any(i not in _links for i in p)):   # a call makes phones connect anew: not in the middle of pairing
                    call_out()
                    for i, x in p.items():
                        if i not in _links and x.get("ip"):
                            call_out(x["ip"])
            elif _srv["udp"]:
                _close()
                changed()
        except (OSError, ValueError) as e:
            print(f"phone: {e}", flush=True)
        _srv["wake"].wait((15 if _links else 5) if adding else 60)
        _srv["wake"].clear()

def _door(how):
    if Path(f"/etc/doodleos/doors.d/{how}.nft").exists():
        return                                                # open already: nobody is asked for the password twice
    if not store.DEV and Path("/etc/doodleos/firewall.nft").exists():
        import system
        try:
            system.admin("door", how)
        except system.Fail as e:
            raise ValueError(str(e))

# ---------------------------------------------------------------- pairing
def _ask_ends(i, stamp):
    def late():
        if _pairing.get(i, {}).get("stamp") == stamp:
            _pairing.pop(i, None)
            _srv["error"] = "The phone didn't answer in time. Try again."
            changed()
    threading.Timer(30, late).start()

def pair(i):
    x = _links.get(i)
    if not x:
        raise ValueError("That phone isn't connected any more.")
    if paired(i):
        return
    p = _pairing.get(i)
    if p and p["who"] == "them":
        return answer(i, True)
    stamp = int(time.time())
    _srv["error"] = ""
    _pairing[i] = {"who": "us", "stamp": stamp, "key": key_for(x.ours, x.pub, stamp)}
    x.send("pair", {"pair": True, "timestamp": stamp})
    _ask_ends(i, stamp)

def answer(i, yes):
    x, p = _links.get(i), _pairing.pop(i, None)
    if x and p:
        x.send("pair", {"pair": bool(yes)})
        if yes and p["who"] == "them":
            _trust(x)
    changed()

def _trust(x):
    with _lock:
        s = _state()
        s["phones"][x.id] = {**{k: v for k, v in s["phones"].get(x.id, {}).items() if k in ("far", "push")}, "name": x.info["name"], "type": x.info["type"], "version": x.info["version"], "os": x.info["os"], "cert": base64.b64encode(x.der).decode(), "ip": x.ip, "since": int(time.time())}
        _save(s)
    _pairing.pop(x.id, None)
    _srv["until"], _srv["error"] = 0, ""
    store.update("phone", {"on": True})
    files_menu(True)
    _hello(x)
    changed()

def files_menu(on):
    """Files: right-click › Scripts › Send to phone."""
    f = store.HOME / ".local" / "share" / "nautilus" / "scripts" / "Send to phone"
    if on:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text('#!/bin/sh\nexec doodlectl phone send "$@"\n')
        f.chmod(0o755)
    else:
        f.unlink(missing_ok=True)

def forget(i):
    with _lock:
        s = _state()
        s["phones"].pop(i, None)
        _save(s)
    x = _links.get(i)
    if x:
        try:
            x.send("pair", {"pair": False})                   # it hears it first, then the line goes
        except OSError:
            pass
        x.close()
    hooks["calls"]()
    for d in (_notes, _bat):
        d.pop(i, None)
    if not s["phones"]:
        files_menu(False)
        _srv["wake"].set()
    changed()

def _pair_packet(x, b):
    p = _pairing.get(x.id)
    if not b.get("pair"):
        _pairing.pop(x.id, None)
        if paired(x.id):
            _say(f"{x.info['name']} isn't linked any more", "It was removed on the phone.")
            forget(x.id)
        elif p:
            _srv["error"] = "The phone said no."
        return changed()
    if p and p["who"] == "us":
        return _trust(x)
    if getattr(x, "sure", False) and time.time() < _srv["until"]:      # it came with the code from this screen: nothing to compare
        x.send("pair", {"pair": True})
        return _trust(x)
    if paired(x.id) and "timestamp" not in b:
        return
    if paired(x.id):                                          # it forgot us: start over, with a new question
        with _lock:
            s = _state()
            s["phones"].pop(x.id, None)
            _save(s)
    stamp = int(b.get("timestamp") or 0)
    if abs(stamp - time.time()) > 1800:
        _srv["error"] = "The clocks of the phone and this computer don't match. Set both to automatic time."
        x.send("pair", {"pair": False})
        return changed()
    if time.time() > _srv["until"]:
        return x.send("pair", {"pair": False})
    _pairing[x.id] = {"who": "them", "stamp": stamp or int(time.time()), "key": key_for(x.ours, x.pub, stamp)}
    _ask_ends(x.id, _pairing[x.id]["stamp"])
    changed()

# ---------------------------------------------------------------- messages
def want(k):
    return bool(store.get("phone").get(k, False))

def _hello(x):
    with _lock:
        s = _state()
        if getattr(x, "far", False):
            x.ip = s["phones"].get(x.id, {}).get("ip") or ""     # it's not in this network now
        if x.id in s["phones"] and (s["phones"][x.id].get("ip") != x.ip or s["phones"][x.id]["name"] != x.info["name"] or s["phones"][x.id]["version"] != x.info["version"]):
            s["phones"][x.id].update(ip=x.ip, name=x.info["name"], version=x.info["version"])
            _save(s)
    _notes[x.id] = {}
    x.hello = time.time()
    if want("notifications"):
        x.send("notification.request", {"request": True})
    if want("input"):
        x.send("mousepad.keyboardstate", {"state": True})
    if want("media"):
        threading.Thread(target=_media_follow, args=(x,), daemon=True).start()
    _catch_up(x)
    hooks["hello"](x)

def _gone(x):
    n = _notes.get(x.id, {})
    for k in list(n):
        n[k]["old"] = True
    if getattr(x, "paused", False):
        x.paused = False
        _player("play")

def _got(x, kind, b, p):
    if os.environ.get("DOODLE_PHONE_LOG"):
        print(f"phone: got {kind} {str(b)[:200]}", flush=True)
    if kind == "pair":
        return _pair_packet(x, b)
    if not paired(x.id):
        return                                               # strangers may only ask to be paired
    if kind == "battery":
        c = max(0, min(100, int(b.get("currentCharge", -1))))
        low = int(b.get("thresholdEvent") or 0) == 1 and not b.get("isCharging")
        if low and not _bat.get(x.id, {}).get("low"):
            _say(f"{x.info['name']} is at {c}%", "Plug it in soon.")
        _bat[x.id] = {"charge": c, "charging": bool(b.get("isCharging")), "low": low}
        changed()
    elif kind == "notification":
        _note(x, b, p)
    elif kind == "clipboard" and want("clipboard"):
        t = b.get("content")
        if isinstance(t, str) and t.strip() and not _older(b):
            _copy(t, x)
    elif kind == "share.request" and b.get("to") == "clipboard":
        if want("clipboard") and not _older(b):
            threading.Thread(target=_copy_picture, args=(x, p), daemon=True).start()
    elif kind == "share.request" and want("files"):
        if b.get("filename"):
            threading.Thread(target=_receive, args=(x, b, p), daemon=True).start()
        elif b.get("text"):
            _copy(str(b["text"]), x)
            _say(f"Text from {x.info['name']}", str(b["text"])[:200] + "\nIt's on the clipboard.")
        elif b.get("url"):
            u = str(b["url"])
            if re.match(r"https?://", u):
                import pickup
                pickup.came(x.info["name"], "web", str(b.get("title") or "")[:200] or re.sub(r"^https?://(www\.)?", "", u), u)
                _say(f"A page from {x.info['name']}", u[:200] + "\nClick to open it. It's in the dock too.", lambda: subprocess.Popen(["xdg-open", u], start_new_session=True))
    elif kind == "telephony":
        _call(x, b)
    elif kind == "ping":
        _say(x.info["name"], str(b.get("message") or "Ping! The phone link works."))
    elif kind == "findmyphone.request":
        threading.Thread(target=_ring_here, args=(x,), daemon=True).start()
    elif kind == "mousepad.request" and want("input"):
        try:
            x.keys.put_nowait(b)
        except queue.Full:
            pass
    elif kind == "mpris.request" and want("media"):
        _media_request(x, b)
    else:
        hooks["got"](x, kind, b, p)

# ---- notifications
def _note(x, b, p):
    i, box = str(b.get("id") or ""), _notes.setdefault(x.id, {})
    if b.get("isCancel"):
        n = box.pop(i, None)
        if n and n.get("card"):
            subprocess.run(["makoctl", "dismiss", "-h", "-n", n["card"]], check=False)
        return changed()
    if not i or not want("notifications"):
        return
    t = lambda k, n=600: str(b.get(k) or "").strip()[:n]
    app, title, text = t("appName", 60) or "Phone", t("title", 200), t("text") or t("ticker")
    old = box.pop(i, None)
    if old and old.get("old"):
        old = None
    n = {"id": i, "app": app, "title": title, "text": text, "at": (int(b["time"]) / 1000 if str(b.get("time", "")).isdigit() else time.time()), "reply": t("requestReplyId", 200) or None,
         "clear": bool(b.get("isClearable", True)), "actions": [str(a)[:40] for a in b.get("actions") or [] if isinstance(a, str)][:3], "icon": None, "card": (old or {}).get("card")}
    box[i] = n
    while len(box) > 60:
        box.pop(next(iter(box)))
    new = not b.get("silent") and n["at"] > x.hello - 5 and (not old or (old["title"], old["text"]) != (title, text)) and (title or text)
    def go():
        h = str(b.get("payloadHash") or "")
        if re.fullmatch(r"[0-9a-fA-F]{32}", h) and p.get("payloadTransferInfo"):
            with _icons:
                n["icon"] = _icon(x, h.lower(), p)
        if new and box.get(i) is n:
            _card(x, n)
        changed()
    threading.Thread(target=go, daemon=True).start()

def _icon(x, h, p):
    f = DIR / "icons" / f"{h}.png"
    if not f.exists():
        try:
            size = int(p.get("payloadSize") or -1)
            if size > 1 << 20:
                return None
            out = io.BytesIO()
            _fetch(x, p, out, min(size, 1 << 20) if size > 0 else 1 << 20)
            d = out.getvalue()
            if not d.startswith(b"\x89PNG") or hashlib.md5(d).hexdigest() != h:
                return None
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(d)
            for old in sorted(f.parent.glob("*.png"), key=lambda q: q.stat().st_mtime)[:-200]:
                old.unlink(missing_ok=True)
        except (OSError, ValueError):
            return None
    return h

def _card(x, n):
    body = html.escape(n["text"], quote=False) + ("\nClick to answer." if n["reply"] else "")
    if store.DEV:
        return store.broadcast({"type": "toast", "text": f"{n['app']}: {n['title']}"})
    p = subprocess.Popen(["notify-send", "-p", "-a", "Phone", "-i", str(DIR / "icons" / f"{n['icon']}.png") if n["icon"] else "phone", "-t", "9000", "-A", "default=Open", *(["-r", n["card"]] if n.get("card") else []),
                          html.escape(n["title"] or n["app"], quote=False) + (f" · {html.escape(n['app'], quote=False)}" if n["title"] and n["title"] != n["app"] else ""), body], stdout=subprocess.PIPE, text=True)
    n["card"] = p.stdout.readline().strip()
    def wait():
        if p.stdout.readline().strip() == "default":
            hooks["open"]("phone")
        p.wait()
        n["card"] = None
    threading.Thread(target=wait, daemon=True).start()

def _say(title, body="", click=None):
    if store.DEV:
        return store.broadcast({"type": "toast", "text": f"{title}. {body}" if body else title})
    def go():
        r = subprocess.run(["notify-send", "-a", "Phone", "-i", "phone", "-t", "12000", *(["-A", "default=Open"] if click else []), html.escape(title, quote=False), html.escape(body, quote=False)], capture_output=True, text=True, check=False)
        if click and r.stdout.strip() == "default":
            click()
    threading.Thread(target=go, daemon=True).start()

# ---- calls
def _call(x, b):
    ev, who = str(b.get("event")), str(b.get("contactName") or b.get("phoneNumber") or "Somebody")[:80]
    if b.get("isCancel") or ev == "missedCall":
        if getattr(x, "paused", False):
            x.paused = False
            _player("play")
        if ev == "missedCall" and not b.get("isCancel"):
            _say(f"Missed call from {who}", x.info["name"])
    elif ev in ("ringing", "talking"):
        if not getattr(x, "paused", False) and want("media") and _player("status") == "Playing":
            x.paused = True
            _player("pause")
        if ev == "ringing":
            _say(f"{who} is calling", f"On {x.info['name']}. Click to stop the ringing.", lambda: x.send("telephony.request_mute", {}))

# ---- clipboard: copy on one, paste on the other. The newest copy wins, also when they weren't connected at that moment.
def _older(b):
    """Was this copied before the last copy here? The phone says how many seconds ago it was, so the clocks don't matter."""
    return time.time() - max(0, float(b.get("age") or 0)) < max(_last_copy["at"], hooks["copied_at"]())

def _took(text, x=None, pic=None):
    _last_copy.update(text=text, pic=pic, by=(x.id if x else None), at=time.time())

def _copy(t, x=None):
    t = t[:1 << 20]
    _took(t, x)
    if store.DEV:
        return store.broadcast({"type": "toast", "text": "Copied from the phone"})
    subprocess.Popen(["wl-copy"], stdin=subprocess.PIPE).communicate(t.encode(), timeout=5)

def _copy_picture(x, p):
    """A picture that was copied on the phone. It never becomes a file here."""
    size, o = int(p.get("payloadSize") or 0), io.BytesIO()
    try:
        if not 0 < size <= PICTURE or _fetch(x, p, o, size) != size:
            return
    except (OSError, ValueError, KeyError, TypeError) as e:
        return print(f"phone: clipboard: {e}", flush=True)
    d = o.getvalue()
    mime = "image/png" if d[:8] == b"\x89PNG\r\n\x1a\n" else "image/jpeg" if d[:3] == b"\xff\xd8\xff" else "image/webp" if d[:4] == b"RIFF" and d[8:12] == b"WEBP" else None
    if not mime:
        return
    _took(None, x, hashlib.sha256(d).hexdigest()[:20])
    if store.DEV:
        return store.broadcast({"type": "toast", "text": f"Copied a picture from the phone ({mime})"})
    subprocess.Popen(["wl-copy", "--type", mime], stdin=subprocess.PIPE).communicate(d, timeout=15)

def copied(e):
    """Something was copied here (clip.py already left out what password managers mark as secret)."""
    if not e:
        return
    echo = e["text"] == _last_copy["text"] if e["kind"] == "text" else e["id"] == _last_copy["pic"]
    if not echo:
        _last_copy.update(text=None, pic=None, by=None, at=time.time())
    _last_copy["what"] = e
    if want("clipboard"):
        for i in paired():
            if i in _links and not (echo and i == _last_copy["by"]):      # with two phones, the other one gets it too
                _give(_links[i], e)

def _give(x, e, age=None):
    b = {} if age is None else {"age": int(age)}
    try:
        if e["kind"] == "text":
            x.send("clipboard", {"content": e["text"][:1 << 20], **b})
        elif "clipboard.image" in x.info["can"] and e.get("size", 0) <= PICTURE:
            threading.Thread(target=_give_picture, args=(x, e, b), daemon=True).start()
    except OSError:
        x.close()

def _give_picture(x, e, b):
    import clip
    try:
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / f"Clipboard.{e['mime'].split('/')[1]}"
            f.write_bytes(e.get("data") or (clip.DIR / e["file"]).read_bytes())
            _send_one(x, f, {}, 1, f.stat().st_size, to="clipboard", **b)
    except (OSError, ValueError) as z:
        print(f"phone: clipboard: {z}", flush=True)

def _catch_up(x):
    """What was copied here in the last ten minutes, for a phone that comes back. The phone keeps its own copy if that's newer."""
    e, age = _last_copy.get("what"), time.time() - _last_copy["at"]
    if e and age < 600 and want("clipboard") and x.id != _last_copy["by"]:
        _give(x, e, age)

# ---- ringing
def ring(i):
    x = next((_links[k] for k in paired() if k in _links and i in (None, k)), None)
    if x:
        return x.send("findmyphone.request", {})
    return _away(i, "Here I am!", f"{name()} is looking for this phone.", "ring")

def _ring_here(x):
    """The phone is looking for this computer."""
    if store.DEV:
        return _say(f"{x.info['name']} is looking for this computer")
    f = Path(tempfile.gettempdir()) / f"doodle-ring-{os.getuid()}.wav"
    with wave.open(str(f), "wb") as w:
        w.setparams((1, 2, 22050, 0, "NONE", ""))
        w.writeframes(b"".join(struct.pack("<h", int(22000 * math.sin(k * 2 * math.pi * (880 if k // 4400 % 2 else 660) / 22050) * (k % 8800 < 7700))) for k in range(35200)))
    stop = threading.Event()
    _say(f"{x.info['name']} is looking for this computer", "Click to stop the sound.", stop.set)
    for _ in range(12):
        if stop.is_set():
            break
        subprocess.run(["pw-play", str(f)], check=False, timeout=10)
    f.unlink(missing_ok=True)

# ---- the phone as mouse and keyboard
KEYS = {1: "BackSpace", 2: "Tab", 4: "Left", 5: "Up", 6: "Right", 7: "Down", 8: "Prior", 9: "Next", 10: "Home", 11: "End", 12: "Return", 13: "Delete", 14: "Escape", 15: "Print", 16: "Scroll_Lock",
        17: "Control_L", 18: "Alt_L", 19: "Shift_L", 20: "Super_L", **{20 + n: f"F{n}" for n in range(1, 13)}}
MODS = {"ctrl": "ctrl", "alt": "alt", "shift": "shift", "super": "logo"}

def type_args(b):
    """What wtype gets for one message, or None."""
    k = KEYS.get(int(b.get("specialKey") or 0))
    t = str(b.get("key") or "")[:2000]
    if not k and not t:
        return None
    mods = [m for n, m in MODS.items() if b.get(n)]
    if k == "Super_L":                                        # the phone sends Super on its own together with "super"
        mods = []
    return [*[a for m in mods for a in ("-M", m)], *(["-k", k] if k else ["--", t] if not mods else [a for c in t for a in ("-k", "space" if c == " " else c)]), *([a for m in mods for a in ("-m", m)] if k or mods else [])]

def _keyboard(x):
    while not x.dead.is_set():
        try:
            b = x.keys.get(timeout=5)
        except queue.Empty:
            continue
        try:
            _input(b)
        except (OSError, ValueError, TypeError, subprocess.TimeoutExpired) as e:
            print(f"phone: input: {e}", flush=True)

def _input(b):
    import help as remote
    if remote.locked():
        return                                                # never past the lock screen
    n = lambda k: max(-2000, min(2000, float(b.get(k) or 0)))
    w = apps.window_cmd
    click = lambda c: (w(f"button {c} 1"), w(f"button {c} 0"))
    if b.get("scroll"):
        w(f"scroll {-n('dx') * 1.5:.0f} {-n('dy') * 1.5:.0f}")
    elif b.get("singleclick"):
        click(272)
    elif b.get("doubleclick"):
        click(272), click(272)
    elif b.get("rightclick"):
        click(273)
    elif b.get("middleclick"):
        click(274)
    elif b.get("singlehold"):
        w("button 272 1")
    elif b.get("singlerelease"):
        w("button 272 0")
    elif b.get("key") or b.get("specialKey"):
        a = type_args(b)
        if a and not store.DEV:
            subprocess.run(["wtype", *a], timeout=10, check=False)
    elif "dx" in b or "dy" in b:
        w(f"nudge {n('dx'):.2f} {n('dy'):.2f}")

# ---- music and video
def _player(*a, who=None):
    try:
        return subprocess.run(["playerctl", *(["-p", who] if who else []), *a], capture_output=True, text=True, timeout=5, check=False).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""

def _players():
    return [p for p in _player("-l").split("\n") if p and "No players" not in p][:12]

def _playing(who):
    f = _player("metadata", "--format", "{{status}}\x1f{{title}}\x1f{{artist}}\x1f{{album}}\x1f{{mpris:length}}\x1f{{position}}\x1f{{volume}}", who=who).split("\x1f")
    if len(f) != 7:
        return {"player": who, "isPlaying": False, "title": "", "artist": "", "nowPlaying": ""}
    num = lambda v, d=0: int(float(v) / 1000) if re.fullmatch(r"-?[\d.]+", v) else d
    return {"player": who, "isPlaying": f[0] == "Playing", "title": f[1], "artist": f[2], "album": f[3], "nowPlaying": " - ".join(t for t in (f[2], f[1]) if t), "length": num(f[4], -1), "pos": num(f[5]),
            "volume": int(float(f[6]) * 100) if re.fullmatch(r"[\d.]+", f[6]) else 100, "canPlay": True, "canPause": True, "canGoNext": True, "canGoPrevious": True, "canSeek": bool(num(f[4]))}

def _media_list(x):
    x.send("mpris", {"playerList": _players(), "supportAlbumArtPayload": False})

def _media_request(x, b):
    if b.get("requestPlayerList"):
        _media_list(x)
    who = str(b.get("player") or "")
    if who not in _players():
        return
    a = {"PlayPause": "play-pause", "Play": "play", "Pause": "pause", "Stop": "stop", "Next": "next", "Previous": "previous"}.get(b.get("action"))
    if a:
        _player(a, who=who)
    if "setVolume" in b:
        _player("volume", f"{max(0, min(100, int(b['setVolume']))) / 100:.2f}", who=who)
    if "SetPosition" in b:
        _player("position", f"{max(0, int(b['SetPosition'])) / 1000:.2f}", who=who)
    if "Seek" in b:
        s = int(b["Seek"]) / 1e6
        _player("position", f"{abs(s):.2f}{'+' if s > 0 else '-'}", who=who)
    if b.get("requestNowPlaying") or b.get("requestVolume") or a:
        if a:
            time.sleep(0.2)
        x.send("mpris", _playing(who))

def _media_follow(x):
    """Tells the phone when a song changes, without asking all the time."""
    if not shutil.which("playerctl"):
        return
    p = subprocess.Popen(["playerctl", "-a", "-F", "metadata", "--format", "{{playerName}} {{status}} {{title}}"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    threading.Thread(target=lambda: (x.dead.wait(), p.terminate()), daemon=True).start()
    try:
        _media_list(x)
        for _ in p.stdout:
            l = _players()
            x.send("mpris", {"playerList": l, "supportAlbumArtPayload": False})
            for who in l:
                x.send("mpris", _playing(who))
    except (OSError, ValueError):
        pass
    p.terminate()
    p.wait()

# ---------------------------------------------------------------- files
def _fetch(x, p, out, most, step=lambda n: None):
    if hasattr(x, "fetch"):
        return x.fetch(p, out, most, step)
    port = int(p["payloadTransferInfo"]["port"])
    if not 1024 <= port <= 65535:
        raise ValueError("bad port")
    with socket.create_connection((x.ip, port), 10) as raw:
        raw.settimeout(30)
        with _client_ctx().wrap_socket(raw) as s:
            if s.getpeercert(True) != x.der:
                raise OSError("another computer answered")
            n = 0
            while n < most:
                b = s.recv(min(262144, most - n))
                if not b:
                    break
                out.write(b)
                n += len(b)
                step(n)
    return n

def free_name(d, n):
    n = re.sub(r"[\x00-\x1f/\\]", "_", str(n).replace("\\", "/").split("/")[-1]).strip().lstrip(".")[:180] or "File"
    f, k = d / n, 1
    while f.exists():
        k += 1
        f = d / f"{Path(n).stem} ({k}){Path(n).suffix}"
    return f

def downloads():
    try:
        d = subprocess.run(["xdg-user-dir", "DOWNLOAD"], capture_output=True, text=True, timeout=5, check=False).stdout.strip() if not store.DEV else ""
    except OSError:
        d = ""
    d = Path(d) if d and d != str(Path.home()) else store.HOME / "Downloads"
    d.mkdir(parents=True, exist_ok=True)
    return d

def photo_folder(x):
    """Pictures/<the phone's name>, for the photos it copies by itself."""
    d = store.HOME / "Pictures" / (re.sub(r"[^\w .'-]", "", paired(x.id)["name"]).strip(" .") or "Phone")
    d.mkdir(parents=True, exist_ok=True)
    return d

_recv = threading.Semaphore(3)

def _receive(x, b, p):
    fid, photos = uuid.uuid4().hex[:8], b.get("to") == "photos"
    d = photo_folder(x) if photos else downloads()
    size = int(p.get("payloadSize") or 0)
    f = _files[fid] = {"id": fid, "name": str(b["filename"])[:120], "way": "in", "pct": 0, "state": "waiting", "at": time.time()}
    part = d / f".{fid}.part"
    with _recv:
        try:
            if size < 0:
                raise ValueError("The file size wasn't valid.")
            if size > shutil.disk_usage(d).free - (200 << 20):
                raise ValueError("There isn't enough space for it.")
            f["state"] = "running"
            changed()
            if size:
                with open(part, "wb") as o:
                    n = _fetch(x, p, o, size if size > 0 else 1 << 40, _steps(f, size))
                if size > 0 and n != size:
                    raise ValueError("The phone stopped in the middle of it.")
            else:
                part.touch()
            to = free_name(d, b["filename"])
            part.replace(to)
            if str(b.get("lastModified", "")).isdigit():
                os.utime(to, (time.time(), int(b["lastModified"]) / 1000))
            f.update(state="done", pct=100, path=str(to), name=to.name)
            if not photos:
                import pickup
                _tell_files(x, str(to))
                pickup.came(x.info["name"], "file", to.name, str(to))
            if b.get("n"):
                x.send("event", {"what": "arrived", "n": str(b["n"])[:60]})
        except (OSError, ValueError, KeyError, TypeError) as e:
            part.unlink(missing_ok=True)
            f.update(state="error", error=str(e) if isinstance(e, ValueError) else "It didn't arrive. Try again.")
            if not photos:
                _say(f"{f['name']} didn't arrive", f["error"])
    _trim()
    changed()

def _steps(f, size):
    last = [0]
    def step(n):
        if size > 0 and time.time() - last[0] > 0.5:
            last[0], f["pct"] = time.time(), int(n * 100 / size)
            changed()
    return step

_batch = {"n": [], "t": None}

def _tell_files(x, path):
    """Ten photos make one message."""
    def now():
        l, _batch["n"] = _batch["n"], []
        if l:
            _say(f"{Path(l[0]).name} arrived" if len(l) == 1 else f"{len(l)} files arrived", f"From {x.info['name']}, in Downloads. Click to open.", lambda: subprocess.Popen(["nautilus", "--select", l[0]] if len(l) > 1 else ["doodlectl", "open", l[0]], start_new_session=True))
    with _lock:
        _batch["n"] = [*_batch["n"], path]
        if _batch["t"]:
            _batch["t"].cancel()
        _batch["t"] = threading.Timer(1.5, now)
        _batch["t"].start()

def _trim():
    for k in sorted(_files, key=lambda k: _files[k]["at"])[:-12]:
        if _files[k]["state"] in ("done", "error"):
            _files.pop(k)

def _need(i=None):
    """The phone that's meant, if it's there. Without an id: the only one."""
    l = [_links[k] for k in paired() if k in _links and i in (None, k)]
    if not l:
        raise ValueError("The phone isn't connected. Open Doodle Connect on it.")
    return l[0]

def _away(i, title, body, kind):
    """The phone isn't connected. If it allowed notifications, it gets one, and this gives its id."""
    l = [k for k in paired() if i in (None, k)]
    for k in l[:1]:
        if hooks["nudge"](k, title, body, kind):
            return k
    raise ValueError("The phone isn't connected. Open Doodle Connect on it.")

def _when_there(k, secs=600):
    end = time.time() + secs
    while time.time() < end:
        if k in _links and paired(k):
            time.sleep(0.5)                                   # it says hello first
            return _links.get(k)
        time.sleep(0.5)
    return None

def send_files(paths, i=None):
    x = next((_links[k] for k in paired() if k in _links and i in (None, k)), None)
    l = [Path(p) for p in paths]
    if any(p.is_dir() for p in l):
        raise ValueError("Folders can't be sent. Compress the folder first, then send that file.")
    l = [p for p in l if p.is_file()]
    if not l:
        raise ValueError("That file isn't there.")
    todo = []
    for p in l:
        fid = uuid.uuid4().hex[:8]
        _files[fid] = {"id": fid, "name": p.name, "way": "out", "pct": 0, "state": "waiting", "at": time.time()}
        todo.append((p, _files[fid]))
    if x:
        threading.Thread(target=_send_all, args=(x, todo), daemon=True).start()
    else:
        try:
            k = _away(i, f"A file from {name()}" if len(l) == 1 else f"{len(l)} files from {name()}", f"Tap to get {l[0].name}" if len(l) == 1 else "Tap to get them", "files")
        except ValueError:
            for _, f in todo:
                _files.pop(f["id"], None)
            raise
        def later():
            y = _when_there(k)
            if y:
                return _send_all(y, todo)
            for _, f in todo:
                f.update(state="error", error="The phone wasn't opened in time.")
            changed()
            return None
        threading.Thread(target=later, daemon=True).start()
    changed()
    return {"sending": len(l)}

def _send_all(x, todo):
    total = sum(p.stat().st_size for p, _ in todo)
    ok = 0
    with x.__dict__.setdefault("out", threading.Lock()):      # one after the other
        try:
            if len(todo) > 1:
                x.send("share.request.update", {"numberOfFiles": len(todo), "totalPayloadSize": total})
        except OSError:
            pass
        for p, f in todo:
            try:
                _send_one(x, p, f, len(todo), total)
                f.update(state="done", pct=100)
                ok += 1
            except (OSError, ValueError) as e:
                f.update(state="error", error=str(e) if isinstance(e, ValueError) and not isinstance(e, ssl.SSLError) else "The phone didn't take it. Try again.")
                print(f"phone: {type(e).__name__}: {e}", flush=True)
            changed()
    if ok:
        _say(f"{todo[0][0].name} is on the phone" if len(todo) == 1 else f"{ok} files are on the phone")
    if ok < len(todo):
        _say(f"{len(todo) - ok} didn't get to the phone" if len(todo) > 1 else f"{todo[0][0].name} didn't get to the phone", next(f["error"] for _, f in todo if f["state"] == "error"))
    _trim()

def _send_one(x, p, f, count, total, **more):
    st = p.stat()
    b = {"filename": p.name, "numberOfFiles": count, "totalPayloadSize": total, "lastModified": int(st.st_mtime * 1000), **more}
    f["state"] = "running"
    with open(p, "rb") as src:
        if not st.st_size:
            raise ValueError("The file is empty.")
        if hasattr(x, "offer"):
            return x.offer(b, src, st.st_size, _steps(f, st.st_size))
        with socket.socket() as srv:
            srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            for port in FILE_PORTS:
                try:
                    srv.bind(("", port))
                    break
                except OSError:
                    if port == FILE_PORTS[-1]:
                        raise
            srv.listen(2)
            x.send("share.request", b, payloadSize=st.st_size, payloadTransferInfo={"port": port})
            end = time.time() + 20
            while True:
                rem = end - time.time()
                if rem <= 0:
                    raise TimeoutError("Timed out waiting for the phone.")
                srv.settimeout(max(0.1, rem))
                raw, a = srv.accept()
                if a[0] == x.ip:
                    break
                raw.close()
            raw.settimeout(30)
            with _server_ctx(x.der).wrap_socket(raw, server_side=True) as s:
                if s.getpeercert(True) != x.der:
                    raise OSError("another computer asked for the file")
                n, step = 0, _steps(f, st.st_size)
                while n < st.st_size and (d := src.read(min(262144, st.st_size - n))):
                    s.sendall(d)
                    n += len(d)
                    step(n)
                if n < st.st_size:
                    raise ValueError("The file changed while it was being sent.")
                try:
                    s.settimeout(0)
                    s.unwrap()                                # says "that was all" …
                except (OSError, ValueError):
                    pass
                try:
                    s.shutdown(socket.SHUT_WR)
                    s.settimeout(15)
                    while s.recv(4096):                       # … and waits until the phone has read it and hangs up
                        pass
                except OSError:
                    pass

def pick(title="Send to the phone", folder=False):
    """The normal "open" window, for files to send."""
    import gi
    gi.require_version("Gio", "2.0")
    from gi.repository import Gio, GLib
    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    got, ctx = [], GLib.MainContext.new()
    ctx.push_thread_default()
    try:
        loop, token = GLib.MainLoop.new(ctx, False), "doodle" + uuid.uuid4().hex[:8]
        path = f"/org/freedesktop/portal/desktop/request/{bus.get_unique_name()[1:].replace('.', '_')}/{token}"
        def back(_b, _s, _p, _i, _n, v):
            got.extend(v.unpack()[1].get("uris", []) if v.unpack()[0] == 0 else [])
            loop.quit()
        sub = bus.signal_subscribe("org.freedesktop.portal.Desktop", "org.freedesktop.portal.Request", "Response", path, None, 0, back)
        bus.call_sync("org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop", "org.freedesktop.portal.FileChooser", "OpenFile",
                      GLib.Variant("(ssa{sv})", ("", title, {"directory": GLib.Variant("b", folder), "handle_token": GLib.Variant("s", token), "multiple": GLib.Variant("b", True), "accept_label": GLib.Variant("s", "Send")})), None, 0, 10000, None)
        end = GLib.timeout_source_new_seconds(600)
        end.set_callback(lambda *_: loop.quit())
        end.attach(ctx)
        loop.run()
        bus.signal_unsubscribe(sub)
    finally:
        ctx.pop_thread_default()
    return [GLib.filename_from_uri(u)[0] for u in got if u.startswith("file:")]

# ---------------------------------------------------------------- for the pages
_quiet = {"t": None}

def changed():
    """Many small changes come at once when a phone connects: one message for all of them."""
    with _lock:
        if _quiet["t"]:
            return
        def go():
            _quiet["t"] = None
            store.broadcast({"type": "phone", "phone": state()})
            hooks["status"]()
        _quiet["t"] = threading.Timer(0.15, go)
        _quiet["t"].daemon = True
        _quiet["t"].start()

def brief():
    """For the status: the phone that's connected."""
    for i, p in paired().items():
        if i in _links:
            return {"id": i, "name": p["name"], "battery": _bat.get(i, {}).get("charge"), "charging": _bat.get(i, {}).get("charging")}
    return None

def state(_q=None):
    known = paired()
    adding = time.time() < _srv["until"]
    ph = [{"id": i, "name": p["name"], "type": p["type"], "on": i in _links, "push": bool(p.get("push")), "far": bool(getattr(_links.get(i), "far", False)), "battery": _bat.get(i) if i in _links else None, "can": _links[i].info["can"] if i in _links else [], "os": _links[i].info["os"] if i in _links else p.get("os", ""), "asks": _links[i].info["asks"] if i in _links else [] if p.get("os") == "web" else None, **hooks["state"](i),
           "notes": sorted(({k: v for k, v in n.items() if k != "card"} for n in list(_notes.get(i, {}).values()) if not n.get("old")), key=lambda n: -n["at"])[:40]} for i, p in known.items()]
    return {"me": name(), "phones": ph, "adding": adding, "invite": hooks["invite"]() if adding else None, "found": [{"id": i, "name": x.info["name"], "type": x.info["type"], "ask": _pairing.get(i)} for i, x in list(_links.items()) if i not in known] if adding else [],
            "files": sorted((dict(f) for f in list(_files.values())), key=lambda f: -f["at"])[:6], "set": {**{k: want(k) for k in SWITCHES}, "on": bool(store.get("phone")["on"])}, "error": _srv.get("error", "")}

def act(a, b):
    i = b.get("id")
    if a == "add":
        _srv.update(until=time.time() + 900, error="")
        _open()
        call_out()
        _srv["wake"].set()
    elif a == "done":
        _srv["until"] = 0
        for k, x in list(_links.items()):
            if not paired(k):
                x.close()
        _srv["wake"].set()
    elif a == "address":
        ip = str(b.get("address") or "").strip()
        try:
            if not near(ip):
                raise ValueError
        except ValueError:
            raise ValueError("That isn't an address in your network. It looks like 192.168.1.23.")
        call_out(ip)
    elif a == "pair":
        pair(i)
    elif a == "answer":
        answer(i, bool(b.get("yes")))
    elif a == "forget":
        forget(i)
    elif a == "ring":
        ring(i)
    elif a == "send":
        return send_files(b.get("paths") or pick_or_stop(), i)
    elif a == "clipboard":
        x, t = _need(i), hooks["clip"]()
        if not t:
            raise ValueError("There's no text on the clipboard.")
        x.send("clipboard", {"content": t[:1 << 20]})
    elif a == "reply":
        x, t = _need(i), str(b.get("text") or "").strip()
        n = _notes.get(i, {}).get(str(b.get("note")))
        if not n or not n["reply"]:
            raise ValueError("That message can't be answered any more.")
        if not t:
            raise ValueError("Type an answer first.")
        x.send("notification.reply", {"requestReplyId": n["reply"], "message": t[:4000]})
        n["answered"] = t[:200]
    elif a == "do":
        n = _notes.get(i, {}).get(str(b.get("note")))
        if n and b.get("name") in n["actions"]:
            _need(i).send("notification.action", {"key": n["id"], "action": b["name"]})
    elif a == "dismiss":
        box = _notes.get(i, {})
        for k in [str(b["note"])] if b.get("note") else [k for k, n in box.items() if n["clear"]]:
            if box.pop(k, None) and i in _links:
                _links[i].send("notification.request", {"cancel": k})
    elif a == "set":
        k = b.get("key")
        if k not in ("on", *SWITCHES):
            raise ValueError("Unknown")
        store.update("phone", {k: bool(b.get("on"))})
        if k == "on":
            if not b.get("on"):
                _close()
            _srv["wake"].set()
            hooks["calls"]()
        elif k == "away":
            hooks["calls"]()
        elif k == "notifications" and b.get("on") and i in _links:
            _links[i].send("notification.request", {"request": True})
    else:
        raise ValueError("Unknown")
    changed()
    return state()

def pick_or_stop():
    l = pick() if not store.DEV else []
    if not l:
        raise ValueError("No file picked.")
    return l

def icon_file(q):
    h = str(q.get("h", ""))
    f = DIR / "icons" / f"{h}.png"
    return (f, "image/png") if re.fullmatch(r"[0-9a-f]{32}", h) and f.is_file() else None

SECTION = {"phone": (state, act)}
