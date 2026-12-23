"""Settings › Camera: the webcam with a mirror, zoom, light, looks and a blurred background, and a phone as a webcam. Both end up
in one camera called "Doodle Camera" that apps can choose. /usr/lib/doodle/camera does the work while it's on."""
import base64
import json
import os
import re
import subprocess
import threading
from pathlib import Path

import phone
import store

PROG = "/usr/lib/doodle/camera"
RUN = Path(os.environ.get("XDG_RUNTIME_DIR") or store.DATA) / "doodle"
_lock = threading.RLock()
_now = {"proc": None, "live": False, "fps": 0, "error": "", "key": None, "on": False}
LOOKS, BACKS = ("none", "bw", "warm", "cool", "vivid"), ("none", "blur", "strong", "dark", "light", "yellow", "green")

def devices():
    if store.DEV:
        return [{"id": "/dev/video0", "name": "Built-in camera"}]
    out = []
    for d in sorted(Path("/sys/class/video4linux").glob("video*")) if os.path.isdir("/sys/class/video4linux") else []:
        try:
            if (d / "index").read_text().strip() == "0":       # the others of the same camera carry no picture
                out.append({"id": "/dev/" + d.name, "name": (d / "name").read_text().strip().split(":")[0][:60]})
        except OSError:
            pass
    return out

def _address():
    import system
    try:
        a = json.loads(system.quiet("ip", "-j", "-4", "route", "get", "1.1.1.1") or "[]")[0].get("prefsrc")
    except (ValueError, IndexError, AttributeError):
        a = None
    return a or next((x.split("/")[0] for x in system.quiet("hostname", "-I").split() if phone.near(x) and not x.startswith("127.")), None)

def state(_q=None):
    c = store.get("camera")
    out = {**c, "on": _now["on"], "live": _now["live"], "fps": _now["fps"], "error": _now["error"], "devices": devices(), "link": None, "qr": None, "available": store.DEV or os.path.exists(PROG)}
    if c["source"] == "phone" and _now["on"] and _now["key"]:
        ip = "192.168.1.20" if store.DEV else _address()
        if ip:
            out["link"] = f"https://{ip}:17175/{_now['key']}"
            try:
                svg = subprocess.run(["qrencode", "-t", "SVG", "-m", "1", "-o", "-", out["link"]], capture_output=True, timeout=5, check=False).stdout
                out["qr"] = "data:image/svg+xml;base64," + base64.b64encode(svg).decode() if svg else None
            except (OSError, subprocess.TimeoutExpired):
                pass
        else:
            out["error"] = "This computer isn't in a network, so the phone can't reach it."
    return out

def _tell():
    p = _now["proc"]
    if p and p.poll() is None:
        try:
            p.stdin.write((json.dumps(store.get("camera")) + "\n").encode())
            p.stdin.flush()
        except OSError:
            pass

def _changed():
    store.broadcast({"type": "camera"})

def _read(p):
    for line in p.stdout:
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if "phone_key" in d:
            _now["key"] = d["phone_key"]
        if "live" in d:
            _now.update(live=d["live"], fps=d["fps"])
            if d["live"]:
                _now["error"] = ""
        if "error" in d:
            _now["error"] = d["error"]
        _changed()
    with _lock:
        if _now["proc"] is p:
            _now.update(proc=None, on=False, live=False, key=None, error=_now["error"] or "The camera stopped by itself.")
    _changed()

def start():
    with _lock:
        if _now["on"]:
            return
        if store.DEV:
            _now.update(on=True, live=True, fps=30, key="preview", error="")
            return
        if store.get("camera")["source"] == "phone":
            phone._door("camera")
        store.CONF.mkdir(parents=True, exist_ok=True)
        (store.CONF / "virtual-camera").touch()               # Chromium asks PipeWire for cameras from its next start on (chromium.d)
        log = open(store.DATA / "camera.log", "wb")
        p = subprocess.Popen([PROG], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, start_new_session=True)
        log.close()
        _now.update(proc=p, on=True, live=False, fps=0, error="", key=None)
        threading.Thread(target=_read, args=(p,), daemon=True).start()
        _tell()

def stop():
    with _lock:
        p = _now["proc"]
        _now.update(proc=None, on=False, live=False, key=None, error="")
        if p and p.poll() is None:
            p.terminate()
        # The firewall's door stays open, so the phone doesn't need the password every time. Nothing listens behind it now.

def act(a, b):
    if a == "switch":
        start() if b.get("on") else stop()
    elif a == "set":
        v = {}
        for k, ok in (("source", ("webcam", "phone", "test")), ("look", LOOKS), ("background", BACKS), ("size", ("720p", "360p")), ("mirror", (True, False))):
            if k in b:
                if b[k] not in ok:
                    raise ValueError("unknown choice")
                v[k] = b[k]
        for k, lo, hi in (("zoom", 1.0, 4.0), ("brightness", -100, 100), ("contrast", -100, 100)):
            if k in b:
                v[k] = max(lo, min(float(b[k]), hi))
        if "device" in b:
            if b["device"] is not None and not re.fullmatch(r"/dev/video\d{1,3}", str(b["device"])):
                raise ValueError("unknown camera")
            v["device"] = b["device"]
        if v.get("source") == "phone" and not store.DEV and _now["on"]:
            phone._door("camera")
        store.update("camera", v)
        _tell()
    else:
        raise ValueError("unknown action")
    return state()

def picture(_q=None):
    """The small picture in Settings: 320 × 180 points, three bytes each."""
    if store.DEV:
        import time
        t = int(time.time() * 60)
        return bytes((x * 2 + t) % 256 if c == 0 else y + 60 if c == 1 else 60 for y in range(180) for x in range(320) for c in range(3)), "application/octet-stream"
    try:
        return (RUN / "camera.rgb").read_bytes() if _now["on"] else b"", "application/octet-stream"
    except OSError:
        return b"", "application/octet-stream"

SECTION = {"camera": (state, act)}
