"""Little helpers around windows: filling the other half after a snap, hot corners, a small window that stays on top, and
rules for how an app's windows open.

labwc does the work; session.py writes its settings. Nothing here reads what is inside a window."""
import re
import threading
import time

import apps
import session
import store

# ---------------------------------------------------------------- filling the rest of the screen after a snap
OTHERS = {"left": ["right"], "right": ["left"], "top": ["bottom"], "bottom": ["top"], "wide-left": ["third-right"], "wide-right": ["third-left"],
          "third-left": ["third-middle", "third-right"], "third-middle": ["third-left", "third-right"], "third-right": ["third-left", "third-middle"],
          **{q: [x for x in ("top-left", "top-right", "bottom-left", "bottom-right") if x != q] for q in ("top-left", "top-right", "bottom-left", "bottom-right")}}

def free_windows(used):
    """Windows that could fill the empty place: on this workspace, not the ones that have a place already."""
    here = next((w["n"] for w in apps.workspaces() if w.get("active")), 1)
    return [{"id": w["id"], "title": w.get("title") or "", "app": w.get("app")} for w in apps.windows()
            if not w.get("system") and w["id"] not in used and w["id"] not in _small and w.get("ws", here) == here]

def assist(b):
    """A window was put in `region`: offer the others for the places that are still empty."""
    region = str(b.get("region", ""))
    rest = [r for r in (b.get("rest") if isinstance(b.get("rest"), list) else OTHERS.get(region, [])) if r in session.REGIONS and r != region]
    if not store.get("tiling").get("assist", True) or not rest:
        return {"ok": True}
    used = [int(i) for i in (b.get("used") or [])][:20]
    if not used:
        time.sleep(0.25)                                   # labwc is still moving it
        f = apps.front()
        if not f or f.get("system"):
            return {"ok": True}
        used = [f["id"]]
    wins = free_windows(used)
    if wins:
        store.broadcast({"type": "shell", "cmd": "assist", "arg": {"place": session.REGIONS[rest[0]], "region": rest[0], "rest": rest, "used": used, "windows": wins}})
    return {"ok": True}

# ---------------------------------------------------------------- a small window that stays on top
_small = set()

def small(_b=None):
    """Super + Shift + P: the window in front becomes small, in the corner, above everything and on every workspace. Again: as it was."""
    for i in _small - {w["id"] for w in apps.windows()}:
        _small.discard(i)
    f = apps.front()
    if not f or f.get("system"):
        raise ValueError("Click a window first, then press Super + Shift + P.")
    on = f["id"] not in _small
    if not store.DEV:
        top = f.get("app_id") in session.top_ids()             # a rule keeps it on top already
        apps.hidden(("small:fit" if on else "small:back") if top else ("small:on" if on else "small:off"))
    (_small.add if on else _small.discard)(f["id"])
    return {"on": on}

_switch = [None]

def workspace_changed():
    """Windows that stay on top lose that when the workspace changes (session.TOP): give it back, once, when the switching is over."""
    def again():
        ids = session.top_ids()
        if any(w["id"] in _small or w.get("title") in session.VIDEO or w.get("app_id") in ids for w in apps.windows()):
            apps.hidden("keep:top")
    if _switch[0]:
        _switch[0].cancel()
    _switch[0] = threading.Timer(0.15, again)
    _switch[0].daemon = True
    _switch[0].start()

# ---------------------------------------------------------------- hot corners
CORNERS = ("tl", "tr", "bl", "br")
CORNER_DOES = [("none", "Nothing"), ("spotlight", "Search"), ("launchpad", "All apps"), ("workspaces", "Workspaces"), ("show-desktop", "Show the desktop"),
               ("notifications", "Notifications"), ("control-center", "Control Center"), ("palette", "Commands"), ("screen-off", "Turn the screen off"), ("lock", "Lock")]
_last = [0.0]

def corner(b):
    """The pointer rested in a corner (doodle-shell noticed)."""
    which = b.get("corner")
    does = store.get("corners").get(which, "none") if which in CORNERS else "none"
    f = apps.front()
    if does == "none" or time.monotonic() - _last[0] < 1 or (f and f.get("fullscreen")):       # not in games and films
        return {"did": None}
    _last[0] = time.monotonic()
    if does == "show-desktop":
        apps.window_cmd("show-desktop")
    elif does == "screen-off":
        if not store.DEV:
            session._q("wlopm", "--off", "*")
    elif does == "lock":
        if not store.DEV:
            session._q("loginctl", "lock-session")
    else:
        store.broadcast({"type": "shell", "cmd": does, "arg": None})
    return {"did": does}

# ---------------------------------------------------------------- window rules
PLACES = [("", "Where it wants"), ("max", "Maximized"), ("full", "Full screen")]

def _ids(app_id):
    """What an app may call its windows: the name of its .desktop file, its class, and what it was seen to use."""
    a = apps.get(app_id) or {}
    ids = [app_id.removesuffix(".desktop"), a.get("wmclass", "")] + [w.get("app_id", "") for w in apps.windows() if w.get("app") == app_id]
    return list(dict.fromkeys(i for i in ids if i and re.fullmatch(r"[\w .+-]{1,100}", i)))

def rule(b):
    app = str(b.get("app", ""))
    if not re.fullmatch(r"[\w .+-]{1,200}\.desktop", app):
        raise ValueError("Pick an app.")
    place = str(b.get("place", ""))
    if place not in ("", "max", "full") and place not in session.REGIONS:
        raise ValueError("No such place.")
    return {"app": app, "name": (apps.get(app) or {}).get("name") or app.removesuffix(".desktop"), "ids": _ids(app), "ws": max(0, min(int(b.get("ws") or 0), 9)),
            "place": place, "top": bool(b.get("top")), "all": bool(b.get("all")), "bar": b.get("bar") is not False}

def rules_get(_q=None):
    t = store.get("tiling")
    return {"rules": store.get("window_rules"), "apps": [{"id": a["id"], "name": a["name"], "icon": a["icon"]} for a in apps.all_apps()], "workspaces": t["workspaces"], "names": t["names"],
            "places": PLACES + [(r, r.replace("-", " ").capitalize()) for r in session.REGIONS], "corners": store.get("corners"), "corner_does": CORNER_DOES, "assist": t.get("assist", True)}

def rules_act(a, b):
    rules = store.get("window_rules")
    if a == "corner":
        if b.get("corner") not in CORNERS or b.get("does") not in dict(CORNER_DOES):
            raise ValueError("No such corner.")
        store.update("corners", {b["corner"]: b["does"]})
        return rules_get()
    if a == "assist":
        store.update("tiling", {"assist": bool(b.get("on"))})
        session.labwc()
        return rules_get()
    rest = [r for r in rules if r["app"] != b.get("app")]
    if a == "save":
        r = rule(b)
        at = next((i for i, x in enumerate(rules) if x["app"] == r["app"]), None)
        if at is None:
            if len(rules) >= 60:
                raise ValueError("There's room for 60 rules.")
            rules.append(r)
        else:
            rules[at] = r
    elif a == "remove":
        rules = rest
    else:
        raise ValueError("unknown action")
    store.update("window_rules", rules)
    session.labwc()
    return rules_get()

def peek(b):
    """The Dock's preview: shows a window while the pointer rests on its card, and goes back when it leaves."""
    if b.get("id"):
        w = next((w for w in apps.windows() if w["id"] == int(b["id"])), None)
        if w:
            if "back" not in _peek:
                f = apps.front()
                _peek["back"] = f["id"] if f else None
            _peek.setdefault("min", {})[w["id"]] = bool(w.get("minimized"))
            apps.window_cmd("activate", w["id"])
    else:
        back, was = _peek.pop("back", None), _peek.pop("min", {})
        if not b.get("stay"):
            for i, m in was.items():
                if m:
                    apps.window_cmd("minimize", i)
            if back:
                apps.window_cmd("activate", back)
    return {"ok": True}

_peek = {}

def soon(fn, *a, wait=0.0):
    def run():
        time.sleep(wait)
        fn(*a)
    threading.Thread(target=run, daemon=True).start()
    return {"ok": True}

apps.hooks["workspace"] = workspace_changed
SECTION = {"rules": (rules_get, rules_act)}
POST = {"window/assist": assist, "window/small": small, "window/corner": corner, "window/peek": peek}
