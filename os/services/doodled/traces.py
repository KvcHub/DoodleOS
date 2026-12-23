"""Settings › What Apps Did: which app used the camera, the microphone or the screen's picture, when, and how much each one
sent and received. The last seven days, on this computer only.

Camera, microphone and screen come from PipeWire (pw-dump tells every change as it happens) and from the device files for
programs that go around it. The internet is counted by the kernel (rust/admin/src/count.rs). Nothing is an app's own word."""
import ctypes
import glob
import json
import os
import re
import struct
import subprocess
import threading
import time

import apps
import store

KINDS = ("cam", "mic", "screen")
DAYS = 7
NET = os.environ.get("DOODLE_NET", "/run/doodle-net")
_lock = threading.RLock()
_log = {}                                   # "2026-12-14" -> app -> {"name", "cam": [[from, to], …], …}
_now = {}                                   # (app, kind) -> the entry that is still running
_from = {"pipewire": set(), "device": set(), "own": set()}
hooks = {"recording": lambda: None}         # what DoodleOS's own screen recorder is taking: None or "", "microphone", "both"…

def _file():
    return store.DATA / "traces.json"

def _day(t=None):
    return time.strftime("%Y-%m-%d", time.localtime(t))

# ---------------------------------------------------------------- who is it?
def _label(app):
    """What an app is called. Programs without a place in All apps keep their own name."""
    a = apps.get(app) or {}
    if a:
        return a["name"]
    if app == "doodleos":
        return "DoodleOS"
    if app.startswith("doodle:"):
        import sdk
        return next((x["name"] for x in sdk.listing() if x["id"] == app[7:]), app[7:])
    return app.split(":", 1)[-1].removesuffix(".desktop")

def who(pid, procs, owner):
    """The app a process belongs to. What isn't an app is named by its program, so nothing is left out."""
    if owner.get(pid):
        return owner[pid]
    p, hops, me = procs.get(pid), 0, os.getpid()
    if p and os.path.basename(p["exe"] or (p["argv"] or [""])[0]) == "doodle-open":      # it stands in for the program in its sandbox
        return "prog:" + os.path.basename(next((x for x in p["argv"][1:] if not x.startswith("-")), "A program"))[:60]
    while p and hops < 30:
        if p["pid"] == me or any(x.startswith(("/usr/lib/doodle/", "/usr/bin/doodle-")) for x in [p["exe"], *p["argv"][:3]]):
            return "doodleos"
        p, hops = procs.get(p["ppid"]), hops + 1
    p = procs.get(pid)
    if not p:
        return None
    n = os.path.basename(p["exe"])
    if re.match(r"python|node$|bash$|sh$|dash$|perl", n):
        script = next((x for x in p["argv"][1:4] if not x.startswith("-")), "") if "-c" not in p["argv"][1:4] else ""
        n = os.path.basename(script) or n
    return _by_name(n) or "prog:" + n[:60]

def _by_name(*names):
    """Apps behind PipeWire's sound server can only be known by the name they give."""
    names = {str(n).lower() for n in names if n}
    for a in apps.all_apps():
        if names & {a["id"].removesuffix(".desktop").lower(), a["name"].lower(), os.path.basename(a.get("bin") or "").lower() or None}:
            return a["id"]
    return None

# ---------------------------------------------------------------- PipeWire
def uses(objs):
    """[(kind, stream's props, client's props)] of everything that is listening or looking right now."""
    nodes = {i: (o.get("info") or {}) for i, o in objs.items() if str(o.get("type", "")).endswith(":Node")}
    out = []
    feeds = {}
    for o in objs.values():
        if str(o.get("type", "")).endswith(":Link"):
            i = o.get("info") or {}
            feeds.setdefault(i.get("input-node-id"), set()).add(i.get("output-node-id"))
    for n, i in nodes.items():
        p = i.get("props") or {}
        c = str(p.get("media.class", ""))
        if not c.startswith("Stream/Input/") or i.get("state") != "running" or p.get("node.link-group"):
            continue
        src = [(nodes.get(x) or {}).get("props") or {} for x in feeds.get(n, ())]
        client = ((objs.get(p.get("client.id")) or {}).get("info") or {}).get("props") or {}
        if "Audio" in c:
            # A meter or captions listen to what the speakers play. That isn't the microphone
            if any("Source" in str(s.get("media.class", "")) for s in src):
                out.append(("mic", p, client))
        elif "Video" in c and src:
            shown = any("xdg-desktop-portal" in " ".join(str(s.get(k, "")) for k in ("node.name", "application.name", "media.name")) or str(s.get("media.class", "")).startswith("Stream/") for s in src)
            out.append(("screen" if shown else "cam", p, client))
    return out

def _apps_of(found):
    """{(app, kind)}"""
    import boxes
    if not found:
        return set()
    procs = boxes._procs()
    owner = {pid: a for a, pids in boxes.groups(procs).items() for pid in pids}
    out = set()
    for kind, p, c in found:
        aid = p.get("pipewire.access.portal.app_id") or c.get("pipewire.access.portal.app_id")
        app = f"{aid}.desktop" if aid and apps.get(f"{aid}.desktop") else None
        if not app:
            box = "flatpak" in str(c.get("pipewire.access", "")) + str(c.get("pipewire.client.access", ""))
            try:                                                  # a number from inside a box means nothing out here
                sec = int(c.get("pipewire.sec.pid") or 0)
                pid = sec if sec and "pulse" not in os.path.basename((procs.get(sec) or {}).get("exe", "") + " ".join((procs.get(sec) or {}).get("argv", [])[:1])) and (procs.get(sec) or {}).get("argv") else 0 if box else int(p.get("application.process.id") or c.get("application.process.id") or 0)
            except ValueError:
                pid = 0
            app = who(pid, procs, owner) if pid else None
        if not app or app.startswith("prog:"):
            app = _by_name(p.get("application.id"), p.get("application.process.binary"), p.get("application.name"), c.get("application.name")) or app
        out.add((app or "prog:" + str(p.get("application.name") or p.get("node.name") or "A program")[:60], kind))
    return out

def _pipewire():
    """Follows `pw-dump --monitor`: the whole list first, then a short list for every change."""
    while True:
        try:
            p = subprocess.Popen(["pw-dump", "--monitor", "--no-colors"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1)
        except OSError:
            return
        objs, buf, was = {}, [], []
        for line in p.stdout:
            buf.append(line)
            if line.rstrip("\n") != "]":
                continue
            try:
                for o in json.loads("".join(buf)):
                    if o.get("info") is None:
                        objs.pop(o.get("id"), None)
                    elif str(o.get("type", "")).endswith((":Node", ":Link", ":Client")):
                        old = objs.get(o["id"])
                        if old and o["type"] == old["type"]:      # a change may leave out what stayed the same
                            o["info"] = {**(old.get("info") or {}), **o["info"]}
                        objs[o["id"]] = o
            except (ValueError, KeyError, TypeError):
                pass
            buf = []
            u = uses(objs)
            if u != was:
                was = u
                try:
                    put("pipewire", _apps_of(u))
                except Exception as e:
                    print(f"traces: {type(e).__name__}: {e}", flush=True)
        p.wait()
        put("pipewire", set())
        time.sleep(5)

# ---------------------------------------------------------------- programs that open the device themselves
def _holders():
    import boxes
    procs, found = boxes._procs(), {}
    for pid, p in procs.items():
        if os.path.basename(p["exe"]) in ("pipewire", "wireplumber"):
            continue
        try:
            for f in os.scandir(f"/proc/{pid}/fd"):
                t = os.readlink(f.path)
                if t.startswith("/dev/video"):
                    found.setdefault(pid, set()).add("cam")
                elif re.match(r"/dev/snd/pcmC\d+D\d+c$", t):
                    found.setdefault(pid, set()).add("mic")
        except OSError:
            pass
    if not found:
        return set()
    owner = {pid: a for a, pids in boxes.groups(procs).items() for pid in pids}
    return {(who(pid, procs, owner) or "prog:A program", k) for pid, ks in found.items() for k in ks}

def _devices():
    """The kernel says when a camera or sound input is opened. Looking who it was happens only then."""
    libc = ctypes.CDLL(None, use_errno=True)
    try:
        fd = libc.inotify_init1(0o2000000)
    except AttributeError:
        return
    OPEN, CLOSE, CREATE = 0x20, 0x18, 0x100
    watched = {}
    def watch():
        for f in glob.glob("/dev/video*") + glob.glob("/dev/snd/pcm*c"):
            if f not in watched.values():
                w = libc.inotify_add_watch(fd, f.encode(), OPEN | CLOSE)
                if w >= 0:
                    watched[w] = f
    for d in ("/dev", "/dev/snd"):
        libc.inotify_add_watch(fd, d.encode(), CREATE)
    watch()
    while True:
        b = os.read(fd, 8192)
        at = 0
        while at + 16 <= len(b):
            w, mask, _c, n = struct.unpack_from("iIII", b, at)
            at += 16 + n
            if mask & 0x8000:                                    # unplugged
                watched.pop(w, None)
        time.sleep(1.5)                                          # browsers open every camera for a moment, only to see what's there
        watch()
        put("device", _holders())
        while _from["device"]:
            time.sleep(4)
            put("device", _holders())

# ---------------------------------------------------------------- writing it down
def put(source, found):
    with _lock:
        before = set().union(*_from.values())
        _from[source] = set(found)
        after, t = set().union(*_from.values()), int(time.time())
        if after == before:
            return
        for k in before - after:
            e = _now.pop(k, None)
            if e:
                e[1] = t
        for app, kind in after - before:
            a = _log.setdefault(_day(t), {}).setdefault(app, {"name": _label(app)})
            l = a.setdefault(kind, [])
            if l and t - l[-1][1] < 30:                          # the same call, after a hiccup
                e = l[-1]
            else:
                e = [t, t]
                l.append(e)
                del l[:-60]
            _now[(app, kind)] = e
        save()
    store.broadcast({"type": "using", "using": using()})

def using():
    """What's being used right now, for the bar."""
    out = {}
    with _lock:
        for app, kind in set().union(*_from.values()):
            if not (app == "doodleos" and kind == "screen"):     # the recorder has its own red button
                out.setdefault(app, set()).add(kind)
    return [{"id": a, "name": _label(a), "kinds": sorted(k)} for a, k in sorted(out.items())]

def save():
    with _lock:
        t = int(time.time())
        for k, e in list(_now.items()):
            e[1] = t
            if _day(e[0]) != _day(t):                            # past midnight: the rest belongs to the new day
                a = _log.setdefault(_day(t), {}).setdefault(k[0], {"name": _label(k[0])})
                _now[k] = [t, t]
                a.setdefault(k[1], []).append(_now[k])
        for d in sorted(_log)[:-DAYS]:
            del _log[d]
        try:
            store.DATA.mkdir(parents=True, exist_ok=True)
            tmp = _file().with_suffix(".tmp")
            tmp.touch(0o600)
            tmp.write_text(json.dumps(_log))
            os.replace(tmp, _file())
        except OSError as e:
            print(f"traces: {e}", flush=True)

def watcher():
    if store.DEV:
        return
    try:
        _log.update(json.loads(_file().read_text()))
    except (OSError, ValueError, TypeError):
        pass
    for f in (_pipewire, _devices):
        threading.Thread(target=f, daemon=True).start()
    n = 0
    while True:
        time.sleep(3)
        n += 1
        r = hooks["recording"]()
        put("own", set() if r is None else {("doodleos", "screen")} | ({("doodleos", "mic")} if r in ("microphone", "both") else set()))
        if _now and n % 20 == 0:
            save()

# ---------------------------------------------------------------- the internet
SYSTEM = {"packagekit": "Updates and apps", "apt-daily": "Updates and apps", "apt-daily-upgrade": "Updates and apps", "flatpak-system-helper": "Updates and apps", "systemd-timesyncd": "The clock",
          "NetworkManager": "Finding the network", "systemd-resolved": "Finding addresses", "avahi-daemon": "Finding devices nearby", "cups": "Printers", "cups-browsed": "Printers", "ipp-usb": "Printers", "NetworkManager-dispatcher": "Finding the network",
          "doodle-avd": "Antivirus", "brief": "Programs that ran for a moment", "ssh": "Remote login", "clamav-freshclam": "Antivirus", "fwupd": "Updates and apps", "unattended-upgrades": "Updates and apps"}
MINE = {"foot-server": "foot.desktop", "session": "session", "xdg-desktop-portal": "doodleos", "gvfs-daemon": "gvfs"}
NAMED = {"session": "Programs of your login", "gvfs": "Network folders"}

def _net_app(unit):
    kind, _, n = unit.partition(":")
    if kind in ("flatpak", "dbus", "auto"):
        return n + ".desktop"
    if kind == "app":
        return n
    return MINE.get(n) or ("doodleos" if n.startswith(("doodle", "mako")) else "prog:" + n)

def _sums(name):
    try:
        with open(f"{NET}/{name}.json") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}

def state(_q=None):
    if store.DEV and not _log:
        _fake()
    days = {}
    with _lock:
        for d, l in _log.items():
            for app, a in l.items():
                days.setdefault(d, {})[app] = {"id": app, "name": a["name"], **{k: [list(e) for e in a[k]] for k in KINDS if a.get(k)}}
        live = set(_now)
    net = _sums(os.getuid()) if not store.DEV else _fakenet()
    for d, l in net.items():
        for unit, (up, down) in l.items():
            app = _net_app(unit)
            a = days.setdefault(d, {}).setdefault(app, {"id": app, "name": NAMED.get(app) or _label(app)})
            a["up"], a["down"] = a.get("up", 0) + up, a.get("down", 0) + down
    sysd = {}
    for d, l in (_sums("system") if not store.DEV else {}).items():
        for unit, (up, down) in l.items():
            n = unit.split(":", 1)[1]
            n = SYSTEM.get(n) or ("DoodleOS" if n.startswith("doodle") else n)
            x = sysd.setdefault(d, {}).setdefault(n, [0, 0])
            x[0], x[1] = x[0] + up, x[1] + down
    out = []
    for d in sorted(set(days) | {_day()}, reverse=True)[:DAYS]:
        l = list(days.get(d, {}).values())
        for a in l:
            i = apps.get(a["id"])
            a["icon"], a["known"] = (i or {}).get("icon") or "", bool(i)
            a["now"] = sorted(k for x, k in live if x == a["id"]) if d == _day() else []
        l.sort(key=lambda a: (not a["now"], not any(a.get(k) for k in KINDS), -(a.get("up", 0) + a.get("down", 0))))
        out.append({"day": d, "apps": [a for a in l if any(a.get(k) for k in KINDS) or a.get("up", 0) + a.get("down", 0) > 0],
                    "system": sorted(({"name": n, "up": u, "down": w} for n, (u, w) in sysd.get(d, {}).items()), key=lambda x: -x["up"] - x["down"])})
    return {"days": out, "counts": store.DEV or os.path.isdir(NET)}

def act(a, _b):
    if a != "forget":
        raise ValueError("unknown action")
    with _lock:
        _log.clear()
        for k in list(_now):
            t = int(time.time())
            _now[k] = [t, t]
            _log.setdefault(_day(t), {}).setdefault(k[0], {"name": _label(k[0])})[k[1]] = [_now[k]]
        save()
    if not store.DEV:
        try:
            with open(f"{NET}/forget/{os.urandom(8).hex()}", "x"):
                pass
            for _ in range(40):                                  # the counter looks every few seconds
                if not os.path.exists(f"{NET}/{os.getuid()}.json"):
                    break
                time.sleep(.5)
        except OSError:
            pass
    return state()

def _fake():
    t = int(time.time())
    _log[_day(t)] = {"us.zoom.Zoom.desktop": {"name": "Zoom", "cam": [[t - 9000, t - 6200]], "mic": [[t - 9000, t - 6200], [t - 900, t]]}, "chromium.desktop": {"name": "Chromium", "screen": [[t - 5000, t - 4400]]}}
    _log[_day(t - 86400)] = {"us.zoom.Zoom.desktop": {"name": "Zoom", "mic": [[t - 90000, t - 88000]]}}
    _now[("us.zoom.Zoom.desktop", "mic")] = _log[_day(t)]["us.zoom.Zoom.desktop"]["mic"][1]
    _from["pipewire"] = {("us.zoom.Zoom.desktop", "mic")}

def _fakenet():
    return {_day(): {"app:chromium.desktop": [9_400_000, 812_000_000], "flatpak:us.zoom.Zoom": [310_000_000, 420_000_000], "unit:doodled": [20_000, 1_900_000]}}

SECTION = {"today": (state, act)}
GET = {"using": lambda q: {"using": using()}}
