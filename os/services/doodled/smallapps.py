"""The small everyday apps: Notes, Clock, Weather and Music (with a voice recorder).

Everything stays on this computer, in plain files: notes in ~/.local/share/doodle/notes.json, alarms in
alarms.json, music and recordings in ~/Music. No account, no AI, nothing in the background except the alarm check.
Weather uses the same forecast as the desktop widget (widgets.weather).
"""
import json
import mimetypes
import os
import shutil
import signal
import subprocess
import threading
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

import store

_lock = threading.Lock()
NOTES = store.DATA / "notes.json"
ALARMS = store.DATA / "alarms.json"
MUSIC = store.HOME / "Music"
RECS = MUSIC / "Recordings"
SOUNDS = (".mp3", ".m4a", ".aac", ".ogg", ".oga", ".opus", ".flac", ".wav", ".webm")


def _read(p, empty):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return empty


def _write(p, data):
    p.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = p.with_suffix(".tmp")
    with os.fdopen(os.open(tmp, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        f.write(json.dumps(data, ensure_ascii=False))
    os.replace(tmp, p)


# ---------------------------------------------------------------- Notes
def notes(_q=None):
    with _lock:
        n = _read(NOTES, [])
    return {"notes": sorted(n, key=lambda x: (not x.get("pinned"), -x.get("at", 0)))}


def notes_post(b):
    a = b.get("action")
    with _lock:
        n = _read(NOTES, [])
        if a == "save":
            text = str(b.get("text", ""))[:200_000]
            nid = str(b.get("id") or "")
            hit = next((x for x in n if x["id"] == nid), None)
            if not hit:
                hit = {"id": uuid.uuid4().hex[:12], "pinned": False}
                n.append(hit)
            hit.update(text=text, at=time.time())
            if "pinned" in b:
                hit["pinned"] = bool(b["pinned"])
            nid = hit["id"]
        elif a == "delete":
            nid = str(b.get("id"))
            n = [x for x in n if x["id"] != nid]
        else:
            raise ValueError("What should happen to the note?")
        _write(NOTES, n)
    return {**notes(), "id": nid}


# ---------------------------------------------------------------- Clock: alarms ring even with the app closed
def alarms(_q=None):
    with _lock:
        return {"alarms": sorted(_read(ALARMS, []), key=lambda x: x["time"])}


def alarms_post(b):
    a = b.get("action")
    with _lock:
        al = _read(ALARMS, [])
        if a == "add":
            t = str(b.get("time", ""))
            if len(t) != 5 or t[2] != ":" or not (t[:2].isdigit() and t[3:].isdigit()) or int(t[:2]) > 23 or int(t[3:]) > 59:
                raise ValueError("Pick a time, like 07:30.")
            days = [int(d) for d in b.get("days", []) if str(d).isdigit() and 0 <= int(d) <= 6]
            al.append({"id": uuid.uuid4().hex[:10], "time": t, "label": str(b.get("label", ""))[:60], "days": sorted(set(days)), "on": True})
        elif a in ("toggle", "delete"):
            aid = str(b.get("id"))
            if a == "delete":
                al = [x for x in al if x["id"] != aid]
            else:
                for x in al:
                    if x["id"] == aid:
                        x["on"] = not x["on"]
        else:
            raise ValueError("What should happen to the alarm?")
        _write(ALARMS, al)
    return alarms()


def _ring(label, title="Alarm"):
    subprocess.Popen(["notify-send", "-a", "Clock", "-i", "alarm-symbolic", "-u", "critical", title, label or "It's time."],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    sound = next((f for f in ("/usr/share/sounds/freedesktop/stereo/alarm-clock-elapsed.oga", "/usr/share/sounds/freedesktop/stereo/complete.oga",
                              "/usr/share/sounds/alsa/Front_Center.wav") if os.path.exists(f)), None)
    if sound and shutil.which("pw-play"):
        def play():
            for _ in range(4):
                subprocess.run(["pw-play", sound], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        threading.Thread(target=play, daemon=True).start()
    store.broadcast({"type": "clock", "ring": label or "It's time."})


def watcher():
    """Once a minute: rings the alarms that are due. Weekday 0 is Monday."""
    last = ""
    while True:
        now = time.localtime()
        stamp = time.strftime("%Y-%m-%d %H:%M", now)
        if stamp != last:
            last = stamp
            hm = time.strftime("%H:%M", now)
            with _lock:
                al = _read(ALARMS, [])
                due = [x for x in al if x["on"] and x["time"] == hm and (not x["days"] or now.tm_wday in x["days"])]
                for x in due:
                    if not x["days"]:
                        x["on"] = False                     # a one-time alarm switches itself off
                if due:
                    _write(ALARMS, al)
            for x in due:
                _ring(x["label"])
        time.sleep(60 - time.localtime().tm_sec + 0.5)


# ---------------------------------------------------------------- Music and the recorder
def music(_q=None):
    out = []
    if MUSIC.is_dir():
        for root, dirs, files in os.walk(MUSIC):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            for f in files:
                p = Path(root) / f
                if p.suffix.lower() in SOUNDS:
                    rel = str(p.relative_to(MUSIC))
                    out.append({"id": rel, "title": p.stem, "folder": str(p.parent.relative_to(MUSIC)) if p.parent != MUSIC else "",
                                "size": p.stat().st_size, "at": p.stat().st_mtime})
            if len(out) > 20000:
                break
    out.sort(key=lambda x: (x["folder"].lower(), x["title"].lower()))
    return {"songs": out, "folder": str(MUSIC), "recording": _rec_state()}


def _song(q):
    rel = str(q.get("id", ""))
    p = (MUSIC / rel).resolve()
    if not str(p).startswith(str(MUSIC.resolve()) + os.sep) or p.suffix.lower() not in SOUNDS or not p.is_file():
        raise KeyError(rel)
    return p


def song(q):
    p = _song(q)
    if p.stat().st_size > 400_000_000:
        raise ValueError("That file is too big to play here.")
    return p.read_bytes(), mimetypes.guess_type(p.name)[0] or "audio/mpeg"


_rec = {"proc": None, "wav": None, "started": 0}


def _rec_state():
    return {"on": bool(_rec["proc"]), "since": _rec["started"]} if _rec["proc"] else {"on": False}


def record_post(b):
    a = b.get("action")
    with _lock:
        if a == "start":
            if _rec["proc"]:
                return {"recording": _rec_state()}
            if not shutil.which("pw-record"):
                raise ValueError("Recording needs PipeWire, which isn't here.")
            RECS.mkdir(parents=True, exist_ok=True)
            wav = RECS / time.strftime("Recording %Y-%m-%d %H.%M.%S.wav")
            _rec.update(proc=subprocess.Popen(["pw-record", "--channels", "1", str(wav)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL),
                        wav=wav, started=time.time())
            return {"recording": _rec_state()}
        if a == "stop":
            p, wav = _rec["proc"], _rec["wav"]
            _rec.update(proc=None, wav=None, started=0)
        else:
            raise ValueError("Start or stop?")
    if p:
        p.send_signal(signal.SIGINT)
        try:
            p.wait(5)
        except subprocess.TimeoutExpired:
            p.kill()
        if wav and wav.exists() and shutil.which("ffmpeg"):
            ogg = wav.with_suffix(".ogg")       # a tenth of the size, same sound for a voice
            r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(wav), "-c:a", "libopus", "-b:a", "48k", str(ogg)], capture_output=True)
            if r.returncode == 0 and ogg.exists():
                wav.unlink(missing_ok=True)
    return music()


def music_post(b):
    if b.get("action") == "delete":
        p = _song(b)
        if not str(p).startswith(str(RECS.resolve()) + os.sep):
            raise ValueError("Only recordings can be deleted here. Other music is in Files.")
        p.unlink()
        return music()
    raise ValueError("What should happen?")


# ---------------------------------------------------------------- Programs downloaded in any browser
# Chromium, Firefox and the rest save a finished download under its real name (they write ".crdownload" or ".part" first).
# A new program file in Downloads gets a notification: one click opens it with Run Program, like a double-click in Files.
RUNNABLE = (".exe", ".msi", ".appimage", ".deb", ".flatpakref")


def downloads_watcher():
    d, seen = store.HOME / "Downloads", None
    while True:
        try:
            now = {e.name: e.stat().st_size for e in os.scandir(d) if e.is_file() and e.name.lower().endswith(RUNNABLE)} if d.is_dir() else {}
        except OSError:
            now = {}
        if seen is not None:
            for name in now.keys() - seen.keys():
                path = str(d / name)
                def go(path=path, name=name):
                    r = subprocess.run(["notify-send", "-a", "Downloads", "-i", "application-x-executable", "-t", "20000", "-A", "default=Open",
                                        f"{name[:60]} downloaded", "Click to open it."], capture_output=True, text=True, check=False)
                    if r.stdout.strip() == "default":
                        subprocess.Popen(["doodlectl", "open", path], start_new_session=True)
                threading.Thread(target=go, daemon=True).start()
        seen = now
        time.sleep(2)


# ---------------------------------------------------------------- Radio and Discover (free, open music on the internet)
# Radio comes from Radio Browser (radio-browser.info, a free community list, no key). Discover plays free recordings:
# Musopen's public-domain classical music on the Internet Archive (no key), and Jamendo's Creative Commons music once
# a free Jamendo app id is in /etc/doodle/jamendo-client-id (or /usr/share/doodle/jamendo-client-id).
# Nothing about the person is sent: no account, and a plain DoodleOS user agent.
UA = {"User-Agent": "DoodleOS-Music/2.0"}
PLAYABLE = {"MP3", "AAC", "AAC+", "OGG", "OPUS", "FLAC"}
SHELF = [  # Musopen recordings on the Internet Archive that stream as MP3 (checked by hand; all public domain or CC)
    ("musopen-chopin", "The Complete Chopin Collection", "Frédéric Chopin · Musopen"),
    ("SymphonyNo.5", "Symphony No. 5", "Ludwig van Beethoven · Musopen"),
    ("MoonlightSonata_845", "Moonlight Sonata", "Ludwig van Beethoven · Paul Pitman"),
    ("Sonata.no.16InCMajor", "Piano Sonata No. 16 in C major", "Wolfgang Amadeus Mozart · Musopen"),
    ("MusopenChopinWaltzOp69no1", "Waltz in A flat major, Op. 69 No. 1", "Frédéric Chopin · Luke Faulkner"),
    ("Musopen-Libre", "Musopen and Libre Classic Music", "Bach, Mozart, Beethoven, Brahms and more"),
]
_albums = {}


def _get(url, timeout=12):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return json.load(r)


def radio(q):
    words, tag, country = str(q.get("q", "")).strip()[:60], str(q.get("tag", "")).strip()[:30], str(q.get("country", "")).strip()[:2]
    p = {"hidebroken": "true", "limit": 80, "order": "clickcount", "reverse": "true"}
    if words:
        p["name"] = words
    if tag:
        p["tag"] = tag
    if country:
        p["countrycode"] = country.upper()
    try:
        d = _get("https://all.api.radio-browser.info/json/stations/search?" + urllib.parse.urlencode(p))
    except (OSError, ValueError):
        raise ValueError("Radio needs the internet. Check your connection and try again.")
    out, seen = [], set()
    for s in d:
        url = s.get("url_resolved") or s.get("url") or ""
        if s.get("hls") or not url.startswith(("http://", "https://")) or (s.get("codec") or "").upper() not in PLAYABLE:
            continue
        key = (s.get("name") or "").strip().lower()
        if not key or key in seen:
            continue
        seen.add(key)
        icon = s.get("favicon") or ""
        out.append({"id": s.get("stationuuid"), "name": s["name"].strip()[:80], "url": url, "codec": s.get("codec"), "kbps": s.get("bitrate") or 0,
                    "country": s.get("countrycode") or "", "tags": [t for t in (s.get("tags") or "").split(",") if t][:3],
                    "icon": icon if icon.startswith("https://") else ""})
        if len(out) >= 60:
            break
    return {"stations": out}


def _jamendo_id():
    for f in ("/etc/doodle/jamendo-client-id", "/usr/share/doodle/jamendo-client-id"):
        try:
            v = Path(f).read_text().strip()
            if v.isalnum():
                return v
        except OSError:
            pass
    return ""


def discover(q):
    words = str(q.get("q", "")).strip()[:60]
    out = {"musopen": [a for a in SHELF if not words or words.lower() in (a[1] + " " + a[2]).lower()], "jamendo": None}
    out["musopen"] = [{"id": i, "title": t, "by": b} for i, t, b in out["musopen"]]
    cid = _jamendo_id()
    if cid:
        p = {"client_id": cid, "format": "json", "limit": 40, "audioformat": "mp32", "include": "musicinfo", "imagesize": 100}
        if words:
            p["search"] = words
        else:
            p["order"] = "popularity_week"
        try:
            d = _get("https://api.jamendo.com/v3.0/tracks/?" + urllib.parse.urlencode(p))
            out["jamendo"] = [{"title": t["name"], "by": t["artist_name"], "url": t["audio"], "art": t.get("image") or "", "length": t.get("duration") or 0,
                               "license": t.get("license_ccurl") or ""} for t in d.get("results", []) if t.get("audio", "").startswith("https://")]
        except (OSError, ValueError, KeyError):
            out["jamendo"] = []
    return out


def album(q):
    i = str(q.get("id", ""))
    if i not in {a[0] for a in SHELF}:
        raise KeyError(i)
    if i not in _albums:
        try:
            d = _get("https://archive.org/metadata/" + urllib.parse.quote(i), 20)
        except (OSError, ValueError):
            raise ValueError("Discover needs the internet. Check your connection and try again.")
        tracks = []
        for f in d.get("files", []):
            if f.get("format") in ("VBR MP3", "128Kbps MP3") and f.get("name", "").lower().endswith(".mp3"):
                name = f["name"].rsplit("/", 1)[-1][:-4]
                tracks.append({"title": (f.get("title") or name).replace("_", " ").strip(), "url": "https://archive.org/download/" + urllib.parse.quote(i) + "/" + urllib.parse.quote(f["name"]),
                               "length": float(f.get("length") or 0) if str(f.get("length", "")).replace(".", "", 1).isdigit() else 0})
        tracks.sort(key=lambda t: t["url"])
        _albums[i] = {"id": i, "license": d.get("metadata", {}).get("licenseurl", ""), "tracks": tracks}
    return _albums[i]


GET = {"notes": notes, "alarms": alarms, "music": music, "music/radio": radio, "music/discover": discover, "music/album": album}
POST = {"notes": notes_post, "alarms": alarms_post, "clock/ring": lambda b: (_ring(str(b.get("label", ""))[:60], "Timer"), {"ok": True})[1], "music/record": record_post, "music": music_post}
RAW = {"music/file": song}
