"""Emergency Remote Lock: lock a misplaced DoodleOS computer from any browser and show a return note.

Zero permanent storage: uses a 20-character emergency code (`scrypt` salt `doodle-remote-lock` ->
32-hex channel + 32-byte AES-256-GCM key). The cloud either pushes the <2 KB encrypted signal live over
WebSocket or burns-on-first-read when the laptop wakes onto Wi-Fi.
"""
import json
import os
import re
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import cloud
import store
import tunnel

_lock = threading.RLock()
_wake = threading.Event()
_ws_ref = None
_listening = False
_last_err = ""
hooks = {"lock_screen": lambda: None, "notify": lambda title, body="": None}


def _runtime_dir() -> Path:
    return Path(os.environ.get("XDG_RUNTIME_DIR") or store.DATA) / "doodle"


def _cfg() -> dict:
    return store.get("remote_lock") or {"on": False, "code": "", "last_at": 0, "active": False, "message": ""}


def _ensure_code() -> str:
    c = _cfg()
    if c.get("code") and len(tunnel.clean_code(c["code"])) == 20:
        return c["code"]
    fresh = tunnel.new_code20()
    store.update("remote_lock", {"code": fresh})
    return fresh


def _sanitize_msg(raw: str) -> str:
    s = re.sub(r"[\x00-\x1f\x7f]+", " ", str(raw or "")).strip()
    return s[:160]


def write_lock_hint(text: str):
    run = _runtime_dir()
    run.mkdir(parents=True, exist_ok=True)
    f = run / "lock-hint"
    tmp = run / "lock-hint.tmp"
    try:
        tmp.write_text(text[:380])
        os.replace(tmp, f)
    except OSError:
        pass


def banner_text() -> str:
    c = _cfg()
    if not c.get("active"):
        return ""
    msg = _sanitize_msg(c.get("message") or "")
    return f"Locked remotely — {msg}" if msg else "Locked remotely. Type your password to unlock."


def clear_active():
    if _cfg().get("active"):
        store.update("remote_lock", {"active": False, "message": ""})
        write_lock_hint("")
        _changed()


def _changed():
    store.broadcast({"type": "remotelock", "remotelock": state()})
    try:
        import family                                            # the Doodle Account's list of computers learns the new code
        family.ring_soon()
    except Exception:
        pass


def apply_envelope(raw_key: bytes, outer_obj: dict) -> bool:
    """Decrypts and applies one lock signal envelope; returns True if valid and fresh."""
    if not isinstance(outer_obj, dict) or not outer_obj.get("data"):
        return False
    payload = tunnel.unseal_json(raw_key, "lock", str(outer_obj["data"]))
    if payload.get("do") != "lock":
        return False
    ts = int(payload.get("at") or 0)
    now = int(time.time())
    with _lock:
        c = _cfg()
        if ts <= int(c.get("last_at") or 0):
            return False
        if abs(now - ts) > 7 * 86400:
            return False
        msg = _sanitize_msg(payload.get("message") or "")
        store.update("remote_lock", {"last_at": ts, "active": True, "message": msg})

    write_lock_hint(banner_text())
    if not store.DEV:
        subprocess.run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "1"], capture_output=True, check=False)
    hooks["lock_screen"]()
    _changed()
    return True


def poll_once() -> bool:
    """HTTP burn-on-read check (catches signals sent while the laptop lid was closed)."""
    base = cloud.server()
    cfg = _cfg()
    if not base or not cfg.get("on"):
        return False
    code = _ensure_code()
    channel, raw_key = tunnel.derive_pairing_keys(code, "doodle-remote-lock")
    req = urllib.request.Request(f"{base}/v1/lock/{channel}", headers={"User-Agent": "DoodleOS"})
    with urllib.request.urlopen(req, timeout=15) as r:
        data = json.loads(r.read(65536) or b"{}")
    sig = data.get("signal")
    if sig:
        return apply_envelope(raw_key, sig)
    return False


def _close_ws():
    global _ws_ref, _listening
    with _lock:
        w, _ws_ref = _ws_ref, None
        _listening = False
    if w:
        try:
            w.close()
        except Exception:
            pass


def watcher():
    global _ws_ref, _listening, _last_err
    try:
        from websockets.sync.client import connect
    except ImportError:
        return
    backoff = 5
    while True:
        _wake.clear()
        cfg = _cfg()
        base = cloud.server()
        if not cfg.get("on") or not base:
            _close_ws()
            _wake.wait(30)
            backoff = 5
            continue

        try:
            code = _ensure_code()
            channel, raw_key = tunnel.derive_pairing_keys(code, "doodle-remote-lock")
            # First check any queued wake signal over HTTP, then hold idle live WebSocket
            try:
                poll_once()
            except Exception:
                pass

            ws_url = re.sub(r"^http", "ws", base) + f"/v1/lock/{channel}"
            ws = connect(ws_url, open_timeout=15, max_size=16384, user_agent_header="DoodleOS", compression=None)
            with _lock:
                _ws_ref = ws
                _listening = True
                _last_err = ""
            backoff = 5
            _changed()

            for msg in ws:
                if not _cfg().get("on"):
                    break
                if isinstance(msg, str):
                    try:
                        if apply_envelope(raw_key, json.loads(msg)):
                            ws.send("ack")
                    except Exception:
                        pass
        except Exception as e:
            if "ConnectionClosed" not in type(e).__name__:
                _last_err = "Waiting for internet connection…"
        finally:
            _close_ws()
            _changed()

        _wake.wait(backoff)
        backoff = min(60, backoff * 2)


def state(_q=None) -> dict:
    cfg = _cfg()
    base = cloud.server()
    code = _ensure_code() if cfg.get("on") else cfg.get("code", "")
    page = f"{base}/lock/" if base else None
    return {
        "cloud": bool(base),
        "on": bool(cfg.get("on")),
        "listening": bool(_listening),
        "active": bool(cfg.get("active")),
        "message": cfg.get("message") or "",
        "code": code,
        "page": page,
        "qr": tunnel.qr_svg_data_url(page) if (cfg.get("on") and page) else None,
        "error": _last_err,
    }


def act(a: str, b: dict) -> dict:
    global _last_err
    if a == "toggle":
        on = bool(b.get("on"))
        if on:
            _ensure_code()
        store.update("remote_lock", {"on": on})
        _last_err = ""
        if not on:
            _close_ws()
        _wake.set()
        _changed()
        return state()
    if a == "rotate":
        store.update("remote_lock", {"code": tunnel.new_code20()})
        _last_err = ""
        _close_ws()
        _wake.set()
        _changed()
        return state()
    if a == "clear_banner":
        clear_active()
        return state()
    if a == "test":
        msg = _sanitize_msg(b.get("message") or "If found, please return to owner.")
        store.update("remote_lock", {"active": True, "message": msg})
        write_lock_hint(banner_text())
        hooks["lock_screen"]()
        _changed()
        return state()
    raise ValueError("Unknown action")


SECTION = {"remotelock": (state, act)}
