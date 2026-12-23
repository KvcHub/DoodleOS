"""Settings › Disk Lock: is this computer's disk locked (encrypted), its password, a recovery key, and locking USB drives.

A locked disk can't be read without the password, also not from another computer. The system disk is locked while installing;
changing that later means installing again, and the page says so instead of pretending."""
import json
import re
import subprocess
import sys
from pathlib import Path

import store
import system

_dev = {"locked": True, "recovery": False}

def _blocks():
    try:
        return json.loads(system.quiet("lsblk", "-J", "-b", "-o", "NAME,PATH,TYPE,FSTYPE,MOUNTPOINTS,RM,HOTPLUG,SIZE,MODEL,LABEL,TRAN") or "{}").get("blockdevices", [])
    except ValueError:
        return []

def _flat(d):
    return [d] + [x for c in d.get("children", []) for x in _flat(c)]

def state(_q=None):
    if store.DEV:
        return {**_dev, "drives": [{"id": "sdb", "name": "SanDisk Ultra", "size": 32e9, "locked": False, "label": "PHOTOS"}], "backup": False}
    ds = _blocks()
    root = next((d for d in ds if any(m in ("/", "/home") for x in _flat(d) for m in (x.get("mountpoints") or []))), None)
    locked = bool(root and any(x["type"] == "crypt" for x in _flat(root)))
    usb = []
    for d in ds:
        ms = [m for x in _flat(d) for m in (x.get("mountpoints") or []) if m]
        if d is root or d["type"] != "disk" or not (d.get("rm") or d.get("tran") in ("usb", "mmc")) or not d.get("size") or any(not m.startswith(("/media/", "/run/media/")) for m in ms):
            continue
        usb.append({"id": d["name"], "name": (d.get("model") or "USB drive").strip(), "size": d["size"], "locked": any(x.get("fstype") == "crypto_LUKS" for x in _flat(d)),
                    "label": next((x["label"] for x in _flat(d) if x.get("label")), "")})
    return {"locked": locked, "recovery": Path("/var/lib/doodle/recovery-key").exists(), "drives": usb, "live": Path("/run/live/medium").is_dir(), "job": system._jobs.get("usb-lock")}

def check_password(p, again=None):
    p = str(p or "")
    if len(p) < 8:
        raise ValueError("Use at least 8 characters: this password is all that protects the disk.")
    if any(ord(c) < 32 for c in p):
        raise ValueError("That password has a character that can't be typed at the start.")
    if again is not None and again != p:
        raise ValueError("The two passwords aren't the same.")
    return p

def act(a, b):
    if a == "password":
        new = check_password(b.get("new"), b.get("again"))
        if not store.DEV:
            system.admin("disk-password", inp=f"{b.get('old', '')}\n{new}\n")
    elif a == "recovery":
        if store.DEV:
            _dev["recovery"] = True
            return {**state(), "key": "48213-90577-12046-66231-08814-57390"}
        return {**state(), "key": system.admin("disk-recovery", "on", inp=f"{b.get('old', '')}\n").strip(), "recovery": True}
    elif a == "recovery-off":
        if store.DEV:
            _dev["recovery"] = False
        else:
            system.admin("disk-recovery", "off", inp=f"{b.get('old', '')}\n")
    elif a == "usb":
        d = next((d for d in state()["drives"] if d["id"] == b.get("id")), None)
        if not d:
            raise ValueError("That drive isn't plugged in any more.")
        pw = check_password(b.get("new"), b.get("again"))
        name = re.sub(r"[^\w -]", "", str(b.get("name") or "Locked drive"))[:16].strip() or "Locked drive"
        if not store.DEV:
            def go():
                r = subprocess.run([sys.executable, str(Path(__file__).with_name("usbformat.py")), "/org/freedesktop/UDisks2/block_devices/" + d["id"], name], input=pw + "\n", capture_output=True, text=True, timeout=1200, check=False)
                if r.returncode:
                    raise ValueError(r.stderr.strip().splitlines()[-1][:200] if r.stderr.strip() else "It didn't work.")
                return True
            system.job("usb-lock", go)
    else:
        raise ValueError("unknown action")
    return state()

SECTION = {"crypt": (state, act)}
