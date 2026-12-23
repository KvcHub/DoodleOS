"""Bridge between the Installer app and the root helper /usr/lib/doodle/doodle-install.
The live user may run that one helper through sudo without a password (see /etc/sudoers.d/doodle-live)."""
import json
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

import store

HELPER = os.environ.get("DOODLE_INSTALL_BIN", "/usr/lib/doodle/doodle-install")
_state = {"state": "idle"}
_lock = threading.Lock()

def _helper(*args, inp=None):
    r = subprocess.run(["sudo", "-n", HELPER, *args], input=inp, capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise RuntimeError((r.stderr or r.stdout).strip()[-300:] or "installer helper failed")
    return json.loads(r.stdout)

def _timezones():
    try:
        out = subprocess.run(["timedatectl", "list-timezones"], capture_output=True, text=True, timeout=10).stdout.split()
    except (OSError, subprocess.TimeoutExpired):
        out = []
    return out or ["UTC"]

def _languages():
    langs = set()
    for f in ("/usr/share/i18n/SUPPORTED",):
        if os.path.exists(f):
            for line in Path(f).read_text().splitlines():
                m = re.match(r"([a-z]{2,3}_[A-Z]{2})\.UTF-8 UTF-8", line)
                if m:
                    langs.add(m.group(1) + ".UTF-8")
    return sorted(langs) or ["en_US.UTF-8"]

def _guess_tz():
    """What the live system thinks, unless that's just UTC: then where its internet connection is."""
    try:
        tz = os.path.realpath("/etc/localtime").split("zoneinfo/")[1]
        if tz not in ("UTC", "Etc/UTC"):
            return tz
    except (OSError, IndexError):
        pass
    return located()

# ---------------------------------------------------------------- where is this computer? (only on the USB stick)
LOOKUP = "https://geoip.ubuntu.com/lookup"      # Canonical's, for Ubuntu's installer: it sees the internet address, nothing else
_where = {"tz": None, "at": 0}

WIFI_LOOKUP = "https://api.beacondb.net/v1/geolocate"   # beaconDB: free and open, from the Wi-Fi networks around (no account)

def _zones():
    """{zone: (lat, lon)} from tzdata's own list: every time zone and its main city."""
    out = {}
    try:
        for line in open("/usr/share/zoneinfo/zone1970.tab", encoding="utf-8"):
            p = line.split("\t")
            m = re.fullmatch(r"([+-]\d{4,6})([+-]\d{5,7})", p[1]) if len(p) > 2 and not line.startswith("#") else None
            if m:
                f = lambda v, d: int(v[0] + "1") * (int(v[1:d + 1]) + int(v[d + 1:d + 3]) / 60 + (int(v[d + 3:d + 5]) / 3600 if len(v) > d + 3 else 0))
                out[p[2].strip()] = (f(m[1], 2), f(m[2], 3))
    except OSError:
        pass
    return out

def _km(a, b):
    import math
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 12742 * math.asin(min(1, math.sqrt(h)))

def _wifi_place():
    """(lat, lon) from the Wi-Fi networks this computer can see (their names aren't sent, only their hardware
    addresses and strength), or None. Only on the USB stick, only until the time zone is known."""
    try:
        out = subprocess.run(["nmcli", "-t", "-f", "BSSID,SIGNAL", "dev", "wifi", "list"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    aps = []
    for line in out.splitlines():
        m = re.fullmatch(r"((?:[0-9A-F]{2}\\:){5}[0-9A-F]{2}):(\d+)", line.strip(), re.I)
        if m:
            aps.append({"macAddress": m[1].replace("\\", "").lower(), "signalStrength": int(m[2]) // 2 - 100})
    if len(aps) < 2:
        return None
    body = json.dumps({"considerIp": False, "wifiAccessPoints": sorted(aps, key=lambda a: -a["signalStrength"])[:20]}).encode()
    try:
        req = urllib.request.Request(WIFI_LOOKUP, body, {"Content-Type": "application/json", "User-Agent": "DoodleOS installer"})
        with urllib.request.urlopen(req, timeout=6) as r:
            loc = json.loads(r.read(4000))["location"]
        return float(loc["lat"]), float(loc["lng"])
    except (OSError, ValueError, KeyError, TypeError):
        return None

def located():
    """The time zone of where this computer is, or "" (no internet, or no answer). The Wi-Fi networks around say
    where it is (that works through a VPN too); the internet address is the second opinion, and wins near a border."""
    if _where["tz"] or time.time() - _where["at"] < 20:
        return _where["tz"] or ""
    _where["at"] = time.time()
    by_ip = ""
    try:
        req = urllib.request.Request(LOOKUP, headers={"User-Agent": "DoodleOS installer"})
        with urllib.request.urlopen(req, timeout=4) as r:
            m = re.search(r"<TimeZone>([A-Za-z]+(?:/[A-Za-z0-9_+-]+){1,2})</TimeZone>", r.read(4000).decode("utf-8", "replace"))
        if m and os.path.isfile(f"/usr/share/zoneinfo/{m[1]}"):
            by_ip = m[1]
    except (OSError, ValueError):
        pass
    here, zones = _wifi_place(), _zones()
    by_wifi = min(zones, key=lambda z: _km(here, zones[z])) if here and zones else ""
    # The internet address's time zone, unless the Wi-Fi says this is far from there (a VPN, a phone's hotspot abroad)
    if by_ip and (not by_wifi or by_ip not in zones or _km(here, zones[by_ip]) < 600):
        _where["tz"] = by_ip
    elif by_wifi and os.path.isfile(f"/usr/share/zoneinfo/{by_wifi}"):
        _where["tz"] = by_wifi
    return _where["tz"] or ""

def set_clock_from_place(tries=60):
    """On the USB stick the clock starts as UTC: once there's internet, the right time zone (so dark mode and the clock fit)."""
    for _ in range(tries):
        z = located()
        if z:
            try:
                _helper("timezone", z)
            except (RuntimeError, OSError, ValueError, subprocess.TimeoutExpired):
                pass
            return z
        time.sleep(5)
    return ""

def info():
    if store.DEV:
        return {"uefi": True, "secure_boot": True, "arch": "x86_64", "memory": 16e9, "live": True, "min_bytes": 24 * 1024**3,
                "timezones": ["America/New_York", "America/Chicago", "America/Los_Angeles", "Europe/London", "Europe/Berlin", "Europe/Istanbul", "Asia/Tokyo", "Australia/Sydney", "UTC"],
                "languages": ["de_DE.UTF-8", "en_GB.UTF-8", "en_US.UTF-8", "es_ES.UTF-8", "fr_FR.UTF-8", "ja_JP.UTF-8", "tr_TR.UTF-8"],
                "layouts": [{"id": "us", "name": "English (US)"}, {"id": "gb", "name": "English (UK)"}, {"id": "de", "name": "German"}, {"id": "fr", "name": "French"}, {"id": "tr", "name": "Turkish"}],
                "guess_tz": "Europe/London", "state": _state}
    import system
    base = _helper("info")
    return {**base, "timezones": _timezones(), "languages": _languages(), "layouts": system._layouts(), "guess_tz": _guess_tz(), "state": _state}

def disks():
    if store.DEV:
        return [{"path": "/dev/nvme0n1", "name": "Samsung SSD 980", "size": 512110190592, "kind": "NVMe SSD", "removable": False, "table": "gpt",
                 "systems": ["Windows"], "free": 96 * 1024**3, "busy": False,
                 "parts": [{"path": "/dev/nvme0n1p1", "size": 104857600, "fs": "vfat", "label": "", "type": "C12A7328-F81F-11D2-BA4B-00A0C93EC93B", "mounted": False},
                           {"path": "/dev/nvme0n1p3", "size": 400e9, "fs": "ntfs", "label": "Windows", "type": "EBD0A0A2-B9E5-4433-87C0-68B6B72699C7", "mounted": False}]},
                {"path": "/dev/sda", "name": "WD Blue", "size": 1000204886016, "kind": "SATA drive", "removable": False, "table": "gpt",
                 "systems": [], "free": 0, "busy": False, "parts": [{"path": "/dev/sda1", "size": 1000e9, "fs": "ext4", "label": "Backup", "type": "", "mounted": False}]}]
    return _helper("disks")

def unlock():
    """The live system runs from a partition on the internal disk (so that disk isn't offered): restart into
    memory mode (doodle-install reboot-toram), after which it is. Restarts the computer."""
    if store.DEV:
        return {"ok": True}
    r = subprocess.run(["sudo", "-n", HELPER, "reboot-toram"], capture_output=True, text=True, timeout=60)
    for line in r.stdout.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get("error"):
            raise RuntimeError(ev["error"])
    if r.returncode:
        raise RuntimeError((r.stderr or r.stdout).strip()[-300:] or "couldn't restart into memory mode")
    return {"ok": True}

def state():
    return dict(_state)

def start(plan):
    with _lock:
        if _state.get("state") == "running":
            return state()
        _state.clear(); _state.update(state="running", step="disk", pct=0, msg="Starting")
    threading.Thread(target=_fake if store.DEV else _run, args=(plan,), daemon=True).start()
    return state()

def _update(**kw):
    _state.update(kw)
    store.broadcast({"type": "install", **_state})

def _hold_sleep():
    """No sleep while it installs, if possible not even when a laptop's lid is closed: a half-written disk doesn't
    start. Holding off the lid needs an active login session, so each hold is tried first; without one, the install
    runs anyway (systemd-inhibit would otherwise refuse to start it at all)."""
    if not shutil.which("systemd-inhibit"):
        return []
    for what in ("sleep:idle:handle-lid-switch", "sleep:idle"):
        cmd = ["systemd-inhibit", f"--what={what}", "--who=DoodleOS installer", "--why=Installing DoodleOS", "--mode=block"]
        try:
            if subprocess.run([*cmd, "true"], capture_output=True, timeout=10).returncode == 0:
                return cmd
        except (OSError, subprocess.SubprocessError):
            pass
    return []

def _run(plan):
    try:
        p = subprocess.Popen([*_hold_sleep(), "sudo", "-n", HELPER, "run"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        p.stdin.write(json.dumps(plan)); p.stdin.close()
        for line in p.stdout:
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            if "error" in ev:
                _update(state="error", error=ev["error"])
            elif ev.get("done"):
                _update(state="done", pct=100, msg="Done")
            elif "step" in ev:
                _update(step=ev["step"], pct=ev.get("pct", _state.get("pct", 0)), msg=ev.get("msg", ""))
        rc = p.wait()
        if rc and _state.get("state") == "running":
            _update(state="error", error=(p.stderr.read() or "The installer stopped unexpectedly.").strip()[-300:])
    except Exception as e:     # never leave the UI spinning
        _update(state="error", error=str(e))

def _fake(plan):
    for step, pct, msg in [("disk", 2, "Preparing the disk"), ("format", 6, "Formatting")] + [("copy", p, "Copying files") for p in range(10, 81, 5)] + \
                          [("configure", 82, "Setting up your account"), ("boot", 90, "Making it start up"), ("finish", 98, "Finishing")]:
        _update(step=step, pct=pct, msg=msg)
        time.sleep(0.35)
    _update(state="done", pct=100, msg="Done")
