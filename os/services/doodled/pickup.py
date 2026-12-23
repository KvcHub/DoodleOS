"""Pick up where you left off: the phone offers what's open on this computer, and what the phone sent waits in the dock here.

What's open is found without a browser extension: the window in front says its title, and the browser's own history on this
computer says which address has that title. Private windows aren't in the history, so they're never offered. Documents are found the
same way among the recently used files. The phone only gets the title, and the address or the file once the person taps on it
(a page's address goes along right away). Only phones that are paired get any of it, and nothing while the screen is locked."""
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import threading
import time
import urllib.parse
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

import store

BROWSER = re.compile(r"chrom|brave|edge|vivaldi|opera|firefox|librewolf|waterfox|zen", re.I)
TAIL = re.compile(r"\s+[-–—]\s+(Chromium|Google Chrome|Brave|Microsoft\W*Edge|Vivaldi|Opera|Mozilla Firefox|Firefox|LibreWolf|Waterfox|Zen Browser)(?P<more>.*)$")
KEEP = 20 * 60                                               # what the phone sent waits this long
hooks = {"notify": None}
_lock = threading.Lock()
_now = {"at": 0, "key": None, "item": None, "path": None, "tries": 0}
_last = {"id": None}
_came = []                                                   # what phones sent, newest first

# ---------------------------------------------------------------- what's open here
def _window():
    """The window the person used last (Spotlight, the dock and dialogs don't count)."""
    import apps
    l = [w for w in apps.windows() if not w.get("system")]
    w = next((w for w in l if w.get("activated") and not w.get("minimized")), None)
    if w:
        _last["id"] = w["id"]
    return w or next((w for w in l if w["id"] == _last["id"] and not w.get("minimized")), None)

def histories():
    """(file, is it Firefox's) of every browser here, the one used last first."""
    c = store.HOME / ".config"
    out = []
    for root in (c, *(store.HOME / ".var/app").glob("*/config")):
        for b in ("chromium", "google-chrome", "BraveSoftware/Brave-Browser", "microsoft-edge", "vivaldi", "opera"):
            out += [(p, False) for d in ("Default/History", "Profile */History", "History") for p in (root / b).glob(d)]
    for root in (store.HOME / ".mozilla/firefox", store.HOME / ".librewolf", store.HOME / ".config/mozilla/firefox", *(store.HOME / ".var/app").glob("*/.mozilla/firefox")):
        out += [(p, True) for p in root.glob("*/places.sqlite")]
    def age(x):
        try:
            return -max(os.stat(str(x[0]) + e).st_mtime for e in ("", "-wal") if os.path.exists(str(x[0]) + e))
        except (OSError, ValueError):
            return 0
    return sorted(out, key=age)

def _written():
    """When the browsers last wrote their history down."""
    t = 0
    for f, _fox in histories()[:6]:
        for e in ("", "-wal", "-journal"):
            try:
                t = max(t, os.stat(f"{f}{e}").st_mtime_ns)
            except OSError:
                pass
    return t

def address(title):
    """The page with this title that was open last, or None."""
    for f, fox in histories()[:6]:
        tmp = None
        try:
            p = f
            if fox:                                          # Firefox keeps its file to itself, and the newest in a second one
                tmp = tempfile.mkdtemp(prefix="doodle-", dir=os.environ.get("XDG_RUNTIME_DIR"))
                p = Path(tmp) / "p"
                for e in ("", "-wal"):
                    if os.path.exists(f"{f}{e}"):
                        shutil.copyfile(f"{f}{e}", f"{p}{e}")
            c = sqlite3.connect(f"file:{urllib.parse.quote(str(p))}{'' if fox else '?immutable=1'}", uri=True, timeout=2)
            try:
                q = "select url, last_visit_date/1000000 from moz_places where title=? order by last_visit_date desc limit 1" if fox else "select url, last_visit_time/1000000-11644473600 from urls where title=? order by last_visit_time desc limit 1"
                r = c.execute(q, (title,)).fetchone()
            finally:
                c.close()
            if r and re.match(r"https?://", r[0]) and (r[1] or 0) > time.time() - 30 * 86400:
                return r[0][:4000]
        except (sqlite3.Error, OSError):
            continue
        finally:
            if tmp:
                shutil.rmtree(tmp, ignore_errors=True)
    return None

def at_second(url, title):
    """A film goes on where it is, on the pages that can start in the middle."""
    u = urllib.parse.urlsplit(url)
    if not re.search(r"(^|\.)(youtube\.com|youtu\.be)$", u.hostname or "") or "/watch" not in u.path and u.hostname != "youtu.be" or store.DEV:
        return url
    try:
        r = subprocess.run(["playerctl", "-a", "metadata", "--format", "{{position}}\t{{title}}"], capture_output=True, text=True, timeout=3, check=False).stdout
    except (OSError, subprocess.TimeoutExpired):
        return url
    return _second(url, title, r)

def _second(url, title, players):
    for l in players.splitlines():
        pos, _t, name = l.partition("\t")
        if pos.isdigit() and name.strip() and name.strip() in title and int(pos) > 15_000_000:
            u = urllib.parse.urlsplit(url)
            q = [(k, v) for k, v in urllib.parse.parse_qsl(u.query) if k != "t"]
            return urllib.parse.urlunsplit(u._replace(query=urllib.parse.urlencode([*q, ("t", f"{int(pos) // 1_000_000}s")])))
    return url

def document(title):
    """The recently used file this window shows, by its name."""
    t = re.sub(r"^[*•●]\s*", "", title)
    best = None
    try:
        for b in ET.parse(store.HOME / ".local/share/recently-used.xbel").getroot().iter("bookmark"):
            h = b.get("href", "")
            if not h.startswith("file:///"):
                continue
            p = Path(urllib.parse.unquote(h[7:]))
            if len(p.name) > 3 and re.search(r"(?<![\w.-])" + re.escape(p.name) + r"(?![\w-])", t) and (best is None or b.get("modified", "") > best[0]):
                best = (b.get("modified", ""), p)
    except (OSError, ET.ParseError):
        pass
    import pdfedit
    p = best[1] if best else None
    o = pdfedit.opened.get("path")
    if not p and o and Path(o).name == t:
        p = Path(o)
    return _mine(p) if p else None

def _mine(p):
    """Only real files of this person, no hidden ones."""
    try:
        r = p.resolve()
        rel = r.relative_to(store.HOME.resolve())
        return r if r.is_file() and not any(x.startswith(".") for x in rel.parts) else None
    except (OSError, ValueError):
        return None

def now(fresh=False):
    """What the phone may offer: {id, kind, title, sub, url?, size?}, or None."""
    import phoneplus
    if phoneplus._locked():
        return None
    w = _window()
    key = (w["id"], w.get("title")) if w else None
    with _lock:
        if key != _now["key"]:
            _now.update(key=key, item=None, path=None, tries=0, at=0)
        # The browser writes the visit down about ten seconds later, and pages can share a title: a web page is
        # looked up again whenever the browser's history changed.
        if w and _now["item"] and _now["item"]["kind"] == "web" and _now.get("hist") != _written():
            _now.update(tries=0, at=0)
        if w and (not _now["item"] or _now["item"]["kind"] == "web") and _now["tries"] < 7 and time.time() - _now["at"] > (0 if fresh else 3):
            _now["hist"] = _written()
            _now["tries"] += 1                               # the browser writes its history down a few seconds later
            _now["at"] = time.time()
            _look(w)
        i = _now["item"]
    if i and i["kind"] == "web":
        i = {**i, "url": at_second(i["url"], w["title"])}
    return i

def _look(w):
    title = (w.get("title") or "").strip()
    m = TAIL.search(title)
    if m or BROWSER.search(w.get("app_id") or ""):
        if not m or re.search(r"incognito|inprivate|private", m["more"], re.I) or re.search(r"private browsing", title, re.I):
            return
        name = title[:m.start()]
        u = address(name) or address(re.sub(r"^\(\d+\+?\)\s*", "", name))
        if u and _now["item"] and _now["item"].get("url") == u:
            return
        if u:
            _now["item"] = {"id": uuid.uuid4().hex[:10], "kind": "web", "title": name[:200], "sub": re.sub(r"^www\.", "", urllib.parse.urlsplit(u).hostname or ""), "url": u}
        return
    p = document(title)
    if p:
        _now["item"] = {"id": uuid.uuid4().hex[:10], "kind": "file", "title": p.name, "sub": "", "size": p.stat().st_size}
        _now["path"] = str(p)

def give(x, b):
    """The person tapped on the file: it goes to the phone as it is now."""
    import phone
    with _lock:
        p = _now["path"] if _now["item"] and _now["item"]["id"] == b.get("id") else None
    if not p or not _mine(Path(p)):
        raise ValueError("That isn't open on the computer any more.")
    phone.send_files([p], x.id)

def watcher():
    """Tells the phones when something else is open (the Android app shows it in its notification)."""
    import phone
    said = {}
    while True:
        time.sleep(3)
        try:
            links = [x for x in list(phone._links.values()) if phone.paired(x.id)]
            if not links or not phone.want("pickup"):
                said.clear()
                continue
            i = now()
            for x in links:
                k = i and (i["id"], i["title"])
                if said.get(x) != k:
                    said[x] = k
                    x.send("event", {"what": "now", "item": i and {k: v for k, v in i.items() if k != "url"} | ({"url": i["url"]} if "url" in i else {})})
            for x in [x for x in said if x not in links]:
                del said[x]
        except OSError:
            pass
        except Exception as e:                               # noqa: BLE001  the loop has to go on
            print(f"pickup: {type(e).__name__}: {e}", flush=True)

# ---------------------------------------------------------------- what the phone sent
def came(who, kind, title, where):
    """A page or a file from the phone waits in the dock."""
    with _lock:
        _came[:] = [{"id": uuid.uuid4().hex[:10], "kind": kind, "title": str(title or where)[:200], "where": where, "from": who, "at": time.time()}, *(c for c in _came if c["where"] != where)][:5]
    store.broadcast({"type": "pickup", **state()})

def state(_q=None):
    with _lock:
        _came[:] = [c for c in _came if time.time() - c["at"] < KEEP and (c["kind"] == "web" or os.path.exists(c["where"]))]
        return {"items": [{k: c[k] for k in ("id", "kind", "title", "from", "at")} for c in _came]}

def post(b):
    with _lock:
        c = next((c for c in _came if c["id"] == b.get("id")), None)
        if c:
            _came.remove(c)
    if c and b.get("action") == "open":
        subprocess.Popen(["xdg-open", c["where"]], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    store.broadcast({"type": "pickup", **state()})
    return {"ok": bool(c)}

GET = {"pickup": state}
POST = {"pickup": post}
