"""Doodle Phone Connect from anywhere: the same link as phoneweb.py, passed along by the DoodleOS cloud when the phone isn't in the
same network (or the network keeps devices apart, like in hotels and offices). The cloud only hands on locked bytes.

Adding a phone: Settings › Phone shows a code of 20 letters, also as a QR code: the page and, after the #, the code. Browsers never
send that part to a website. Both sides prove that they know the code (tunnel.py), so there's nothing to compare. It works once and
for as long as the page that adds a phone is open. After that every phone has a secret of its own for coming back, made here and
sent through the locked link. Removing the phone throws it away."""
import base64
import queue
import re
import threading
import time

import cloud
import phone
import phoneweb
import store
import tunnel

DOMAIN = "doodle-phone-relay"
MOST = 6                                                      # phones that are waited for
_wake = threading.Event()
_lock = threading.RLock()
_tuns = {}                                                    # "add" or a phone's id: {"code", "tun", "link"}
_keys = {}                                                    # code: what tunnel.py makes of it (takes a moment, so only once)
_add = {"code": "", "until": 0, "error": ""}

class _Pipe:
    """What a WebLink writes to: here the tunnel, there a WebRTC channel."""
    readyState, bufferedAmount = "open", 0                    # the tunnel waits by itself when the line is slow
    def __init__(self, tun):
        self.tun = tun
    def send(self, x):
        if self.tun.over.is_set() or not self.tun.box:
            raise OSError("the phone went away")
        if isinstance(x, str):
            self.tun.send_json({"t": x})
        else:
            self.tun.send_bytes(x)

class FarLink(phoneweb.WebLink):
    far = True
    def __init__(self, tun, key):
        self.key, self.mark = key, tun.mark                   # mark: what both sides made this line from; the phone signs it
        self.begin(_Pipe(tun), "")
    def _do(self, f, *a):
        if self.dead.is_set():
            raise OSError("the phone doesn't answer")
        f(*a)
    def close(self):
        self.over()

def code():
    """The code for adding a phone, new each time the page is opened. None: there's no cloud to pass it on."""
    if not cloud.server():
        return None
    with _lock:
        if _add["until"] != phone._srv["until"]:
            _add.update(until=phone._srv["until"], code=tunnel.new_code20(), error="")
            _wake.set()
        return _add["code"]

def error():
    return _add["error"]

def _pair_keys(c):
    if c not in _keys:
        if len(_keys) > 30:
            _keys.clear()
        _keys[c] = tunnel.derive_pairing_keys(c, DOMAIN)
    return _keys[c]

def secret(i):
    """A phone's own secret for coming back. Made when it's added."""
    with phone._lock:
        s = phone._state()
        p = s["phones"].get(i)
        if not p or not cloud.server() or not phone.want("away"):
            return ""
        if not p.get("far"):
            p["far"] = tunnel.new_code20()
            phone._save(s)
            _wake.set()
        return p["far"]

def _wanted():
    """Who may call: the phone that's being added, and the ones that were."""
    out = {}
    if not cloud.server():
        return out
    if time.time() < phone._srv["until"] and _add["code"] and _add["until"] == phone._srv["until"]:
        out["add"] = _add["code"]
    if store.get("phone")["on"] and phone.want("away"):
        for i, p in list(phone.paired().items())[:MOST]:
            if p.get("far"):
                out[i] = p["far"]
    return out

def _drop(k):
    with _lock:
        x = _tuns.pop(k, None)
    if x:
        if x.get("link"):
            x["link"].close()
        x["tun"].close()

def _call(k, c):
    channel, psk = _pair_keys(c)
    me = {"code": c, "tun": None, "link": None}
    def ready(t):
        if me["link"]:
            me["link"].close()
        l = me["link"] = FarLink(t, k)
        try:
            phoneweb._incoming(l)
        finally:
            if me["link"] is l:
                me["link"] = None
    def said(_t, m):
        if me["link"] and isinstance(m.get("t"), str):
            me["link"].heard(m["t"])
    def bytes_(_t, b):
        if me["link"]:
            me["link"].heard(b)
    def left(_t=None, _why=""):
        if me["link"]:
            me["link"].close()
    def closed(_t, _why):
        left()
        with _lock:
            if _tuns.get(k) is me:
                _tuns.pop(k)
        _wake.set()
    me["tun"] = tunnel.TunnelSession(ws_url=re.sub(r"^http", "ws", cloud.server()) + f"/v1/phone/{channel}", role="computer", peer_role="phone", first_role="computer", psk=psk, domain=DOMAIN,
                                     persist_when_peer_leaves=True, on_ready=ready, on_json=said, on_binary=bytes_, on_peer_left=left, on_close=closed)
    with _lock:
        _tuns[k] = me
    try:
        me["tun"].connect_async()
    except ValueError:
        with _lock:
            if _tuns.get(k) is me:
                _tuns.pop(k)
        raise

def watcher():
    """Keeps a line to the cloud open for each phone that may call. A line that waits costs nothing."""
    pause = 4
    while True:
        _wake.clear()
        want, ok = _wanted(), True
        for k, x in list(_tuns.items()):                      # a phone that was just added stays on its line until it changes over by itself
            if want.get(k) != x["code"] and not (k == "add" and k not in want and x["link"] and not x["link"].dead.is_set() and phone.paired(getattr(x["link"], "id", ""))):
                _drop(k)
        for k, c in want.items():
            if k not in _tuns:
                try:
                    _call(k, c)
                    if k == "add" and _add["error"]:
                        _add["error"] = ""
                        phone.changed()
                except ValueError:
                    ok = False
                    if k == "add" and not _add["error"]:
                        _add["error"] = "This computer isn't online. Connect it to the internet first."
                        phone.changed()
        pause = 4 if ok else min(60, pause * 2)
        if ok:
            _wake.wait(25 if want else 60)
        else:                                                 # no internet: less and less often, but somebody who adds a phone doesn't wait for that
            end, soon = time.time() + pause, time.time() + 4
            while time.time() < end and not ("add" in _wanted() and ("add" not in want or time.time() > soon)):
                time.sleep(0.5)

def stop():
    for k in list(_tuns):
        _drop(k)
