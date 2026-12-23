"""One mouse and keyboard for two DoodleOS computers (Settings › One Mouse & Keyboard). Push the pointer off the edge of
this screen and it carries on over there, with the keyboard; come back the same way, or press Ctrl + Alt + Esc.

The computer that is reached ("Let another computer reach this one") shows a code for ten minutes. The other one types it
in once; then both keep a long secret of their own and the code is gone. Every connection proves that secret and is
encrypted with it, exactly like Sync (builds._Wire). Only the same network, nothing online. Here doodle-reach watches the
edge; there doodle-windows moves the pointer and presses the keys (the same way remote help does, after it's allowed)."""
import json
import os
import secrets
import socket
import socketserver
import subprocess
import threading
import time
import uuid

import apps
import builds
import lan
import store

PORT = 17178
CODE_FOR = 600
_lock = threading.RLock()
_pair = {"code": None, "until": 0}
_srv = {"s": None, "ad": None}
_out = {"proc": None, "wire": None, "sock": None, "x": 0.0, "y": 0.0, "w": 1920, "h": 1080, "peer": None, "down": set(), "error": ""}

def _cfg():
    return store.get("reach")

def _layout():
    """The other screens together, in points: the box around all of them."""
    import capture
    w = h = 0
    for o in capture.outputs():
        m = next((m for m in o.get("modes", []) if m.get("current")), None)
        if not m:
            continue
        s = float(o.get("scale") or 1)
        p = o.get("position") or {"x": 0, "y": 0}
        tw, th = (m["height"], m["width"]) if str(o.get("transform", "normal")) in ("90", "270", "flipped-90", "flipped-270") else (m["width"], m["height"])
        w, h = max(w, p["x"] + round(tw / s)), max(h, p["y"] + round(th / s))
    return (w or 1920, h or 1080)

# ---------------------------------------------------------------- the reached computer
def _do(e, wh):
    w, h = wh
    if "go" in e:
        x = 1 if e.get("from") == "left" else w - 2
        apps.window_cmd(f"pointer {int(x * 65535 / w)} {int(float(e['go']) * 65535)}")
    elif "m" in e:
        apps.window_cmd(f"nudge {float(e['m'][0]):.2f} {float(e['m'][1]):.2f}")
    elif "b" in e:
        apps.window_cmd(f"button {int(e['b'][0])} {1 if e['b'][1] else 0}")
    elif "s" in e:
        apps.window_cmd(f"scroll {int(round(float(e['s'][0])))} {int(round(float(e['s'][1])))}")
    elif "k" in e:
        apps.window_cmd(f"key {int(e['k'][0])} {1 if e['k'][1] else 0}")
    elif "release" in e:
        apps.window_cmd("release")

class _In(socketserver.BaseRequestHandler):
    def handle(self):
        s = self.request
        s.settimeout(30)
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        try:
            hello = json.loads(builds._exact(s, int.from_bytes(builds._exact(s, 2), "big")))
            salt = bytes.fromhex(str(hello.get("salt", "")))[:32]
            if len(salt) < 16:
                return
            if hello.get("pair"):
                with _lock:
                    code = _pair["code"] if time.time() < _pair["until"] else None
                if not code:
                    return
                w = builds._Wire(s, code, salt, False)
                them = w.hear()                                       # fails unless they typed the same code
                secret, pid = secrets.token_hex(32), uuid.uuid4().hex[:12]
                with _lock:
                    _pair.update(code=None, until=0)
                    peers = [p for p in _cfg()["in"] if p["name"] != them.get("name")][:7]
                    # Showing a code means "let it reach this one": that stays on (Settings can turn it off)
                    store.update("reach", {"allow": True, "in": peers + [{"id": pid, "name": str(them.get("name", "A computer"))[:60], "secret": secret, "at": time.time()}]})
                w.say({"id": pid, "secret": secret, "name": lan.name()})
                store.broadcast({"type": "reach"})
                return
            p = next((p for p in _cfg()["in"] if p["id"] == hello.get("id")), None)
            if not p or not _cfg()["allow"]:
                return
            w = builds._Wire(s, p["secret"], salt, False)
            if w.hear().get("hi") != "reach":
                return
            wh = _layout()
            w.say({"ok": True, "w": wh[0], "h": wh[1]})
            s.settimeout(None)
            try:
                while True:
                    _do(w.hear(), wh)
            finally:
                apps.window_cmd("release")                          # no key stays pressed down when the link goes
        except (OSError, ValueError, KeyError, TypeError):
            pass

def serve():
    """Listens while "Let another computer reach this one" is on, and says so in the network (mDNS)."""
    with _lock:
        on = _cfg()["allow"] or time.time() < _pair["until"]
        if on and not _srv["s"]:
            try:
                s = builds._Tcp(("0.0.0.0", PORT), _In)
            except OSError:
                return
            threading.Thread(target=s.serve_forever, daemon=True).start()
            _srv.update(s=s, ad=lan.publish("doodle-reach", PORT))
        elif not on and _srv["s"]:
            _srv["s"].shutdown()
            _srv["s"].server_close()
            if _srv["ad"]:
                _srv["ad"].terminate()
            _srv.update(s=None, ad=None)

# ---------------------------------------------------------------- this computer's mouse goes over
def _connect(p, hello):
    s = socket.create_connection((p["address"], PORT), timeout=6)
    s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    salt = os.urandom(16)
    h = json.dumps({**hello, "salt": salt.hex()}).encode()
    s.sendall(len(h).to_bytes(2, "big") + h)
    return s, salt

def pair(b):
    """Here: the code the other computer shows. It must be in the same network."""
    code = "".join(c for c in str(b.get("code", "")).upper() if c in builds.LETTERS)
    if len(code) != 12:
        raise ValueError("The code has 12 letters and numbers.")
    found = [c for c in lan.browse("doodle-reach")] if not b.get("address") else [{"name": "", "address": str(b["address"])}]
    if not found:
        raise ValueError("No computer is waiting. On the other one, open Settings › One Mouse & Keyboard and choose “Show a code”.")
    for c in found:
        try:
            s, salt = _connect(c, {"pair": True})
            w = builds._Wire(s, code, salt, True)
            w.say({"name": lan.name()})
            got = w.hear()
            s.close()
        except (OSError, ValueError):
            continue
        peer = {"id": got["id"], "secret": got["secret"], "name": str(got.get("name", c["name"]))[:60], "address": c["address"]}
        store.update("reach", {"out": peer, "on": True})
        start()
        return state()
    raise ValueError("That code didn't work. Check it, and that the other computer still shows it.")

def _send(e):
    w = _out["wire"]
    if not w:
        return False
    try:
        w.say(e)
        return True
    except OSError:
        _drop("The other computer went away.")
        return False

def _drop(why=""):
    for k in ("sock",):
        try:
            _out[k] and _out[k].close()
        except OSError:
            pass
    _out.update(wire=None, sock=None, error=why)
    _back()

def _back():
    p = _out["proc"]
    if p and p.poll() is None:
        try:
            p.stdin.write(b"back\n")
            p.stdin.flush()
        except OSError:
            pass
    _out["down"].clear()

def _over(y):
    """The pointer went off the edge: link up (or keep the link) and put it at the near edge over there."""
    p = _cfg()["out"]
    if not p:
        return _back()
    if not _out["wire"]:
        try:
            s, salt = _connect(p, {"id": p["id"]})
        except OSError:
            found = [c for c in lan.browse("doodle-reach") if c["name"] == p["name"]]
            if not found:
                _out["error"] = f"{p['name']} isn't reachable. Is it on, in the same network, with “Let another computer reach this one” on?"
                return _back()
            store.update("reach", {"out": {**p, "address": found[0]["address"]}})
            p = _cfg()["out"]
            try:
                s, salt = _connect(p, {"id": p["id"]})
            except OSError as e:
                _out["error"] = str(e)
                return _back()
        try:
            w = builds._Wire(s, p["secret"], salt, True)
            w.say({"hi": "reach"})
            got = w.hear()
            s.settimeout(None)
        except (OSError, ValueError):
            _out["error"] = f"{p['name']} doesn't know this computer any more. Connect them again."
            s.close()
            return _back()
        _out.update(wire=w, sock=s, w=float(got.get("w", 1920)), h=float(got.get("h", 1080)), error="")
    edge = _cfg()["edge"]
    _out["x"] = 1.0 if edge == "right" else _out["w"] - 2
    _out["y"] = y * _out["h"]
    _send({"go": y, "from": "left" if edge == "right" else "right"})

def _event(e):
    if "go" in e:
        return _over(float(e["go"]))
    if "m" in e:
        dx, dy = float(e["m"][0]), float(e["m"][1])
        x = _out["x"] + dx
        edge = _cfg()["edge"]
        if (edge == "right" and x < 0) or (edge == "left" and x > _out["w"] - 1):
            _send({"release": True})
            return _back()
        _out["x"], _out["y"] = max(0.0, min(x, _out["w"] - 1)), max(0.0, min(_out["y"] + dy, _out["h"] - 1))
    if "k" in e:
        code, down = int(e["k"][0]), e["k"][1]
        (_out["down"].add if down else _out["down"].discard)(code)
        if code == 1 and down and _out["down"] & {29, 97} and _out["down"] & {56, 100}:      # Ctrl + Alt + Esc: back here
            _send({"k": [1, 0]})
            _send({"release": True})
            return _back()
    _send(e)

def _run():
    edge = _cfg()["edge"]
    try:
        p = subprocess.Popen(["doodle-reach", edge], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(store.DATA / "reach.log", "wb"), start_new_session=True)
    except OSError as e:
        _out["error"] = str(e)
        return
    _out["proc"] = p
    for line in p.stdout:
        try:
            _event(json.loads(line))
        except (ValueError, KeyError, TypeError, IndexError):
            continue
    if _out["proc"] is p:
        _out["proc"] = None

def start():
    with _lock:
        if store.DEV or not _cfg()["on"] or not _cfg()["out"] or (_out["proc"] and _out["proc"].poll() is None):
            return
        threading.Thread(target=_run, daemon=True).start()

def stop():
    with _lock:
        p = _out["proc"]
        _out["proc"] = None
        if p and p.poll() is None:
            try:
                p.stdin.write(b"quit\n")
                p.stdin.flush()
                p.wait(3)
            except (OSError, subprocess.TimeoutExpired):
                p.kill()
        _drop()

def watcher():
    """At login: listen if this one may be reached, and watch the edge if this one reaches another."""
    time.sleep(8)
    serve()
    start()
    while True:
        time.sleep(30)
        with _lock:
            if _pair["until"] and time.time() > _pair["until"]:
                _pair.update(code=None, until=0)
                store.broadcast({"type": "reach"})
        serve()
        start()

# ---------------------------------------------------------------- Settings
def state(_q=None):
    c = _cfg()
    return {"on": c["on"], "edge": c["edge"], "allow": c["allow"], "out": {"name": c["out"]["name"]} if c["out"] else None,
            "in": [{"id": p["id"], "name": p["name"]} for p in c["in"]], "code": _pair["code"] if time.time() < _pair["until"] else None,
            "code_left": max(0, int(_pair["until"] - time.time())), "error": _out["error"], "running": bool(_out["proc"])}

def act(a, b):
    import phone
    if a == "show_code":
        phone._door("reach")
        with _lock:
            _pair.update(code="".join(secrets.choice(builds.LETTERS) for _ in range(12)), until=time.time() + CODE_FOR)
        serve()
    elif a == "pair":
        return pair(b)
    elif a == "allow":
        if b.get("on"):
            phone._door("reach")
        store.update("reach", {"allow": bool(b.get("on"))})
        serve()
    elif a == "forget_in":
        store.update("reach", {"in": [p for p in _cfg()["in"] if p["id"] != b.get("id")]})
    elif a == "set":
        v = {}
        if b.get("edge") in ("left", "right"):
            v["edge"] = b["edge"]
        if "on" in b:
            v["on"] = bool(b["on"])
        store.update("reach", v)
        stop()
        start()
    elif a == "forget_out":
        stop()
        store.update("reach", {"out": None, "on": False})
    else:
        raise ValueError("unknown action")
    return state()

SECTION = {"reach": (state, act)}
