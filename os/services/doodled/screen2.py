"""Second Screen (Settings › Second Screen): a tablet or phone in the same Wi-Fi becomes an extra screen, to the right of
the others. Nothing to install there: it scans a code and the browser shows it. labwc makes the screen (session.py's
hidden keys "screen2:add/remove"), /usr/lib/doodle/screen2 shows it to the tablet, only with the secret in the link."""
import base64
import json
import subprocess
import threading
import time

import apps
import session
import store

PROG = "/usr/lib/doodle/screen2"
_lock = threading.RLock()
_now = {"proc": None, "key": None, "error": "", "seen": False, "size": [1280, 800]}

def _outputs():
    import capture
    return capture.outputs()

def _place(w, h):
    """The extra screen goes to the right of the others, at the top, in the size the tablet asked for."""
    others = [o for o in _outputs() if o.get("name") != session.SCREEN2]
    right = 0
    for o in others:
        m = next((m for m in o.get("modes", []) if m.get("current")), None)
        if m:
            right = max(right, (o.get("position") or {}).get("x", 0) + round(m["width"] / float(o.get("scale") or 1)))
    subprocess.run(["wlr-randr", "--output", session.SCREEN2, "--custom-mode", f"{w}x{h}", "--pos", f"{right},0", "--scale", "2" if w >= 2000 else "1"],
                   capture_output=True, timeout=10, check=False)

def _read(p):
    for line in p.stdout:
        try:
            d = json.loads(line)
        except ValueError:
            continue
        with _lock:
            if "key" in d:
                _now["key"] = d["key"]
            if "error" in d:
                _now["error"] = d["error"]
            if "size" in d:
                _now["size"] = d["size"]
                threading.Thread(target=_place, args=d["size"], daemon=True).start()
            if d.get("seen"):
                _now["seen"] = True
        store.broadcast({"type": "screen2"})
    with _lock:
        if _now["proc"] is p:
            _now.update(proc=None, key=None)
            _remove()
    store.broadcast({"type": "screen2"})

def _remove():
    """Takes the extra screen away, and waits until it's gone (so switching on again right away makes a new one)."""
    try:
        apps.hidden("screen2:remove")
    except ValueError:
        return
    for _ in range(30):
        if not any(o.get("name") == session.SCREEN2 for o in _outputs()):
            return
        time.sleep(0.1)

def start():
    import phone
    with _lock:
        if _now["proc"] and _now["proc"].poll() is None:
            return
        phone._door("screen")
        apps.hidden("screen2:add")
        for _ in range(20):                                  # labwc makes it at once; wlr-randr sees it a moment later
            if any(o.get("name") == session.SCREEN2 for o in _outputs()):
                break
            time.sleep(0.15)
        else:
            _now["error"] = "This computer couldn't make an extra screen."
            return
        _place(*_now["size"])
        log = open(store.DATA / "screen2.log", "wb")
        p = subprocess.Popen([PROG], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, start_new_session=True, text=True)
        log.close()
        _now.update(proc=p, key=None, error="", seen=False)
        threading.Thread(target=_read, args=(p,), daemon=True).start()
    for _ in range(30):
        if _now["key"] or _now["error"]:
            break
        time.sleep(0.1)

def stop():
    with _lock:
        p = _now["proc"]
        _now.update(proc=None, key=None, seen=False)
        if p and p.poll() is None:
            p.stdin.close()
            try:
                p.wait(4)
            except subprocess.TimeoutExpired:
                p.kill()
        _remove()

def state(_q=None):
    import camera
    out = {"on": bool(_now["proc"]), "error": _now["error"], "seen": _now["seen"], "link": None, "qr": None, "available": store.DEV or bool(__import__("shutil").which("wayvnc"))}
    if _now["key"]:
        ip = "192.168.1.20" if store.DEV else camera._address()
        if ip:
            out["link"] = f"https://{ip}:17176/{_now['key']}"
            try:
                svg = subprocess.run(["qrencode", "-t", "SVG", "-m", "1", "-o", "-", out["link"]], capture_output=True, timeout=5, check=False).stdout
                out["qr"] = "data:image/svg+xml;base64," + base64.b64encode(svg).decode() if svg else None
            except (OSError, subprocess.TimeoutExpired):
                pass
        else:
            out["error"] = "This computer isn't in a network, so the tablet can't reach it."
    return out

def act(a, b):
    if a == "switch":
        start() if b.get("on") else stop()
    else:
        raise ValueError("unknown action")
    return state()

SECTION = {"screen2": (state, act)}
