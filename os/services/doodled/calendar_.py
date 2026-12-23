"""The Calendar: events on this computer, with repeats and reminders, and .ics files in and out.

No account and no server. The rules about days are plain functions (occurs, between), so they're easy to test."""
import calendar as _cal
import datetime as dt
import json
import os
import re
import threading
import time
import uuid
from pathlib import Path

import store

REPEAT = ("none", "day", "weekday", "week", "two-weeks", "month", "year")
REMIND = (-1, 0, 5, 10, 15, 30, 60, 120, 1440, 2880, 10080)       # minutes before; -1: no reminder
COLOURS = ("#F5E636", "#FFC46B", "#FFB0A1", "#F7B3D2", "#CDBBFF", "#A9CCFF", "#9BE3D8", "#B9E38D")
_lock = threading.Lock()
hooks = {"notify": None, "open": lambda day: None}

def _file():
    return store.DATA / "calendar.json"

def load():
    try:
        d = json.loads(_file().read_text())
        return [e for e in d.get("events", []) if e.get("id") and e.get("day")]
    except (OSError, ValueError, AttributeError):
        return []

def _save(events):
    store.DATA.mkdir(parents=True, exist_ok=True)
    tmp = _file().with_suffix(".tmp")
    with os.fdopen(os.open(tmp, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "w") as f:
        json.dump({"events": events}, f, ensure_ascii=False, indent=1)
    os.replace(tmp, _file())
    store.broadcast({"type": "calendar"})

def day(s):
    try:
        return dt.date.fromisoformat(str(s))
    except ValueError:
        raise ValueError("That isn't a day.")

def clean(b, old=None):
    o = old or {}
    g = lambda k, other: b.get(k, o.get(k, other))
    title = " ".join(str(g("title", "")).split())[:200]
    if not title:
        raise ValueError("Give it a name.")
    d = day(g("day", ""))
    last = day(g("last", None) or d.isoformat())
    if last < d:
        last = d
    hm = re.compile(r"([01]\d|2[0-3]):[0-5]\d")
    start, end = str(g("from", "") or ""), str(g("to", "") or "")
    if start and not hm.fullmatch(start) or end and not hm.fullmatch(end):
        raise ValueError("That isn't a time.")
    if not start:
        end = ""
    if start and end and last == d and end < start:
        last = d + dt.timedelta(1)                                        # a party until 2 in the morning
    until = g("until", None)
    rep = g("repeat", "none") if g("repeat", "none") in REPEAT else "none"
    return {"title": title, "day": d.isoformat(), "last": last.isoformat(), "from": start, "to": end, "where": str(g("where", "")).strip()[:200], "note": str(g("note", "")).strip()[:4000],
            "repeat": rep, "until": day(until).isoformat() if until and rep != "none" else None, "remind": int(g("remind", -1)) if int(g("remind", -1)) in REMIND else -1,
            "colour": g("colour", COLOURS[0]) if g("colour", COLOURS[0]) in COLOURS else COLOURS[0], "skip": [x for x in g("skip", []) if isinstance(x, str)][:400]}

def occurs(e, a, b):
    """The days this event starts on, from day a up to and with day b."""
    first = dt.date.fromisoformat(e["day"])
    until = dt.date.fromisoformat(e["until"]) if e.get("until") else None
    end = min(b, until) if until else b
    r, out = e.get("repeat", "none"), []
    if first > end:
        return []
    if r == "none":
        out = [first] if first >= a else []
    elif r in ("day", "weekday", "week", "two-weeks"):
        step = {"day": 1, "weekday": 1, "week": 7, "two-weeks": 14}[r]
        n = max(0, -(-(a - first).days // step))
        d = first + dt.timedelta(n * step)
        while d <= end:
            if r != "weekday" or d.weekday() < 5:
                out.append(d)
            d += dt.timedelta(step)
    else:
        y, m = (a.year, a.month) if a > first else (first.year, first.month)
        if r == "year":
            m = first.month
        while dt.date(y, m, 1) <= end:
            dd = min(first.day, _cal.monthrange(y, m)[1])                 # the 31st, in a short month: its last day
            d = dt.date(y, m, dd)
            if a <= d <= end and d >= first:
                out.append(d)
            y, m = (y + 1, m) if r == "year" else (y + m // 12, m % 12 + 1)
    return [d for d in out if d.isoformat() not in e.get("skip", [])]

def between(events, a, b):
    """Everything on the days a…b, also what began earlier and still goes on. [{…event, "on": first day, "off": last day}]"""
    out = []
    for e in events:
        long = (dt.date.fromisoformat(e["last"]) - dt.date.fromisoformat(e["day"])).days
        for d in occurs(e, a - dt.timedelta(long), b):
            if d + dt.timedelta(long) >= a:
                out.append({**e, "on": d.isoformat(), "off": (d + dt.timedelta(long)).isoformat()})
    return sorted(out, key=lambda x: (x["on"], x["from"] or "", x["title"].lower()))

def listing(q):
    a, b = day(q.get("from") or dt.date.today().isoformat()), day(q.get("to") or dt.date.today().isoformat())
    if (b - a).days > 800:
        raise ValueError("That's a very long time.")
    return {"events": between(load(), a, b), "colours": COLOURS}

def act(b):
    a = b.get("action")
    with _lock:
        es = load()
        old = next((e for e in es if e["id"] == b.get("id")), None)
        if a == "save":
            if old and b.get("only") and old.get("repeat") != "none":      # just this one of a repeating event
                old.setdefault("skip", []).append(day(b["only"]).isoformat())
                old = None
                b = {**b, "repeat": "none", "until": None}
            e = {"id": old["id"] if old else uuid.uuid4().hex[:12], **clean(b, old)}
            if old:
                es[es.index(old)] = e
            else:
                es.append(e)
            _save(es)
            return {"id": e["id"]}
        if a == "remove" and old:
            if b.get("only") and old.get("repeat") != "none":
                old.setdefault("skip", []).append(day(b["only"]).isoformat())
            else:
                es.remove(old)
            _save(es)
            return {"ok": True}
        if a in ("import", "import-file"):
            if a == "import-file":                                      # opened from Files
                f = Path(str(b.get("path", "")))
                if f.suffix.lower() not in (".ics", ".ical", ".ifb") or not f.is_file() or f.stat().st_size > 30_000_000:
                    raise ValueError("That isn't a calendar file.")
                b = {"text": f.read_text("utf-8", "replace")}
            new = from_ics(str(b.get("text", "")))
            have = {(e["title"], e["day"], e["from"]) for e in es}
            new = [e for e in new if (e["title"], e["day"], e["from"]) not in have]
            _save(es + [{"id": uuid.uuid4().hex[:12], **e} for e in new])
            return {"added": len(new)}
        if a == "export":
            p = store.HOME / "Documents" / "DoodleOS calendar.ics"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(to_ics(es), encoding="utf-8", newline="")
            return {"path": str(p)}
    raise ValueError("That event is gone.")

# ---------------------------------------------------------------- .ics
RULE = {"day": "FREQ=DAILY", "weekday": "FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR", "week": "FREQ=WEEKLY", "two-weeks": "FREQ=WEEKLY;INTERVAL=2", "month": "FREQ=MONTHLY", "year": "FREQ=YEARLY"}

def to_ics(events):
    esc = lambda t: t.replace("\\", "\\\\").replace("\n", "\\n").replace(",", "\\,").replace(";", "\\;")
    out = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//DoodleOS//Calendar//EN"]
    def fold(l):
        while len(l.encode()) > 73:
            n = 73
            while len(l[:n].encode()) > 73:
                n -= 1
            out.append(l[:n])
            l = " " + l[n:]
        out.append(l)
    for e in events:
        out += ["BEGIN:VEVENT", f"UID:{e['id']}@doodleos", f"DTSTAMP:{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}"]
        d, l = e["day"].replace("-", ""), e["last"].replace("-", "")
        if e["from"]:
            out += [f"DTSTART:{d}T{e['from'].replace(':', '')}00", f"DTEND:{l}T{(e['to'] or e['from']).replace(':', '')}00"]
        else:
            out += [f"DTSTART;VALUE=DATE:{d}", f"DTEND;VALUE=DATE:{(dt.date.fromisoformat(e['last']) + dt.timedelta(1)).strftime('%Y%m%d')}"]
        fold("SUMMARY:" + esc(e["title"]))
        for k, n in (("where", "LOCATION"), ("note", "DESCRIPTION")):
            if e.get(k):
                fold(f"{n}:{esc(e[k])}")
        if e["repeat"] != "none":
            out.append("RRULE:" + RULE[e["repeat"]] + (f";UNTIL={e['until'].replace('-', '')}T235959" if e.get("until") else ""))
            out += [f"EXDATE;VALUE=DATE:{x.replace('-', '')}" if not e["from"] else f"EXDATE:{x.replace('-', '')}T{e['from'].replace(':', '')}00" for x in e.get("skip", [])]
        if e["remind"] >= 0:
            out += ["BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:Reminder", f"TRIGGER:-PT{e['remind']}M", "END:VALARM"]
        out.append("END:VEVENT")
    return "\r\n".join(out + ["END:VCALENDAR", ""])

def from_ics(text):
    """Events of an .ics file (Google, Apple, Outlook…). Times with a zone become this computer's time."""
    import zoneinfo
    lines = re.sub(r"\r?\n[ \t]", "", text.replace("\r\n", "\n")).split("\n")
    un = lambda t: t.replace("\\n", "\n").replace("\\N", "\n").replace("\\,", ",").replace("\\;", ";").replace("\\\\", "\\")
    def when(params, v):
        m = re.fullmatch(r"(\d{4})(\d\d)(\d\d)(?:T(\d\d)(\d\d)(\d\d)?(Z)?)?", v.strip())
        if not m:
            return None, ""
        if not m[4]:
            return dt.date(int(m[1]), int(m[2]), int(m[3])), ""
        t = dt.datetime(int(m[1]), int(m[2]), int(m[3]), int(m[4]), int(m[5]))
        zone = re.search(r'TZID="?([^";:]+)', params)
        try:
            tz = dt.timezone.utc if m[7] else zoneinfo.ZoneInfo(zone[1]) if zone else None
            t = t.replace(tzinfo=tz).astimezone() if tz else t
        except (zoneinfo.ZoneInfoNotFoundError, ValueError, OSError):
            pass
        return t.date(), t.strftime("%H:%M")
    out, e, alarm = [], None, False
    for l in lines[:400_000]:
        if l == "BEGIN:VEVENT":
            e = {}
        elif l == "BEGIN:VALARM":
            alarm = True
        elif l == "END:VALARM":
            alarm = False
        elif l == "END:VEVENT" and e is not None:
            try:
                if e.get("day") and e.get("title"):
                    if not e.get("from") and e.get("last", e["day"]) > e["day"]:
                        e["last"] -= dt.timedelta(1)                        # whole days: the end is the morning after
                    out.append(clean({**e, "day": e["day"].isoformat(), "last": e.get("last", e["day"]).isoformat()}))
            except (ValueError, TypeError):
                pass
            e = None
            if len(out) >= 5000:
                break
        elif e is not None and ":" in l:
            head, _, v = l.partition(":")
            k, _, params = head.partition(";")
            if alarm:
                m = re.fullmatch(r"-P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:\d+S)?)?", v.strip()) if k == "TRIGGER" else None
                if m:
                    n = int(m[1] or 0) * 10080 + int(m[2] or 0) * 1440 + int(m[3] or 0) * 60 + int(m[4] or 0)
                    e["remind"] = min((r for r in REMIND if r >= 0), key=lambda r: abs(r - n))
            elif k == "SUMMARY":
                e["title"] = un(v)
            elif k == "LOCATION":
                e["where"] = un(v)
            elif k == "DESCRIPTION":
                e["note"] = un(v)
            elif k == "DTSTART":
                e["day"], e["from"] = when(params, v)
            elif k == "DTEND":
                e["last"], e["to"] = when(params, v)
            elif k == "EXDATE":
                e.setdefault("skip", []).extend(d.isoformat() for d in (when(params, x)[0] for x in v.split(",")) if d)
            elif k == "RRULE":
                r = dict(x.split("=", 1) for x in v.split(";") if "=" in x)
                f, n = r.get("FREQ"), r.get("INTERVAL", "1")
                days = set(filter(None, r.get("BYDAY", "").split(",")))
                e["repeat"] = {"DAILY": "day", "WEEKLY": "weekday" if days == {"MO", "TU", "WE", "TH", "FR"} else "two-weeks" if n == "2" else "week", "MONTHLY": "month", "YEARLY": "year"}.get(f, "none") if n == "1" or f == "WEEKLY" and n == "2" else "none"
                if "UNTIL" in r:
                    u = when("", r["UNTIL"])[0]
                    e["until"] = u.isoformat() if u else None
    return out

# ---------------------------------------------------------------- reminders
def due(events, a, b):
    """Reminders that fall between two moments (datetimes without a zone: the clock on the wall)."""
    out = []
    for e in events:
        if e.get("remind", -1) < 0:
            continue
        lead = dt.timedelta(minutes=e["remind"])
        for d in occurs(e, (a + lead).date() - dt.timedelta(1), (b + lead).date()):
            t = dt.datetime.combine(d, dt.time.fromisoformat(e["from"] or "09:00"))
            if a < t - lead <= b:
                out.append((t, e))
    return sorted(out, key=lambda x: x[0])

def say_when(t, e, now):
    days = (t.date() - now.date()).days
    d = "Today" if days == 0 else "Tomorrow" if days == 1 else f"{t:%A}, {t.day} {t:%B}"
    return d + (" at " + (f"{t:%H:%M}" if store.get("look")["clock_24h"] else f"{t.hour % 12 or 12}:{t:%M} {t:%p}") if e["from"] else "") + (f" · {e['where']}" if e.get("where") else "")

def watcher():
    """Looks every 20 seconds. After a sleep or a restart, what was missed in the last hours still shows (once)."""
    time.sleep(10)
    f = store.DATA / "calendar-seen"
    try:
        last = dt.datetime.fromisoformat(f.read_text().strip())
    except (OSError, ValueError):
        last = dt.datetime.now()
    while True:
        now = dt.datetime.now()
        last = max(min(last, now), now - dt.timedelta(hours=18))
        try:
            for t, e in due(load(), last, now):
                if hooks["notify"]:
                    hooks["notify"](e["title"], say_when(t, e, now), t.date().isoformat())
            store.DATA.mkdir(parents=True, exist_ok=True)
            f.write_text(now.isoformat())
        except (OSError, ValueError) as x:
            print(f"calendar: {x}", flush=True)
        last = now
        time.sleep(20)

GET = {"calendar": listing}
POST = {"calendar": act}
