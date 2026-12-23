"""Fingerprint and face (Settings › Fingerprint & Face), the lock screen, and Passwords with a finger.

The looking is done by a system service (services/bio) that knows who asks; here it's only asked and shown."""
import base64
import json
import os
import signal
import socket
import subprocess
import threading
import time
from pathlib import Path

import store

SOCK = os.environ.get("DOODLE_BIO_SOCK", "/run/doodle-bio.sock")
RUN = Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp")) / "doodle"
hooks = {"remote_banner": lambda: "", "remote_unlocked": lambda: None}
_job = {"sock": None}                                            # adding a finger or a face, on the page
_lockd = {"thread": None, "wake": 0.0, "sock": None}
_dev = {"finger": {"device": {"name": "Test sensor", "stages": 5, "swipe": False}, "fingers": ["right-index-finger"], "use": {"unlock": True, "admin": True, "vault": True}},
        "face": {"camera": True, "ir": False, "known": 0, "known_ir": False, "use": {"unlock": True}, "turn": True}, "why": None, "vault": False}

def talk(q, got=None, keep=None, wait=40):
    """One question to the service. Lines on the way go to got(); the last one is the answer."""
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(wait)
        try:
            s.connect(SOCK)
        except OSError as e:
            raise ValueError("The fingerprint and face service isn't running.") from e
        if keep is not None:
            keep["sock"] = s
        try:
            s.sendall(json.dumps(q).encode() + b"\n")
            for l in s.makefile():
                m = json.loads(l)
                if "end" in m:
                    if m["end"] == "error":
                        raise ValueError(m["error"])
                    return m
                if got:
                    got(m)
        except OSError:
            pass
        finally:
            if keep is not None:
                keep["sock"] = None
    return {"end": "stopped"}

def hang_up(keep):
    s = keep.get("sock")
    if s:
        try:
            s.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

def state(_q=None):
    if store.DEV:
        return _dev
    try:
        return talk({"do": "state"})
    except ValueError as e:
        return {"none": str(e)}

# ---------------------------------------------------------------- the page
def _add(q):
    def run():
        try:
            m = talk(q, lambda m: store.broadcast({"type": "bio", **m}), _job, wait=None)
        except ValueError as e:
            m = {"end": "error", "error": str(e)}
        store.broadcast({"type": "bio", **m})
    hang_up(_job)
    threading.Thread(target=run, daemon=True).start()
    return {"started": True}

def act(b):
    a = b.get("action")
    if store.DEV:
        return _pretend(a, b)
    if a == "password":
        return {"key": talk({"do": "password", "password": str(b.get("password", ""))})["key"]}
    key = {"key": str(b.get("key", ""))}
    if a == "stop":
        hang_up(_job)
        return {"ok": True}
    if a == "finger-add":
        return _add({"do": a, "finger": b.get("finger"), **key})
    if a == "face-add":
        return _add({"do": a, "more": bool(b.get("more")), **key})
    if a in ("finger-remove", "face-remove"):
        talk({"do": a, "finger": b.get("finger"), **key})
    elif a == "set":
        talk({"do": "set", **{k: b[k] for k in ("finger", "face") if isinstance(b.get(k), dict)}, **key})
    else:
        raise ValueError("unknown action")
    return state()

def _pretend(a, b):
    """For working on the page without a sensor."""
    if a == "password":
        if b.get("password") != "doodle":
            raise ValueError("That password isn't right.")
        return {"key": "dev"}
    if a in ("finger-add", "face-add"):
        def run():
            if a == "finger-add":
                for i in range(6):
                    time.sleep(.5)
                    store.broadcast({"type": "bio", "stage": i, "of": 5})
                _dev["finger"]["fingers"].append(b["finger"])
            else:
                for i, t in enumerate(("straight", "left", "right", "up", "down")):
                    store.broadcast({"type": "bio", "step": i, "of": 5, "todo": t, "picture": base64.b64encode(bytes(120 * 120 * 3)).decode()})
                    time.sleep(.7)
                _dev["face"]["known"] = 8
            store.broadcast({"type": "bio", "end": "yes"})
        threading.Thread(target=run, daemon=True).start()
        return {"started": True}
    if a == "finger-remove":
        _dev["finger"]["fingers"].remove(b["finger"])
    elif a == "face-remove":
        _dev["face"]["known"] = 0
    elif a == "set":
        _dev["finger"]["use"].update(b.get("finger", {}))
        f = dict(b.get("face", {}))
        _dev["face"]["turn"] = f.pop("turn", _dev["face"]["turn"])
        _dev["face"]["use"].update(f)
    return _dev if a != "stop" else {"ok": True}

# ---------------------------------------------------------------- the lock screen
HINTS = {"with-finger": "Touch the fingerprint sensor, or type your password", "with-face": "Look at the camera, or type your password", "rest-face": "Press Super to be recognised, or type your password",
         "again": "Once more, a little longer", "short": "Swipe a little slower", "center": "Put the finger in the middle", "lift": "Lift the finger and touch again", "no": "That finger isn’t known",
         "look": "Look at the camera", "closer": "Come a little closer", "dark": "It’s too dark to see you", "one": "Only one person at a time, please", "turn-left": "Turn your head a little to the left",
         "turn-right": "Turn your head a little to the right", "hold": "Hold still…", "other": "You don’t look like the owner of this computer", "flat": "That looks like a picture",
         "face-no": "Type your password, or press Super to try again", "face-busy": "Another app is using the camera. Type your password", "face-no-camera": "",
         "why-restart": "After a start, type your password once", "why-tries": "Type your password. Finger and face work again after that"}

def _locked():
    try:
        out = subprocess.run(["pidof", "gtklock"], capture_output=True, text=True, timeout=5, check=False).stdout.split()
    except (OSError, subprocess.TimeoutExpired):
        return None
    mine = [int(p) for p in out if os.path.exists(f"/proc/{p}") and os.stat(f"/proc/{p}").st_uid == os.getuid()]
    return mine[0] if mine else None

def _tell(text):
    """One line on the lock screen; its little module shows this file."""
    f = RUN / "lock-hint"
    try:
        f.with_suffix(".tmp").write_text(text)
        os.replace(f.with_suffix(".tmp"), f)
    except OSError:
        pass

def _watch(pid):
    """Looks for the person for as long as this lock is on the screen."""
    opened = False
    def alive():
        try:
            return os.stat(f"/proc/{pid}").st_uid == os.getuid() and Path(f"/proc/{pid}/comm").read_text().strip() == "gtklock"
        except OSError:
            return False
    def closed():                                                # opened with the password: stop looking right away
        while alive():
            time.sleep(.4)
        hang_up(_lockd)
    threading.Thread(target=closed, daemon=True).start()
    _tell(hooks["remote_banner"]() or "")
    while alive():
        banner = hooks["remote_banner"]()
        if banner:                                               # remotely locked: show return note and require password
            _tell(banner)
            time.sleep(.5)
            continue
        face = time.monotonic() - _lockd["wake"] < 8
        _lockd["wake"] = 0.0
        how = []
        def got(m):
            if hooks["remote_banner"]():
                _tell(hooks["remote_banner"]())
                return
            if "with" in m:
                how[:] = m["with"]
                _tell(HINTS["with-finger" if "finger" in how else "with-face"])
            elif "hint" in m:
                _tell(HINTS.get(m["hint"], ""))
                if m["hint"] == "no" and "left" in m and m["left"] == 0:
                    _tell(HINTS["why-tries"])
        try:
            m = talk({"do": "verify", "purpose": "unlock", "face": face}, got, _lockd, wait=None)
        except ValueError:
            break
        if hooks["remote_banner"]():
            continue
        e = m.get("end")
        if e == "yes" and alive():
            subprocess.run(["wlopm", "--on", "*"], capture_output=True, check=False)
            opened = True
            os.kill(pid, signal.SIGTERM)                         # gtklock takes this as "open", like after the right password
            for _ in range(20):
                if not alive():
                    break
                time.sleep(.1)
            break
        if e == "none":                                          # nothing is set up
            _tell("")
            break
        if e == "password":
            _tell(HINTS["why-" + m.get("why", "tries")])
            break
        if e == "rest" and m.get("with") == ["face"] and not face:
            _tell(HINTS["rest-face"])
        until = time.monotonic() + (2 if e in ("taken", "away") else 3600 if e == "rest" else 1)
        while alive() and time.monotonic() < until and not _lockd["wake"]:
            time.sleep(.2)
    while alive():
        time.sleep(1)
    _tell("")
    hooks["remote_unlocked"]()
    if not opened:
        try:
            talk({"do": "typed"}, wait=5)
        except ValueError:
            pass
    _lockd["thread"] = None

def lock(_b=None):
    """The lock screen is there (doodle-idle says so)."""
    pid = _locked()
    if pid and not store.DEV and not (_lockd["thread"] and _lockd["thread"].is_alive()):
        _lockd["wake"] = 0.0
        _lockd["thread"] = threading.Thread(target=_watch, args=(pid,), daemon=True)
        _lockd["thread"].start()
    return {"ok": bool(pid)}

def pause_lock():
    """Interrupt any active biometric unlock prompt (e.g. when Remote Lock engages)."""
    hang_up(_lockd)

def wake(_b=None):
    """Somebody came back to the locked computer: the camera may look once."""
    t = _lockd["thread"]
    if t and t.is_alive():
        _lockd["wake"] = time.monotonic()
        hang_up(_lockd)
    return {"ok": True}

# ---------------------------------------------------------------- Passwords
def vault_ready():
    try:
        return not store.DEV and "finger" in talk({"do": "ready", "purpose": "vault"}, wait=5).get("with", [])
    except ValueError:
        return False

def vault_keep(key):
    """The open vault's key waits in the service's memory until a finger asks for it. It's gone after a restart."""
    if store.DEV:
        return
    def run():
        try:
            talk({"do": "keep", "secret": base64.b64encode(key).decode()}, wait=10)
        except ValueError:
            pass
    threading.Thread(target=run, daemon=True).start()

def vault_drop():
    if not store.DEV:
        try:
            talk({"do": "drop"}, wait=5)
        except ValueError:
            pass

_vault = {"sock": None}

def vault_open():
    """Waits for the finger. Returns the key, or says why not."""
    m = talk({"do": "verify", "purpose": "vault"}, lambda m: "hint" in m and store.broadcast({"type": "bio-vault", "text": HINTS.get(m["hint"], "")}), _vault, wait=None)
    if m.get("end") == "yes":
        return base64.b64decode(m["key"])
    if m.get("end") == "password":
        raise ValueError("Type your master password this time.")
    return None

GET = {"bio": state}
POST = {"bio": act, "bio/lock": lock, "bio/wake": wake}
SECTION = {"bio": (state, lambda _a, b: act(b))}
