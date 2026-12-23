"""Doodle Antivirus and App Check, for Settings and for opening programs.

Doodle Antivirus runs as its own program (doodle-avd, Rust) with its engines (doodle-avscan in C with ClamAV,
doodle-avheur in C++); this module only asks it things over $XDG_RUNTIME_DIR/doodle/av.sock.
App Check's rules and memory live in doodlepkg (shared with doodle-run and doodle-open); this module is the
Settings side: what was stopped, what the person allowed, and "Open Anyway"."""
import shutil
import subprocess
import threading
import time
from pathlib import Path

import perms
import sdk
import store

pkg = sdk.pkg
PROGRAM_KINDS = ("linux", "appimage", "windows", "mac", "flatpak", "deb")   # what App Check covers among files (doodle-open's kinds)

def ask(m, timeout=150, **kw):
    return pkg.antivirus({"m": m, **kw}, timeout=timeout)

# ---------------------------------------------------------------- before a program opens
def gate(path, kind):
    """Checks a program before it opens. None = go ahead; else what the shell shows instead:
    {"blocked": "threat", …} (moved to quarantine) or {"blocked": "unverified", …} (allow it in Settings first)."""
    p = Path(path)
    if kind not in PROGRAM_KINDS:
        return None
    v = ask("check", path=str(p.resolve()))
    if v and v.get("verdict") == "threat":
        return {"blocked": "threat", "name": p.name, "threat": v.get("name", "a threat"), "quarantine": v.get("quarantine")}
    try:
        key = "file:" + perms._key(p)
    except OSError:
        return {"blocked": "missing", "name": p.name}
    if pkg.app_check_allowed(key):
        return None
    pkg.app_check_block(key, {"name": p.name, "kind": kind, "path": str(p.resolve())})
    return {"blocked": "unverified", "name": p.name, "kind": kind, "key": key,
            "suspicious": (v or {}).get("reasons") if (v or {}).get("verdict") == "suspicious" else None}

# ---------------------------------------------------------------- Settings › Privacy & Security
def app_check():
    """What App Check stopped and what the person allowed, newest first. Files that changed or moved since
    are shown as such (their approval no longer matches them)."""
    d = pkg.app_check_listing()
    if store.DEV and not d["blocked"] and not d["allowed"]:
        d = {"blocked": [{"key": "file:preview", "name": "setup.exe", "kind": "windows", "at": int(time.time()) - 120}], "allowed": []}
    for e in d["blocked"] + d["allowed"]:
        e["gone"] = bool(e.get("path")) and not Path(e["path"]).exists()
    return d

def open_anyway(key, open_path, launch_app):
    """The person chose Open Anyway: remember it, then open the thing. open_path/launch_app come from doodled."""
    entry = pkg.app_check_allow(key)
    if entry is None:
        raise ValueError("That isn't waiting for your approval any more.")
    if key.startswith("app:") and entry.get("app"):
        launch_app(entry["app"])
        return {"ok": True}
    if entry.get("path") and Path(entry["path"]).exists():
        try:
            if "file:" + perms._key(entry["path"]) != key:   # it changed since it was stopped: ask about the new one
                pkg.app_check_forget(key)
                raise ValueError("The file changed since it was stopped. Open it again to check the new version.")
        except OSError:
            raise ValueError("That file is gone.")
        r = open_path(entry["path"])
        if r.get("needs_permission"):
            store.broadcast({"type": "shell", "cmd": "permission", "arg": r})
        return {"ok": True}
    return {"ok": True}

def forget(key):
    pkg.app_check_forget(key)
    return {"ok": True}

# ---------------------------------------------------------------- Settings › Privacy & Security › Security
def _active(unit):
    try:
        return subprocess.run(["systemctl", "is-active", "--quiet", unit], timeout=5).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False

def _encrypted_root():
    try:
        src = subprocess.run(["findmnt", "-no", "SOURCE", "/"], capture_output=True, text=True, timeout=5).stdout.strip().split("[")[0]
        kinds = subprocess.run(["lsblk", "-s", "-no", "TYPE", src], capture_output=True, text=True, timeout=5).stdout.split()
        return "crypt" in kinds
    except (OSError, subprocess.TimeoutExpired):
        return None

def _secure_boot():
    efi = Path("/sys/firmware/efi")
    if not efi.exists():
        return "legacy"
    try:
        b = (efi / "efivars/SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c").read_bytes()
        return "on" if b[-1:] == b"\x01" else "off"
    except FileNotFoundError:          # the firmware doesn't offer Secure Boot (many ARM computers and VMs)
        return "unsupported"
    except OSError:
        return "unknown"

_sec_cache = [0.0, None]

def security(fresh=False):
    """Settings › Privacy & Security › Security. Kept for a few seconds: it asks several system tools."""
    if not fresh and _sec_cache[1] and time.monotonic() - _sec_cache[0] < 10:
        return _sec_cache[1]
    try:
        auto = 'Unattended-Upgrade "1"' in Path("/etc/apt/apt.conf.d/20doodleos-auto-upgrades").read_text()
    except OSError:
        auto = False
    try:   # the kernel supports it, and the profiles were loaded (Debian skips that in the live session)
        apparmor = Path("/sys/module/apparmor/parameters/enabled").read_text().strip() == "Y" and _active("apparmor.service")
    except OSError:
        apparmor = False
    if not apparmor and Path("/run/live/overlay").exists():
        apparmor = "live"
    v = {"firewall": _active("doodle-firewall.service"), "auto_updates": auto, "encrypted": _encrypted_root(),
         "secure_boot": _secure_boot(), "antivirus": ask("status", timeout=3) is not None,
         "sandbox": bool(shutil.which("bwrap")), "apparmor": apparmor, "live": Path("/run/live/overlay").exists()}
    _sec_cache[:] = [time.monotonic(), v]
    return v

def set_security(what, on, admin):
    """admin: doodled's way to run doodle-admin (pkexec asks for the password)."""
    if what == "firewall":
        admin("firewall", "on" if on else "off")
    elif what == "auto_updates":
        admin("auto-updates", "on" if on else "off")
    else:
        raise ValueError("unknown setting")
    _sec_cache[1] = None

# ---------------------------------------------------------------- Settings › Virus Protection
def _dev_status():
    """What the preview on a computer without DoodleOS shows."""
    now = int(time.time())
    return {"running": True, "realtime": store.get("antivirus").get("realtime", True), "updating": False,
            "engine": {"clamav": {"engine": "ClamAV 1.4.6", "signatures": 3628211}, "loaded": False, "definitions_at": now - 3 * 3600},
            "scan": {"running": False}, "last_scan": {"at": now - 2 * 86400, "files": 48211, "found": 0, "finished": True},
            "quarantine": [{"id": "1765380000-ab12cd34", "name": "free-game-installer.exe", "threat": "Win.Trojan.Agent-1035",
                            "engine": "ClamAV", "at": now - 5 * 3600, "path": "/home/you/Downloads/free-game-installer.exe"}],
            "events": [{"at": now - 5 * 3600, "kind": "quarantined", "path": "/home/you/Downloads/free-game-installer.exe",
                        "name": "Win.Trojan.Agent-1035"},
                       {"at": now - 26 * 3600, "kind": "suspicious", "path": "/home/you/Downloads/Invoice.html", "name": "Doodle.HTML.LoginForm"}]}

def status():
    if store.DEV:
        return _dev_status()
    st = ask("status", timeout=10)
    running = st is not None
    st = st or {}
    return {
        "running": running,
        "realtime": store.get("antivirus").get("realtime", True),
        "engine": st.get("engine", {}),
        "scan": st.get("scan", {}),
        "last_scan": st.get("last_scan"),
        "quarantine": ask("quarantine", timeout=10) or [],
        "events": (ask("events", timeout=10) or [])[:30],
        "updating": _updating.is_set(),
    }

_updating = threading.Event()

def update_definitions():
    """freshclam runs as a system service; doodle-admin restarts it so it fetches now."""
    if _updating.is_set():
        return
    _updating.set()

    def work():
        try:
            subprocess.run(["pkexec", "/usr/lib/doodle/doodle-admin", "av-update"], capture_output=True, timeout=600)
            time.sleep(2)
        finally:
            _updating.clear()
            store.broadcast({"type": "sys", "section": "antivirus"})
    threading.Thread(target=work, daemon=True).start()

def act(action, b, open_path=None):
    if store.DEV and action != "realtime":
        return status()
    if action == "realtime":
        store.update("antivirus", {"realtime": bool(b.get("on"))})
    elif action == "scan":
        ask("scan-home", timeout=10)
    elif action == "cancel":
        ask("cancel", timeout=10)
    elif action == "update":
        update_definitions()
    elif action in ("restore", "erase"):
        r = ask(action, id=str(b.get("id", "")), timeout=120)
        if r is None:
            raise RuntimeError("Doodle Antivirus isn't running.")
        if r.get("error"):
            raise ValueError(r["error"])
        if action == "restore" and r.get("path"):
            # Open Anyway on a quarantined program also counts as App Check approval for that exact file
            try:
                key = "file:" + perms._key(r["path"])
                pkg.app_check_block(key, {"name": Path(r["path"]).name, "kind": "restored", "path": r["path"]})
                pkg.app_check_allow(key)
            except OSError:
                pass
            if open_path and b.get("open", True):          # Open Anyway means open it, like on a Mac
                try:
                    o = open_path(r["path"])
                    if o.get("needs_permission"):
                        store.broadcast({"type": "shell", "cmd": "permission", "arg": o})
                except (OSError, subprocess.SubprocessError):
                    pass
    else:
        raise ValueError("unknown action")
    return status()
