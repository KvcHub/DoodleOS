"""Remote help: somebody else sees this screen, and may use the mouse and keyboard after the person here said yes.

The code has two halves. The first (six digits) finds the room on the relay. The second never leaves this computer except
through the person who reads it out: both sides prove they know it, agree on a new key (ECDH), and everything after that is
locked with it. The relay only passes locked bytes on. The helper needs nothing but a browser. Wrong codes: five, then the
code is dead. The picture stops while the screen is locked."""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import subprocess
import threading
import time

import apps
import cloud
import store

LETTERS = "ABCDEFGHJKMNPQRSTVWXYZ23456789"
ROUNDS = 200_000
_lock = threading.RLock()
_s = None                                                    # the session that's running
_last = {"error": ""}
hooks = {"open": lambda pane: None, "status": lambda: None}

def clean_key(c):
    return re.sub(r"[^A-Z0-9]", "", str(c).upper())

def key_from(secret, room):
    return hashlib.pbkdf2_hmac("sha256", clean_key(secret).encode(), b"doodle-help|" + room.encode(), ROUNDS)

class Box:
    """The locked channel: each side has its own key and counts its messages."""
    def __init__(self, shared, h, v, code_key, host=True):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        d = lambda w: AESGCM(hmac.new(code_key, b"doodle-help|" + w + shared + h + v, hashlib.sha256).digest())
        self.me, self.you = (d(b"host"), d(b"viewer")) if host else (d(b"viewer"), d(b"host"))
        self.out = self.inn = 0

    def lock(self, b):
        self.out += 1
        return self.me.encrypt(self.out.to_bytes(12, "big"), b, b"")

    def unlock(self, b):
        self.inn += 1
        return self.you.decrypt(self.inn.to_bytes(12, "big"), b, b"")

def proof(code_key, who, h, v):
    return hmac.new(code_key, who + b"|" + h + v, hashlib.sha256).digest()

class Session:
    def __init__(self):
        self.room, self.secret = f"{secrets.randbelow(10**6):06d}", "".join(secrets.choice(LETTERS) for _ in range(8))
        self.ws = self.box = self.priv = None
        self.state, self.control, self.asked, self.wrong = "waiting", False, False, 0
        self.since, self.over, self.room_free = time.time(), threading.Event(), threading.Semaphore(2)
        self.v = self.h = b""
        self.frames, self.not_now, self.line = 0, 0, threading.Lock()

    # ---- the line
    def open(self):
        from websockets.sync.client import connect
        base = cloud.server()
        if not base:
            raise ValueError("Remote help opens together with the DoodleOS cloud. It comes with a later update.")
        self.code_key = key_from(self.secret, self.room)
        try:
            self.ws = connect(re.sub(r"^http", "ws", base) + f"/v1/help/{self.room}?role=host", open_timeout=15, max_size=200_000, user_agent_header="DoodleOS", compression=None)
        except Exception as e:
            raise ValueError("The room is taken. Try again." if "409" in str(e) else "Too many tries. Wait a few minutes and try again." if "429" in str(e) else "The DoodleOS cloud can't be reached. Check your internet connection.")
        threading.Thread(target=self.listen, daemon=True).start()

    def send(self, kind, body):
        with self.line:
            if self.box:
                self.ws.send(self.box.lock(kind + body))

    def say(self, **d):
        self.send(b"J", json.dumps(d).encode())

    def listen(self):
        why = ""
        try:
            for m in self.ws:
                if isinstance(m, str):
                    self.plain(json.loads(m))
                elif self.box:
                    b = self.box.unlock(m)
                    if b[:1] == b"J":
                        self.hear(json.loads(b[1:]))
                if self.over.is_set():
                    break
        except Exception as e:
            why = "" if "ConnectionClosed" in type(e).__name__ else "The connection broke."
            if why:
                print(f"help: {type(e).__name__}: {e}", flush=True)
        finish(self, why)

    def plain(self, d):
        """Before both know that the other one has the code."""
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
        if d.get("relay") == "left":
            self.release()
            self.box = None
            self.state, self.control, self.asked = "waiting", False, False
            changed()
        elif "pub" in d and not self.box:
            self.v = base64.b64decode(d["pub"])
            self.priv = ec.generate_private_key(ec.SECP256R1())
            self.h = self.priv.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
            self.ws.send(json.dumps({"pub": base64.b64encode(self.h).decode()}))
        elif "proof" in d and self.priv and not self.box:
            if not hmac.compare_digest(base64.b64decode(d["proof"]), proof(self.code_key, b"viewer", self.h, self.v)):
                self.wrong += 1
                self.priv = None
                self.ws.send(json.dumps({"no": "That isn't the right code." if self.wrong < 5 else "Too many wrong codes. Ask for a new one."}))
                if self.wrong >= 5:
                    _last["error"] = "Somebody typed a wrong code five times, so it was cancelled."
                    self.over.set()
                return
            shared = self.priv.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), self.v))
            self.ws.send(json.dumps({"proof": base64.b64encode(proof(self.code_key, b"host", self.h, self.v)).decode()}))
            self.box, self.state, self.room_free = Box(shared, self.h, self.v, self.code_key), "watching", threading.Semaphore(2)
            self.priv = None
            notice("Somebody can see your screen", "They used your code. Stop it any time with the red button at the top.")
            changed()
            threading.Thread(target=self.film, args=(self.box,), daemon=True).start()

    # ---- what the helper sends
    def hear(self, d):
        t = d.get("t")
        if t == "ack":
            self.room_free.release()
        elif t == "want" and not self.control and not self.asked:
            if time.time() - self.not_now < 20:              # nobody gets asked again and again until they give in
                return self.say(t="control", on=False)
            self.asked = True
            changed()
            threading.Thread(target=self.question, args=(self.box,), daemon=True).start()
        elif t == "drop":
            self.release()
        elif self.control and not locked():
            n = lambda k, lo, hi: max(lo, min(hi, int(d[k])))
            if t == "move":
                apps.window_cmd(f"pointer {n('x', 0, 65535)} {n('y', 0, 65535)}")
            elif t == "btn" and d["b"] in (0, 1, 2):
                apps.window_cmd(f"button {(272, 274, 273)[d['b']]} {int(bool(d['down']))}")
            elif t == "wheel":
                apps.window_cmd(f"scroll {n('dx', -200, 200)} {n('dy', -200, 200)}")
            elif t == "key":
                apps.window_cmd(f"key {n('c', 1, 247)} {int(bool(d['down']))}")

    def question(self, box):
        if store.DEV:
            return
        p = subprocess.Popen(["notify-send", "-p", "-a", "Remote help", "-i", "dialog-question", "-u", "critical", "-A", "default=Answer", "They ask to use your mouse and keyboard",
                              "Click here to say yes or no. Only say yes to somebody you know and are talking to right now."], stdout=subprocess.PIPE, text=True)
        card = p.stdout.readline().strip()
        threading.Thread(target=lambda: p.stdout.readline().strip() == "default" and self.asked and hooks["open"]("help"), daemon=True).start()
        while self.asked and self.box is box and not self.over.wait(0.3):
            pass
        if card.isdigit():                                   # answered, or the helper is gone: the card goes too
            subprocess.run(["makoctl", "dismiss", "-h", "-n", card], check=False)
        p.wait()

    def allow(self, yes):
        if self.state != "watching" or not (self.asked or not yes):
            return
        self.asked, self.control = False, bool(yes)
        if not yes:
            self.not_now = time.time()
            self.release(False)
        self.say(t="control", on=self.control)
        changed()

    def release(self, tell=True):
        was, self.control, self.asked = self.control, False, False
        if was:
            apps.window_cmd("release")
            if tell and self.box:
                self.say(t="control", on=False)
            changed()

    # ---- the picture
    def film(self, box):
        """A new picture when something moved and the helper has got the last ones. Slow lines get smaller pictures."""
        last, q, scale, size = b"", 60, 1.0, None
        while not self.over.is_set() and self.box is box:
            t = time.time()
            if not self.room_free.acquire(timeout=1):
                continue
            waited = time.time() - t
            q = max(30, q - 6) if waited > 0.6 else min(72, q + 1)
            try:
                if locked():
                    self.say(t="locked")
                    while locked() and not self.over.is_set():
                        time.sleep(1)
                    last = b""
                pic = b""
                while not self.over.is_set() and self.box is box:
                    raw = shoot(scale)
                    h = hashlib.blake2b(raw, digest_size=16).digest()
                    if raw and h != last:
                        pic = jpeg(raw, q)
                        if len(pic) > 850_000:
                            scale = max(0.4, scale * 0.8)
                            continue
                        last = h
                        break
                    time.sleep(0.12)
                if not pic:
                    break
                self.send(b"F", bytes(pic))
                self.frames += 1
            except Exception as e:
                if not self.over.is_set() and self.box is box:
                    print(f"help: {type(e).__name__}: {e}", flush=True)
                    time.sleep(1)
                    self.room_free.release()
            time.sleep(max(0, 0.1 - (time.time() - t)))

def shoot(scale=1.0):
    """The screen as plain pixels (PPM). Debian builds grim without JPEG, so the packing happens in jpeg()."""
    if store.DEV:
        f = os.environ.get("DOODLE_HELP_PICTURE")
        return open(f, "rb").read() + os.urandom(8) if f else b""
    return subprocess.run(["grim", "-c", "-t", "ppm", *(["-s", f"{scale:.2f}"] if scale < 1 else []), "-"], capture_output=True, timeout=10, check=False).stdout

def jpeg(raw, q):
    if store.DEV:
        return raw
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf, GLib
    _p6, size, _max, px = raw.split(b"\n", 3)
    w, h = map(int, size.split())
    return GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(px), GdkPixbuf.Colorspace.RGB, False, 8, w, h, w * 3).save_to_bufferv("jpeg", ["quality"], [str(int(q))])[1]

_lockstate = {"at": 0, "on": False}

def _my_gtklock_running():
    me = os.getuid()
    r = subprocess.run(["pidof", "gtklock"], capture_output=True, text=True, check=False)
    for p in r.stdout.split():
        try:
            if p.isdigit() and os.stat(f"/proc/{p}").st_uid == me:
                return True
        except OSError:
            continue
    return False

def locked():
    if store.DEV:
        return False
    if time.time() - _lockstate["at"] > 1:
        _lockstate.update(at=time.time(), on=_my_gtklock_running())
    return _lockstate["on"]

def notice(title, body):
    if store.DEV:
        store.broadcast({"type": "toast", "text": f"{title}. {body}"})
    else:
        subprocess.Popen(["notify-send", "-a", "Remote help", "-i", "dialog-information", title, body])

def changed():
    store.broadcast({"type": "help", "help": state()})
    hooks["status"]()

# ---------------------------------------------------------------- start and stop
def start(_b=None):
    global _s
    with _lock:
        if _s:
            return state()
        _last["error"] = ""
        s = Session()
    s.open()
    with _lock:
        _s = s
    changed()
    threading.Thread(target=watch, args=(s,), daemon=True).start()
    return state()

def watch(s):
    """A code nobody uses ends after 15 minutes."""
    while not s.over.wait(5):
        if s.state == "waiting" and time.time() - s.since > 900:
            _last["error"] = "Nobody used the code for 15 minutes, so it ended."
            break
        if s.state != "waiting":
            s.since = time.time()
    else:
        return                                               # ended already
    finish(s)

def finish(s, why=""):
    global _s
    s.over.set()
    s.release(False)
    s.box = None                                             # not one more picture leaves, however slowly the line closes
    threading.Thread(target=hang_up, args=(s.ws,), daemon=True).start()
    with _lock:
        if _s is not s:
            return
        _s = None
    if why:
        _last["error"] = why
    if s.state == "watching":
        notice("Remote help ended", "Nobody can see your screen any more.")
    changed()

def hang_up(ws):
    try:
        ws.close()
    except Exception:
        pass

def stop(_b=None):
    if _s:
        finish(_s)
    return state()

def state(_q=None):
    s = _s
    return {"on": bool(s), "state": s.state if s else "off", "code": f"{s.room[:3]} {s.room[3:]}" if s else None, "secret": f"{s.secret[:4]}-{s.secret[4:]}" if s else None, "control": bool(s and s.control), "asked": bool(s and s.asked),
            "cloud": bool(cloud.server()), "page": cloud.server() + "/help" if cloud.server() else None, "error": _last["error"]}

def act(a, b):
    if a == "allow":
        if _s:
            _s.allow(bool(b.get("yes")))
        return state()
    if a == "take":
        if _s:
            _s.release()
        return state()
    fn = {"start": start, "stop": stop}.get(a)
    if not fn:
        raise ValueError("Unknown")
    return fn(b)

SECTION = {"help": (state, act)}
