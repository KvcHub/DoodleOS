"""What Doodle Phone Connect does on top of the link in phone.py: text messages, calls, the phone's photos and files, its screen on
this computer, photos that copy themselves, locking when you walk away, and what the phone may do here (volume, lock, screenshot,
commands you made, this computer's files, a question for the AI).

Both sides can ask each other something: {"type": "doodle.ask", "body": {"n", "what", …}} gets {"type": "doodle.answer", "body": {"n", "ok", "data" or "error"}}.
What a phone may ask for here is in SERVE, each with the switch in Settings › Phone that allows it. Nothing that shows or changes
this computer works while its screen is locked."""
import functools
import json
import os
import queue
import re
import shutil
import socket
import struct
import subprocess
import tempfile
import threading
import time
import uuid
from pathlib import Path

import phone
import phonepush
import phonerelay
import phoneweb
import store
import tunnel

_wait, _info, _screen, _since = {}, {}, {}, {}
hooks = {"status": lambda: {}, "power": lambda a: None, "volume": lambda p: None, "brightness": lambda p: None, "shot": lambda: None, "ai": lambda text, say: None}

# ---------------------------------------------------------------- asking the phone
def ask(i, what, t=15, **body):
    x = phone._need(i)
    n, q = uuid.uuid4().hex[:12], queue.Queue(1)
    _wait[n] = (x, q)
    try:
        x.send("ask", {"n": n, "what": what, **body})
        end = time.time() + t
        while True:
            try:
                a = q.get(timeout=0.5)
                break
            except queue.Empty:
                if x.dead.is_set():
                    raise ValueError("The phone went away.")
                if time.time() > end:
                    raise ValueError("The phone didn't answer. Unlock it and try again.")
    except OSError:
        raise ValueError("The phone went away.")
    finally:
        _wait.pop(n, None)
    if not a.get("ok"):
        raise ValueError(str(a.get("error") or "The phone couldn't do that.")[:300])
    return a.get("data")

def _text(v, most=200):
    return re.sub(r"[\x00-\x08\x0b-\x1f]", "", str(v if v is not None else ""))[:most]

def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0

def _rows(l, most, **kinds):
    """Only what's expected, in the size that's expected: a phone's answer ends up in a page here."""
    return [{k: f(r.get(k)) for k, f in kinds.items()} for r in (l if isinstance(l, list) else [])[:most] if isinstance(r, dict)]

T = lambda n: functools.partial(_text, most=n)
PIC = lambda v: v if isinstance(v, str) and len(v) < 200_000 and re.fullmatch(r"[A-Za-z0-9+/=]*", v) else ""

def threads(b):
    return {"threads": _rows(ask(b.get("id"), "sms.threads"), 200, id=T(40), name=T(80), number=T(40), text=T(300), at=_int, unread=_int)}

def messages(b):
    return {"messages": _rows(ask(b.get("id"), "sms.messages", thread=_text(b.get("thread"), 40)), 300, text=T(4000), at=_int, me=bool)}

def text(b):
    to, t = _text(b.get("to"), 40), str(b.get("text") or "").strip()
    if not re.fullmatch(r"\+?[\d\s()./-]{3,30}|\d{2,8}", to):
        raise ValueError("That isn't a phone number.")
    if not t:
        raise ValueError("Type a message first.")
    ask(b.get("id"), "sms.send", 30, to=to, text=t[:2000])
    return {"ok": True}

def contacts(b):
    return {"contacts": _rows(ask(b.get("id"), "contacts", q=_text(b.get("q"), 60)), 30, name=T(80), number=T(40))}

def call(b):
    how = b.get("how")
    if how == "dial":
        if not re.fullmatch(r"\+?[\d\s()./#*-]{2,30}", str(b.get("to") or "")):
            raise ValueError("That isn't a phone number.")
        ask(b.get("id"), "call.dial", to=str(b["to"]))
    elif how in ("answer", "end"):
        ask(b.get("id"), "call." + how)
    else:
        raise ValueError("Unknown")
    return {"ok": True}

def photos(b):
    return {"photos": _rows(ask(b.get("id"), "photos", 30, before=_int(b.get("before"))), 60, id=T(60), name=T(120), at=_int, size=_int, video=bool, thumb=PIC)}

def folder(b):
    d = ask(b.get("id"), "files.list", 30, path=_text(b.get("path"), 1000))
    return {"path": _text(d.get("path"), 1000), "up": d.get("up") if isinstance(d.get("up"), str) else None, "items": _rows(d.get("items"), 2000, name=T(255), path=T(1000), folder=bool, size=_int, at=_int)}

def get(b):
    """A photo or a file from the phone: it comes like any other file, into Downloads."""
    ask(b.get("id"), "files.get", path=_text(b.get("path"), 1000), photo=_text(b.get("photo"), 60))
    return {"ok": True}

def snap(b):
    """Opens the phone's camera; the picture somebody takes lands in Downloads."""
    ask(b.get("id"), "photo.take")
    return {"ok": True}

def switch(b):
    k, v = b.get("key"), b.get("value")
    if k == "volume":
        ask(b.get("id"), "volume", level=max(0, min(100, _int(v))))
    elif k in ("quiet", "torch"):
        ask(b.get("id"), k, on=bool(v))
    else:
        raise ValueError("Unknown")
    return {"ok": True}

# ---------------------------------------------------------------- the phone's screen on this computer
def mirror(b):
    x = phone._need(b.get("id"))
    if b.get("on"):
        _screen.pop(x.id, None)
        ask(x.id, "screen.start", 60)                         # the phone asks its owner first, every time
    else:
        s = _screen.pop(x.id, None)
        if s:
            s["stop"].set()
        if not x.dead.is_set():
            ask(x.id, "screen.stop")
    return {"ok": True}

def _watch(x, p):
    """Pictures, one after the other: four bytes of length, then a JPEG. Only the newest is kept."""
    s = _screen[x.id] = {"cond": threading.Condition(), "n": 0, "jpeg": b"", "stop": threading.Event()}
    phone.changed()
    class Out:
        """What _fetch writes into; puts the pictures together again."""
        buf = bytearray()
        def write(self, d):
            if s["stop"].is_set():
                raise OSError("stopped")
            self.buf += d
            while len(self.buf) >= 4:
                n = struct.unpack(">I", self.buf[:4])[0]
                if not 100 < n < 8 << 20:
                    raise OSError("not a picture")
                if len(self.buf) < 4 + n:
                    return
                j = bytes(self.buf[4:4 + n])
                del self.buf[:4 + n]
                if j.startswith(b"\xff\xd8"):
                    with s["cond"]:
                        s["jpeg"], s["n"] = j, s["n"] + 1
                        s["cond"].notify_all()
    try:
        phone._fetch(x, p, Out(), 1 << 50)
    except (OSError, ValueError, KeyError) as e:
        print(f"phone: the screen stopped ({e})", flush=True)
    s["stop"].set()
    with s["cond"]:
        s["cond"].notify_all()
    if _screen.get(x.id) is s:
        _screen.pop(x.id)
    phone.changed()

def frame(q):
    """The next picture after number `n`; waits for it up to two seconds."""
    i, n = str(q.get("id", "")), _int(q.get("n"))
    end = time.time() + 2
    while time.time() < end:
        s = _screen.get(i)
        if not s:
            time.sleep(0.1)
            continue
        with s["cond"]:
            if s["n"] <= n and not s["stop"].is_set():
                s["cond"].wait(max(0.05, end - time.time()))
            if s["n"] > n:
                return s["jpeg"], "image/jpeg", {"X-Number": str(s["n"])}
    raise ValueError("No picture.")

# ---------------------------------------------------------------- what the phone may ask here
def _home(p):
    """A path inside the home folder, without hidden parts, also after following links."""
    home = store.HOME.resolve()
    f = (home / str(p or "").lstrip("/")).resolve()
    if f != home and home not in f.parents or any(c.startswith(".") for c in f.relative_to(home).parts):
        raise ValueError("That folder isn't shared.")
    return f, home

def _pc_files(_x, b):
    d, home = _home(b.get("path"))
    if not d.is_dir():
        raise ValueError("That folder isn't there.")
    out = []
    for f in sorted(d.iterdir(), key=lambda f: f.name.lower()):
        try:
            st = f.stat()
            _home(f.relative_to(home))
        except (OSError, ValueError):
            continue
        if not f.name.startswith(".") and (f.is_dir() or f.is_file()):
            out.append({"name": f.name, "path": str(f.relative_to(home)), "folder": f.is_dir(), "size": st.st_size, "at": int(st.st_mtime)})
    return {"path": str(d.relative_to(home)) if d != home else "", "items": out[:2000]}

def _pc_get(x, b):
    f, _h = _home(b.get("path"))
    if not f.is_file():
        raise ValueError("That file isn't there.")
    phone.send_files([str(f)], x.id)

def commands():
    return [{"id": c["id"], "name": c["name"], "run": c["run"]} for c in store.get("phone").get("commands", []) if isinstance(c, dict) and c.get("id") and c.get("run")]

def _pc_run(_x, b):
    c = next((c for c in commands() if c["id"] == b.get("id")), None)
    if not c:
        raise ValueError("That command isn't there any more.")
    if not store.DEV:
        subprocess.Popen(["sh", "-c", c["run"]], start_new_session=True, cwd=store.HOME, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    phone._say(f"{_x.info['name']} started “{c['name']}”")

def _pc_set(_x, b):
    if "volume" in b:
        hooks["volume"](max(0, min(100, _int(b["volume"]))))
    if "brightness" in b:
        hooks["brightness"](max(1, min(100, _int(b["brightness"]))))

def _pc_do(_x, b):
    if b.get("do") not in ("lock", "sleep"):
        raise ValueError("Unknown")
    threading.Timer(0.3, hooks["power"], [b["do"]]).start()   # the answer gets out first

def _pc_shot(x, _b):
    f = hooks["shot"]()
    if not f:
        raise ValueError("The screenshot didn't work.")
    phone.send_files([str(f)], x.id)

_asking = threading.Semaphore(1)

def _pc_ai(x, b):
    """The question is answered by the model on this computer. Only words: from the phone it can't change anything here."""
    t = str(b.get("text") or "").strip()[:4000]
    if not t:
        raise ValueError("Type a question first.")
    if not _asking.acquire(blocking=False):
        raise ValueError("It's still busy with the last question.")
    try:
        return {"text": hooks["ai"](t, lambda piece: x.send("event", {"what": "ai", "n": b.get("n"), "t": piece}))}
    finally:
        _asking.release()

def _pc_info(x, _b):
    s = hooks["status"]()
    f = shutil.disk_usage(store.HOME)
    return {"name": phone.name(), "volume": round(min(1, s.get("volume") or 0) * 100), "muted": s.get("muted"), "brightness": s.get("brightness"), "battery": s.get("battery"), "locked": _locked(), "free": f.free, "size": f.total,
            "commands": [{"id": c["id"], "name": c["name"]} for c in commands()] if phone.want("control") else [], "may": {k: phone.want(k) for k in phone.SWITCHES}}

def _have(x, b):
    """Which of these photos aren't here yet? So nothing is copied twice, also after the app was installed again."""
    d = phone.photo_folder(x)
    here = {(f.name, f.stat().st_size) for f in d.iterdir() if f.is_file()}
    return {"want": [str(p.get("n")) for p in (b.get("photos") or [])[:2000] if isinstance(p, dict) and (phone.free_name(Path("/nonexistent"), p.get("name", "")).name, _int(p.get("size"))) not in here]}

def _pc_webcam(_x, b):
    """The phone becomes this computer's webcam: it gets the address of the camera page to open in its browser."""
    import time
    import camera
    if b.get("off"):
        camera.stop()
        return {}
    camera.act("set", {"source": "phone"})
    camera.start()
    for _ in range(40):
        st = camera.state()
        if st.get("link") or st.get("error"):
            break
        time.sleep(0.25)
    if not st.get("link"):
        raise ValueError(st.get("error") or "The camera didn't start on the computer.")
    return {"link": st["link"]}

def _pickup():
    import pickup
    return pickup

# what: (function, the switch that allows it, also while the screen is locked?)
SERVE = {"info": (_pc_info, None, True), "set": (_pc_set, "control", False), "do": (_pc_do, "control", True), "shot": (_pc_shot, "control", False), "run": (_pc_run, "control", False),
         "files": (_pc_files, "browse", False), "get": (_pc_get, "browse", False), "ai": (_pc_ai, "ai", False), "photos.have": (_have, "photos", True), "webcam": (_pc_webcam, "control", False),
         "now": (lambda _x, _b: {"item": _pickup().now(True)}, "pickup", False), "now.get": (lambda x, b: _pickup().give(x, b), "pickup", False)}

def _locked():
    import help as remote
    return remote.locked()

_slots = threading.Semaphore(6)

def _serve(x, b):
    n, what = _text(b.get("n"), 40), b.get("what")
    out = {"n": n, "ok": True}
    with _slots:
        try:
            if what not in SERVE:
                raise ValueError("This computer doesn't know that yet. Update DoodleOS.")
            fn, key, always = SERVE[what]
            if key and not phone.want(key):
                raise ValueError("That's switched off on the computer (Settings › Phone).")
            if not always and _locked():
                raise ValueError("Unlock the computer first.")
            out["data"] = fn(x, b)
        except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as e:
            out.update(ok=False, error=str(e) if isinstance(e, ValueError) else "That didn't work.")
        except Exception as e:                                # noqa: BLE001  a phone's odd question mustn't end a thread silently
            print(f"phone: {what}: {type(e).__name__}: {e}", flush=True)
            out.update(ok=False, error="That didn't work.")
    try:
        x.send("answer", out)
    except OSError:
        pass

# ---------------------------------------------------------------- from phone.py
def got(x, kind, b, p):
    if kind == "push" and x.info["os"] == "web":
        return phonepush.keep(x, b)
    if kind == "answer":
        w = _wait.get(str(b.get("n")))
        if w and w[0] is x:                                   # only the phone that was asked may answer
            try:
                w[1].put_nowait(b)
            except queue.Full:
                pass
    elif kind == "ask":
        threading.Thread(target=_serve, args=(x, b), daemon=True).start()
    elif kind == "stream" and b.get("what") == "screen":
        if x.id not in _screen:
            threading.Thread(target=_watch, args=(x, p), daemon=True).start()
    elif kind == "event":
        w = b.get("what")
        if w == "info":
            keep = {"volume": _int, "quiet": bool, "torch": bool, "free": _int, "size": _int, "wifi": T(40), "signal": _int, "alarm": _int, "network": T(40)}
            _info[x.id] = {k: f(b[k]) for k, f in keep.items() if b.get(k) is not None}
            phone.changed()
        elif w == "sms" and phone.want("messages"):
            store.broadcast({"type": "phone-sms", "id": x.id, "thread": _text(b.get("thread"), 40)})

def hello(x):
    _since[x.id] = time.time()
    if x.info["os"] == "web":                                 # how to find this computer next time: here, and from anywhere else
        x.send("way", {"near": phoneweb.way(), "far": phonerelay.secret(x.id), "name": phone.name(), "push": phonepush.public()})

def left(x):
    _info.pop(x.id, None)
    s = _screen.pop(x.id, None)
    if s:
        s["stop"].set()
    if phone.want("walk") and x.info["os"] not in ("ios", "web") and time.time() - _since.get(x.id, time.time()) > 300:
        _later(60, _walked, x)

def _later(secs, fn, *a):
    t = threading.Timer(secs, fn, a)
    t.daemon = True                                           # DoodleOS can close meanwhile
    t.start()

def _online():
    """Is this computer itself still in a network? If not, the phone didn't walk away: the Wi-Fi did."""
    try:
        return bool(store.DEV or subprocess.run(["ip", "route", "show", "default"], capture_output=True, timeout=5, check=False).stdout.strip())
    except (OSError, subprocess.TimeoutExpired):
        return False

def _walked(x):
    if x.id not in phone._links and phone.paired(x.id) and phone.want("walk") and not _locked() and _online():
        hooks["power"]("lock")

def more(i):
    return {"info": _info.get(i), "screen": i in _screen}

# ---------------------------------------------------------------- adding a phone: one page, and one code for it
_qr = {"link": None, "svg": None}

def invite():
    """What Settings shows while a phone is being added: the page's address with the code after the #, as a QR code."""
    if time.time() >= phone._srv["until"]:
        return None
    code = phonerelay.code()
    link = f"{phoneweb.SITE}#{code}" if code else phoneweb.link()      # no cloud: the address of this computer instead
    if not link:
        return None
    if _qr["link"] != link:
        _qr.update(link=link, svg=tunnel.qr_svg_data_url(link))
    return {"code": code, "page": re.sub(r"^https?://|/$", "", phoneweb.SITE), "link": link, "qr": _qr["svg"], "error": phonerelay.error() if code else ""}

# ---------------------------------------------------------------- for the pages
def save_commands(b):
    l = []
    for c in (b.get("commands") or [])[:30]:
        n, r = _text(c.get("name"), 40).strip(), str(c.get("run") or "").strip()[:500]
        if not n or not r:
            raise ValueError("A command needs a name and what it runs.")
        l.append({"id": _text(c.get("id"), 12) if re.fullmatch(r"[0-9a-f]{12}", str(c.get("id"))) else uuid.uuid4().hex[:12], "name": n, "run": r})
    store.replace("phone", {**store.get("phone"), "commands": l})
    phone.changed()
    return {"commands": l}

ASKS = {"threads": threads, "messages": messages, "text": text, "contacts": contacts, "call": call, "photos": photos, "folder": folder, "get": get, "snap": snap, "switch": switch, "mirror": mirror}

def page_ask(b):
    w = b.get("what")
    if w not in ASKS:
        raise ValueError("Unknown")
    if w in ("threads", "messages", "text", "contacts", "call") and not phone.want("messages"):
        raise ValueError("Messages and calls are switched off in Settings › Phone.")
    return ASKS[w](b)

phone.hooks.update(got=got, hello=hello, left=left, state=more, invite=invite, calls=phonerelay._wake.set, nudge=phonepush.send)
GET = {"phone/commands": lambda q: {"commands": commands()}}
POST = {"phone/ask": page_ask, "phone/commands": save_commands}
RAW = {"phone/frame": frame}
