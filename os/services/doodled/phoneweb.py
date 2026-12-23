"""Doodle Phone Connect in a phone's browser (phone/web has the page): straight to this computer when both are in the same network.
From anywhere else the same link goes through phonerelay.py.

A browser can't open a plain connection, and a page from the internet may not talk to http:// in the house. WebRTC can: it goes
straight to this computer, locked, over the port that's open already (1816, UDP). Nobody helps to find each other: when it was added
the phone got this computer's address and the fingerprint of its certificate (way() below).

From the bottom: STUN (this side only answers, "ICE-lite"), DTLS (OpenSSL) with the certificate of phone.py, SCTP (aiortc) and on it
one data channel. The browser has its own key, which can't be taken out of it. It signs both certificates, so nobody can sit in
between, and pairing is the same as with the app: eight letters on both. After that WebLink behaves like phone.Link."""
import asyncio
import base64
import hashlib
import hmac
import importlib.util
import ipaddress
import json
import os
import queue
import re
import socket
import struct
import sys
import threading
import time
import types
import urllib.parse
import zlib

import phone

SITE = os.environ.get("DOODLE_PHONE_WEB", "https://doodleos.kvchub.com/phone/")
PIECE = 16000                                                # browsers differ in how big one message may be; all take this
COOKIE = 0x2112A442
_loop = {"loop": None}
_calls, _by_addr = {}, {}                                     # the browser's ICE name: Call / address: Call
_over = {}                                                    # names whose call has ended: when. No more answers, so the browser notices and calls again

def ready():
    return all(n in sys.modules or importlib.util.find_spec(n) for n in ("aiortc", "OpenSSL"))

def _sctp():
    """Only the data part of aiortc. All of it would load a video library, which is also called "av", like our own av.py."""
    if "aiortc" not in sys.modules:
        p, d = types.ModuleType("aiortc"), types.ModuleType("aiortc.rtcdtlstransport")
        p.__path__ = list(importlib.util.find_spec("aiortc").submodule_search_locations)
        d.RTCDtlsTransport = Call                             # it's only named there, as the type of what's underneath
        sys.modules.update({"aiortc": p, "aiortc.rtcdtlstransport": d})
    from aiortc import rtcsctptransport
    return rtcsctptransport

def _print():
    """The fingerprint of our certificate; the name and password for STUN come from it. They only keep strays out."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    with open(phone.me()["pem"], "rb") as f:
        return x509.load_pem_x509_certificate(f.read()).fingerprint(hashes.SHA256()).hex()

def address():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))                       # sends nothing: only asks which address would be used
            return s.getsockname()[0]
        except OSError:
            return ""

def way(ip=None):
    """How a phone in the same network finds this computer."""
    ip = ip or address()
    if not ip or not ready():
        return {}
    return {"h": ip, "p": phone.PORT, "f": base64.urlsafe_b64encode(bytes.fromhex(_print())).decode().rstrip("="), "m": socket.gethostname().split(".")[0], "n": phone.name()}

def link(ip=None):
    """The page with all of that after the #: only when there's no cloud to pass on a code (phonerelay.py)."""
    w = way(ip)
    return f"{SITE}#" + urllib.parse.urlencode(w) if w else ""

# ---------------------------------------------------------------- STUN
def _attrs(d):
    i, out = 20, {}
    while i + 4 <= len(d):
        t, n = struct.unpack_from("!HH", d, i)
        out.setdefault(t, (i, d[i + 4:i + 4 + n]))
        i += 4 + n + (-n % 4)
    return out

def _stun(d, addr, key, name):
    """The answer to "are you there?", and the browser's name in it; None if it isn't for us."""
    if len(d) < 20 or struct.unpack_from("!HHI", d) != (1, len(d) - 20, COOKIE):
        return None
    a = _attrs(d)
    if 6 not in a or 8 not in a or not a[6][1].startswith(name + b":"):
        return None
    at, mac = a[8]
    if not hmac.compare_digest(hmac.new(key, d[:2] + struct.pack("!H", at + 4) + d[4:at], "sha1").digest(), mac):
        return None
    tid, ip = d[4:20], ipaddress.ip_address(addr[0]).packed
    port = addr[1] ^ (COOKIE >> 16)
    body = struct.pack("!HHBBH", 0x20, 8, 0, 1, port) + bytes(x ^ y for x, y in zip(ip, d[4:8]))
    o = struct.pack("!HH", 0x101, len(body) + 24) + tid + body
    o += struct.pack("!HH", 8, 20) + hmac.new(key, o, "sha1").digest()
    o = o[:2] + struct.pack("!H", len(o) - 20 + 8) + o[4:]
    return o + struct.pack("!HHI", 0x8028, 4, zlib.crc32(o) ^ 0x5354554E), a[6][1].split(b":", 1)[1], 0x25 in a

class _Role:
    role = "controlled"

class Call:
    """DTLS for one browser, in the shape aiortc's SCTP expects."""
    def __init__(self, u, addr, who):
        from OpenSSL import SSL
        self.u, self.addr, self.who, self.last = u, addr, who, time.time()
        self.state, self.transport, self.receiver, self.q, self.link, self.hello = "new", _Role, None, asyncio.Queue(2000), None, False
        c = SSL.Context(SSL.DTLS_METHOD)
        c.set_verify(SSL.VERIFY_PEER | SSL.VERIFY_FAIL_IF_NO_PEER_CERT, lambda *a: True)      # there are no authorities: its signature is checked in Web.hello
        c.use_certificate_file(phone.me()["pem"])
        c.use_privatekey_file(phone.me()["pem"])
        c.set_cipher_list(b"ECDHE-ECDSA-AES128-GCM-SHA256:ECDHE-ECDSA-AES256-GCM-SHA384:ECDHE-ECDSA-CHACHA20-POLY1305")
        self.ssl = SSL.Connection(c)
        self.ssl.set_ciphertext_mtu(1200)
        self.ssl.set_accept_state()
        self.task = asyncio.ensure_future(self.run())

    def _register_data_receiver(self, r):
        self.receiver = r
    def _unregister_data_receiver(self, r):
        self.receiver = None
    async def _send_data(self, d):
        if self.state != "connected":
            raise ConnectionError
        self.ssl.send(d)
        self.flush()

    def flush(self):
        """What OpenSSL wants to say, cut where its records end."""
        from OpenSSL import SSL
        buf = b""
        while True:
            try:
                buf += self.ssl.bio_read(65536)
            except SSL.Error:
                break
        out, i = b"", 0
        while i + 13 <= len(buf):
            n = 13 + int.from_bytes(buf[i + 11:i + 13], "big")
            if out and len(out) + n > 1200:
                self.put(out)
                out = b""
            out += buf[i:i + n]
            i += n
        if out:
            self.put(out)
    def put(self, d):
        try:
            self.u.sendto(d, self.addr)
        except OSError:
            pass

    async def take(self):
        from OpenSSL import SSL
        t = self.ssl.DTLSv1_get_timeout() if self.state == "new" else None
        try:
            d = await asyncio.wait_for(self.q.get(), 20 if t is None else t)
        except (asyncio.TimeoutError, TimeoutError):
            if t is None:
                if time.time() - self.last > 18:
                    raise ConnectionError("it's gone")
                return None
            self.ssl.DTLSv1_handle_timeout()
            self.flush()
            return None
        if d is None:
            raise ConnectionError("closed")
        if not self.hello:                                    # a call starts with a greeting. Anything else is from a call before we were restarted
            if d[0] != 22 or d[3:5] != b"\0\0":
                raise ConnectionError("an old call")
            self.hello = True
        self.ssl.bio_write(d)
        if self.state == "new":
            return None
        out = []
        while True:
            try:
                out.append(self.ssl.recv(65536))
            except SSL.ZeroReturnError:
                raise ConnectionError("it hung up")
            except SSL.Error:
                break
        self.flush()
        return out

    async def run(self):
        from OpenSSL import SSL
        sctp, end = None, time.time() + 15
        try:
            while True:
                try:
                    self.ssl.do_handshake()
                    break
                except SSL.WantReadError:
                    self.flush()
                    if time.time() > end:
                        raise ConnectionError("no handshake")
                    await self.take()
            self.flush()
            self.state = "connected"
            self.cert = self.ssl.get_peer_certificate(as_cryptography=True)
            m = _sctp()
            sctp = m.RTCSctpTransport(self, 5000)
            sctp.on("datachannel", self.opened)
            await sctp.start(m.RTCSctpCapabilities(maxMessageSize=65536), 5000)
            while True:
                for d in await self.take() or []:
                    if d and self.receiver:
                        await self.receiver._handle_data(d)
        except (ConnectionError, SSL.Error, OSError) as e:
            if os.environ.get("DOODLE_PHONE_LOG"):
                print(f"phone: web: {type(e).__name__} {e}", flush=True)
        finally:
            self.state = "closed"
            if _calls.get(self.who) is self:
                _calls.pop(self.who)
                _over[self.who] = time.time()
                while len(_over) > 500:
                    _over.pop(next(iter(_over)))
            for a in [a for a, c in _by_addr.items() if c is self]:
                _by_addr.pop(a)
            if self.link:
                self.link.over()
            if sctp:
                try:
                    await sctp.stop()
                except (ConnectionError, SSL.Error, OSError):
                    pass
            try:
                self.ssl.shutdown()
                self.flush()
            except SSL.Error:
                pass

    def opened(self, ch):
        if not self.link:
            self.link = WebLink(self, ch)
            threading.Thread(target=_incoming, args=(self.link,), daemon=True).start()

# ---------------------------------------------------------------- what phone.py sees
class WebLink:
    far = False                                               # through the cloud: phonerelay.py
    def __init__(self, call, ch):
        self.call, self.loop = call, asyncio.get_running_loop()
        self.begin(ch, call.addr[0])
        ch.on("message", self.heard)
        ch.on("close", self.close)
    def begin(self, ch, ip):
        self.ch, self.ip = ch, ip
        self.dead, self.keys, self.q, self.text = threading.Event(), queue.Queue(200), queue.Queue(), ""
        self.files, self.no = {}, 0
        self.ours = bytes.fromhex(_print())                   # for the eight letters: what the browser really checked
    def theirs(self):
        """What the phone's end of the line is made from: it signs this."""
        from cryptography.hazmat.primitives import hashes
        return self.mark if self.far else self.call.cert.fingerprint(hashes.SHA256()).hex()

    def heard(self, m):
        if isinstance(m, str):
            self.text += m
            *l, self.text = self.text.split("\n")
            for x in l:
                self.expect(x)
                self.q.put(x)
            if len(self.text) > phone.MOST:
                self.close()
        elif len(m) > 4:
            f = self.files.get(int.from_bytes(m[:4], "big"))
            if f:
                f.put(m[4:])

    def expect(self, x):
        """A file's pieces come right behind the message about it, before anybody has read that."""
        if '"payloadTransferInfo"' in x:
            try:
                i = json.loads(x)["payloadTransferInfo"]["stream"]
                if isinstance(i, int) and len(self.files) < 40:
                    self.files[i] = queue.Queue()
            except (ValueError, KeyError, TypeError):
                pass

    def _do(self, f, *a):
        """In the thread of the connection, and waits until it's done."""
        d = threading.Event()
        def now():
            try:
                if self.ch.readyState == "open":
                    f(*a)
            finally:
                d.set()
        self.loop.call_soon_threadsafe(now)
        if self.dead.is_set() or not d.wait(15) or self.dead.is_set():
            raise OSError("the phone doesn't answer")

    def send(self, kind, body, **more):
        self.raw(phone.packet(kind, body, **more))
    def raw(self, b):
        t = b.decode()
        self._do(lambda: [self.ch.send(t[i:i + PIECE // 2]) for i in range(0, len(t), PIECE // 2)])

    def lines(self):
        while not self.dead.is_set():
            x = self.q.get()
            if x is None:
                return
            yield x.encode()

    def over(self):
        self.dead.set()
        self.q.put(None)
        for f in list(self.files.values()):
            f.put(None)
    def close(self):
        self.over()
        try:
            self.loop.call_soon_threadsafe(self.call.q.put_nowait, None)
        except (RuntimeError, asyncio.QueueFull):
            pass

    # files go through the same channel, in numbered pieces
    def fetch(self, p, out, most, step):
        i, n = int(p["payloadTransferInfo"]["stream"]), 0
        q = self.files[i]
        try:
            while n < most:
                d = q.get(timeout=30)
                if not d:
                    break
                d = d[:most - n]
                out.write(d)
                n += len(d)
                step(n)
        except queue.Empty:
            raise OSError("it stopped")
        finally:
            self.files.pop(i, None)
        return n
    def offer(self, body, src, size, step):
        self.no += 1
        head, n = self.no.to_bytes(4, "big"), 0
        self.send("share.request", body, payloadSize=size, payloadTransferInfo={"stream": self.no})
        while n < size and (d := src.read(min(PIECE, size - n))):
            while self.ch.bufferedAmount > 1 << 20:
                if self.dead.wait(0.01):
                    raise OSError("it went away")
            self._do(self.ch.send, head + d)
            n += len(d)
            step(n)
        if n < size:
            raise ValueError("The file changed while it was being sent.")
        while self.ch.bufferedAmount:
            if self.dead.wait(0.02):
                raise OSError("it went away")

def _incoming(x):
    """Who is it? The browser signs a number we made up, with both certificates: so it's talking to us and nobody else."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes, serialization as ser
    from cryptography.hazmat.primitives.asymmetric import ec, utils
    try:
        n = os.urandom(24).hex()
        x.raw(phone.identity(nonce=n, **({"print": _print()} if x.far else {})))
        raw = x.q.get(timeout=15)
        if raw is None:
            return
        b, d = json.loads(raw)["body"], phone.read_identity(raw)
        x.der = x.pub = base64.b64decode(b["pub"])
        key, sig = ser.load_der_public_key(x.pub), base64.b64decode(b["sig"])
        if not isinstance(key, ec.EllipticCurvePublicKey) or hashlib.sha256(x.pub).hexdigest()[:32] != d["id"]:
            raise ValueError("another key")
        key.verify(utils.encode_dss_signature(int.from_bytes(sig[:32], "big"), int.from_bytes(sig[32:], "big")), f"doodle-web-1|{n}|{_print()}|{x.theirs()}".encode(), ec.ECDSA(hashes.SHA256()))
        d.update(os="web", asks=[], can=[c for c in d["can"] if c in ("ask", "answer", "event", "clipboard", "clipboard.image", "share.request", "findmyphone.request", "ping", "mpris")])
        known = phone.paired(d["id"])
        if x.far and x.key not in ("add", d["id"]):
            raise ValueError("another phone's line")
        if not (known or phone.wanted(d)) or known and base64.b64decode(known["cert"]) != x.der:
            x.send("bye", {"why": "new"})
            return
        x.info, x.id = d, d["id"]
        x.sure = x.far and x.key == "add"                     # it proved that it knows the code from this screen
        phone.run(x, known)
    except (OSError, ValueError, KeyError, TypeError, queue.Empty, InvalidSignature) as e:
        print(f"phone: web: {type(e).__name__}: {e}", flush=True)
    finally:
        x.close()

# ---------------------------------------------------------------- every datagram on port 1816 that isn't a phone's call
def datagram(u, d, addr):
    if not (phone.near(addr[0]) and ready()):
        return
    if not _loop["loop"]:
        l = _loop["loop"] = asyncio.new_event_loop()
        threading.Thread(target=l.run_forever, daemon=True).start()
        f = _loop["print"] = _print()
        _loop.update(name=f[:8].encode(), key=f[8:40].encode())
    _loop["loop"].call_soon_threadsafe(_got, u, d, addr)

def _got(u, d, addr):
    if d[0] < 4:
        r = _stun(d, addr, _loop["key"], _loop["name"])
        if not r or r[1] in _over:
            return
        u.sendto(r[0], addr)
        c = _calls.get(r[1])
        if not c or c.u is not u:
            if len(_calls) > 12:
                return
            c = _calls[r[1]] = Call(u, addr, r[1])
        c.last = time.time()
        _by_addr[addr] = c
        if r[2]:                                              # this is the way it chose
            c.addr = addr
    elif 19 < d[0] < 64 and addr in _by_addr:
        c = _by_addr[addr]
        try:
            c.q.put_nowait(d)
        except asyncio.QueueFull:
            pass

def bye():
    """This service stops: the browsers hear it now, and not when they start to wonder."""
    l, done = _loop["loop"], threading.Event()
    if not l or not _calls:
        return
    def hang_up():
        for c in list(_calls.values()):
            try:
                c.ssl.shutdown()
                c.flush()
            except Exception:                                 # still in its greeting
                pass
        done.set()
    l.call_soon_threadsafe(hang_up)
    done.wait(0.5)

phone.hooks["datagram"] = datagram
