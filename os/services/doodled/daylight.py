"""When it's dark outside (for the automatic dark mode), and wallpapers that change by themselves."""
import math
import os
import random
import re
import threading
import time

import store

def sun(lat, lon, when=None):
    """(sunrise, sunset) as times on the clock in seconds since 1970, for the day of `when`. None near the poles, when the sun stays up or down."""
    when = when or time.time()
    lt = time.localtime(when)
    noon = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 12, 0, 0, 0, 0, -1))
    n = noon / 86400 + 2440587.5 - 2451545.0 - lon / 360            # days since 2000, at this longitude
    n = round(n)
    j = n + 0.0009 - lon / 360
    m = math.radians((357.5291 + 0.98560028 * j) % 360)
    c = 1.9148 * math.sin(m) + 0.02 * math.sin(2 * m) + 0.0003 * math.sin(3 * m)
    lam = math.radians((math.degrees(m) + c + 180 + 102.9372) % 360)
    transit = 2451545.0 + j + 0.0053 * math.sin(m) - 0.0069 * math.sin(2 * lam)
    dec = math.asin(math.sin(lam) * math.sin(math.radians(23.44)))
    la = math.radians(lat)
    cosw = (math.sin(math.radians(-0.833)) - math.sin(la) * math.sin(dec)) / (math.cos(la) * math.cos(dec))
    if abs(cosw) > 1:
        return None
    w = math.degrees(math.acos(cosw)) / 360
    unix = lambda jd: (jd - 2440587.5) * 86400
    return unix(transit - w), unix(transit + w)

def _clock(t, other):
    m = re.fullmatch(r"([01]\d|2[0-3]):([0-5]\d)", str(t or ""))
    return int(m[1]) * 60 + int(m[2]) if m else other

def is_dark(look, place=None, now=None):
    """For the style "auto": by the sun (at `place`) or by two times."""
    now = now or time.time()
    lt = time.localtime(now)
    if look.get("dark_when", "fixed") == "sun" and place:
        s = sun(place[0], place[1], now)
        if s:
            return not s[0] <= now < s[1]
    a, b, m = _clock(look.get("dark_from"), 19 * 60), _clock(look.get("dark_to"), 7 * 60), lt.tm_hour * 60 + lt.tm_min
    return a <= m < b if a <= b else m >= a or m < b

# ---------------------------------------------------------------- wallpapers that change
PICS = (".png", ".jpg", ".jpeg", ".webp")
EVERY = {"5min": 300, "30min": 1800, "hour": 3600, "day": 86400, "login": 0}
_now = {"at": time.time(), "bag": []}
_wake = threading.Event()
BUILT_IN = ("glow", "dots", "paper", "night")

def pictures(folder):
    try:
        out = [os.path.join(folder, n) for n in sorted(os.listdir(folder)) if n.lower().endswith(PICS) and not n.startswith(".")]
    except OSError:
        return []
    return [p for p in out if os.path.isfile(p)][:2000]

def next_one(_b=None):
    """Shows the next picture. Shuffled: each one comes up once before any comes again."""
    s = store.get("slideshow")
    pics = pictures(s["folder"]) if s["folder"] else []
    if not pics:
        raise ValueError("There are no pictures in that folder. Choose one in Settings › Wallpaper Slideshow.")
    cur = store.get("look")["wallpaper"]
    if s["shuffle"]:
        _now["bag"] = [p for p in _now["bag"] if p in pics and p != cur]
        if not _now["bag"]:
            _now["bag"] = random.sample(pics, len(pics))
            if len(pics) > 1 and _now["bag"][-1] == cur:
                _now["bag"].insert(0, _now["bag"].pop())
        pick = _now["bag"].pop()
    else:
        pick = pics[(pics.index(cur) + 1) % len(pics)] if cur in pics else pics[0]
    _now["at"] = time.time()
    store.update("look", {"wallpaper": pick})
    return {"picture": pick}

def state(_q=None):
    s = store.get("slideshow")
    return {**s, "count": len(pictures(s["folder"])) if s["folder"] else 0, "folders": suggestions(), "pictures": str(store.HOME / "Pictures")}

def suggestions():
    """Folders with pictures in them, the likely ones first."""
    home = store.HOME
    out = []
    for p in (home / "Pictures" / "Wallpapers", home / "Pictures"):
        if pictures(str(p)):
            out.append(str(p))
    try:
        out += [e.path for e in sorted(os.scandir(home / "Pictures"), key=lambda e: e.name) if e.is_dir() and e.path not in out and e.name != "Screenshots" and pictures(e.path)]
    except OSError:
        pass
    return out[:20]

def act(a, b):
    v = {}
    if "folder" in b:
        f = os.path.realpath(os.path.expanduser(str(b["folder"])))
        if not f.startswith(str(store.HOME.resolve()) + "/") or not os.path.isdir(f):
            raise ValueError("Pick a folder in your home.")
        if not pictures(f):
            raise ValueError("There are no pictures in that folder.")
        v["folder"] = f
    if b.get("every") in EVERY:
        v["every"] = b["every"]
    if "shuffle" in b:
        v["shuffle"] = bool(b["shuffle"])
    if "on" in b:
        v["on"] = bool(b["on"])
        if v["on"] and not (v.get("folder") or store.get("slideshow")["folder"]):
            s = suggestions()
            if not s:
                raise ValueError("Put some pictures in your Pictures folder first.")
            v["folder"] = s[0]
    store.update("slideshow", v)
    if v.get("on") or "folder" in v and store.get("slideshow")["on"]:
        next_one()
    _wake.set()
    return state()

def watcher():
    time.sleep(15)
    s = store.get("slideshow")
    first = s["on"] and s["every"] == "login"
    while True:
        s = store.get("slideshow")
        every = EVERY.get(s["every"], 1800)
        try:
            if s["on"] and (first or every and time.time() - _now["at"] >= every):
                next_one()
        except ValueError:
            pass
        first = False
        _wake.wait(60 if s["on"] else 3600)
        _wake.clear()

SECTION = {"slideshow": (state, act)}
POST = {"slideshow/next": next_one}
