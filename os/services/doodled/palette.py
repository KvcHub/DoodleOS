"""The command palette (Super + K): everything DoodleOS can do, in one list you type into.

Each command says what happens when it's chosen: {"shell": cmd} opens something in the shell, {"post": [path, body]} asks
doodled, {"pane": id} opens a page of Settings, {"act": {…}} is a Spotlight result. Only what is listed here can run."""
import os

import apps
import focus
import session
import store

hooks = {"panes": lambda: []}
MAX_RECENT = 8

def _keys(cmd):
    """The shortcut of something in session.SHORTCUTS, to show next to it."""
    return next((s["keys"] for k, c, d in session.SHORTCUTS if c == cmd and d for s in session.shortcuts_list() if s["what"] == d), "")

def commands():
    lk, inp = store.get("look"), store.get("notifications")
    dark = session.dark_now()
    out = []
    def add(cid, title, group, icon, do, keys="", words=""):
        out.append({"id": cid, "title": title, "group": group, "icon": icon, "keys": keys, "words": words, **do})
    # things to open
    for cid, title, icon, cmd, words in [
            ("search", "Search", "search", "spotlight", "find files apps spotlight"), ("apps", "All apps", "apps", "launchpad", "launchpad open program"), ("clip", "Clipboard history", "clip", "clipboard", "copy paste"),
            ("cc", "Control Center", "gear", "control-center", "quick settings"), ("notes", "Notifications", "bell", "notifications", "history missed messages"), ("shot", "Take a screenshot or record the screen", "screenshot", "capture", "picture video"),
            ("text", "Copy text from a picture", "area", "read-text", "ocr scan words screen"), ("translate", "Translate the selected text", "translate", "translate", "language"), ("emoji", "Emoji and symbols", "heart", "emoji", "smiley character insert"),
            ("layout", "Window layouts", "window", "snap", "tile snap split half"), ("spaces", "Workspaces", "grid", "workspaces", "virtual desktops"), ("voice", "Voice control", "mic", "voice", "speak talk"),
            ("cal", "Calendar", "clock", "calendar", "date month"), ("tour", "Show me around", "help", "tour", "help welcome guide")]:
        add("open." + cid, title, "Open", icon, {"shell": cmd}, _keys("doodlectl " + cmd), words)
    add("open.writer", "Writing helper for the selected text", "Open", "pen", {"post": ["writer/open", {}]}, _keys("doodlectl writer"), "fix spelling rewrite grammar")
    add("open.drop", "Send or receive with Doodle Drop", "Open", "cloud", {"pane": "drop"}, "", "stream share file link qr wormhole airdrop encrypted")
    add("open.remotelock", "Emergency Remote Lock code", "Open", "key", {"pane": "remotelock"}, "", "lost stolen misplaced laptop lock screen message")
    # windows
    if any(w.get("activated") and not w.get("system") for w in apps.windows()):
        for r, t in [("left", "left half"), ("right", "right half"), ("middle", "middle"), ("third-left", "left third"), ("third-middle", "middle third"), ("third-right", "right third"), ("top-left", "top left quarter"),
                     ("top-right", "top right quarter"), ("bottom-left", "bottom left quarter"), ("bottom-right", "bottom right quarter")]:
            add("win." + r, f"Window to the {t}", "Windows", "window", {"post": ["snap", {"region": r}]}, words="snap tile move")
        add("win.small", "Small window on top, or back", "Windows", "window", {"post": ["window/small", {}]}, _keys("doodlectl small"), "picture in picture pip always on top float")
        for n in range(1, store.get("tiling")["workspaces"] + 1):
            add(f"win.send{n}", f"Send the window to workspace {n}", "Windows", "grid", {"post": ["snap", {"workspace": n}]}, words="move")
    add("win.desktop", "Show the desktop", "Windows", "display", {"post": ["shell", {"cmd": "show-desktop"}]}, _keys("doodlectl show-desktop"), "minimize all")
    for n in range(1, store.get("tiling")["workspaces"] + 1):
        add(f"ws.{n}", f"Go to workspace {n}", "Windows", "grid", {"post": ["workspace", {"n": n}]}, f"Super + {n}")
    # switches
    sw = lambda cid, title, icon, path, body, words="": add("sw." + cid, title, "Switches", icon, {"post": [path, body]}, words=words)
    sw("dark", "Light mode" if dark else "Dark mode", "sun" if dark else "moon", "settings/look", {"theme": "light" if dark else "dark"}, "dark light mode appearance theme night")
    sw("auto", "Light or dark by the time of day", "clock", "settings/look", {"theme": "auto"}, "appearance automatic")
    sw("dnd", "Turn off Do Not Disturb" if inp["dnd"] else "Do Not Disturb", "belloff", "sys/notifications", {"on": not inp["dnd"]}, "quiet silence notifications")
    night = store.get("display")["night_light"]
    sw("night", "Turn off Night Light" if night else "Night Light", "sun", "sys/display", {"action": "night_light", "night_light": not night}, "warm blue light")
    low = store.get("low_power")["on"]
    sw("low", "Turn off low power mode" if low else "Low power mode", "leaf", "sys/power", {"action": "low_power", "on": not low}, "battery saver")
    sw("mute", "Sound on or off", "mute", "palette/mute", {}, "volume silence")
    sw("captions", "Live captions on or off", "file", "captions/toggle", {}, "subtitles hearing speech")
    sw("reader", "Screen reader on or off", "access", "access/reader", {}, "blind orca accessibility")
    sw("seconds", "Hide the seconds in the clock" if lk["show_seconds"] else "Show seconds in the clock", "clock", "settings/look", {"show_seconds": not lk["show_seconds"]})
    on = focus.active()
    for m in store.get("focus")["modes"]:
        me = bool(on and on["id"] == m["id"])
        sw("focus." + m["id"], f"End {m['name']} focus" if me else f"{m['name']} focus", m["icon"], "sys/focus", {"action": "off"} if me else {"action": "on", "id": m["id"]}, "quiet mode")
    sw("next-wall", "Next wallpaper picture", "image", "slideshow/next", {}, "background slideshow")
    # the computer
    for a, t, i, words in [("lock", "Lock the screen", "lock", ""), ("sleep", "Sleep", "sleep", "suspend"), ("restart", "Restart…", "restart", "reboot"), ("shutdown", "Shut down…", "power", "off"), ("logout", "Log out…", "logout", "sign out")]:
        add("pc." + a, t, "Computer", i, {"post": ["power", {"action": a}]} if a in ("lock", "sleep") else {"shell": "power", "arg": a}, _keys("loginctl lock-session") if a == "lock" else "", words)
    add("pc.print", "Print", "Computer", "printer", {"post": ["print", {}]}, _keys("doodlectl print"))
    # apps of our own, and every page of Settings
    for aid in ("doodle-calendar", "doodle-pad", "doodle-passwords", "doodle-maps", "doodle-scanner", "doodle-phone", "doodle-mover", "doodle-versions", "doodle-jobs", "doodle-photos", "doodle-pdf"):
        a = apps.get(aid + ".desktop")
        if a:
            add("app." + aid, a["name"], "Apps", "apps", {"act": {"type": "launch", "id": a["id"]}}, words=a.get("comment", ""))
    add("app.whatsnew", "What's new", "Apps", "sparkle", {"act": {"type": "app", "name": "whatsnew", "page": ""}}, words="news update features")
    for pid, title, words in hooks["panes"]():
        add("set." + pid, title, "Settings", "gear", {"pane": pid}, words=words)
    return out

def listing(_q=None):
    recent = store.get("palette")["recent"]
    return {"commands": commands(), "recent": recent}

def used(b):
    """Remembers what was chosen, so it's on top the next time."""
    cid = str(b.get("id", ""))[:80]
    r = [cid] + [x for x in store.get("palette")["recent"] if x != cid]
    store.update("palette", {"recent": r[:MAX_RECENT]})
    return {"ok": True}

def mute(_b=None):
    if not store.DEV:
        session._q("wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle")
    store.broadcast({"type": "status"})
    return {"ok": True}

def one(q):
    """A command that Spotlight found: what it does."""
    c = next((c for c in commands() if c["id"] == q.get("id")), None)
    if not c:
        raise ValueError("That command isn't there any more.")
    return c

GET = {"palette": listing, "palette/one": one}
POST = {"palette/used": used, "palette/mute": mute}
