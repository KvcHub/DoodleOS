"""Crash reports. When an app stops by itself, a message offers to send a report. The report is shown exactly as it would be
sent, and nothing is sent without the person's click (or the "always send" switch, which is off).

Names, folders, addresses and keys are taken out first. Reports go to the DoodleOS cloud; when that isn't set up, the
report opens as a new issue on GitHub, where the person sees and sends it themselves."""
import json
import os
import platform
import re
import socket
import subprocess
import threading
import time
import urllib.parse
from pathlib import Path

import apps
import store

FILE = store.DATA / "crashes.json"
ISSUES = "https://github.com/KvcHub/DoodleOS/issues/new"
MESSAGE = "fc2e22bc6ee647b6b90729ab34a250b1"         # systemd-coredump's "a program crashed"
_lock = threading.Lock()
hooks = {"notify": None, "send": None, "show": None}

def _load():
    try:
        return json.loads(FILE.read_text())
    except (OSError, ValueError):
        return []

def _save(d):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(d[:30]))
    os.chmod(tmp, 0o600)
    os.replace(tmp, FILE)

def clean(t):
    """Takes out what could say who this is: the home folder, user and computer names, addresses, keys."""
    import getpass
    t = t.replace(str(store.HOME), "~")
    t = re.sub(r"/(home|media|run/media)/[^/\s:\"']+", r"/\1/…", t)
    names = {getpass.getuser(), socket.gethostname().split(".")[0]}
    try:
        import pwd
        names |= set(pwd.getpwuid(os.getuid()).pw_gecos.split(",")[0].split())
    except (KeyError, OSError):
        pass
    for n in sorted((n for n in names if len(n) > 2 and n.lower() not in ("root", "doodle", "doodleos", "user")), key=len, reverse=True):
        t = re.sub(rf"\b{re.escape(n)}\b", "…", t, flags=re.I)
    t = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "(email)", t)
    t = re.sub(r"\b(?:\d{1,3}\.){3}\d{1,3}\b|\b(?:[0-9a-f]{0,4}:){4,7}[0-9a-f]{1,4}\b", "(address)", t, flags=re.I)
    t = re.sub(r"\b(?:[0-9a-f]{2}:){5}[0-9a-f]{2}\b", "(address)", t, flags=re.I)
    t = re.sub(r"(https?://[^\s/?#]+)[^\s]*", r"\1/…", t)
    return re.sub(r"\b(?=[A-Za-z0-9_-]*\d)(?=[A-Za-z0-9_-]*[A-Za-z])[A-Za-z0-9_-]{28,}\b", "(key)", t)

def _version():
    try:
        return re.search(r'^BUILD_ID="?([^"\n]+)', Path("/usr/lib/os-release").read_text(), re.M).group(1)
    except (OSError, AttributeError):
        return "?"

def _name(exe, unit=""):
    m = re.search(r"app-flatpak-([\w.-]+?)-\d+\.scope", unit)
    if m:
        a = apps.get(m.group(1) + ".desktop")
        return a["name"] if a else m.group(1)
    base = os.path.basename(exe)
    for a in apps.all_apps():
        if a.get("bin") and os.path.basename(a["bin"]) == base:
            return a["name"]
    return {"doodle-shell": "The desktop", "doodled.py": "The desktop service", "labwc": "The window manager", "doodlerunner": "The AI"}.get(base, base)

def report(c):
    """The text that would be sent."""
    ram = 0
    try:
        ram = round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30)
    except (OSError, ValueError):
        pass
    return clean(f"{c['name']} stopped by itself ({c['why']})\n\nWhen: {time.strftime('%Y-%m-%d %H:%M', time.localtime(c['at']))}\nProgram: {c['exe']}\n"
                 f"DoodleOS: {_version()} · {platform.machine()} · Linux {platform.release()} · {ram} GB of memory\n\nWhere it stopped:\n{c['trace'] or '(unknown)'}\n\nWhat it said last:\n{c['log'] or '(nothing)'}")[:16000]

def add(exe, why, trace="", log="", unit=""):
    c = {"id": os.urandom(6).hex(), "at": int(time.time()), "exe": exe, "name": _name(exe, unit), "why": why, "trace": trace[:8000], "log": log[-4000:], "sent": False}
    with _lock:
        d = _load()
        again = next((x for x in d if x["exe"] == exe and c["at"] - x["at"] < 600), None)
        if again:                                   # the same thing over and over: one message is enough
            again.update(at=c["at"], times=again.get("times", 1) + 1, trace=c["trace"] or again["trace"], log=c["log"] or again["log"])
            return _save(d)
        _save([c] + d)
    if store.get("crash")["always"] and hooks["send"]:
        try:
            return send({"id": c["id"]})
        except (ValueError, OSError):
            pass
    store.broadcast({"type": "crash"})
    if hooks["notify"]:
        threading.Thread(target=hooks["notify"], args=(c,), daemon=True).start()

SIGNALS = {4: "bad instruction", 5: "trap", 6: "it gave up", 7: "bad memory", 8: "bad sum", 9: "killed", 11: "bad memory"}

def _from_journal(e):
    exe, uid = e.get("COREDUMP_EXE") or e.get("COREDUMP_COMM") or "", e.get("COREDUMP_UID")
    if not exe or str(uid) != str(os.getuid()):
        return
    msg = e.get("MESSAGE") or ""
    msg = msg if isinstance(msg, str) else bytes(msg).decode(errors="replace")
    trace = msg[msg.find("Stack trace of thread"):] if "Stack trace of thread" in msg else ""
    unit = e.get("COREDUMP_USER_UNIT") or ""
    log = ""
    pid = str(e.get("COREDUMP_PID") or "")
    if pid.isdigit():
        r = subprocess.run(["journalctl", "--user", "-o", "cat", "-n", "25", f"_PID={pid}"], capture_output=True, text=True, timeout=10, check=False)
        log = r.stdout.strip()
    add(exe, SIGNALS.get(int(e.get("COREDUMP_SIGNAL") or 0), "unknown reason"), trace, log, unit)

def watcher():
    if store.DEV:
        return
    while True:
        try:
            p = subprocess.Popen(["setpriv", "--pdeathsig", "TERM", "journalctl", "-f", "-n", "0", "-o", "json", "--all", f"MESSAGE_ID={MESSAGE}"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
            for line in p.stdout:
                try:
                    _from_journal(json.loads(line))
                except (ValueError, OSError, subprocess.SubprocessError, KeyError):
                    continue
        except OSError:
            pass
        time.sleep(20)

def state(_q=None):
    d = _load()
    return {"always": store.get("crash")["always"], "cloud": bool(hooks["send"] and hooks["send"](None)),
            "crashes": [{"id": c["id"], "name": c["name"], "at": c["at"], "sent": c["sent"], "times": c.get("times", 1), "why": c["why"], "report": report(c)} for c in d]}

def send(b):
    """One click: to the DoodleOS cloud, or as a GitHub issue that the person still has to send."""
    d = _load()
    c = next((x for x in d if x["id"] == b.get("id")), None)
    if not c:
        raise ValueError("That report is gone.")
    note = str(b.get("note") or "").strip()[:1000]
    text = (f"What I was doing: {clean(note)}\n\n" if note else "") + report(c)
    if hooks["send"] and hooks["send"](None):
        hooks["send"]({"title": clean(f"{c['name']}: {c['why']}")[:120], "text": text, "version": _version()})
        c["sent"] = True
        _save(d)
        return {**state(), "sent": True}
    return {**state(), "open": f"{ISSUES}?" + urllib.parse.urlencode({"title": clean(f"Crash: {c['name']} ({c['why']})")[:120], "body": "```\n" + text[:5500] + "\n```", "labels": "crash"})}

def act(b):
    a = b.get("action")
    if a == "send":
        return send(b)
    if a == "always":
        store.update("crash", {"always": bool(b.get("on"))})
    elif a == "delete":
        with _lock:
            _save([x for x in _load() if b.get("id") and x["id"] != b["id"]])
    return state()

SECTION = {"crash": (state, lambda _a, b: act(b))}
