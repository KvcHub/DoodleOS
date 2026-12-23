"""Settings › Running Apps: every open app, how it's boxed in, and what it is using right now (microphone, camera, internet).

Nothing here comes from the app's own word: it's read from the system (/proc, PipeWire, the list of connections)."""
import json
import os
import re
import signal
import subprocess
import time
from pathlib import Path

import apps
import store
import traces

_cpu = {}

def _run(*a):
    try:
        return subprocess.run(a, capture_output=True, text=True, timeout=8, check=False).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""

def _procs():
    """{pid: {ppid, exe, argv, env, …}} of this person's programs."""
    out, me = {}, os.getuid()
    for d in os.scandir("/proc"):
        if not d.name.isdigit():
            continue
        try:
            if d.stat().st_uid != me:
                continue
            st = open(d.path + "/stat").read()
            f = st[st.rindex(")") + 2:].split()
            p = {"pid": int(d.name), "ppid": int(f[1]), "ticks": int(f[11]) + int(f[12]), "rss": int(f[21]) * 4096, "exe": "", "argv": [], "desktop": "", "start": int(f[19])}
            p["argv"] = open(d.path + "/cmdline", "rb").read().decode("utf-8", "replace").split("\0")[:-1]
            p["exe"] = os.readlink(d.path + "/exe")
            e = open(d.path + "/environ", "rb").read()
            m = re.search(rb"(?:^|\0)GIO_LAUNCHED_DESKTOP_FILE=([^\0]+)", e)
            p["desktop"] = os.path.basename(m[1].decode("utf-8", "replace")) if m else ""
        except (OSError, ValueError, IndexError):
            if "p" not in locals() or p.get("pid") != int(d.name):
                continue
        out[p["pid"]] = p
    return out

def _walls(pid):
    """What the kernel says about a process: its own network, its own view of the files, filters, a profile."""
    w = {"net": None, "files": None, "filter": False, "profile": ""}
    for k, n in (("net", "net"), ("files", "mnt")):
        try:
            w[k] = os.readlink(f"/proc/{pid}/ns/{n}") != os.readlink(f"/proc/self/ns/{n}")
        except OSError:
            pass
    try:
        s = open(f"/proc/{pid}/status").read()
        w["filter"] = "Seccomp:\t2" in s
        p = open(f"/proc/{pid}/attr/current").read().strip("\0\n ")
        w["profile"] = p[:-10] if p.endswith(" (enforce)") else ""
    except OSError:
        pass
    return w

def _sound():
    """{pid: {"sound"}} from PipeWire. Who uses the camera, the microphone or the screen is known already (traces)."""
    out = {}
    try:
        dump = json.loads(_run("pw-dump") or "[]")
    except ValueError:
        return out
    for o in dump:
        i = o.get("info") or {}
        p = i.get("props") or {}
        if not str(p.get("media.class", "")).startswith("Stream/Output/Audio") or i.get("state") != "running":
            continue
        try:
            out.setdefault(int(p.get("application.process.id") or p.get("pipewire.sec.pid") or 0), set()).add("sound")
        except ValueError:
            pass
    return out

def _online():
    """{pid: number of connections to other computers}"""
    out = {}
    for line in _run("ss", "-Htunp", "state", "established").splitlines():
        far = line.split()[4] if len(line.split()) > 4 else ""
        if far.startswith(("127.", "[::1]")):
            continue
        for pid in set(re.findall(r"pid=(\d+)", line)):
            out[int(pid)] = out.get(int(pid), 0) + 1
    return out

def groups(procs):
    """Which app every process belongs to: started from its button (the button's name stays in the environment), by its program,
    or by its parent."""
    by_bin = {a["bin"]: a["id"] for a in apps.all_apps() if a.get("bin") and not re.search(r"/(bash|sh|python3[\d.]*|env|flatpak|doodle-\w+)$", a["bin"])}
    flat = {}
    for line in _run("flatpak", "ps", "--columns=pid,child-pid,application").splitlines():
        f = line.split()
        if len(f) == 3:
            flat.update({int(p): f[2] for p in f[:2] if p.isdigit()})
    own = {}
    def find(pid, deep=0):
        p = procs.get(pid)
        if not p or deep > 40:
            return None
        if pid in own:
            return own[pid]
        j = " ".join(p["argv"][:6])
        m = re.search(r"doodle-run (?:--\S+ )*([\w.-]+)", j)
        a = flat.get(pid) and flat[pid] + ".desktop"
        a = a or (f"doodle:{m[1]}" if m and "." in m[1] else None)
        a = a or (p["desktop"] if apps.get(p["desktop"]) else None) or by_bin.get(p["exe"]) or next((by_bin[os.path.realpath(x)] for x in p["argv"][:2] if x.startswith("/") and os.path.realpath(x) in by_bin), None)
        own[pid] = None
        own[pid] = a or find(p["ppid"], deep + 1)
        return own[pid]
    out = {}
    for pid in procs:
        a = find(pid)
        if a:
            out.setdefault(a, []).append(pid)
    return out

FAKE = [{"id": "chromium.desktop", "name": "Chromium", "icon": "chromium", "kind": "program", "box": "own", "text": "Its pages are locked in by Chromium itself.", "memory": 9.4e8, "cpu": 4.2, "using": ["sound"], "online": 12, "can": {"net": True, "files": True}, "count": 14},
        {"id": "us.zoom.Zoom.desktop", "name": "Zoom", "icon": "us.zoom.Zoom", "kind": "store", "box": "full", "text": "Runs in a box from the App Store.", "memory": 4.1e8, "cpu": 11.0, "using": ["mic", "cam"], "online": 3, "can": {"net": True, "files": False}, "count": 5},
        {"id": "org.gnome.TextEditor.desktop", "name": "Text Editor", "icon": "org.gnome.TextEditor", "kind": "program", "box": "none", "text": "An ordinary program: it can do what you can do.", "memory": 8.8e7, "cpu": 0.0, "using": [], "online": 0, "can": {"net": True, "files": True}, "count": 1}]

def listing(_q=None):
    if store.DEV:
        return {"apps": FAKE}
    procs = _procs()
    using, online = _sound(), _online()
    seen = {u["id"]: set(u["kinds"]) for u in traces.using()}
    now, hz = time.monotonic(), os.sysconf("SC_CLK_TCK")
    out, open_ = [], {w.get("app") for w in apps.windows()}
    for aid, pids in groups(procs).items():
        a = apps.get(aid) or {}
        doodle = aid.startswith("doodle:")
        if not a and not doodle or aid.startswith(("doodle-", "org.doodleos.")):
            continue
        inside = max(pids, key=lambda p: procs[p]["rss"])
        w = [_walls(p) for p in sorted(pids, key=lambda p: -procs[p]["rss"])[:8]]
        kind = "doodle" if doodle else "store" if "/flatpak/" in (a.get("path") or "") else "program"
        nonet = bool(w) and w[0]["net"] is True
        own = any(x["filter"] and x["net"] for x in w[1:]) or any(x["net"] is None for x in w)
        box = "full" if kind != "program" else "own" if own and not nonet else "some" if nonet or w[0]["profile"] else "none"
        text = {"full": "Runs in a box of its own: it only sees what you allowed.", "own": "Keeps its own risky parts (web pages) in boxes.",
                "some": "Started without internet." if nonet else "Held back by rules of the system (AppArmor).", "none": "An ordinary program: it can do what you can do."}[box]
        if aid not in open_ and any(x in ("--server", "--gapplication-service") for p in pids for x in procs[p]["argv"]):
            continue                                       # waiting to open quickly: nothing of it is on the screen
        t, key = sum(procs[p]["ticks"] for p in pids), aid
        was = _cpu.get(key)
        _cpu[key] = (now, t)
        u = set().union(*(using.get(p, set()) for p in pids)) | seen.get(aid, set())
        out.append({"id": aid, "name": a.get("name") or aid[7:], "icon": a.get("icon") or aid[7:], "kind": kind, "box": box, "text": text, "memory": sum(procs[p]["rss"] for p in pids),
                    "cpu": round(max(0, t - was[1]) / hz / max(0.2, now - was[0]) * 100, 1) if was else None, "using": sorted(u), "online": sum(online.get(p, 0) for p in pids),
                    "can": {"net": not nonet, "files": kind == "program"}, "count": len(pids), "window": aid in open_, "main": inside})
    return {"apps": sorted(out, key=lambda a: (not a["using"], -a["memory"]))}

def act(a, b):
    """Stop: asks nicely first (windows with unsaved work may still ask), then for real."""
    if a not in ("stop", "kill"):
        raise ValueError("unknown action")
    if store.DEV:
        return {"apps": [x for x in FAKE if x["id"] != b.get("id")]}
    procs = _procs()
    pids = groups(procs).get(str(b.get("id", "")), [])
    if not pids:
        raise ValueError("It isn't running any more.")
    if a == "stop":
        for w in apps.windows():
            if w.get("app") == b["id"]:
                apps.window_cmd("close", w["id"])
        time.sleep(0.8)
        if any(w.get("app") == b["id"] for w in apps.windows()):
            return {**listing(), "asking": True}                      # it has a question for you ("Save changes?")
    me = {os.getpid(), os.getppid()}
    for p in pids:
        try:
            if p not in me:
                os.kill(p, signal.SIGKILL if a == "kill" else signal.SIGTERM)
        except OSError:
            pass
    time.sleep(0.4)
    return listing()

SECTION = {"boxes": (listing, act)}
