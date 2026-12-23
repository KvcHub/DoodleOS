"""Apps that developers send in themselves, for the App Store. appstore.py mixes them with the apps from Flathub: one store, the
same lists, one search. Here: the server's list, ratings, reviews, one-click install, and sending in an app of your own.

The server is not trusted with safety: after the download this computer checks by itself that the file is the one that was
listed, that its Doodle Signature is right, that it's the app and version it says, and that Doodle Antivirus has nothing
against it. Only then it's unpacked. An update must be signed by the same developer as the app that's there."""
import base64
import hashlib
import os
import re
import tempfile
import threading
import time
from pathlib import Path

import cloud
import sdk
import store

pkg = sdk.pkg
APP = re.compile(r"^" + pkg.ID_RE.pattern + r"$")
_jobs = {}
hooks = {}

def _id(v):
    if not APP.match(str(v or "")):
        raise ValueError("No such app.")
    return v

def _mine():
    """{id: version} of the .doodle apps on this computer."""
    return {a["id"]: a["version"] for a in pkg.installed() if a.get("where") != "system"}

def newer(a, b):
    """Is version a newer than b? "1.10" is newer than "1.9"."""
    n = lambda v: [int(x) for x in re.findall(r"\d+", str(v))]
    return n(a) > n(b)

def _card(a, have):
    v = have.get(a["id"])
    return {**a, "made": True, "installed": v, "update": bool(v and newer(a["version"], v)), "job": _jobs.get(a["id"])}

_lists, _lists_lock = {}, threading.Lock()

def cards(q="", sort="popular", cat=""):
    """For the App Store's lists. They never wait long for our server and never break because of it: without it there are just fewer apps."""
    from urllib.parse import urlencode
    if not cloud.server():
        return []
    k = (cloud.server(), q, sort, cat)
    with _lists_lock:
        hit = _lists.get(k)
    if not hit or time.time() > hit[0]:
        try:
            hit = (time.time() + 120, cloud.call("GET", "/store?" + urlencode({"q": q, "sort": sort, "cat": cat}), sign=False, timeout=4)["apps"])
        except (cloud.Offline, cloud.Refused, KeyError):
            hit = (time.time() + 20, [])
        with _lists_lock:
            if len(_lists) > 200:
                _lists.clear()
            _lists[k] = hit
    have = _mine()
    return [_card(a, have) for a in hit[1]]

def app(q):
    a = cloud.call("GET", "/store/" + _id(q.get("id")))
    return {**_card(a, _mine()), "user": (cloud.me() or {}).get("user")}

def here(_q=None):
    """The .doodle apps on this computer, also the ones that didn't come from the store."""
    return {"apps": sorted(({"id": a["id"], "name": a["name"], "installed": a["version"], "update": False, "job": _jobs.get(a["id"])} for a in pkg.installed() if a.get("where") != "system"), key=lambda a: a["name"].lower())}

def icon(q):
    """(bytes, type) for <img>; the server already made sure it's a picture."""
    b = cloud.call("GET", f"/store/{_id(q.get('id'))}/icon", sign=False, raw=True)
    t = "image/png" if b.startswith(b"\x89PNG") else "image/jpeg" if b[:2] == b"\xff\xd8" else "image/webp" if b[8:12] == b"WEBP" else "image/svg+xml" if re.search(rb"<svg[\s>]", b[:2000]) else None
    if not t:
        raise ValueError("No picture.")
    return b, t

def check(path, want):
    """Everything that has to be right before an app from the store may be unpacked."""
    p = pkg.Package(path)
    if p.id != want["id"] or str(p.manifest.get("version")) != str(want["version"]):
        raise ValueError("The store sent a different app than the one you picked, so it wasn't installed.")
    if p.revoked:
        raise ValueError(f"DoodleOS knows this app is harmful ({p.revoked}), so it wasn't installed.")
    if not p.notary:
        raise ValueError("The app has no valid Doodle Signature, so it wasn't installed.")
    return p

def _job(app_id, state, **k):
    _jobs[app_id] = {"state": state, **k}
    store.broadcast({"type": "dstore", "id": app_id, "job": _jobs[app_id]})

def install(b):
    i = _id(b.get("id"))
    if _jobs.get(i, {}).get("state") == "running":
        return {"ok": True}
    def work():
        f = None
        try:
            _job(i, "running", phase="download")
            a = cloud.call("GET", "/store/" + i, sign=False)
            data = cloud.call("GET", f"/store/{i}/file", sign=False, raw=True, timeout=300)
            if hashlib.sha256(data).hexdigest() != a["sha256"]:
                raise ValueError("The download was damaged on the way. Try again.")
            _job(i, "running", phase="checking")
            fd, f = tempfile.mkstemp(suffix=".doodle", prefix="store-")
            with os.fdopen(fd, "wb") as o:
                o.write(data)
            p = check(f, a)
            v = {} if store.DEV else pkg.antivirus({"m": "check", "path": f}) or {}
            if v.get("verdict") == "threat":
                raise ValueError(f"Doodle Antivirus found {v.get('name', 'a threat')} in it, so it wasn't installed.")
            pkg.install(p)
            p.close()
            _job(i, "done", action="install")
        except Exception as e:                                       # whatever it was, the person sees it on the button
            _job(i, "error", error=str(e), action="install")
        finally:
            if f:
                Path(f).unlink(missing_ok=True)
    threading.Thread(target=work, daemon=True).start()
    return {"ok": True}

def remove(b):
    i = _id(b.get("id"))
    pkg.remove(i, keep_data=False)
    _job(i, "done", action="remove")
    return {"ok": True}

def review(b):
    i = _id(b.get("id"))
    if b.get("remove"):
        cloud.call("POST", f"/store/{i}/review", {"remove": True})
    else:
        if i not in _mine():
            raise ValueError("Install the app first, then say how it is.")
        cloud.call("POST", f"/store/{i}/review", {"stars": int(b.get("stars") or 0), "text": str(b.get("text") or "")[:1000]})
    return app({"id": i})

def report(b):
    if b.get("what") not in ("app", "review", "theme"):
        raise ValueError("Report what?")
    cloud.call("POST", "/report", {"what": b["what"], "id": str(b.get("id"))[:120], "why": str(b.get("why") or "")[:500]})
    return {"ok": True}

def publish(b):
    """`doodlectl publish FILE`: checks the app here first, then sends it. It shows up when it has been looked at."""
    f = Path(str(b.get("path", "")))
    if not f.is_file() or f.suffix != ".doodle":
        raise ValueError("Give the .doodle file that `doodle-sdk notarize` made.")
    p = pkg.Package(f)
    if not p.notary:
        raise ValueError("The app has no Doodle Signature yet. Get one first: doodle-sdk notarize MyApp-1.0.doodle")
    i, v = p.id, str(p.manifest["version"])
    p.close()
    r = cloud.call("PUT", f"/store/{i}/{v}", f.read_bytes(), kind="application/octet-stream", timeout=300)
    return {"id": i, "version": v, "state": r["state"]}

def publish_file(name, data, _q=None):
    """The same from the App Store's "Publish an app" page, where the file comes from a file window."""
    if not str(name).endswith(".doodle"):
        raise ValueError("Choose the .doodle file that `doodle-sdk notarize` made.")
    fd, f = tempfile.mkstemp(suffix=".doodle", prefix="publish-")
    try:
        with os.fdopen(fd, "wb") as o:
            o.write(data)
        return _plain(publish)({"path": f})
    finally:
        Path(f).unlink(missing_ok=True)

def mine(_q=None):
    """What the "Publish an app" page shows: is the service open, who is signed in, and what they've sent."""
    user = (cloud.me() or {}).get("user")
    if not cloud.server():
        return {"open": False, "user": None, "uploads": []}
    return {"open": True, "user": user, "uploads": cloud.call("GET", "/store/mine")["uploads"] if user else []}

def updates():
    """Apps sent in by developers that have a newer version, for Settings › Software Update."""
    have = _mine()
    if not have or not cloud.server():
        return []
    try:
        return [{"id": a["id"], "name": a["name"], "from": have[a["id"]], "to": a["version"]} for a in cloud.call("GET", "/store", sign=False)["apps"] if a["id"] in have and newer(a["version"], have[a["id"]])]
    except (cloud.Offline, cloud.Refused):
        return []

def _plain(fn):
    """What doodlepkg has to say is written for people, so it may be shown as it is."""
    def run(x=None):
        try:
            return fn(x)
        except pkg.PackageError as e:
            raise ValueError(str(e))
    return run

GET = {"dstore/app": app, "dstore/mine": mine, "dstore/updates": lambda q: {"apps": updates()}}
POST = {"dstore/install": install, "dstore/remove": _plain(remove), "dstore/review": review, "dstore/report": report, "dstore/publish": _plain(publish)}
UPLOAD = {"publish-app": publish_file}
