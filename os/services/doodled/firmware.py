"""Firmware updates (Settings › Software Update › Firmware), through fwupd and the LVFS: the same firmware the
computer's maker publishes for Windows, for laptops, docks, mice, SSDs and more. Looking needs no password;
installing goes through doodle-admin, which saves a snapshot first. Some firmware is put in at the next start."""
import json
import subprocess

import store

def _fw(*args):
    try:
        p = subprocess.run(["fwupdmgr", *args, "--json"], capture_output=True, text=True, timeout=120)
        return json.loads(p.stdout) if p.stdout.strip().startswith("{") else {}
    except (OSError, ValueError, subprocess.SubprocessError):
        return None

def _dev(d):
    return {"id": d.get("DeviceId", ""), "name": d.get("Name", "Device"), "vendor": d.get("Vendor", ""), "version": d.get("Version", ""),
            "reboot": d.get("UpdateState") in ("needs-reboot", 3)}         # an update waits for the restart (the "needs-reboot" flag only says one would)

def state():
    if store.DEV:
        return {"there": True, "devices": [{"id": "abc", "name": "System Firmware", "vendor": "Doodle", "version": "1.2", "reboot": False}],
                "updates": [{"id": "abc", "name": "System Firmware", "version": "1.2", "to": "1.3", "text": "Fixes waking from sleep."}]}
    devs = _fw("get-devices")
    if devs is None:
        return {"there": False}
    ups = []
    for d in (_fw("get-updates") or {}).get("Devices", []):
        rel = (d.get("Releases") or [{}])[0]
        if rel.get("Version"):
            ups.append({**_dev(d), "to": rel["Version"], "text": rel.get("Summary", "")})
    devices = [_dev(d) for d in devs.get("Devices", []) if "updatable" in (d.get("Flags") or [])]
    return {"there": True, "devices": devices, "updates": ups, "restart": any(d["reboot"] for d in devices)}

def act(a, x):
    import system
    if a == "fw_check":
        if not store.DEV:
            system.admin("firmware", "refresh")
    elif a == "fw_update":
        dev = str(x.get("id", ""))
        if not dev or not all(c in "0123456789abcdef" for c in dev):
            raise ValueError("Which device?")
        if not store.DEV:
            system.job("firmware", lambda: system.admin("firmware", "update", dev, timeout=1800))
    return state()
