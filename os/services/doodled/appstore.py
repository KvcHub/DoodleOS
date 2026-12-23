"""App Store backend: Flathub's public API (cached), and flatpak for installing.  Apps install per user,
so no password is needed and each app stays in its own sandbox.

There's one App Store. The apps developers send in themselves (dstore.py, "made": true) are in the same lists as Flathub's."""
import html.parser
import json
import os
import platform
import pty
import re
import subprocess
import threading
import time
import urllib.parse
from pathlib import Path
import urllib.request

import dstore
import store

API = "https://flathub.org/api/v2"
ARCH = {"x86_64": "x86_64", "aarch64": "aarch64", "arm64": "aarch64"}.get(platform.machine(), platform.machine())
CATEGORIES = [("audiovideo", "Music & Video"), ("development", "Developer Tools"), ("education", "Learning"), ("game", "Games"),
              ("graphics", "Photos & Graphics"), ("network", "Internet"), ("office", "Productivity"), ("science", "Science"),
              ("system", "System"), ("utility", "Utilities")]
ID_RE = re.compile(r"[A-Za-z0-9_-]+(\.[A-Za-z0-9_-]+){2,}")
_cache, _jobs, _lock = {}, {}, threading.Lock()

def _get(path, body=None, ttl=600):
    key = path + json.dumps(body or "")
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    req = urllib.request.Request(API + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", "User-Agent": "DoodleOS-AppStore/1.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        data = json.load(r)
    _cache[key] = (time.time(), data)
    return data

def _card(h):
    return {"id": h.get("app_id"), "name": h.get("name"), "summary": h.get("summary"), "icon": h.get("icon"),
            "developer": h.get("developer_name"), "verified": bool(h.get("verification_verified")),
            "installs": h.get("installs_last_month")}

def _hits(data):
    return [_card(h) for h in data.get("hits", []) if h.get("type", "desktop-application") == "desktop-application"
            and (not h.get("arches") or ARCH in h["arches"])]

def _mix(flathub, made, first=2):
    """One list of two: after every `first` apps from Flathub comes one that a developer sent in. Both keep their own order."""
    out, made = [], list(made)
    for n, a in enumerate(flathub, 1):
        out.append(a)
        if made and n % first == 0:
            out.append(made.pop(0))
    return out + made

def _match(name, q):
    """How well a name fits what was typed: 0 is the best."""
    n, q = (name or "").lower(), q.lower()
    return 0 if n == q else 1 if n.startswith(q) else 2 if q in n else 3

def _found(flathub, made, q):
    """Search results as one list: the better name goes first, and at a tie Flathub's, which far more people have tried."""
    out, f, m = [], list(flathub), list(made)
    while f and m:
        out.append(m.pop(0) if _match(m[0]["name"], q) < _match(f[0]["name"], q) else f.pop(0))
    return out + f + m

def home():
    pop = _get("/collection/popular?page=1&per_page=36")
    new = _get("/collection/recently-added?page=1&per_page=24")
    return {"popular": _mix(_hits(pop), dstore.cards()), "new": _mix(_hits(new), dstore.cards(sort="new")), "categories": [{"id": c, "name": n} for c, n in CATEGORIES], "installed": everything()}

def category(cat):
    if cat not in dict(CATEGORIES):
        raise KeyError(cat)
    return {"apps": _mix(_hits(_get(f"/collection/category/{cat}?page=1&per_page=60")), dstore.cards(cat=cat)), "name": dict(CATEGORIES)[cat]}

def search(q):
    q = q.strip()[:80]
    return {"apps": _found(_hits(_get("/search", {"query": q, "filters": []}, ttl=120)), dstore.cards(q), q)} if q else {"apps": []}

class _Text(html.parser.HTMLParser):
    """AppStream descriptions are a little HTML; keep only paragraphs and list items as plain text."""
    def __init__(self):
        super().__init__()
        self.blocks, self.cur, self.kind = [], "", "p"
    def handle_starttag(self, tag, _a):
        if tag in ("p", "li"):
            self.flush(); self.kind = tag
    def handle_endtag(self, tag):
        if tag in ("p", "li"):
            self.flush()
    def handle_data(self, d):
        self.cur += d
    def flush(self):
        t = " ".join(self.cur.split())
        if t:
            self.blocks.append({"kind": self.kind, "text": t})
        self.cur, self.kind = "", "p"

def app(app_id):
    if not ID_RE.fullmatch(app_id):
        raise KeyError(app_id)
    d = _get(f"/appstream/{urllib.parse.quote(app_id)}")
    p = _Text(); p.feed(d.get("description") or ""); p.flush()
    shots = []
    for s in d.get("screenshots") or []:
        sizes = sorted(s.get("sizes") or [], key=lambda z: abs(int(z.get("width", 0)) - 752))
        if sizes:
            shots.append({"src": sizes[0]["src"], "caption": s.get("caption") or ""})
    rel = (d.get("releases") or [{}])[0]
    try:
        stats = _get(f"/stats/{urllib.parse.quote(app_id)}", ttl=3600)
    except OSError:
        stats = {}
    inst = {a["id"]: a for a in installed()}
    return {"id": app_id, "name": d.get("name"), "summary": d.get("summary"), "icon": d.get("icon"), "developer": d.get("developer_name"),
            "description": p.blocks[:40], "screenshots": shots[:6], "license": d.get("project_license"), "free": d.get("is_free_license"),
            "version": rel.get("version"), "updated": rel.get("timestamp"), "website": (d.get("urls") or {}).get("homepage"),
            "verified": (d.get("metadata") or {}).get("flathub::verification::verified") in (True, "true"),
            "installs": stats.get("installs_total"), "installed": app_id in inst, "job": _jobs.get(app_id)}

def installed():
    if store.DEV:
        return [{"id": "org.gimp.GIMP", "name": "GNU Image Manipulation Program", "version": "3.2.8", "where": "user"}]
    out = subprocess.run(["flatpak", "list", "--app", "--columns=application,name,version,installation"], capture_output=True, text=True).stdout
    return [dict(zip(("id", "name", "version", "where"), l.split("\t"))) for l in out.splitlines() if l.count("\t") >= 3]

def everything():
    """All the apps somebody installed on this computer, from wherever they came, as one list."""
    new = {a["id"] for a in dstore.cards() if a["update"]}
    return sorted(installed() + [{"id": a["id"], "name": a["name"], "version": a["installed"], "where": "user", "made": True, "update": a["id"] in new, "job": a["job"]} for a in dstore.here()["apps"]], key=lambda a: a["name"].lower())

def _job(app_id, args):
    def run():
        _jobs[app_id] = {"state": "running", "pct": 0, "action": args[0]}
        store.broadcast({"type": "store", "id": app_id, "job": _jobs[app_id]})
        try:
            if store.DEV:
                for pct in range(0, 101, 10):
                    _jobs[app_id]["pct"] = pct; store.broadcast({"type": "store", "id": app_id, "job": dict(_jobs[app_id])}); time.sleep(0.25)
            else:
                if args[0] == "install":
                    rem = subprocess.run(
                        ["flatpak", "remote-add", "--user", "--if-not-exists", "flathub", "https://dl.flathub.org/repo/flathub.flatpakrepo"],
                        capture_output=True, text=True,
                    )
                    if rem.returncode != 0:
                        msg = (rem.stderr or rem.stdout or "").strip()
                        raise RuntimeError(msg or "Couldn’t add Flathub remote")
                master, slave = pty.openpty()
                try:
                    # Not --noninteractive: that mode prints no percentages, so the ring stood still for the whole
                    # first install (the parts all apps share, 1-2 GB). -y still answers every question.
                    p = subprocess.Popen(["flatpak", *args, "-y"], stdin=slave, stdout=slave, stderr=slave, close_fds=True,
                                         env={**os.environ, "COLUMNS": "200", "LINES": "50"})
                finally:
                    os.close(slave)
                buf, last, told_shared = "", 0, False
                try:
                    while True:
                        try:
                            chunk = os.read(master, 256)
                        except OSError:
                            break
                        if not chunk:
                            break
                        text = chunk.decode("utf-8", errors="replace")
                        buf = (buf + text)[-2000:]
                        m = re.findall(r"(\d{1,3})%", buf[-200:])
                        if m:
                            pct = min(100, int(m[-1]))
                            # "Installing 2/3…": the app and the parts it needs, one after the other, as one ring
                            if not told_shared and args[0] == "install" and re.search(r"\.Platform\b", buf):
                                told_shared = True
                                store.broadcast({"type": "toast", "text": "The first app also gets the parts all apps share (1 to 2 GB, once). Apps after this one come much quicker."})
                            k = re.findall(r"(\d+)/(\d+)\u2026|(\d+)/(\d+)\.\.\.", buf)
                            if k:
                                a, b = [int(x) for x in (k[-1][:2] if k[-1][0] else k[-1][2:])]
                                if 0 < a <= b:
                                    pct = min(99, int(((a - 1) * 100 + pct) / b))
                            if pct != last:
                                last = pct
                                _jobs[app_id]["pct"] = last
                                store.broadcast({"type": "store", "id": app_id, "job": dict(_jobs[app_id])})
                finally:
                    os.close(master)
                if p.wait():
                    lines = [ln.strip() for ln in buf.splitlines() if ln.strip()]
                    err_lines = [ln for ln in lines if ln.lower().startswith("error:")]
                    raise RuntimeError(err_lines[-1] if err_lines else (lines[-1] if lines else "flatpak failed"))
                if args[0] == "install":
                    _scan_installed(app_id)
            _jobs[app_id] = {"state": "done", "action": args[0]}
        except Exception as e:
            _jobs[app_id] = {"state": "error", "error": str(e)[-200:], "action": args[0]}
        store.broadcast({"type": "store", "id": app_id, "job": _jobs[app_id]})
        store.broadcast({"type": "apps"})
    if _jobs.get(app_id, {}).get("state") != "running":
        threading.Thread(target=run, daemon=True).start()
    return {"started": True}

def _scan_installed(app_id):
    """Every app is checked for malware once it's installed. If Doodle Antivirus finds anything, the app is
    removed again straight away (its files are reported in Settings › Virus Protection)."""
    import av
    _jobs[app_id] = {"state": "running", "pct": 100, "action": "install", "phase": "checking"}
    store.broadcast({"type": "store", "id": app_id, "job": dict(_jobs[app_id])})
    files = store.HOME / ".local/share/flatpak/app" / app_id / "current/active/files"
    if not files.is_dir():
        return
    r = av.ask("scan-dir", path=str(files.resolve()), quarantine=False, timeout=1800)
    threats = (r or {}).get("threats") or []
    if threats:
        subprocess.run(["flatpak", "uninstall", "--user", "-y", "--noninteractive", app_id], capture_output=True)
        name = threats[0].get("name", "a threat")
        subprocess.Popen(["notify-send", "-a", "Doodle Antivirus", "-i", "security-low", "-u", "critical", "App removed",
                          f"Doodle Antivirus found {name} in {app_id}, so it was removed again."])
        raise RuntimeError(f"Doodle Antivirus found {name} in it, so it was removed again.")

def install(app_id):
    if not ID_RE.fullmatch(app_id):
        raise KeyError(app_id)
    return _job(app_id, ["install", "--user", "flathub", app_id])

def remove(app_id):
    if not ID_RE.fullmatch(app_id):
        raise KeyError(app_id)
    where = next((a["where"] for a in installed() if a["id"] == app_id), "user")
    return _job(app_id, ["uninstall", "--system" if where == "system" else "--user", app_id])

# ---------------------------------------------------------------- the parts apps share, fetched ahead
# Most apps need a "runtime" (GNOME's or KDE's shared libraries, 1-2 GB with its graphics part). Without it,
# the first app from the store took ten minutes or more. So once, some time after the first start, the most used
# runtime among the popular apps comes down quietly: only when the connection isn't metered, the computer is on
# mains power, there's plenty of room, and nobody is installing anything.
SHARED_MARK = store.DATA / "store-shared-parts"

def _metered():
    r = subprocess.run(["busctl", "get-property", "org.freedesktop.NetworkManager", "/org/freedesktop/NetworkManager",
                        "org.freedesktop.NetworkManager", "Metered"], capture_output=True, text=True)
    return r.returncode != 0 or r.stdout.split()[-1:] in (["1"], ["3"])      # 1 yes, 3 guessed yes; no answer: don't

def _on_battery():
    sup = Path("/sys/class/power_supply")
    mains = [d for d in sup.glob("*") if (d / "type").is_file() and (d / "type").read_text().strip() == "Mains"]
    batt = any((d / "type").is_file() and (d / "type").read_text().strip() == "Battery" for d in sup.glob("*"))
    return batt and not any((d / "online").is_file() and (d / "online").read_text().strip() == "1" for d in mains)

def _have_runtime():
    r = subprocess.run(["flatpak", "list", "--runtime", "--columns=application"], capture_output=True, text=True)
    return any(l.strip().endswith(".Platform") for l in r.stdout.splitlines())

def prefetch():
    import shutil
    if store.DEV or SHARED_MARK.exists():
        return
    time.sleep(600)                                    # not while the computer is starting up
    for _ in range(48):                                # tries for about a day, then leaves it to the first install
        try:
            if _have_runtime():
                break
            busy = any(j.get("state") == "running" for j in _jobs.values())
            if not busy and not _metered() and not _on_battery() and shutil.disk_usage(store.HOME).free > 20e9:
                hits = [h for h in _get("/collection/popular?page=1&per_page=36").get("hits", []) if ARCH in (h.get("arches") or [ARCH])]
                runs = [h["runtime"] for h in hits if str(h.get("runtime", "")).count("/") == 2]
                if runs:
                    name, _arch, branch = max(set(runs), key=runs.count).split("/")
                    subprocess.run(["flatpak", "remote-add", "--user", "--if-not-exists", "flathub", "https://dl.flathub.org/repo/flathub.flatpakrepo"], capture_output=True)
                    r = subprocess.run(["nice", "-n", "19", "ionice", "-c", "3", "flatpak", "install", "--user", "-y", "--noninteractive",
                                        "flathub", f"{name}//{branch}"], capture_output=True, text=True)
                    if r.returncode == 0:
                        break
        except Exception:
            pass
        time.sleep(1800)
    SHARED_MARK.parent.mkdir(parents=True, exist_ok=True)
    SHARED_MARK.write_text(time.strftime("%Y-%m-%d\n"))
