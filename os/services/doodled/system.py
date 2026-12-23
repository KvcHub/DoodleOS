"""Real system settings, built on standard Linux tools:
NetworkManager (nmcli), BlueZ (bluetoothctl), PipeWire (wpctl/pw-dump), wlr-randr,
brightnessctl, power-profiles-daemon, systemd (timedatectl/localectl/hostnamectl/loginctl),
PackageKit (pkcon), Flatpak, and doodle-admin (our small root helper, via polkit).

Each section has get() -> dict and act(action, args) -> dict. In development
(DOODLE_DEV=1) the calls go to fake.py instead, so the UI can be previewed anywhere.
"""
import glob
import json
import os
import platform
import re
import shutil
import subprocess
import threading
import time
import urllib.parse
from pathlib import Path

import session
import store

class Fail(Exception):
    pass

def sh(*args, inp=None, timeout=15, check=True):
    try:
        r = subprocess.run(args, input=inp, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        raise Fail(f"{args[0]} is not installed")
    except subprocess.TimeoutExpired:
        raise Fail(f"{args[0]} took too long")
    if check and r.returncode != 0:
        raise Fail((r.stderr or r.stdout).strip().splitlines()[-1] if (r.stderr or r.stdout).strip() else f"{args[0]} failed")
    return r.stdout

def quiet(*args, **kw):
    try:
        return sh(*args, check=False, **kw)
    except Fail:
        return ""

def admin(*args, inp=None, timeout=600):
    """Run doodle-admin as root. polkit asks for the password (remembered for a few minutes)."""
    try:
        return sh("pkexec", "/usr/lib/doodle/doodle-admin", *args, inp=inp, timeout=timeout)
    except Exception as e:
        if re.search(r"Request dismissed|Not authorized", str(e)):
            raise type(e)("Nothing was changed, because the password wasn’t given.") from None
        raise

def nm_split(line):
    return [p.replace("\\:", ":").replace("\\\\", "\\") for p in re.split(r"(?<!\\):", line)]

_jobs = {}   # long-running work (updates, scans) reported through events

def job(name, fn):
    def run():
        _jobs[name] = {"state": "running"}
        store.broadcast({"type": "job", "name": name, "job": _jobs[name]})
        try:
            _jobs[name] = {"state": "done", "result": fn()}
        except Exception as e:
            _jobs[name] = {"state": "error", "error": str(e)}
        store.broadcast({"type": "job", "name": name, "job": _jobs[name]})
    if _jobs.get(name, {}).get("state") != "running":
        threading.Thread(target=run, daemon=True).start()
    return {"started": True}

# ---------------------------------------------------------------- Wi-Fi & network
def wifi_saved():
    return [nm_split(l)[0] for l in quiet("nmcli", "-t", "-f", "NAME,TYPE", "con", "show").splitlines()
            if len(nm_split(l)) > 1 and nm_split(l)[1] == "802-11-wireless"]

def wifi_get():
    on = quiet("nmcli", "-t", "-f", "WIFI", "radio").strip() == "enabled"
    nets, seen = [], set()
    for line in quiet("nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "dev", "wifi", "list", "--rescan", "no").splitlines():
        p = nm_split(line)
        if len(p) < 4 or not p[1] or p[1] in seen:
            continue
        seen.add(p[1])
        nets.append({"ssid": p[1], "signal": int(p[2] or 0), "secure": bool(p[3] and p[3] != "--"), "connected": p[0] == "*"})
    saved = wifi_saved()
    for n in nets:
        n["saved"] = n["ssid"] in saved
    other = []
    for l in quiet("nmcli", "-t", "-f", "NAME,TYPE,DEVICE,STATE", "con", "show", "--active").splitlines():
        p = nm_split(l)
        if len(p) > 3 and p[1] in ("802-3-ethernet", "vpn", "wireguard"):
            other.append({"name": p[0], "type": {"802-3-ethernet": "Wired"}.get(p[1], "VPN"), "device": p[2]})
    has_wifi = "wifi" in quiet("nmcli", "-t", "-f", "TYPE", "dev")
    return {"available": has_wifi, "on": on, "networks": sorted(nets, key=lambda n: (-n["connected"], -n["signal"])),
            "connections": other, "online": quiet("nmcli", "-t", "networking", "connectivity").strip() == "full"}

def wifi_scan():
    """Look for networks now and wait for the answer (`nmcli dev wifi rescan` returns before the list is there)."""
    quiet("nmcli", "-t", "-f", "SSID", "dev", "wifi", "list", "--rescan", "yes", timeout=25)

def wifi_connect(ssid, password="", hidden=False):
    ssid = ssid.strip() if hidden else ssid
    if not ssid:
        raise Fail("Type the network’s name first.")
    if not any(n["ssid"] == ssid for n in wifi_get()["networks"]):
        wifi_scan()                                       # it may have come into range since the last look
    was_saved = ssid in wifi_saved()
    if was_saved and not password:
        args = ["nmcli", "--wait", "40", "con", "up", "id", ssid]
    else:
        args = ["nmcli", "--wait", "40", "dev", "wifi", "connect", ssid] + (["password", password] if password else []) + (["hidden", "yes"] if hidden else [])
    try:
        sh(*args, timeout=50)
    except Fail as e:
        why = str(e)
        if not was_saved and ssid in wifi_saved():
            quiet("nmcli", "con", "delete", "id", ssid)   # don't keep a network that never worked
        if "ecrets were required" in why or "property is invalid" in why or "802-11-wireless-security" in why:
            raise Fail("That password didn’t work. Check it and try again.")
        if "No network with SSID" in why:
            raise Fail(f"Can’t find “{ssid}”. Move closer to the router and try again.")
        if "could not be found" in why:                   # WPA3 routers say this for a wrong password too
            raise Fail(f"Couldn’t join “{ssid}”. Check the password, or move closer to the router.")
        if "IP configuration" in why:
            raise Fail(f"Joined “{ssid}”, but the router gave no address. Restart the router and try again.")
        raise Fail(re.sub(r"^Error: ", "", why))

SHARE_KINDS = ("smb", "sftp", "ftp")

def share_uri(address, kind="smb"):
    """'192.168.1.20', 'nas.local/Photos' or '\\\\PC\\Share' -> the address Files understands (smb://…)."""
    a = address.strip().replace("\\", "/")
    m = re.match(r"([a-z]+)://(.*)", a, re.I)
    if m:
        kind, a = m.group(1).lower().replace("ssh", "sftp"), m.group(2)
    a = a.lstrip("/")
    if kind not in SHARE_KINDS + ("ftps", "dav", "davs", "nfs") or not re.match(r"([^\s/@]+@)?(\[[0-9a-fA-F:.]+\]|[\w.-]+)(:\d{1,5})?(/|$)", a) or any(ord(c) < 32 for c in a):
        raise Fail("That doesn’t look like an address. Try something like 192.168.1.20 or nas.local.")
    host, _, path = a.partition("/")
    return f"{kind}://{host}/{urllib.parse.quote(path, safe='/%')}"

def wifi_act(a, x):
    if a == "toggle":
        sh("nmcli", "radio", "wifi", "on" if x.get("on") else "off")
    elif a == "scan":
        wifi_scan()
    elif a == "connect":
        wifi_connect(x["ssid"], x.get("password") or "", bool(x.get("hidden")))
    elif a == "open_share":      # a shared folder on another computer or a NAS, opened in Files
        uri = share_uri(x.get("address", ""), x.get("kind", "smb"))
        try:
            subprocess.Popen(["nautilus", "--new-window", uri], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except FileNotFoundError:
            raise Fail("The Files app is not installed")
    elif a == "disconnect":
        sh("nmcli", "con", "down", "id", x["ssid"])
    elif a == "forget":
        sh("nmcli", "con", "delete", "id", x["ssid"])
    elif a == "import_vpn":       # OpenVPN / WireGuard config file
        kind = "wireguard" if x["path"].endswith(".conf") else "openvpn"
        sh("nmcli", "con", "import", "type", kind, "file", x["path"])
    return wifi_get()

# ---------------------------------------------------------------- Bluetooth
def bt_get():
    if not glob.glob("/sys/class/bluetooth/hci*"):
        return {"available": False, "on": False, "devices": []}
    show = quiet("bluetoothctl", "show", timeout=5)
    if not show.strip():
        return {"available": False, "on": False, "devices": []}
    devs = []
    for l in quiet("bluetoothctl", "devices").splitlines():
        m = re.match(r"Device (\S+) (.+)", l)
        if not m:
            continue
        info = quiet("bluetoothctl", "info", m.group(1))
        g = lambda k: re.search(rf"{k}: (\S+)", info)
        devs.append({"mac": m.group(1), "name": m.group(2), "paired": bool(g("Paired") and g("Paired").group(1) == "yes"),
                     "connected": bool(g("Connected") and g("Connected").group(1) == "yes"),
                     "icon": (g("Icon").group(1) if g("Icon") else "bluetooth"),
                     "battery": int(re.search(r"Battery Percentage: \S+ \((\d+)\)", info).group(1)) if "Battery Percentage" in info else None})
    return {"available": True, "on": "Powered: yes" in show, "devices": sorted(devs, key=lambda d: (-d["connected"], -d["paired"], d["name"])),
            "scanning": _jobs.get("bt-scan", {}).get("state") == "running"}

def bt_act(a, x):
    mac = x.get("mac", "")
    if mac and not re.fullmatch(r"[0-9A-F:]{17}", mac):
        raise Fail("bad device address")
    if a == "toggle":
        sh("bluetoothctl", "power", "on" if x.get("on") else "off")
    elif a == "scan":
        job("bt-scan", lambda: quiet("bluetoothctl", "--timeout", "12", "scan", "on", timeout=20))
    elif a == "connect":
        try:
            if not any(d["mac"] == mac and d["paired"] for d in bt_get()["devices"]):
                sh("bluetoothctl", "--timeout", "20", "pair", mac, timeout=30)
                quiet("bluetoothctl", "trust", mac)
            sh("bluetoothctl", "--timeout", "15", "connect", mac, timeout=25)
        except Fail as e:
            msg = str(e)
            if "org.bluez" in msg or "Failed to" in msg or "took too long" in msg:
                raise Fail("Couldn’t connect. Make sure the device is turned on, nearby, and ready to pair.") from None
            raise
    elif a == "disconnect":
        sh("bluetoothctl", "disconnect", mac)
    elif a == "forget":
        sh("bluetoothctl", "remove", mac)
    return bt_get()

# ---------------------------------------------------------------- Sound
def _vol(target):
    out = quiet("wpctl", "get-volume", target, timeout=3)
    m = re.search(r"Volume: ([\d.]+)", out)
    return (float(m.group(1)) if m else 0.0), "MUTED" in out

def sound_get():
    try:
        dump = json.loads(quiet("pw-dump") or "[]")
    except ValueError:
        dump = []
    defaults = {}
    for o in dump:
        if o.get("type") == "PipeWire:Interface:Metadata" and o.get("props", {}).get("metadata.name") == "default":
            for e in o.get("metadata") or []:
                if e.get("key") in ("default.audio.sink", "default.audio.source"):
                    v = e.get("value")
                    defaults[e["key"]] = v.get("name") if isinstance(v, dict) else v
    outs, ins, streams = [], [], {}
    for o in dump:
        p = (o.get("info") or {}).get("props") or {}
        cls = p.get("media.class")
        if cls == "Stream/Output/Audio" and p.get("media.role") != "event":
            a = stream_app(p)
            streams.setdefault(a["key"], {**a, "ids": []})["ids"].append(o["id"])
        if cls in ("Audio/Sink", "Audio/Source") and not p.get("node.name", "").endswith(".monitor"):
            d = {"id": o["id"], "name": p.get("node.description") or p.get("node.nick") or p.get("node.name"),
                 "default": p.get("node.name") in defaults.values()}
            (outs if cls == "Audio/Sink" else ins).append(d)
    v, m = _vol("@DEFAULT_AUDIO_SINK@")
    iv, im = _vol("@DEFAULT_AUDIO_SOURCE@")
    for a in streams.values():
        a["volume"], a["muted"] = _vol(str(a["ids"][0]))
    return {"startup": startup_sound()[0], "outputs": outs, "inputs": ins, "volume": v, "muted": m, "in_volume": iv, "in_muted": im, "apps": sorted(streams.values(), key=lambda a: a["name"].lower())}

START = Path("/var/lib/doodle/sound/state")                # "1 40 0": on, as loud as now, not muted. Read by /usr/lib/doodle/startup-sound
def startup_sound():
    try:
        a, b, c = START.read_text().split()[:3]
        return a != "0", int(b), c == "1"
    except (OSError, ValueError):
        return True, None, False

def keep_sound(v, m, on=None):
    """The start-up sound plays before anybody is logged in, so it looks here how loud it may be."""
    old = startup_sound()
    if not v and not m and "Volume" not in quiet("wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@", timeout=3):
        v, m = (0.4 if old[1] is None else old[1] / 100), old[2]      # no sound at the moment says nothing about the next start
    new = (old[0] if on is None else bool(on), max(0, min(150, round((v or 0) * 100))), bool(m))
    if new == old:
        return True
    try:
        t = START.with_name(f".{os.getuid()}")
        t.write_text(" ".join(str(int(x)) for x in new) + "\n")
        t.chmod(0o644)
        t.replace(START)
        return True
    except OSError:
        return False

def stream_app(p):
    """Which app is playing: its name and icon from its start button when there is one, else what it calls itself."""
    import apps
    ids = [str(p.get(k) or "") for k in ("pipewire.access.portal.app_id", "application.id", "application.icon_name", "application.process.binary", "application.name", "node.name")]
    low = {i.lower().removesuffix(".desktop") for i in ids if i}
    a = next((x for x in apps.all_apps() if x["id"][:-8].lower() in low or x["name"].lower() in low or os.path.basename(x.get("bin") or "-").lower() in low), None)
    name = a["name"] if a else (p.get("application.name") or p.get("node.description") or p.get("media.name") or "An app")
    return {"key": a["id"] if a else str(name), "name": str(name)[:60], "icon": a["icon"] if a else ""}

def sound_act(a, x):
    if a in ("app_volume", "app_mute"):                 # one app's own volume; WirePlumber remembers it for the next time
        for i in [int(i) for i in (x.get("ids") or [])][:16]:
            if a == "app_volume":
                quiet("wpctl", "set-volume", str(i), f"{max(0.0, min(float(x['value']), 1.5)):.2f}")
            quiet("wpctl", "set-mute", str(i), "1" if a == "app_mute" and x.get("on") else "0")
        return sound_get()
    tgt = "@DEFAULT_AUDIO_SOURCE@" if x.get("input") else "@DEFAULT_AUDIO_SINK@"
    if a == "volume":
        sh("wpctl", "set-volume", "-l", "1.5", tgt, f"{max(0.0, min(float(x['value']), 1.5)):.2f}")
        if float(x["value"]) > 0:
            sh("wpctl", "set-mute", tgt, "0")
    elif a == "mute":
        sh("wpctl", "set-mute", tgt, "toggle" if "on" not in x else ("1" if x["on"] else "0"))
    elif a == "default":
        sh("wpctl", "set-default", str(int(x["id"])))
    elif a == "startup":
        if not keep_sound(*_vol(tgt), on=x.get("on")):
            raise Fail("This account may not change that. Ask somebody who looks after this computer.")
    return sound_get()

# ---------------------------------------------------------------- Displays
NIGHT = ("night_light", "night_temp", "night_when", "night_from", "night_to", "tone")

def display_get():
    try:
        outs = json.loads(quiet("wlr-randr", "--json") or "[]")
    except ValueError:
        outs = []
    res = []
    for o in outs:
        modes = [{"w": m["width"], "h": m["height"], "hz": round(m["refresh"], 2), "current": m.get("current", False),
                  "preferred": m.get("preferred", False)} for m in o.get("modes", [])]
        res.append({"name": o["name"], "label": " ".join(x for x in (o.get("make"), o.get("model")) if x and x != "Unknown") or o["name"],
                    "enabled": o.get("enabled", True), "scale": o.get("scale", 1.0), "transform": o.get("transform", "normal"),
                    "x": (o.get("position") or {}).get("x", 0), "y": (o.get("position") or {}).get("y", 0), "modes": modes,
                    "builtin": o["name"].startswith(("eDP", "LVDS", "DSI"))})
    bl = quiet("brightnessctl", "-m", "-c", "backlight").strip().split(",")
    bright = int(bl[3].rstrip("%")) if len(bl) > 3 else None
    cfg = store.get("display")
    return {"outputs": res, "brightness": bright, **{k: cfg[k] for k in NIGHT}, "sunset": session.place() is not None}

def display_act(a, x):
    if a == "brightness":
        sh("brightnessctl", "-q", "-c", "backlight", "set", f"{max(1, min(int(x['value']), 100))}%")
    elif a == "apply":                     # one output: mode / scale / rotation / position / on-off
        name = x["name"]
        if not re.fullmatch(r"[\w.-]+", name):
            raise Fail("bad output name")
        args = ["wlr-randr", "--output", name]
        if x.get("enabled") is False:
            cur_outs = display_get().get("outputs") or []
            if cur_outs and not any(o.get("enabled") and o.get("name") != name for o in cur_outs):
                raise Fail("At least one screen has to stay on.")
            args.append("--off")
        else:
            args.append("--on")
            if x.get("mode"):
                args += ["--mode", x["mode"]]
            if x.get("scale"):
                args += ["--scale", str(float(x["scale"]))]
            if x.get("transform"):
                args += ["--transform", x["transform"]]
            if "x" in x and "y" in x:
                args += ["--pos", f"{int(x['x'])},{int(x['y'])}"]
        sh(*args)
        outs = store.get("display")["outputs"]
        outs[name] = {k: x[k] for k in ("enabled", "mode", "scale", "transform", "x", "y") if k in x}
        store.update("display", {"outputs": outs})
    elif a == "night_light":
        store.update("display", {k: x[k] for k in NIGHT if k in x})
        store.status_soon()
        session.night_light()
    return display_get()

# ---------------------------------------------------------------- Battery & power
def power_get():
    import energy
    bats = energy.batteries()
    prof = quiet("powerprofilesctl", "get").strip() or None
    profiles = re.findall(r"^\*?\s*([\w-]+):$", quiet("powerprofilesctl", "list"), re.M)
    return {"batteries": bats, "profile": prof, "profiles": profiles, **store.get("power")}

def power_act(a, x):
    if a == "profile":
        sh("powerprofilesctl", "set", x["value"])
    elif a == "settings":
        store.update("power", {k: x[k] for k in ("lock_after_min", "screen_off_min", "sleep_after_min", "lock_on_sleep") if k in x})
        session.idle()
    return power_get()

def power_action(a):
    cmds = {"lock": ["loginctl", "lock-session"], "sleep": ["systemctl", "suspend"], "restart": ["systemctl", "reboot"],
            "shutdown": ["systemctl", "poweroff"], "logout": ["labwc", "--exit"]}
    if a not in cmds:
        raise Fail("unknown power action")
    subprocess.Popen(cmds[a], start_new_session=True)
    return {"ok": True}

# ---------------------------------------------------------------- Date & time
def time_get():
    kv = dict(l.split("=", 1) for l in quiet("timedatectl", "show").splitlines() if "=" in l)
    return {"timezone": kv.get("Timezone", "UTC"), "ntp": kv.get("NTP") == "yes", "synced": kv.get("NTPSynchronized") == "yes",
            "zones": quiet("timedatectl", "list-timezones").split(), "clock_24h": store.get("look")["clock_24h"],
            "show_seconds": store.get("look")["show_seconds"]}

def time_act(a, x):
    if a == "timezone":
        if x["value"] not in quiet("timedatectl", "list-timezones").split():
            raise Fail("unknown time zone")
        sh("timedatectl", "set-timezone", x["value"])
    elif a == "ntp":
        sh("timedatectl", "set-ntp", "true" if x["on"] else "false")
    elif a == "set_time":
        if not re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d(:\d\d)?", x["value"]):
            raise Fail("bad time")
        sh("timedatectl", "set-time", x["value"])
    elif a == "clock":
        store.update("look", {k: x[k] for k in ("clock_24h", "show_seconds") if k in x})
    return time_get()

# ---------------------------------------------------------------- Language, region & keyboard
def _layouts():
    out, sect = [], None
    try:
        for l in open("/usr/share/X11/xkb/rules/evdev.lst", encoding="utf-8"):
            if l.startswith("!"):
                sect = l[1:].strip()
            elif sect == "layout" and l.strip():
                k, _, v = l.strip().partition(" ")
                out.append({"id": k, "name": v.strip()})
    except OSError:
        pass
    return sorted(out, key=lambda o: o["name"])

def region_get():
    st = quiet("localectl", "status")
    lang = (re.search(r"LANG=(\S+)", st) or [None, "en_US.UTF-8"])[1]
    supported = []
    try:
        supported = sorted({l.split()[0] for l in open("/usr/share/i18n/SUPPORTED") if "UTF-8" in l})
    except OSError:
        pass
    return {"language": lang, "installed": quiet("locale", "-a").split(), "available": supported,
            "layouts": _layouts(), "layout": store.get("input")["layout"], "variant": store.get("input")["variant"]}

def region_act(a, x):
    if a == "language":
        loc = x["value"]
        if not re.fullmatch(r"[a-z]{2,3}(_[A-Z]{2})?(@\w+)?\.UTF-8", loc):
            raise Fail("bad language")
        admin("set-locale", loc)           # generates the locale if needed, then localectl
    elif a == "layout":
        lay = x["value"]
        if not re.fullmatch(r"[a-z]{2,3}(,[a-z]{2,3})*", lay):
            raise Fail("bad keyboard layout")
        store.update("input", {"layout": lay, "variant": x.get("variant", "")})
        session.labwc()
        quiet("localectl", "set-x11-keymap", lay.split(",")[0])
    return region_get()

# ---------------------------------------------------------------- Mouse, trackpad & keyboard feel
def input_get():
    return {**store.get("input"), "touchpad": bool(glob.glob("/sys/class/input/*/device/name") and
            "touchpad" in quiet("sh", "-c", "cat /sys/class/input/*/device/name").lower())}

def input_act(a, x):
    keys = ("natural_scroll", "tap_to_click", "gestures", "pointer_speed", "repeat_rate", "repeat_delay")
    store.update("input", {k: x[k] for k in keys if k in x})
    session.labwc()
    return input_get()

# ---------------------------------------------------------------- Users
def users_get():
    me = os.environ.get("USER") or quiet("id", "-un").strip()
    admins = quiet("getent", "group", "sudo").strip().split(":")[-1].split(",")
    users = []
    for l in quiet("getent", "passwd").splitlines():
        p = l.split(":")
        if p[0] in ("guest", "kiosk") and os.path.exists(f"/etc/doodleos/{p[0]}.account"):
            continue                       # they have their own switches (guests.py)
        if len(p) > 6 and 1000 <= int(p[2]) < 60000 and not p[6].endswith(("nologin", "false")):
            users.append({"name": p[0], "full": p[4].split(",")[0] or p[0], "admin": p[0] in admins, "me": p[0] == me,
                          "avatar": os.path.exists(os.path.join(p[5], ".face"))})
    return {"users": users, "me": me}

def users_act(a, x):
    name = x.get("name", "")
    if name and not re.fullmatch(r"[a-z_][a-z0-9_-]{0,31}", name):
        raise Fail("Usernames use lowercase letters, numbers, - and _")
    if a in ("add", "password"):
        pw = str(x.get("password", ""))
        if len(pw) < 4 or any(ord(c) < 32 for c in pw):
            raise Fail("Choose a password with at least 4 characters.")
    if a in ("add", "fullname"):
        full = str(x.get("full", name))
        if any(c in full for c in ":,\n\r\0"):
            raise Fail("Names can’t contain : or ,")
    if a == "add":
        admin("user-add", name, x.get("full", name), "admin" if x.get("admin") else "standard", inp=x["password"] + "\n")
    elif a == "delete":
        admin("user-delete", name, "keep-files" if x.get("keep_files") else "delete-files")
    elif a == "password":
        admin("user-password", name, inp=x["password"] + "\n")
    elif a == "admin":
        admin("user-admin", name, "on" if x["on"] else "off")
    elif a == "fullname":
        admin("user-fullname", name, x["full"])
    elif a == "avatar":
        src = Path(str(x.get("path", "")))
        if not src.is_file() or src.stat().st_size > 15_000_000:
            raise Fail("Pick an image file under 15 MB.")
        shutil.copyfile(src, store.HOME / ".face")
    return users_get()

# ---------------------------------------------------------------- Storage
_du_cache = {}

def storage_get():
    disks = []
    for l in quiet("df", "-B1", "--output=source,fstype,size,used,avail,target", "-x", "tmpfs", "-x", "devtmpfs",
                   "-x", "efivarfs", "-x", "squashfs", "-x", "overlay").splitlines()[1:]:
        p = l.split()
        if len(p) >= 6 and p[5] in ("/", "/home") or (len(p) >= 6 and p[5].startswith(("/media", "/run/media"))):
            disks.append({"device": p[0], "fs": p[1], "size": int(p[2]), "used": int(p[3]), "free": int(p[4]), "mount": p[5]})
    return {"disks": disks, "breakdown": _du_cache.get("home"), "scanning": _jobs.get("du", {}).get("state") == "running"}

def _du():
    res = []
    for name in ("Documents", "Downloads", "Pictures", "Music", "Videos", "Desktop", ".cache", ".local/share/doodle/models",
                 ".local/share/flatpak", ".local/share/Trash"):
        p = store.HOME / name
        if p.exists():
            out = quiet("du", "-sb", str(p), timeout=120).split()
            if out:
                res.append({"name": {"" : name, ".cache": "Caches", ".local/share/doodle/models": "AI models",
                                     ".local/share/flatpak": "Apps (yours)", ".local/share/Trash": "Trash"}.get(name, name),
                            "bytes": int(out[0])})
    _du_cache["home"] = sorted(res, key=lambda r: -r["bytes"])
    return _du_cache["home"]

def storage_act(a, x):
    if a == "scan":
        return job("du", _du)
    if a == "empty_trash":
        quiet("gio", "trash", "--empty", timeout=60)
        for sub in ("files", "info"):
            td = store.HOME / ".local/share/Trash" / sub
            if td.is_dir():
                for child in td.iterdir():
                    shutil.rmtree(child, ignore_errors=True) if child.is_dir() and not child.is_symlink() else child.unlink(missing_ok=True)
    elif a == "clear_cache":
        for p in (store.HOME / ".cache").glob("*"):
            if p.name not in ("doodle", "fontconfig"):
                shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)
    elif a == "unused_apps":
        quiet("flatpak", "uninstall", "--unused", "-y", "--user", timeout=300)
        admin("clean-system")
    return storage_get()

# ---------------------------------------------------------------- Software updates
def updates_get():
    return {"live": os.path.exists("/run/live/overlay"), "job": _jobs.get("updates"), "install": _jobs.get("install-updates"), "undo": _undo_point(), "undo_job": _jobs.get("undo-update"),
            "last_check": store.get("updates_checked") if "updates_checked" in store.settings() else None,
            "firmware": _firmware().state(), "fw_job": _jobs.get("firmware")}

def _firmware():
    import firmware
    return firmware

def _undo_point():
    """The snapshot taken before the newest update (doodle-admin snapshot before-update)."""
    try:
        names = sorted(n for n in os.listdir("/.snapshots") if re.fullmatch(r"\d{4}-\d\d-\d\d_\d{6}-before-update", n))
    except OSError:
        return None
    if not names:
        return None
    n = names[-1]
    try:
        if Path("/var/lib/doodle/undone").read_text().strip() == n:     # undone already
            return None
    except OSError:
        pass
    return {"name": n, "when": time.mktime(time.strptime(n[:17], "%Y-%m-%d_%H%M%S"))}

def _undo(name):
    admin("rollback", name, timeout=900)
    return {"restart": True}

def _why_not(text):
    """What went wrong with an update, in words that help."""
    t = text.lower()
    if quiet("nmcli", "-t", "networking", "connectivity").strip() in ("none", "limited", "portal") or "whilst offline" in t or "could not resolve" in t or "temporary failure resolving" in t:
        return "You’re not online. Connect to Wi-Fi or plug in a network cable, then try again."
    if "not valid yet" in t or "is expired" in t:
        return "This computer’s date or time is wrong. Set it in Settings › Date & Time, then try again."
    if "dismissed" in t or "not authorized" in t or "authentication" in t:
        return "Updates need an administrator’s password. Press Update now to try again."
    if "enough free space" in t or "no space left" in t:
        return "There isn’t enough free space. Make some in Settings › Storage, then try again."
    if "could not get lock" in t or "unable to acquire" in t or "is another process" in t:
        return "Another update or installation is running. Try again in a few minutes."
    return text.strip()[-300:] or "The update didn’t finish. Try again."

def _check():
    try:
        sh("pkcon", "refresh", "force", "--noninteractive", timeout=600)
    except Fail as e:
        # One source that doesn't answer shouldn't hide updates from the others. But never say "up to date" when nobody could look.
        found = _list_updates() if "whilst offline" not in str(e) else {"count": 0}
        if not found["count"]:
            raise Fail(_why_not(str(e)))
        return found
    return _list_updates()

def _list_updates():
    sys_up = []
    for l in quiet("pkcon", "get-updates", "--plain", "--noninteractive", timeout=300).splitlines():
        m = re.match(r"\s*(\w+)\s+(\S+?)-(\d\S*)\.(\w+)\s+\((\S+)\)", l)
        if m and m.group(1) not in ("Install", "Remove"):       # what comes along isn't an update of its own
            sys_up.append({"name": m.group(2), "version": m.group(3), "kind": m.group(1)})
    fp = [l.split("\t")[0] for l in quiet("flatpak", "remote-ls", "--updates", "--columns=name", timeout=300).splitlines() if l.strip()]
    store.update("updates_checked", time.time())
    return {"system": sys_up, "apps": fp, "count": len(sys_up) + len(fp)}

def _install():
    known = (_jobs.get("updates") or {}).get("result")
    if not known or known["system"]:
        try:
            admin("update", timeout=7200)     # asks for the password once; saves a snapshot first
        except Fail as e:
            raise Fail(_why_not(str(e)))
    quiet("flatpak", "update", "-y", "--noninteractive", timeout=3600)
    _jobs["updates"] = {"state": "done", "result": _list_updates()}       # or the page would go on offering what's just been installed
    return {"reboot": os.path.exists("/run/reboot-required")}

def updates_act(a, x):
    if a.startswith("fw_"):
        _firmware().act(a, x)
        return updates_get()
    if a == "check":
        return job("updates", _check)
    if a == "install":
        return job("install-updates", _install)
    if a == "undo":
        u = _undo_point()
        if not u or x.get("name") != u["name"]:
            raise Fail("There's no update to undo.")
        job("undo-update", lambda: _undo(u["name"]))
    return updates_get()

# ---------------------------------------------------------------- About
def about_get():
    osr = dict(l.strip().split("=", 1) for l in open("/etc/os-release") if "=" in l) if os.path.exists("/etc/os-release") else {}
    cpu = (re.search(r"model name\s*:\s*(.+)", open("/proc/cpuinfo").read()) or [None, platform.processor() or platform.machine()])[1] \
        if os.path.exists("/proc/cpuinfo") else platform.machine()
    mem = 0
    if os.path.exists("/proc/meminfo"):
        mem = int(open("/proc/meminfo").readline().split()[1]) * 1024
    model = ""
    for f in ("/sys/firmware/devicetree/base/model", "/sys/class/dmi/id/product_name"):
        if os.path.exists(f):
            model = open(f, errors="ignore").read().strip("\0\n ")
            break
    gpu = quiet("sh", "-c", "lspci 2>/dev/null | grep -iE 'vga|3d|display' | head -1 | cut -d: -f3").strip()
    return {"name": quiet("hostnamectl", "hostname").strip() or platform.node(), "os": osr.get("PRETTY_NAME", "DoodleOS").strip('"'),
            "version": osr.get("VERSION_ID", "").strip('"'), "kernel": platform.release(), "arch": platform.machine(),
            "cpu": cpu.strip(), "cores": os.cpu_count(), "memory": mem, "model": model, "gpu": gpu}

def about_act(a, x):
    if a == "rename":
        name = x["value"].strip()
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 '-]{0,62}", name):
            raise Fail("Use letters, numbers, spaces and dashes")
        sh("hostnamectl", "set-hostname", "--pretty", name)
        sh("hostnamectl", "set-hostname", "--static", re.sub(r"[^a-z0-9-]", "-", name.lower()).strip("-") or "doodleos")
    return about_get()

# ---------------------------------------------------------------- Default apps
DEFAULT_KINDS = {"browser": "x-scheme-handler/https", "mail": "x-scheme-handler/mailto", "files": "inode/directory",
                 "text": "text/plain", "images": "image/png", "video": "video/mp4", "music": "audio/mpeg", "pdf": "application/pdf"}

def defaults_get():
    import apps
    cur = {k: quiet("xdg-mime", "query", "default", m).strip() for k, m in DEFAULT_KINDS.items()}
    cands = {k: [] for k in DEFAULT_KINDS}
    for a in apps.all_apps():
        mimes = a.get("mime", [])
        for k, m in DEFAULT_KINDS.items():
            if m in mimes or (k == "browser" and "x-scheme-handler/http" in mimes):
                cands[k].append({"id": a["id"], "name": a["name"], "icon": a["icon"]})
    return {"current": cur, "choices": cands}

def defaults_act(a, x):
    kind, app = x["kind"], x["app"]
    if kind not in DEFAULT_KINDS or not re.fullmatch(r"[\w.-]+\.desktop", app):
        raise Fail("bad default app")
    if kind == "browser":
        for m in ("x-scheme-handler/http", "x-scheme-handler/https", "text/html"):
            sh("xdg-mime", "default", app, m)
    elif kind == "images":
        for m in ("image/png", "image/jpeg", "image/gif", "image/webp", "image/svg+xml"):
            sh("xdg-mime", "default", app, m)
    elif kind == "video":
        for m in ("video/mp4", "video/webm", "video/x-matroska", "video/quicktime"):
            sh("xdg-mime", "default", app, m)
    elif kind == "music":
        for m in ("audio/mpeg", "audio/flac", "audio/ogg", "audio/x-wav"):
            sh("xdg-mime", "default", app, m)
    else:
        sh("xdg-mime", "default", app, DEFAULT_KINDS[kind])
    return defaults_get()

# ---------------------------------------------------------------- Printers
# CUPS finds modern printers by itself (over the network and over USB). Older ones that need a driver are added in
# the printer app (system-config-printer), opened from here.
TEST_PAGE = "/usr/share/cups/data/default-testpage.pdf"

def _lp(*args, **kw):
    return quiet("env", "LC_ALL=C", *args, **kw)

def _lpoptions():
    return Path.home() / ".cups/lpoptions"

def printer_chosen():
    """The printer that print dialogs start with. `lpoptions -d` can't save one that was found by itself, so we write the file."""
    try:
        return next((l.split()[1] for l in _lpoptions().read_text().splitlines() if re.match(r"Default\s+\S", l, re.I)), "")
    except (OSError, UnicodeDecodeError):
        return ""

def choose_printer(name):
    f = _lpoptions()
    try:
        old = [l.split(None, 2) for l in f.read_text().splitlines() if len(l.split()) > 1]
    except (OSError, UnicodeDecodeError):
        old = []
    mine = next((l[2:] for l in old if l[1] == name), [])                       # options saved for it stay
    rest = [["Dest", *l[1:]] for l in old if l[1] != name and (l[0].lower() != "default" or len(l) > 2)]
    f.parent.mkdir(mode=0o700, exist_ok=True)
    tmp = f.with_name("lpoptions.new")
    tmp.write_text("".join(" ".join(l) + "\n" for l in [["Default", name, *mine], *rest]))
    os.replace(tmp, f)

def only_printer():
    """With one printer there's nothing to choose: print dialogs start with it."""
    names = [p["id"] for p in printers_get()["printers"]]
    if len(names) == 1 and printer_chosen() != names[0]:
        choose_printer(names[0])

def printers_get():
    import apps
    found, chosen = [], printer_chosen()
    for line in _lp("lpstat", "-l", "-e").splitlines():       # "Office_Printer network none ipps://…"
        p = line.split()
        if len(p) >= 2 and not line[0].isspace():
            found.append({"id": p[0], "name": re.sub(r"^Printer_(\d+)_(\d+)_(\d+)_(\d+)(_\d+)?$", r"Printer at \1.\2.\3.\4", p[0]).replace("_", " ").strip(), "added": p[1] == "permanent", "chosen": p[0] == chosen})
    jobs = []
    for line in _lp("lpstat", "-o").splitlines():             # "Office_Printer-12  ada  1024  Sat 12 Dec …"
        j = line.split()
        if j and re.fullmatch(r".+-\d+", j[0]):
            jobs.append({"id": j[0], "printer": j[0].rsplit("-", 1)[0].replace("_", " ")})
    return {"printers": found, "jobs": jobs, "ready": bool(shutil.which("lpstat")), "manager": bool(apps.get("system-config-printer.desktop"))}

def printers_act(a, x):
    import apps
    if a == "test":
        if x.get("id") not in [p["id"] for p in printers_get()["printers"]]:
            raise Fail("That printer isn't there any more. Check that it's on.")
        sh("lp", "-d", x["id"], "-t", "DoodleOS test page", TEST_PAGE, timeout=30)
    elif a == "choose":
        if x.get("id") not in [p["id"] for p in printers_get()["printers"]]:
            raise Fail("That printer isn't there any more. Check that it's on.")
        choose_printer(x["id"])
    elif a == "cancel":
        if not re.fullmatch(r"[^\s/-][^\s/]*-\d+", str(x.get("id"))):
            raise Fail("bad print job")
        sh("cancel", x["id"])
    elif a == "add":                                         # by address: a printer that speaks IPP but isn't found by itself
        h = str(x.get("address", "")).strip()
        if not re.fullmatch(r"[A-Za-z0-9]([A-Za-z0-9.-]{0,120}[A-Za-z0-9])?(:\d{1,5})?", h):
            raise Fail("That isn't an address. It looks like 192.168.1.50.")
        name = "Printer_" + re.sub(r"[^A-Za-z0-9]", "_", h)
        for path in ("ipp/print", "ipp", ""):
            r = subprocess.run(["lpadmin", "-p", name, "-E", "-v", f"ipp://{h}/{path}", "-m", "everywhere", "-D", f"Printer at {h}"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=40, check=False)
            if not r.returncode:
                break
            if re.search(r"Forbidden|Unauthorized|not authorized", r.stderr, re.I):
                raise Fail("Only an administrator of this computer can add a printer this way.")
        else:
            quiet("lpadmin", "-x", name)
            raise Fail("No printer answers at that address. Check the address, and that the printer is on.")
    elif a == "manage":
        if not apps.get("system-config-printer.desktop"):
            raise Fail("The printer app isn't installed. Get the newest update in Settings › Software Update.")
        apps.launch("system-config-printer.desktop")
    return printers_get()

# ---------------------------------------------------------------- App compatibility
def compat_get():
    return {"wine": bool(shutil.which("wine")), "darling": bool(shutil.which("darling")),
            "steam": bool(quiet("flatpak", "info", "com.valvesoftware.Steam").strip()), **store.get("compat"),
            "job": _jobs.get("compat")}

def compat_act(a, x):
    if a in ("install_wine", "remove_wine"):
        return job("compat", lambda: admin(a.replace("_", "-")))
    if a == "settings":
        store.update("compat", {"ask_every_time": bool(x.get("ask_every_time"))})
    return compat_get()

# ---------------------------------------------------------------- Notifications
def notif_get():
    return {"dnd": "do-not-disturb" in quiet("makoctl", "mode"), **store.get("notifications")}

def notif_act(a, x):
    if a == "set":
        v = {k: bool(x[k]) for k in ("history", "quiet_sharing") if k in x}
        if isinstance(x.get("history_skip"), list):
            v["history_skip"] = [str(i)[:200] for i in x["history_skip"]][:200]
        store.update("notifications", v)
        return notif_get()
    on = bool(x.get("on"))
    quiet("makoctl", "mode", "-a" if on else "-r", "do-not-disturb")
    store.update("notifications", {"dnd": on})
    store.broadcast({"type": "status"})
    return notif_get()

# ---------------------------------------------------------------- quick status for the top bar
def bt_powered():
    """Bluetooth on?  Read from sysfs/rfkill so it's instant, and skip entirely when there's no adapter
    (bluetoothctl waits a long time for a controller that isn't there)."""
    if not glob.glob("/sys/class/bluetooth/hci*"):
        return False
    for r in glob.glob("/sys/class/rfkill/rfkill*"):
        try:
            if open(f"{r}/type").read().strip() == "bluetooth":
                return open(f"{r}/soft").read().strip() == "0" and open(f"{r}/hard").read().strip() == "0" and \
                    "Powered: yes" in quiet("bluetoothctl", "show", timeout=3)
        except OSError:
            pass
    return "Powered: yes" in quiet("bluetoothctl", "show", timeout=3)

def status():
    w = {}
    for l in quiet("nmcli", "-t", "-f", "TYPE,STATE,CONNECTION", "dev", timeout=3).splitlines():
        p = nm_split(l)
        if len(p) >= 3 and p[1] == "connected" and p[0] in ("wifi", "ethernet"):
            w = {"type": p[0], "name": p[2]}
            break
    sig = 0
    if w.get("type") == "wifi":
        for l in quiet("nmcli", "-t", "-f", "IN-USE,SIGNAL", "dev", "wifi", "list", "--rescan", "no").splitlines():
            if l.startswith("*"):
                sig = int(nm_split(l)[1] or 0)
    v, m = _vol("@DEFAULT_AUDIO_SINK@")
    bats = power_get()["batteries"]
    keep_sound(v, m)
    return {"net": {**w, "signal": sig, "wifi_on": quiet("nmcli", "-t", "-f", "WIFI", "radio", timeout=3).strip() == "enabled"},
            "bt": bt_powered(), "volume": v, "muted": m,
            "battery": bats[0] if bats else None, "dnd": store.get("notifications")["dnd"],
            "brightness": display_get()["brightness"] if glob.glob("/sys/class/backlight/*") else None}

SECTIONS = {
    "wifi": (wifi_get, wifi_act), "bluetooth": (bt_get, bt_act), "sound": (sound_get, sound_act),
    "display": (display_get, display_act), "power": (power_get, power_act), "time": (time_get, time_act),
    "region": (region_get, region_act), "input": (input_get, input_act), "users": (users_get, users_act),
    "storage": (storage_get, storage_act), "updates": (updates_get, updates_act), "about": (about_get, about_act),
    "defaults": (defaults_get, defaults_act), "compat": (compat_get, compat_act), "notifications": (notif_get, notif_act),
    "printers": (printers_get, printers_act),
}
