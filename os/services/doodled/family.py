"""Family, the desktop's side: what a child sees of their own limits, and where a parent sees and changes them.

The limits are kept and enforced by a system service (services/family). Here it's only asked, over a socket that knows who
is asking. Children on other computers are reached through locked letters (cloud.py). Their keys are kept on this computer and, locked
with the Doodle Account's own key, in the account: so every computer and browser signed in to it sees the same children."""
import base64
import hashlib
import json
import os
import re
import secrets
import socket
import subprocess
import threading
import time
from pathlib import Path

import cloud
import store
import system

SOCK = os.environ.get("DOODLE_FAMILY_SOCK", "/run/doodle-family.sock")
FILE = store.CONF / "family.json"
LETTERS = "ABCDEFGHJKMNPQRSTVWXYZ23456789"
hooks = {"open": lambda pane: None}
_lock = threading.RLock()
_fast, _wake, _seen = {"until": 0}, threading.Event(), {}

def talk(q, timeout=40):
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            s.connect(SOCK)
            s.sendall(json.dumps(q).encode() + b"\n")
            b = b""
            while not b.endswith(b"\n"):
                x = s.recv(65536)
                if not x:
                    break
                b += x
        r = json.loads(b)
    except (OSError, ValueError):
        raise ValueError("Family isn't running on this computer. Restart it, then try again.")
    if r.get("error"):
        raise ValueError(r["error"])
    return r

def _change(**q):
    """A change on this computer: doodle-admin asks for an administrator's password and passes it on."""
    if store.DEV:
        return talk(q)
    try:
        r = json.loads(system.admin("family", inp=json.dumps(q) + "\n"))
    except (system.Fail, ValueError) as e:
        raise ValueError(str(e) or "That didn't work.")
    if r.get("error"):
        raise ValueError(r["error"])
    return r

# ---------------------------------------------------------------- children on other computers
def _keys(code):
    c = re.sub(r"[^A-Z0-9]", "", code.upper())
    k = hashlib.scrypt(c.encode(), salt=b"doodle-family", n=2**14, r=8, p=1, dklen=48)
    return k[:16].hex(), k[16:]

def _far():
    try:
        return json.loads(FILE.read_text())
    except (OSError, ValueError):
        return []

def _save(l):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_suffix(".tmp")
    with os.fdopen(os.open(tmp, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "w") as f:
        json.dump(l, f)
    os.replace(tmp, FILE)

# ---------------------------------------------------------------- the account's list of children's computers
_ring = {"at": 0}

def _master():
    m = cloud.me() or {}
    return base64.b64decode(m["key"]) if m.get("key") else None

def _device():
    """This computer, for the account's list: its name and, when Remote Lock is on, its lock code (so a browser signed in to
    the account can lock it without typing the code)."""
    try:
        mid = Path("/etc/machine-id").read_text().strip()
    except OSError:
        mid = socket.gethostname()
    rl = store.get("remote_lock") or {}
    name = subprocess.run(["hostnamectl", "--pretty"], capture_output=True, text=True, check=False).stdout.strip() if not store.DEV else ""
    return hashlib.sha256(f"doodle-device|{mid}".encode()).hexdigest()[:16], {"name": name or socket.gethostname().split(".")[0], "lock": rl.get("code", "") if rl.get("on") else "", "at": int(time.time())}

def ring_sync(push=False):
    """Both ways: what the account knows comes here, what's only here goes up. A computer taken off the list anywhere goes everywhere."""
    key = _master()
    if not key or not cloud.server():
        return
    with _lock:
        got = cloud.call("GET", "/family/ring").get("data")
        ring = cloud.unlock(key, got, "family-ring") if got else {}
        gone = set(ring.get("gone", []))
        here = [x for x in _far() if x["box"] not in gone]
        mine = {x["box"] for x in here}
        add = [{"box": b["box"], "key": b["key"], "made": b.get("made", 0), "after": 0, "seen": 0, "state": None} for b in ring.get("boxes", []) if b["box"] not in mine and b["box"] not in gone]
        if add or len(here) != len(_far()):
            _save(here + add)
        want = sorted({x["box"]: x for x in [*ring.get("boxes", []), *({"box": y["box"], "key": y["key"], "made": y["made"]} for y in here)] if x["box"] not in gone}.values(), key=lambda x: x["made"])
        devs = dict(ring.get("devices", {}))
        did, dev = _device()
        old = devs.get(did, {})
        if old.get("name") != dev["name"] or old.get("lock") != dev["lock"] or time.time() - old.get("at", 0) > 86400:
            devs[did] = dev
        devs = dict(sorted(devs.items(), key=lambda kv: -kv[1].get("at", 0))[:20])
        new = {"boxes": [{"box": x["box"], "key": x["key"], "made": x["made"]} for x in want], "gone": sorted(gone)[-200:], "devices": devs}
        if push or new != {k: ring.get(k) for k in ("boxes", "gone", "devices")}:
            cloud.call("PUT", "/family/ring", {"data": cloud.lock(key, new, "family-ring")})
        _ring["at"] = time.time()
        return bool(add)

def ring_soon():
    """Signed in, or Remote Lock changed: the account's list is brought up to date within seconds."""
    _ring["at"] = 0
    _wake.set()

def _ring_gone(box):
    key = _master()
    if not key:
        return
    try:
        got = cloud.call("GET", "/family/ring").get("data")
        ring = cloud.unlock(key, got, "family-ring") if got else {}
        ring["boxes"] = [x for x in ring.get("boxes", []) if x["box"] != box]
        ring["gone"] = sorted({*ring.get("gone", []), box})[-200:]
        cloud.call("PUT", "/family/ring", {"data": cloud.lock(key, ring, "family-ring")})
    except (cloud.Refused, cloud.Offline, ValueError):
        pass

def new_code(_b=None):
    """A letterbox for one child. The code carries the key, so it's only shown here and typed in there."""
    if not cloud.me():
        raise ValueError("Sign in to your Doodle Account first (Settings › Doodle Account).")
    with _lock:
        l = [x for x in _far() if x.get("state") or time.time() - x["made"] < 86400]       # codes nobody used go after a day
        c = "".join(secrets.choice(LETTERS) for _ in range(20))
        box, key = _keys(c)
        cloud.call("POST", "/box", {"id": box})
        _save(l + [{"box": box, "key": base64.b64encode(key).decode(), "made": int(time.time()), "after": 0, "seen": 0, "state": None}])
    _fast["until"] = time.time() + 900
    _wake.set()
    try:
        ring_sync(push=True)
    except (cloud.Refused, cloud.Offline, ValueError):
        pass
    return {**state(), "code": "-".join(c[i:i + 4] for i in range(0, 20, 4))}

def fetch(x):
    """New letters of one child. True when something changed."""
    key, new = base64.b64decode(x["key"]), False
    for l in cloud.call("GET", f"/box/{x['box']}/child?after={x['after']}", sign=False)["letters"]:
        x["after"] = max(x["after"], l["n"])
        new = True
        try:
            d = cloud.unlock(key, l["data"], "child")
        except ValueError:
            continue
        if d["at"] > x["seen"]:
            x.update(seen=d["at"], state=d["state"])
    return new

def _send(box, d):
    x = next((x for x in _far() if x["box"] == box), None)
    if not x:
        raise ValueError("That computer isn't on your list any more.")
    cloud.call("POST", f"/box/{box}/parent", {"data": cloud.lock(base64.b64decode(x["key"]), {"at": time.time(), **d}, "parent")}, sign=False)
    _fast["until"] = time.time() + 600                           # the answer comes back soon
    _wake.set()

def _open_asks():
    out = []
    for x in _far():
        for a in (x.get("state") or {}).get("asks", []):
            if a["state"] == "open":
                out.append((x["box"], x["state"]["name"], a))
    return out

def _question(a, who):
    return f"{who} asks for more time" if a["kind"] == "time" else f"{who} wants to use {a['name'] or 'an app'}"

def watcher():
    """A parent's computer looks for letters every five minutes, and every 15 seconds while the page is open or a code waits."""
    time.sleep(12 if not store.DEV else 1)
    while True:
        try:
            if cloud.server() and _master() and time.time() - _ring["at"] > 600:
                try:
                    ring_sync()
                except (cloud.Refused, cloud.Offline, ValueError):
                    _ring["at"] = time.time() - 480
            if _far() and cloud.server():
                for x in _far():
                    try:
                        ch = fetch(x)
                    except cloud.Refused as e:
                        if e.status == 404:
                            ch, x = True, {**x, "gone": True}
                        else:
                            continue
                    if ch:
                        with _lock:
                            _save([({**y, **{k: x[k] for k in ("after", "seen", "state")}} if y["box"] == x["box"] else y) for y in _far() if not (y["box"] == x["box"] and x.get("gone"))])
                        store.broadcast({"type": "family"})
                for box, who, a in _open_asks():
                    if a["id"] not in _seen:
                        _seen[a["id"]] = 1
                        threading.Thread(target=_notice, args=(_question(a, who),), daemon=True).start()
        except (cloud.Offline, OSError, ValueError, KeyError) as e:
            print(f"family: {type(e).__name__}", flush=True)
        _wake.wait(15 if time.time() < _fast["until"] else 300)
        _wake.clear()

def _notice(text, body="Click to answer"):
    if store.DEV:
        store.broadcast({"type": "toast", "text": text})
        return
    r = subprocess.run(["notify-send", "-a", "Family", "-i", "system-users", "-t", "0", "-A", "default=Answer", text, body], capture_output=True, text=True, check=False)
    if r.stdout.strip() == "default":
        hooks["open"]("family")

# ---------------------------------------------------------------- the child's own screen
WHY = {"time": "Today's screen time is used up.", "bed": "It's bedtime.", "pause": "A parent paused this computer."}

def _tell(n):
    k, act, title, body = n["kind"], None, "", ""
    if k == "over" and n.get("why") == "pause":
        title, body = "Paused", f"A parent paused this computer. It locks in {n['grace']} seconds."
    elif k == "soon":
        title, body, act = f"{n['minutes']} minute{'s' if n['minutes'] != 1 else ''} left", "Save what you’re doing.", ("time", None, None)
    elif k == "over":
        title, body, act = "Time’s up", f"{WHY[n['why']]} The screen locks in {n['grace']} seconds. Save your work.", ("time", None, None)
    elif k == "app":
        title, body = f"{n['name']} needs a parent’s OK", "A parent has turned it off." if n["blocked"] else "You’ll see the answer here."
        act = ("app", n["app"], n["name"])
    elif k == "note":
        title, body = "A message from a parent", n.get("text", "")
    elif k == "answer":
        what = "More time" if n["what"] == "time" else n["name"]
        title, body = (f"{what}: yes", f"{n['minutes']} more minutes." if n["what"] == "time" else "You can open it now.") if n["yes"] else (f"{what}: not now", "A parent said no this time.")
    if store.DEV:
        store.broadcast({"type": "toast", "text": f"{title}. {body}"})
        return
    r = subprocess.run(["notify-send", "-a", "Family", "-i", "system-users", "-u", "critical" if k in ("over",) else "normal", "-t", "40000", *(["-A", "default=Ask a parent"] if act else []), title, body + (" Click here to ask a parent." if act else "")], capture_output=True, text=True, check=False)
    if act and r.stdout.strip() == "default":
        talk({"do": "ask", **({"app": act[1], "name": act[2]} if act[0] == "app" else {})})

def child_watcher():
    """Shows what the service has to say. Only in a child's session; elsewhere it stops asking."""
    if store.DEV and not os.path.exists(SOCK):
        return
    time.sleep(5)
    after, first, mins = 0, True, None
    while True:
        try:
            m = talk({"do": "mine", "after": after}, 5)
        except ValueError:
            time.sleep(60)
            continue
        if not m.get("on"):
            time.sleep(30)
            continue
        after = m["n"]
        for n in [] if first else m["news"]:
            threading.Thread(target=_tell, args=(n,), daemon=True).start()
        first = False
        if m["left"] != mins:
            mins = m["left"]
            store.broadcast({"type": "family"})
        time.sleep(3)

# ---------------------------------------------------------------- Settings
def state(_q=None):
    srv = (cloud.server() or "").rstrip("/")
    out = {"admin": False, "mine": None, "children": [], "far": [], "user": (cloud.me() or {}).get("user"), "cloud": bool(srv), "page": f"{srv}/family/" if srv else "", "running": True}
    try:
        out["children"] = talk({"do": "children"}, 10)["children"]
        out["admin"] = True
    except ValueError as e:
        if "Only a parent" in str(e):
            out["mine"] = talk({"do": "mine"}, 10)
        else:
            out["running"], out["admin"] = False, True
    out["far"] = [{"box": x["box"], "state": x.get("state"), "seen": x["seen"], "made": x["made"]} for x in _far()]
    if out["far"]:
        _fast["until"] = max(_fast["until"], time.time() + 60)    # somebody looks at the page: keep it fresh
    return out

def act(a, b):
    box, q = b.get("box"), {k: b[k] for k in ("patch", "id", "yes", "minutes", "code", "text") if k in b}
    if a == "ask":
        talk({"do": "ask"})
    elif a == "code":
        return new_code()
    elif a == "forget":
        x = next((x for x in _far() if x["box"] == box), None)
        if x:
            try:
                _send(box, {"do": "leave"})
                cloud.call("DELETE", f"/box/{box}")
            except (cloud.Refused, cloud.Offline):
                pass
            with _lock:
                _save([x for x in _far() if x["box"] != box])
            _ring_gone(box)
    elif a in ("set", "answer", "more", "connect", "leave", "note"):
        if box:
            _send(box, {"do": a, **q})
            return {**state(), "said": "Sent. It arrives as soon as that computer is on and online."}
        own = cloud.server() if a == "connect" and cloud.OWN.exists() else ""
        _change(do=a, user=str(b.get("user", "")), **q, **({"server": own} if own else {}))
    else:
        raise ValueError("Unknown")
    return state()

SECTION = {"family": (state, act)}
