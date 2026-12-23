"""Settings › Health: is everything alright with this computer? One list, worst first, each with a way to fix it.

Nothing here changes anything, and no check needs a password: disks tell their own state through udisks."""
import glob
import json
import os
import re
import subprocess
import time
from pathlib import Path

import store
import system

hooks = {"av": lambda: None, "crashes": lambda: 0, "backup": lambda: None, "security": lambda: {}}

def _run(*a, timeout=15):
    try:
        return subprocess.run(a, capture_output=True, text=True, timeout=timeout, check=False).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""

def item(iid, name, state, text, pane=None, button=None):
    return {"id": iid, "name": name, "state": state, "text": text, "pane": pane, "button": button or ("Open" if pane else None)}

def space():
    st = os.statvfs("/")
    free, size = st.f_bavail * st.f_frsize, st.f_blocks * st.f_frsize
    pct, gb = free / size * 100, free / 1e9
    s = "bad" if gb < 3 or pct < 3 else "warn" if gb < 10 and pct < 15 or pct < 7 else "ok"
    return item("space", "Storage", s, f"{gb:.0f} GB of {size / 1e9:.0f} GB free" + ("" if s == "ok" else ". Updates need room."), "cleaner", "Clean up" if s != "ok" else None)

def drives():
    """What every disk says about itself (SMART)."""
    d = _run("busctl", "--json=short", "call", "org.freedesktop.UDisks2", "/org/freedesktop/UDisks2", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects")
    try:
        objs = json.loads(d)["data"][0]
    except (ValueError, KeyError, IndexError, TypeError):
        return []
    out = []
    for path, i in objs.items():
        dr = i.get("org.freedesktop.UDisks2.Drive")
        if not dr:
            continue
        v = lambda t, k: (t.get(k) or {}).get("data")
        name = " ".join(filter(None, [v(dr, "Vendor"), v(dr, "Model")])).strip() or "Disk"
        ata, nv = i.get("org.freedesktop.UDisks2.Drive.Ata"), i.get("org.freedesktop.UDisks2.NVMe.Controller")
        if ata and v(ata, "SmartEnabled"):
            bad, secs = v(ata, "SmartFailing"), v(ata, "SmartNumBadSectors") or 0
            hours = (v(ata, "SmartPowerOnSeconds") or 0) // 3600
            s = "bad" if bad else "warn" if secs > 0 else "ok"
            t = "It says it may fail soon. Make a backup now." if bad else f"{secs} damaged spot{'s' * (secs != 1)}. Keep a backup." if secs > 0 else f"Healthy · used for {hours:,} hours" if hours else "Healthy"
            out.append(item("disk" + path[-12:], name, s, t, "backup" if s != "ok" else None, "Back up"))
        elif nv:
            warn = v(nv, "SmartCriticalWarning") or []
            hours = v(nv, "SmartPowerOnHours") or 0
            s = "bad" if warn else "ok"
            out.append(item("disk" + path[-12:], name, s, "It reports a problem: " + ", ".join(warn) + ". Make a backup now." if warn else "Healthy" + (f" · used for {hours:,} hours" if hours else ""), "backup" if warn else None, "Back up"))
    return out

def heat():
    temps = []
    for h in glob.glob("/sys/class/hwmon/hwmon*"):
        try:
            n = open(h + "/name").read().strip()
        except OSError:
            continue
        if n in ("coretemp", "k10temp", "zenpower", "cpu_thermal", "acpitz"):
            for f in glob.glob(h + "/temp*_input"):
                try:
                    temps.append(int(open(f).read()) / 1000)
                except (OSError, ValueError):
                    pass
    t = max((x for x in temps if 0 < x < 130), default=None)
    if t is None:
        return None
    return item("heat", "Temperature", "bad" if t >= 97 else "warn" if t >= 88 else "ok", f"{t:.0f} °C" + (". That's hot. Is the fan free?" if t >= 88 else ""))

def memory():
    m = {l.split(":")[0]: int(l.split()[1]) * 1024 for l in open("/proc/meminfo") if ":" in l and l.split()[1].isdigit()}
    free = m["MemAvailable"] / m["MemTotal"] * 100
    s = "warn" if free < 7 else "ok"
    return item("memory", "Memory", s, f"{m['MemAvailable'] / 1e9:.1f} GB of {m['MemTotal'] / 1e9:.0f} GB free" + (". Close something big." if s != "ok" else ""))

def battery():
    b = next(iter(system.power_get().get("batteries") or []), None)
    h = (b or {}).get("health")
    if h is None:
        return None
    return item("battery", "Battery", "bad" if h < 50 else "warn" if h < 75 else "ok", f"Holds {h}% of what it did when it was new", "power")

def services():
    bad = [l.split()[0] for l in (_run("systemctl", "--failed", "--no-legend", "--plain") + _run("systemctl", "--user", "--failed", "--no-legend", "--plain")).splitlines() if l.strip()]
    if not bad:
        return item("services", "Background services", "ok", "All of them run")
    return item("services", "Background services", "warn", ("This one stopped: " if len(bad) == 1 else "These stopped: ") + ", ".join(b.removesuffix(".service") for b in bad[:4]) + ". A restart often helps.")

def updates():
    try:
        at = max(os.stat(p).st_mtime for p in glob.glob("/var/lib/apt/periodic/update-success-stamp") + glob.glob("/var/lib/apt/lists/*InRelease")) if glob.glob("/var/lib/apt/lists/*InRelease") else 0
    except (OSError, ValueError):
        at = 0
    days = (time.time() - at) / 86400
    if os.path.exists("/run/reboot-required"):
        return item("updates", "Updates", "warn", "Restart to finish the last update", "updates")
    return item("updates", "Updates", "ok" if at and days < 14 else "warn", "Checked " + ("today" if days < 1 else f"{days:.0f} days ago") if at else "Not checked yet", "updates", None if days < 14 and at else "Check now")

def safety():
    out = []
    s = hooks["security"]() or {}
    if s.get("firewall") is False:
        out.append(item("firewall", "Firewall", "bad", "Off: others on your network can reach this computer", "privacy", "Turn on"))
    elif s:
        out.append(item("firewall", "Firewall", "ok", "On"))
    if s.get("auto_updates") is False:
        out.append(item("autoupdates", "Security fixes", "warn", "They don't install by themselves", "privacy", "Turn on"))
    n = hooks["av"]()
    if n is not None:
        out.append(item("virus", "Virus Protection", "bad" if n else "ok", f"{n} thing{'s' * (n != 1)} in quarantine" if n else "Nothing found", "antivirus"))
    return out

def copies():
    last = hooks["backup"]()
    if last is None:
        return item("backup", "Backup", "warn", "There's no copy of your files", "backup", "Set it up")
    d = (time.time() - last) / 86400
    return item("backup", "Backup", "ok" if d < 14 else "warn", "Last one " + ("today" if d < 1 else f"{d:.0f} day{'s' * (round(d) != 1)} ago"), "backup")

def crashes():
    n = hooks["crashes"]()
    return item("crashes", "Apps", "warn" if n else "ok", f"{n} stopped by themselves this week" if n > 1 else "One stopped by itself this week" if n else "None stopped by itself this week", "crash" if n else None)

def check(_q=None):
    if store.DEV:
        items = [item("space", "Storage", "warn", "8 GB of 512 GB free. Updates need room.", "cleaner", "Clean up"), item("disk", "Samsung SSD 990", "ok", "Healthy · used for 1,204 hours"), item("heat", "Temperature", "ok", "46 °C"),
                 item("memory", "Memory", "ok", "9.1 GB of 16 GB free"), item("backup", "Backup", "warn", "There's no copy of your files", "backup", "Set it up"), item("firewall", "Firewall", "ok", "On"), item("services", "Background services", "ok", "All of them run")]
    else:
        items = []
        for f in (space, drives, memory, heat, battery, updates, safety, copies, services, crashes):
            try:
                r = f()
                items += r if isinstance(r, list) else [r] if r else []
            except (OSError, ValueError, KeyError, TypeError, system.Fail) as e:
                print(f"health: {f.__name__}: {type(e).__name__}: {e}", flush=True)
    items.sort(key=lambda i: {"bad": 0, "warn": 1, "ok": 2}[i["state"]])
    up = float(Path("/proc/uptime").read_text().split()[0]) if os.path.exists("/proc/uptime") else 93000.0
    return {"items": items, "worst": items[0]["state"] if items else "ok", "uptime": up, "boot": _boot()}

def _boot():
    m = re.search(r"= ([\dhmin. s]+?)\s*$", _run("systemd-analyze", "time", timeout=5).splitlines()[0]) if not store.DEV and _run("systemd-analyze", "time", timeout=5) else None
    return m[1] if m else None

SECTION = {"health": (check, lambda _a, _b: check())}
