#!/usr/bin/env python3
"""doodled: the DoodleOS system service behind the shell, Settings, Setup and Spotlight.

Python standard library only. Listens on 127.0.0.1 (one port per user) and
serves the shell's HTML plus a JSON API. Every API call needs the session
token (an HttpOnly, SameSite=Strict cookie the native host sets, or a header
for doodlectl), so neither websites nor other users can reach it.
"""
import errno
import json
import mimetypes
import os
import pwd
import re
import secrets
import select
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.cookies import SimpleCookie
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

sys.path.insert(0, str(Path(__file__).parent))
import access  # noqa: E402
import archive  # noqa: E402
import account  # noqa: E402
import actions  # noqa: E402
import appperms  # noqa: E402
import answers  # noqa: E402
import apps    # noqa: E402
import av      # noqa: E402
import appstore  # noqa: E402
import backup  # noqa: E402
import bio  # noqa: E402
import bootmenu  # noqa: E402
import boxes   # noqa: E402
import builds  # noqa: E402
import calendar_  # noqa: E402
import camera  # noqa: E402
import captions  # noqa: E402
import capture  # noqa: E402
import cleaner  # noqa: E402
import clip    # noqa: E402
import cloud   # noqa: E402
import crash   # noqa: E402
import crypt   # noqa: E402
import daylight  # noqa: E402
import desk    # noqa: E402
import devmode  # noqa: E402
import drop  # noqa: E402
import dstore  # noqa: E402
import emoji   # noqa: E402
import effects  # noqa: E402
import energy  # noqa: E402
import family  # noqa: E402
import filesearch  # noqa: E402
import focus   # noqa: E402
import fonts   # noqa: E402
import gaming  # noqa: E402
import guests  # noqa: E402
import hardware  # noqa: E402
import health  # noqa: E402
import help  # noqa: E402
import phone  # noqa: E402
import phoneplus  # noqa: E402
import phonerelay  # noqa: E402
import install  # noqa: E402
import jobs  # noqa: E402
import maps    # noqa: E402
import memory  # noqa: E402
import models  # noqa: E402
import mover  # noqa: E402
import moverplus  # noqa: E402
import nearby  # noqa: E402
import netapps  # noqa: E402
import notifs  # noqa: E402
import pad     # noqa: E402
import palette  # noqa: E402
import passwords  # noqa: E402
import perms   # noqa: E402
import pdfedit  # noqa: E402
import photos  # noqa: E402
import pickup  # noqa: E402
import reach  # noqa: E402
import remotelock  # noqa: E402
import reset  # noqa: E402
import screen2  # noqa: E402
import readtext  # noqa: E402
import scan    # noqa: E402
import sdk     # noqa: E402
import session  # noqa: E402
import shortcuts  # noqa: E402
import smart   # noqa: E402
import startup  # noqa: E402
import store   # noqa: E402
import terminal  # noqa: E402
import themes  # noqa: E402
import traces  # noqa: E402
import versions  # noqa: E402
import voice   # noqa: E402
import whatsnew  # noqa: E402
import smallapps  # noqa: E402
import widgets  # noqa: E402
import writer  # noqa: E402
from router import route  # noqa: E402

DEV = store.DEV
if DEV:
    import fake as sysmod   # noqa: E402
else:
    import system as sysmod  # noqa: E402
import system  # noqa: E402  (helpers + section table)

UID = os.getuid() if hasattr(os, "getuid") else 1000
PORT = int(os.environ.get("DOODLE_PORT") or 20000 + (UID % 4000) * 10)
RUNNER = f"http://127.0.0.1:{PORT + 1}"
SHELL_DIR = Path(os.environ.get("DOODLE_SHELL") or (Path(__file__).resolve().parents[2] / "shell" if DEV else "/usr/share/doodle/shell"))
OPEN_BIN = os.environ.get("DOODLE_OPEN") or shutil.which("doodle-open") or "/usr/bin/doodle-open"
RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR") or store.DATA) / "doodle"
TOKEN = secrets.token_urlsafe(32)
PROGRAM_EXT = (".exe", ".msi", ".app", ".appimage", ".flatpakref", ".deb", ".x86_64", ".run")
SKIP_DIRS = {"node_modules", ".git", "__pycache__", "venv", ".venv"}
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob: https://dl.flathub.org; "
       "font-src 'self' data:; connect-src 'self'; worker-src 'self'; frame-src 'self'; object-src 'none'; base-uri 'self'; "
       "form-action 'self'; frame-ancestors 'self'")
# Music plays radio and free music straight from the internet, and shows station pictures (sound and pictures only).
CSP_MUSIC = CSP.replace("default-src 'self';", "default-src 'self'; media-src 'self' blob: https: http:;").replace("img-src 'self' data: blob:", "img-src 'self' data: blob: https:")
CSP_RAW = "sandbox; default-src 'none'; img-src data:; style-src 'unsafe-inline'; frame-ancestors 'self'"

# Parts with their own addresses: each may have GET {path: fn(query)}, POST {path: fn(body)} and
# SECTION {name: (get, act)} for /api/sys/<name>. A ValueError's words are shown to the person.
FEATURES = [access, account, actions, archive, appperms, backup, bio, bootmenu, boxes, builds, calendar_, camera, captions, capture, cleaner, crash, crypt, daylight, desk, devmode, drop, dstore, emoji, family, filesearch, focus, fonts, gaming, guests,
            hardware, health, help, jobs, maps, memory, mover, nearby, netapps, notifs, pad, palette, passwords, pdfedit, phone, phoneplus, phonerelay, photos, pickup, reach, readtext, remotelock, reset, scan, screen2, smallapps, smart, startup, terminal, themes, traces, versions, voice, whatsnew, widgets, writer]
GETS, POSTS, SECTIONS = {}, {}, {}
# Whole files sent to us as they are (/api/upload/<kind>?name=…): {kind: fn(name, bytes, query)}. And answers that aren't JSON.
UPLOADS = {"fonts": lambda n, d, _q: {"added": fonts.add([(n, d)])}, "calendar": lambda _n, d, _q: calendar_.act({"action": "import", "text": d.decode("utf-8", "replace")}), **pad.UPLOAD, **dstore.UPLOAD, **photos.UPLOAD, **pdfedit.UPLOAD}
RAW = {**phoneplus.RAW, **photos.RAW, **pdfedit.RAW, **smallapps.RAW, "dstore/icon": dstore.icon, "themes/picture": themes.picture, "camera/picture": camera.picture, "scan/picture": scan.picture, "versions/file": versions.content, "maps/tile": lambda q: (maps.tile(q), "application/octet-stream")}
MOST_UPLOAD = 100_000_000
for _m in FEATURES:
    GETS.update(getattr(_m, "GET", {}))
    POSTS.update(getattr(_m, "POST", {}))
    SECTIONS.update(getattr(_m, "SECTION", {}))

SETTINGS_PANES = [
    ("wifi", "Wi-Fi", "wifi wireless network internet hotspot vpn ethernet"), ("bluetooth", "Bluetooth", "bluetooth headphones devices pair"),
    ("printers", "Printers", "printer print scanner paper test page"), ("sound", "Sound", "sound volume speakers microphone audio output input"), ("display", "Displays", "display screen resolution scale monitor brightness night light rotate"),
    ("look", "Appearance", "appearance dark light theme wallpaper accent text size"), ("slideshow", "Wallpaper Slideshow", "wallpaper slideshow change background pictures folder"), ("fonts", "Fonts", "fonts install font typeface ttf otf remove"), ("dock", "Dock & Bar", "dock bar pinned apps autohide"),
    ("notifications", "Notifications", "notifications do not disturb alerts"), ("focus", "Focus", "focus modes work gaming quiet notifications hide apps schedule"),
    ("files", "File Search", "file search contents index meaning find documents spotlight private folders"), ("smart", "Smart Folders", "smart folders automatic rules files collect"), ("widgets", "Widgets", "widgets weather calendar notes stats clock desktop"), ("windows", "Windows & Workspaces", "window tiling snap layouts workspaces virtual desktops gap"), ("rules", "Window Rules & Corners", "window rules open always on top workspace maximized hot corners screen corner snap assist"),
    ("appperms", "App Permissions", "app permissions camera microphone location files internet access revoke flatpak sandbox"), ("boxes", "App Sandboxes", "sandbox running apps isolated camera microphone internet stop"), ("today", "What Apps Did", "which app used camera microphone screen internet data today privacy report activity spy"), ("netapps", "Internet per App", "firewall internet per app block offline network access"), ("crash", "Crash Reports", "crash report problem send log bug feedback"),
    ("developer", "Developer", "developer mode git python node npm sdk code programming tools compiler"),
    ("backup", "Backup", "backup usb drive restore files versions time machine copy save"), ("nearby", "Nearby Share", "nearby share send files another computer airdrop quick share"), ("drop", "Doodle Drop", "doodle drop send receive stream file link qr wormhole airdrop transfer encrypted pass through"), ("phone", "Phone", "phone android iphone connect link qr code scan clipboard send files ring find away internet trackpad"), ("help", "Remote Help", "remote help support assist share screen code control fix"), ("sync", "Sync", "sync another computer copy clone key new computer move transfer same settings apps files"), ("account", "Doodle Account", "account sign in devices recovery password cloud reviews"),
    ("power", "Battery & Power", "battery power sleep lock energy profile low power mode health charge limit usage"),
    ("input", "Mouse & Trackpad", "mouse trackpad touchpad scroll tap pointer speed"), ("reach", "One Mouse & Keyboard", "one mouse keyboard two computers share edge barrier synergy control another computer"), ("screen2", "Second Screen", "second screen tablet phone extra display monitor extend ipad"), ("camera", "Camera", "camera webcam blur background effects phone as webcam virtual camera"), ("keyboard", "Keyboard", "keyboard layout shortcuts repeat language input"),
    ("time", "Date & Time", "date time clock timezone 24-hour"), ("region", "Language & Region", "language region locale"),
    ("family", "Family", "family parental controls child kid screen time limit bedtime app approval parent"), ("users", "Users", "users accounts password admin login"), ("goback", "Go Back", "undo restore point time machine snapshot earlier hour ago system restore older versions rollback broken"), ("reset", "Reset", "reset factory reset erase wipe start over fresh clean reinstall like new sell give away"), ("bio", "Fingerprint & Face", "fingerprint face login unlock touch id face id hello sensor camera recognise biometric"), ("remotelock", "Remote Lock", "remote lock lost stolen misplaced laptop find phone message emergency lock screen security"), ("guests", "Guest & Kiosk", "guest account kiosk mode one app full screen visitor"), ("privacy", "Privacy & Security", "privacy security permissions camera microphone sandbox clipboard app check open anyway blocked"),
    ("antivirus", "Virus Protection", "antivirus virus malware quarantine scan threat clamav protection"),
    ("ai", "AI", "ai assistant gemma model download memory remember"), ("gaming", "Gaming", "gaming games steam proton play fps overlay mangohud anti-cheat performance restart windows dual boot"), ("compat", "Windows & Mac Apps", "wine windows exe mac app darling compatibility games steam"), ("startup", "Start-up Apps", "startup apps autostart login open by itself"), ("boot", "Start-up Systems", "dual boot windows linux start first boot order restart into"),
    ("defaults", "Default Apps", "default browser mail apps open with"), ("storage", "Storage", "storage disk space clean trash"), ("cleaner", "Clean Up", "clean up disk space big files cache junk free space cleaner"), ("crypt", "Disk Encryption", "encryption disk password recovery key usb stick encrypt luks"),
    ("updates", "Software Update", "update upgrade security"), ("health", "Health", "health check disk smart temperature battery problems status"), ("access", "Accessibility", "accessibility contrast zoom magnifier motion screen reader text size captions subtitles copy text picture ocr"),
    ("about", "About", "about computer name version hardware check compatibility"),
]

# ---------------------------------------------------------------- file index (Spotlight)
_files = []

def scan_files(limit=40000, depth=6):
    out = []
    def walk(p, d):
        if d > depth or len(out) >= limit:
            return
        try:
            with os.scandir(p) as it:
                for e in it:
                    if e.name.startswith(".") or e.name in SKIP_DIRS:
                        continue
                    out.append(e.path)
                    if e.is_dir(follow_symlinks=False) and not e.name.endswith(".app"):
                        walk(e.path, d + 1)
        except OSError:
            pass
    walk(store.HOME, 0)
    return out

_files_at = 0

def file_indexer():
    global _files, _files_at
    while True:
        _files, _files_at = scan_files(), time.time()
        time.sleep(90)

# ---------------------------------------------------------------- search
def search(q):
    s = q.strip().lower()
    if not s:
        return []
    res = []
    all_apps = apps.all_apps()
    no = gaming.blocked(s)
    if no:
        res.append({"group": "Good to know", "title": f"{no['name']} doesn't work on DoodleOS", "sub": no["why"], "glyph": "game", "act": {"type": "settings", "pane": "gaming"}})
    r = route(q, [a["name"] for a in all_apps])
    if r:
        res.append({"group": "Instant answer", "title": r["text"], "sub": "No AI needed", "glyph": "bolt", "act": {"type": "instant", "q": q}})
    go = answers.site(q)
    if go:
        res.append({"group": "Web", "title": f"Search {go['name']} for “{go['words']}”" if go["words"] else f"Go to {go['name']}", "sub": "Opens your browser", "glyph": "globe", "act": {"type": "web", "url": go["url"]}})
    all_apps = focus.visible(all_apps)
    words = s.split()
    def score(a):
        n = a["name"].lower()
        if n == s: return 0
        if n.startswith(s): return 1
        if any(w.startswith(s) for w in n.split()): return 2
        if s in n: return 3
        hay = " ".join([a.get("generic", ""), a.get("keywords", ""), a.get("comment", "")]).lower()
        return 4 if all(w in hay for w in words) else 9
    ranked = sorted((score(a), a["name"], a) for a in all_apps)
    res += [{"group": "Apps", "title": a["name"], "sub": a.get("generic") or a.get("comment", ""), "app": {"id": a["id"], "icon": a["icon"]},
             "act": {"type": "launch", "id": a["id"]}} for sc, _, a in ranked if sc < 9][:6]
    res += [{"group": "Settings", "title": t, "sub": "Settings", "glyph": "gear", "act": {"type": "settings", "pane": pid}}
            for pid, t, k in SETTINGS_PANES if s in t.lower() or any(w.startswith(s) for w in k.split())][:3]
    if len(s) > 2:
        res += [{"group": "Commands", "title": c["title"], "sub": c["keys"] or c["group"], "glyph": c["icon"], "act": {"type": "command", "id": c["id"]}}
                for c in palette.commands() if not c["id"].startswith(("set.", "app.", "win.", "ws.")) and (s in c["title"].lower() or any(w.startswith(s) for w in c["words"].split()))][:3]
    hits = [p for p in _files if s in os.path.basename(p).lower()]
    hits.sort(key=lambda p: (not os.path.basename(p).lower().startswith(s), len(p)))
    for p in hits[:7]:
        isdir = os.path.isdir(p)
        res.append({"group": "Files", "title": os.path.basename(p), "sub": os.path.dirname(p).replace(str(store.HOME), "Home"),
                    "glyph": "folder" if isdir else ("image" if re.search(r"\.(png|jpe?g|gif|webp|svg|heic)$", p, re.I) else "file"),
                    "act": {"type": "open", "path": p, "program": p.lower().endswith(PROGRAM_EXT)}})
    if store.get("ai")["enabled"]:
        res.append({"group": "Ask AI", "title": f"Ask “{q.strip()}”", "sub": "Answered on this computer", "glyph": "ai", "act": {"type": "ai", "q": q}})
    res.append({"group": "Web", "title": f"Search the web for “{q.strip()}”", "sub": "Opens your browser", "glyph": "globe",
                "act": {"type": "web", "url": "https://duckduckgo.com/?q=" + quote(q.strip())}})
    return res

# ---------------------------------------------------------------- actions
def run_instant(q):
    r = route(q, [a["name"] for a in apps.all_apps()])
    if not r:
        return None
    a = r["action"]
    try:
        if a == "open_app":
            app = next((x for x in apps.all_apps() if x["name"] == r["app"]), None)
            if app:
                apps.launch(app["id"])
        elif a == "do":
            r["text"] = str(actions.do(r["name"], r["args"]))
        elif a == "theme":
            store.update("look", {"theme": r["value"]})
            session.look()
        elif DEV:
            pass
        elif a == "volume":
            v = r["value"]
            if v in ("mute", "unmute"):
                system.quiet("wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "1" if v == "mute" else "0")
            else:
                system.quiet("wpctl", "set-volume", "-l", "1.5", "@DEFAULT_AUDIO_SINK@",
                             {"up": "5%+", "down": "5%-"}.get(v) or f"{min(int(v), 150)}%")
        elif a == "wifi":
            system.quiet("nmcli", "radio", "wifi", r["value"])
        elif a == "bluetooth":
            system.quiet("bluetoothctl", "power", r["value"])
        elif a == "timer":
            sec = int(r["seconds"])
            threading.Timer(sec, lambda: notify("Timer", "Time is up!")).start()
    except (OSError, ValueError, system.Fail) as e:
        r["error"] = str(e)
    store.broadcast({"type": "status"})
    return r

def notify(title, body):
    if DEV:
        store.broadcast({"type": "toast", "text": f"{title}: {body}"})
    else:
        subprocess.Popen(["notify-send", "-a", "DoodleOS", title, body])

def crash_notice(c):
    """A crash: one quiet message with a button. Nothing is sent from here."""
    r = subprocess.run(["notify-send", "-a", "DoodleOS", "-i", "dialog-warning", "-t", "20000", "-A", "default=See the report", f"{c['name']} stopped by itself",
                        "Click here to send a report, so it gets fixed."], capture_output=True, text=True, timeout=3600, check=False)
    if r.stdout.strip() == "default":
        open_settings("crash")

# Windows with nothing to print, and what to say instead. Every other app gets its own print shortcut, Ctrl+P.
CANT_PRINT = {"org.gnome.Nautilus": "Open the file first, then press Super + P.",
              "foot": "Terminal has no print command. Copy the text into Text Editor, then press Super + P."}

def print_front():
    """Super + P: opens the print dialog of the window in front, by pressing Ctrl+P in it."""
    win = next((w for w in apps.windows() if w.get("activated") and not w.get("minimized")), None)
    aid = (win or {}).get("app_id") or ""
    if aid == apps.PORTAL:
        return                 # the print dialog is open already
    if not win or win.get("system"):
        return notify("Nothing to print", "Open a web page, picture or document first, then press Super + P.")
    if aid in CANT_PRINT:
        return notify("Nothing to print here", CANT_PRINT[aid])
    if aid.startswith(("doodle-", "org.doodleos.")):
        return notify("DoodleOS’s own windows don’t print", "Take a screenshot with Super + Shift + S, open it, then press Super + P.")
    if not DEV:
        time.sleep(0.15)       # the fingers are still on Super + P
        apps.window_cmd("press", "p")

def printer_watcher():
    """Printers come and go with the network, so look now and then."""
    time.sleep(20)
    while True:
        try:
            system.only_printer()
        except Exception as e:
            print(f"printers: {type(e).__name__}: {e}", flush=True)
        time.sleep(600)

def open_settings(pane=""):
    if DEV:
        store.broadcast({"type": "toast", "text": f"Opening Settings {pane}"})
        return
    subprocess.Popen(["doodle-app", "settings", pane], start_new_session=True)

def _has_exec_magic(p: Path) -> bool:
    try:
        with open(p, "rb") as f:
            head = f.read(4)
        return head.startswith((b"\x7fELF", b"#!", b"MZ", b"\xfe\xed\xfa", b"\xcf\xfa\xed\xfe", b"\xce\xfa\xed\xfe", b"\xca\xfe\xba\xbe"))
    except OSError:
        return False

BOXED = ("windows", "linux", "appimage", "unknown")       # what runs in the sandbox (rust/open)

def open_path(path, allow=None):
    """Open a file: documents with their app, programs through doodle-open. Those start with nothing extra and ask for what they
    need when they need it (app_ask). Only what can't be boxed in (Mac apps) or gets installed is a question before it starts."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(path)
    is_program = path.lower().endswith(PROGRAM_EXT) or (p.is_file() and os.access(p, os.X_OK) and (not p.suffix or _has_exec_magic(p)))
    if not is_program:
        if not DEV:
            subprocess.Popen(["gio", "open", path], start_new_session=True)
        return {"ok": True}
    kind = subprocess.run([OPEN_BIN, "--detect", path], capture_output=True, text=True, timeout=5).stdout.strip() if os.path.exists(OPEN_BIN) else "unknown"
    if not DEV:
        if allow is None:
            blocked = av.gate(path, kind)     # Doodle Antivirus, then App Check (Settings › Privacy & Security)
            if blocked:
                return blocked
        elif kind in av.PROGRAM_KINDS and not av.pkg.app_check_allowed("file:" + perms._key(path)):
            return {"blocked": "unverified", "name": p.name, "kind": kind}
    again = bool(store.get("compat").get("ask_every_time"))
    if kind not in BOXED and allow is None and (again or not perms.saved(path)):
        return {"needs_permission": True, "kind": kind, "path": path, "name": p.name}
    if allow:
        perms.save(path, allow, kind)
    allow = perms.opened(path, kind, fresh=again and not allow)
    if not DEV:
        subprocess.Popen(apps.scoped("file:" + p.name, [OPEN_BIN, "--allowed", *[f"--allow-{a}" for a in allow if a in perms.KINDS], path]), start_new_session=True)
    return {"ok": True, "kind": kind}

def open_default(kind):
    if kind == "terminal":
        return apps.launch("foot.desktop") if apps.get("foot.desktop") else None
    mime = {"files": "inode/directory", "browser": "x-scheme-handler/https"}.get(kind)
    did = system.quiet("xdg-mime", "query", "default", mime).strip() if mime and not DEV else ""
    target = did or {"files": "org.gnome.Nautilus.desktop", "browser": "chromium.desktop"}.get(kind)
    if target and apps.get(target):
        return apps.launch(target)

# ---------------------------------------------------------------- status loop
_status = {"net": {}, "bt": False, "volume": 0, "muted": False, "battery": None, "dnd": False, "brightness": None, "ai": {}}

_status_now = threading.Event()        # something changed: don't wait for the next round

def phone_ai(text, say):
    """A question typed on the phone. No tools: the answer is only words."""
    a, got = store.get("ai"), []
    if not a["enabled"]:
        raise ValueError("The AI is switched off on the computer (Settings › AI).")
    if not a["model"] and not DEV:
        raise ValueError("The computer has no AI model yet (Settings › AI).")
    def send(o):
        if o.get("t"):
            got.append(o["t"])
            say(o["t"])
    if DEV:
        for w in ("A pretend ", "answer ", "to: ", text):
            send({"t": w})
    else:
        try:
            actions.converse(RUNNER + "/v1/chat/completions", TOKEN, [{"role": "user", "content": text}], send, None)
        except (OSError, urllib.error.HTTPError):
            raise ValueError("The AI on the computer didn't answer.")
    return "".join(got)

def status_loop():
    global _status
    while True:
        try:
            st = sysmod.status()
        except Exception:
            st = {}
        st["ai"] = ai_status()
        f = focus.active()
        st["focus"] = {"id": f["id"], "name": f["name"], "icon": f["icon"]} if f else None
        st["low_power"] = store.get("low_power")["on"]
        st["night"] = {k: v for k, v in store.get("display").items() if k.startswith("night")}
        st["recording"] = capture.state()["recording"]
        st["phone"] = phone.brief()
        h = help.state()
        st["helping"] = "control" if h["control"] else "look" if h["state"] == "watching" else ""
        if not DEV:
            notifs.look()
        if st != _status:
            _status = st
            store.broadcast({"type": "status", "status": st})
        _status_now.wait(4)
        _status_now.clear()

def ai_status():
    a = store.get("ai")
    loaded = False
    if not DEV:
        try:
            with urllib.request.urlopen(urllib.request.Request(RUNNER + "/status", headers={"Authorization": f"Bearer {TOKEN}"}), timeout=1) as r:
                loaded = json.load(r).get("loaded", False)
        except (OSError, ValueError):
            pass
    m = next((x for x in models.CATALOG if x["id"] == a["model"]), None)
    return {"enabled": a["enabled"], "model": m["name"] if m else None, "loaded": loaded}

# ---------------------------------------------------------------- AI
SYSTEM_PROMPT = ("You are the assistant built into DoodleOS, running entirely on this computer. "
                 "Be friendly, clear and brief. Use short paragraphs or lists. If you are unsure, say so.")
NO_EYES = " You cannot see the user's files or screen unless they are included below."
TASKS = {
    "summarize": "Summarize the following text in a few short bullet points.",
    "fix": "Fix spelling and grammar in the following text. Reply with only the corrected text.",
    "rewrite": "Rewrite the following text so it is clearer and friendlier. Reply with only the new text.",
    "translate": "Translate the following text into {lang}. Reply with only the translation.",
    "explain": "Explain the following in simple terms.",
}

# ---------------------------------------------------------------- apps asking to use the AI
_ai_asks = {}          # app -> threading.Event while the person is deciding
_ai_asks_lock = threading.Lock()

def _ai_purpose(app):
    """An SDK app's own words for why it wants the AI (doodle.json), shown in the prompt."""
    if not sdk.WHO_RE.fullmatch(app or ""):
        return ""
    found = sdk.pkg.find_app(app.split(":", 1)[1])
    return str(sdk.pkg._purpose(((found[1].get("permissions") or {}).get("ai")) if found else "") or "")[:200]

_app_asks = {}
_app_asks_lock = threading.Lock()
_one_at_a_time = threading.Lock()

def _hung_up(conn):
    """The one that asked is gone: the program was closed while the question waited."""
    try:
        return bool(select.select([conn], [], [], 0)[0]) and conn.recv(1, socket.MSG_PEEK) == b""
    except (OSError, ValueError):
        return True

def app_ask(b, conn):
    """doodle-open, while a program waits at the thing it needs. Blocks until the person answers; no answer in two minutes, or the
    question closed: no, but only for now, so it isn't kept."""
    key, what, path = str(b.get("key", "")), str(b.get("perm", "")), str(b.get("path", ""))
    if not re.fullmatch(r"[0-9a-f]{24}", key) or what not in perms.KINDS:
        return {"allow": False}
    if key not in perms.load():                            # started from a terminal: it has no place in Settings yet
        try:
            if perms._key(path) != key:
                return {"allow": False}
        except OSError:
            return {"allow": False}
        perms.opened(path, str(b.get("kind", "linux")))
    while not _one_at_a_time.acquire(timeout=0.5):         # two questions on top of each other: nobody could tell which is which
        if _hung_up(conn):
            return {"allow": False}
    try:
        if b.get("fresh"):                                 # Ask every time: an answer from an earlier run doesn't count
            perms.forget(key, what)
        d = perms.decision(key, what)
        if d is None and not _hung_up(conn):
            ev = threading.Event()
            with _app_asks_lock:
                _app_asks[(key, what)] = ev
            q = {"key": key, "perm": what, "name": perms.load()[key]["name"]}
            store.broadcast({"type": "shell", "cmd": "app-permission", "arg": q})
            end = time.monotonic() + 120
            while not ev.wait(0.5):
                if time.monotonic() > end or _hung_up(conn):
                    store.broadcast({"type": "shell", "cmd": "app-permission-gone", "arg": q})
                    break
            with _app_asks_lock:
                _app_asks.pop((key, what), None)
            d = perms.decision(key, what)
    finally:
        _one_at_a_time.release()
    return {"allow": bool(d)}

def app_answer(b):
    key, what = str(b.get("key", "")), str(b.get("perm", ""))
    with _app_asks_lock:
        ev = _app_asks.get((key, what))
    if not ev:                                             # answered already, or it never asked
        return {"ok": True}
    if b.get("allow") in (True, False):
        perms.decide(key, what, b["allow"])
    ev.set()
    return {"ok": True}

def _app_name(app, fallback):
    """A person-friendly name: the app's own name from its .desktop file when there is one."""
    if sdk.WHO_RE.fullmatch(app or ""):
        return sdk.app_name(app)
    if app.startswith("flatpak:"):
        a = apps.get(app[8:] + ".desktop")
        if a:
            return a["name"]
    elif app.startswith("exe:"):
        a = next((x for x in apps.all_apps() if x.get("bin") and x["bin"] == app[4:]), None)
        if a:
            return a["name"]
    return fallback or app.split("/")[-1]

def ai_app_ask(app, name):
    """DoodleRunner calls this before an app's first AI request. Blocks while the prompt is up."""
    if not re.fullmatch(r"(flatpak|exe):[\w./+-]{1,200}", app or "") and not sdk.WHO_RE.fullmatch(app or ""):
        return {"allow": False}
    if not store.get("ai").get("apps_may_use_ai", True):
        return {"allow": False, "reason": "Apps aren't allowed to use the AI (Settings › AI)."}
    d = perms.ai_decision(app)
    if d is not None:
        return {"allow": d}
    with _ai_asks_lock:
        ev = _ai_asks.get(app)
        first = ev is None
        if first:
            ev = _ai_asks[app] = threading.Event()
    if first:
        store.broadcast({"type": "shell", "cmd": "ai-permission", "arg": {"app": app, "name": _app_name(app, name), "purpose": _ai_purpose(app)}})
    ev.wait(120)
    return {"allow": bool(perms.ai_decision(app))}

def ai_app_answer(app, name, allow):
    perms.ai_set(app, _app_name(app, name), allow)
    with _ai_asks_lock:
        ev = _ai_asks.pop(app, None)
    if ev:
        ev.set()

def ai_messages(body):
    task = body.get("task")
    text = body.get("prompt", "")
    if task in writer.TASKS and body.get("writer"):
        text = writer.prompt(body)
    elif task in TASKS:
        text = TASKS[task].format(lang=body.get("lang") or "English") + "\n\n" + text
    content = text
    img = body.get("image")
    if img:
        # Only pictures from the Screenshots folder ("Ask about this screenshot"): never any other file.
        shots = (store.HOME / "Pictures" / "Screenshots").resolve()
        p = Path(img).resolve()
        if p.parent == shots and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") and p.is_file() and p.stat().st_size < 20_000_000:
            import base64
            mime = mimetypes.guess_type(p.name)[0] or "image/png"
            content = [{"type": "text", "text": text or "Describe what is on this screen."},
                       {"type": "image_url", "image_url": {"url": f"data:{mime};base64," + base64.b64encode(p.read_bytes()).decode()}}]
    tools = [] if task or img else actions.choose(" ".join([text] + [str(m.get("content"))[:200] for m in body.get("history", [])[-2:]]), text)
    msgs = [{"role": "system", "content": SYSTEM_PROMPT + (actions.PROMPT if tools else NO_EYES) + ("" if task else memory.prompt())}]
    msgs += [m for m in body.get("history", [])[-8:] if m.get("role") in ("user", "assistant")]
    msgs.append({"role": "user", "content": content})
    return msgs, tools

DEV_REPLY = ("This is a preview on a computer without the AI model, so here's a sample answer. "
             "On DoodleOS, Gemma runs right here on your device and streams its reply word by word. "
             "Nothing you ask leaves this computer.")

def dev_answer(b, tools, send):
    """Development only: a pretend model that calls the first action that fits, so the cards can be previewed."""
    q = str(b.get("prompt", "")).lower()
    pretend = [(r"dark|light", "set_appearance", {"mode": "light" if "light" in q else "dark"}), (r"trash|delete", "trash_file", {"path": "Documents/old.txt"}),
               (r"remind", "set_reminder", {"minutes": 10, "label": "Tea"}), (r"shut", "power", {"what": "shutdown"}), (r"note", "add_note", {"text": "Milk, bread, eggs"})]
    hit = next((x for x in pretend if re.search(x[0], q)), None) if tools else None
    reply = DEV_REPLY
    if hit:
        out, did = actions.use(hit[1], hit[2], send)
        reply = "Done." if did else out if out.startswith("Error") else "OK, I won't."
    for w in re.split(r"(\s+)", reply):
        send({"t": w})
        time.sleep(0.03)
    send({"done": True})

# ---------------------------------------------------------------- HTTP
def privacy():
    return {"perms": [{"key": k, **v} for k, v in perms.listing()], "ai_apps": perms.ai_listing(),
            "sdk_apps": sdk.listing(), "clipboard": store.get("clipboard"), "app_check": av.app_check(),
            "security": {"firewall": True, "auto_updates": True, "encrypted": True, "secure_boot": "on", "antivirus": True,
                         "sandbox": True, "apparmor": True} if DEV else av.security()}

def launch_doodle_app(app_id):
    if not DEV:
        subprocess.Popen(apps.scoped("doodle:" + app_id, ["doodle-run", app_id]), start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def start_job(text):
    """The AI was asked for something with many files: the plan is made in a window of its own."""
    if jobs.busy():
        raise ValueError("A job is running already. The Jobs window shows it.")
    threading.Timer(1.5, lambda: jobs.post({"action": "plan", "text": text})).start()   # the model is still busy with this answer
    if not DEV:
        subprocess.Popen(["doodle-app", "jobs"], start_new_session=True)
    return "The plan opens in the Jobs window. The person looks at it there and says yes or no."

def open_url(url):
    if not DEV:
        subprocess.Popen(["gio", "open", url], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

FULL = (errno.ENOSPC, errno.EDQUOT)
NO_ROOM = "The disk is full, so this wasn’t saved. Settings › Clean Up finds what takes up the space."

class H(SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def __init__(self, *a, **k):
        super().__init__(*a, directory=str(SHELL_DIR), **k)

    def log_message(self, *a):
        pass

    def list_directory(self, _path):
        self.send_error(404)
        return None

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        # Shell pages run only DoodleOS's own script files: no inline code, no javascript: links, nothing from the
        # internet. Pictures may come from Flathub (App Store icons and screenshots).
        # One of these objects answers everything on a connection, so what was true for a picture must not stay for the next page.
        raw, self._raw_csp = getattr(self, "_raw_csp", False), False
        csp = CSP_RAW if raw else CSP_MUSIC if self.path.startswith("/apps/music/") else CSP
        self.send_header("Content-Security-Policy", csp)
        self.send_header("Referrer-Policy", "no-referrer")
        super().end_headers()

    def _json(self, code, obj, headers=()):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(b)

    def _allowed(self):
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        if host not in ("127.0.0.1", "localhost"):
            return False
        origin = self.headers.get("Origin")
        if origin and origin not in (f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}"):
            return False
        sfs = self.headers.get("Sec-Fetch-Site")
        if sfs and sfs not in ("same-origin", "none"):
            return False
        if DEV:
            return True
        c = SimpleCookie()
        try:
            c.load(self.headers.get("Cookie") or "")
        except Exception:
            c = SimpleCookie()
        tok = c["doodle"].value if "doodle" in c else (self.headers.get("Authorization") or "").removeprefix("Bearer ")
        return secrets.compare_digest(tok, TOKEN)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 2_000_000:
            raise ValueError("too large")
        if n and "application/json" not in (self.headers.get("Content-Type") or ""):
            raise ValueError("JSON only")
        return json.loads(self.rfile.read(n) or b"{}")

    # ---- GET
    def do_GET(self):
        if (self.headers.get("Host") or "").rsplit(":", 1)[0] not in ("127.0.0.1", "localhost"):
            return self._json(403, {"error": "forbidden"})
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == "/auth":                     # the native host opens this once per page load
            if secrets.compare_digest(q.get("t", ""), TOKEN):
                nxt = q.get("next", "/")
                if not nxt.startswith("/") or nxt.startswith("//") or "\\" in nxt or any(ord(c) < 32 for c in nxt):
                    nxt = "/"
                self.send_response(302)
                self.send_header("Set-Cookie", f"doodle={TOKEN}; Path=/; HttpOnly; SameSite=Strict")
                self.send_header("Location", nxt)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            return self._json(403, {"error": "bad token"})
        if not u.path.startswith("/api/"):
            return super().do_GET()
        if not self._allowed():
            return self._json(403, {"error": "forbidden"})
        p = u.path[5:]
        try:
            if p == "ping":                              # cheap check that a token is valid (used by the native hosts)
                return self._json(200, {"ok": True})
            if p == "events":
                return self._events()
            if p == "search":
                return self._json(200, search(q.get("q", "")))
            if p == "apps":
                return self._json(200, apps.all_apps() if q.get("all") else focus.visible(apps.all_apps()))
            if p == "icon":
                return self._icon(q.get("name", ""), int(q.get("size", 96)))
            if p == "dock":
                d = store.get("dock")
                hide = focus.hidden_apps()
                return self._json(200, {**d, "pinned": d["pinned"] if q.get("all") else [x for x in d["pinned"] if x not in hide], "windows": apps.windows()})
            if p == "workspaces":
                return self._json(200, {**store.get("tiling"), "workspaces": apps.workspaces(), "windows": apps.windows(), "regions": session.REGIONS})
            if p == "status":
                return self._json(200, _status)          # always the background copy: never wait on system tools here
            if p == "clipboard":
                return self._json(200, clip.items())
            if p in RAW:
                data, mime, *more = RAW[p](q)
                return self._bytes(data, mime, *more)
            if p == "capture/video":
                f = capture.video_path(q.get("path", ""))
                return self._range(f, mimetypes.guess_type(f.name)[0] or "video/mp4") if f else self._json(404, {"error": "not found"})
            if p == "phone/icon":
                f = phone.icon_file(q)
                return self._file(*f) if f else self._json(404, {"error": "not found"})
            if p == "clipboard/image":
                f, mime = clip.image_file(q.get("id", ""))
                return self._file(f, mime) if f else self._json(404, {"error": "not found"})
            if p == "settings/look":
                return self._json(200, effects.look())
            if p == "wallpaper":
                w = store.get("look").get("wallpaper", "")
                if w.startswith("/") and os.path.isfile(w) and re.search(r"\.(png|jpe?g|webp)$", w, re.I):
                    return self._file(w, mimetypes.guess_type(w)[0])
                return self._json(404, {"error": "no picture wallpaper"})
            if p.startswith("settings/"):
                return self._json(200, store.get(p[9:]) if p[9:] in store.DEFAULTS else {})
            if p.startswith("sys/"):
                sec = p[4:]
                if sec == "shortcuts":
                    return self._json(200, {"shortcuts": session.shortcuts_list(), "app_shortcuts": shortcuts.listing()})
                if sec == "privacy":
                    return self._json(200, privacy())
                if sec == "antivirus":
                    return self._json(200, av.status())
                if sec == "ai":
                    return self._json(200, {**models.state(), **store.get("ai"), "status": ai_status()})
                if sec in SECTIONS:
                    return self._json(200, SECTIONS[sec][0]())
                if sec not in system.SECTIONS:
                    return self._json(404, {"error": "unknown section"})
                d = sysmod.get(sec) if DEV else system.SECTIONS[sec][0]()
                return self._json(200, {**d, **energy.extra()} if sec == "power" else d)
            if p in GETS:
                return self._json(200, GETS[p](q))
            if p == "models":
                return self._json(200, models.state())
            if p.startswith("store/"):
                a = p[6:]
                try:
                    if a == "home":
                        return self._json(200, appstore.home())
                    if a == "category":
                        return self._json(200, appstore.category(q.get("c", "")))
                    if a == "search":
                        return self._json(200, appstore.search(q.get("q", "")))
                    if a == "app":
                        return self._json(200, appstore.app(q.get("id", "")))
                    if a == "installed":
                        return self._json(200, appstore.everything())
                except KeyError:
                    return self._json(404, {"error": "No such app."})
                except OSError:
                    return self._json(502, {"error": "Couldn’t reach the App Store. Check your internet connection."})
            if p == "install/info":
                return self._json(200, install.info())
            if p == "install/disks":
                return self._json(200, install.disks())
            if p == "install/state":
                return self._json(200, install.state())
            if p == "setup":
                full = "Alex" if DEV else (pwd.getpwuid(os.getuid()).pw_gecos.split(",")[0] or os.environ.get("USER", ""))
                return self._json(200, {"done": store.get("setup_done"), "user": os.environ.get("USER", ""), "name": full.split(" ")[0]})
            return self._json(404, {"error": "not found"})
        except ValueError as e:
            return self._json(400, {"error": str(e)})
        except (system.Fail, RuntimeError, OSError, subprocess.SubprocessError) as e:
            return self._json(500, {"error": str(e)})

    def _file(self, path, mime):
        return self._bytes(Path(path).read_bytes(), mime)

    def _range(self, path, mime):
        """A file in pieces, as a <video> asks for it (Range: bytes=A-B)."""
        size = path.stat().st_size
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", (self.headers.get("Range") or "").strip())
        a, b = (int(m[1] or 0), min(size - 1, int(m[2]) if m[2] else size - 1)) if m and (m[1] or m[2]) else (0, size - 1)
        if m and not m[1] and m[2]:
            a, b = max(0, size - int(m[2])), size - 1
        if a > b or a >= size:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            self.end_headers()
            return
        self.send_response(206 if m else 200)
        self.send_header("Content-Type", mime)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(b - a + 1))
        if m:
            self.send_header("Content-Range", f"bytes {a}-{b}/{size}")
        self.end_headers()
        with open(path, "rb") as f:
            f.seek(a)
            left = b - a + 1
            while left > 0:
                chunk = f.read(min(1 << 20, left))
                if not chunk:
                    break
                self.wfile.write(chunk)
                left -= len(chunk)

    def _bytes(self, data, mime, more=None):
        self._raw_csp = True
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        for k, v in (more or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _icon(self, name, size):
        f = apps.icon_path(name, size) or apps.icon_path("application-x-executable", size)
        if f:
            return self._file(f, mimetypes.guess_type(f)[0] or "image/png")
        return self._file(SHELL_DIR / "ui" / "app.svg", "image/svg+xml")

    def _events(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        q = store.subscribe()
        try:
            self.wfile.write(b'data: {"type": "_hello"}\n\n')
            self.wfile.flush()
            while not getattr(q, "over", False):
                try:
                    data = q.get(timeout=20)
                    self.wfile.write(f"data: {data}\n\n".encode())
                except Exception:
                    self.wfile.write(b'data: {"type": "_ping"}\n\n')   # notices closed clients, and tells the page that all is well
                self.wfile.flush()
        except OSError:
            pass
        finally:
            store.unsubscribe(q)
            self.close_connection = True

    # ---- POST
    def do_POST(self):
        u = urlparse(self.path)
        if not u.path.startswith("/api/") or not self._allowed():
            return self._json(403, {"error": "forbidden"})
        p = u.path[5:]
        if p.startswith("upload/"):
            return self._upload(p[7:], {k: v[0] for k, v in parse_qs(u.query).items()})
        try:
            b = self._body()
        except ValueError as e:
            return self._json(400, {"error": str(e)})
        try:
            return self._post(p, b)
        except (system.Fail, RuntimeError, subprocess.SubprocessError) as e:
            return self._json(500, {"error": str(e)})
        except ValueError as e:
            return self._json(400, {"error": str(e)})
        except KeyError:
            return self._json(400, {"error": "Something needed for that request was missing."})
        except FileNotFoundError:
            return self._json(404, {"error": "That file no longer exists."})
        except ConnectionError:                             # the page went away
            raise
        except OSError as e:
            print(f"{p}: {e}", flush=True)
            return self._json(507 if e.errno in FULL else 500, {"error": NO_ROOM if e.errno in FULL else e.strerror or str(e)})

    def _upload(self, kind, q):
        n = int(self.headers.get("Content-Length") or 0)
        if kind not in UPLOADS or n > MOST_UPLOAD or (self.headers.get("Content-Type") or "") != "application/octet-stream":
            self.close_connection = True                     # the body isn't read: the connection can't be used any more
            return self._json(413 if n > MOST_UPLOAD else 400, {"error": "That file is too big." if n > MOST_UPLOAD else "unknown upload"})
        data = self.rfile.read(n)
        try:
            return self._json(200, UPLOADS[kind](os.path.basename(q.get("name", "file"))[:200], data, q) or {"ok": True})
        except (ValueError, KeyError) as e:
            return self._json(400, {"error": str(e)})
        except (OSError, subprocess.SubprocessError) as e:
            return self._json(500, {"error": NO_ROOM if getattr(e, "errno", None) in FULL else str(e)})

    def _post(self, p, b):
        if p in POSTS:
            return self._json(200, POSTS[p](b) or {"ok": True})
        if p == "act":                                 # a Spotlight result was chosen
            a = b.get("act") or {}
            t = a.get("type")
            if t == "launch":
                apps.launch(a["id"])
            elif t == "settings":
                open_settings(a.get("pane", ""))
            elif t == "app":                           # one of our own windows, on a page of it
                if a.get("name") not in ("calendar", "pad", "passwords", "maps", "scanner", "whatsnew", "store", "phone", "mover", "versions", "jobs", "photos", "pdf", "notes", "clock", "weather", "music", "archive") or not re.fullmatch(r"[\w-]{0,40}", str(a.get("page", ""))):
                    raise ValueError("unknown app")
                if not DEV:
                    subprocess.Popen(["doodle-app", a["name"], str(a.get("page", ""))], start_new_session=True)
                else:
                    store.broadcast({"type": "toast", "text": f"Opening {a['name']} {a.get('page', '')}"})
            elif t == "open":
                return self._json(200, open_path(a["path"], b.get("allow")))
            elif t == "instant":
                return self._json(200, run_instant(a.get("q", "")) or {})
            elif t == "store":
                if not DEV:
                    subprocess.Popen(["doodle-app", "store", str(a.get("id", ""))], start_new_session=True)
            elif t == "web":
                import cloud
                url = a.get("url", "")
                srv = cloud.server() or ""
                if not (url.startswith("https://") or (srv and url.startswith(srv + "/"))):
                    return self._json(400, {"error": "bad url"})
                if not DEV:
                    subprocess.Popen(["xdg-open", url], start_new_session=True)
            return self._json(200, {"ok": True})
        if p == "launch":
            apps.launch(b["id"], b.get("files", []))
            return self._json(200, {"ok": True})
        if p == "open":
            return self._json(200, open_path(b["path"], b.get("allow")))
        if p == "open/app-ask":                        # from doodle-open: a program needs something it doesn't have yet
            return self._json(200, app_ask(b, self.connection))
        if p == "open/app-answer":                     # from the shell's question
            return self._json(200, app_answer(b))
        if p == "open-default":
            open_default(b.get("kind"))
            return self._json(200, {"ok": True})
        if p == "print":
            print_front()
            return self._json(200, {"ok": True})
        if p == "ai/app-ask":                          # from DoodleRunner: may this app use the AI?
            return self._json(200, ai_app_ask(str(b.get("app", "")), str(b.get("name", ""))[:80]))
        if p in ("app-shortcut", "app-shortcut/answer", "app-shortcut/switch"):
            app, sid = str(b.get("app", "")), str(b.get("id", ""))
            try:
                if p == "app-shortcut":                # labwc, through doodlectl: one was pressed
                    shortcuts.pressed(app, sid)
                elif p.endswith("answer"):             # the shell's question: two apps want the same keys
                    shortcuts.answer(app, sid, b.get("allow") is True)
                else:                                  # Settings › Keyboard
                    shortcuts.switch(app, sid, b.get("on") is True)
            except ValueError as e:
                return self._json(400, {"error": str(e)})
            return self._json(200, {"ok": True})
        if p == "sdk/answer":                          # the shell's prompt for an SDK app (camera, notifications…)
            try:
                sdk.answer(str(b.get("app", "")), str(b.get("perm", "")), bool(b.get("allow")))
            except ValueError as e:
                return self._json(400, {"error": str(e)})
            return self._json(200, {"ok": True})
        if p == "ai/app-answer":                       # from the shell's prompt, or Settings
            ai_app_answer(str(b.get("app", "")), str(b.get("name", ""))[:80], bool(b.get("allow")))
            return self._json(200, {"ok": True})
        if p == "shell":                               # doodlectl / dock asks the shell to show something
            store.broadcast({"type": "shell", "cmd": b.get("cmd"), "arg": b.get("arg")})
            if b.get("cmd") == "show-desktop":
                apps.window_cmd("show-desktop")
            return self._json(200, {"ok": True})
        if p == "window":
            apps.window_cmd(b["action"], int(b["id"]))
            return self._json(200, {"ok": True})
        if p == "workspace":                           # the bar's switcher, or Super + Tab
            apps.window_cmd("workspace", int(b["n"]))
            return self._json(200, {"ok": True})
        if p == "snap":                                # a layout was picked for the window in front
            def later():
                time.sleep(0.2)                        # the picker goes away first, so the window is in front again
                if b.get("id"):
                    apps.window_cmd("activate", int(b["id"]))
                    time.sleep(0.15)
                apps.hidden(f"send:{int(b['workspace'])}" if b.get("workspace") else f"snap:{b.get('region')}")
                if b.get("region") and b.get("id"):        # offer the other windows for the rest of the screen
                    time.sleep(0.15)
                    desk.assist({"region": b["region"], "rest": b.get("rest"), "used": [*(b.get("used") or []), int(b["id"])]})
            if not b.get("workspace") and b.get("region") not in session.REGIONS:
                raise ValueError("unknown place")
            threading.Thread(target=later, daemon=True).start()
            return self._json(200, {"ok": True})
        if p == "settings/tiling":
            v = {k: b[k] for k in ("gap", "edges", "workspaces", "names") if k in b}
            if "names" in v:
                v["names"] = [str(x)[:24] for x in v["names"]][:9]
            if "workspaces" in v:
                v["workspaces"] = max(1, min(int(v["workspaces"]), 9))
            v = store.update("tiling", v)
            session.labwc()
            return self._json(200, v)
        if p == "dock":
            d = store.get("dock")
            if "pin" in b:
                pinned = [x for x in d["pinned"] if x != b["id"]]
                if b["pin"]:
                    pinned.insert(int(b.get("at", len(pinned))), b["id"])
                store.update("dock", {"pinned": pinned})
            else:
                store.update("dock", {k: b[k] for k in ("size", "autohide", "position", "pinned") if k in b})
            store.broadcast({"type": "dock"})
            return self._json(200, store.get("dock"))
        if p == "settings/look":
            if "accent" in b:
                b["accent"] = themes.accent(b["accent"])
            if {"accent", "wallpaper"} & set(b):                    # changed by hand: it isn't the theme any more
                store.update("theme", {"current": None})
            v = store.update("look", {k: b[k] for k in store.DEFAULTS["look"] if k in b})
            session.look()
            return self._json(200, effects.look(v))
        if p == "settings/ai":
            v = store.update("ai", {k: b[k] for k in ("enabled", "vision", "idle_unload", "history", "apps_may_use_ai") if k in b})
            return self._json(200, v)
        if p == "settings/clipboard":
            return self._json(200, store.update("clipboard", {k: b[k] for k in store.DEFAULTS["clipboard"] if k in b}))
        if p.startswith("sys/"):
            sec = p[4:]
            if sec == "antivirus":
                try:
                    return self._json(200, av.act(b.get("action", ""), b, open_path))
                except (ValueError, RuntimeError) as e:
                    return self._json(400, {"error": str(e)})
            if sec == "privacy":
                if b.get("app_check_open"):
                    try:
                        av.open_anyway(str(b["app_check_open"]), open_path, launch_doodle_app)
                    except ValueError as e:
                        return self._json(400, {"error": str(e)})
                    return self._json(200, privacy())
                if b.get("security"):
                    try:
                        av.set_security(str(b["security"]), bool(b.get("on")), system.admin)
                    except (ValueError, RuntimeError, OSError) as e:
                        return self._json(400, {"error": str(e)})
                    return self._json(200, privacy())
                if b.get("app_check_forget"):
                    av.forget(str(b["app_check_forget"]))
                    return self._json(200, privacy())
                if b.get("sdk_app") and b.get("perm") == "ai":
                    perms.ai_set(str(b["sdk_app"]), sdk.app_name(str(b["sdk_app"])) if sdk.WHO_RE.fullmatch(str(b["sdk_app"])) else "", bool(b.get("allow")))
                elif b.get("sdk_app") and b.get("perm"):
                    sdk.answer(str(b["sdk_app"]), str(b["perm"]), bool(b.get("allow")))
                elif b.get("sdk_reset"):
                    sdk.reset(str(b["sdk_reset"]))
                elif b.get("ai_app"):
                    perms.ai_revoke(b["ai_app"])
                else:
                    perms.revoke(b.get("key", ""))
                return self._json(200, privacy())
            if sec in SECTIONS:
                res = SECTIONS[sec][1](b.get("action", ""), b)
                store.broadcast({"type": "sys", "section": sec})
                return self._json(200, res)
            if sec not in system.SECTIONS:
                return self._json(404, {"error": "unknown section"})
            if sec == "power" and b.get("action") in ("low_power", "low_power_auto", "charge_limit", "power_tune"):
                energy.act(b["action"], b)
                return self._json(200, {**(sysmod.get("power") if DEV else system.power_get()), **energy.extra()})
            res = sysmod.act(sec, b.get("action", ""), b) if DEV else system.SECTIONS[sec][1](b.get("action", ""), b)
            store.broadcast({"type": "sys", "section": sec})
            return self._json(200, {**res, **energy.extra()} if sec == "power" else res)
        if p == "power":
            if DEV:
                store.broadcast({"type": "toast", "text": f"Power: {b.get('action')}"})
                return self._json(200, {"ok": True})
            return self._json(200, system.power_action(b.get("action")))
        if p == "models":
            a, mid = b.get("action"), b.get("id")
            {"download": lambda: models.download(mid, b.get("activate", False)), "cancel": lambda: models.cancel(mid),
             "delete": lambda: models.delete(mid), "choose": lambda: models.choose(mid)}[a]()
            return self._json(200, models.state())
        if p.startswith("clipboard/"):
            a = p[10:]
            if a == "changed":
                phone.copied(clip.changed())
            elif a == "use":
                clip.use(b["id"])
                if b.get("paste") and not DEV:
                    time.sleep(0.15)   # let the overlay close so the paste goes to the right window
                    apps.window_cmd("press", "v")
            elif a == "pin":
                clip.pin(b["id"], b.get("on", True))
            elif a == "delete":
                clip.delete(b.get("id"), b.get("all", False))
            return self._json(200, {"ok": True})
        if p == "screenshot":
            path = capture.screenshot(b)
            if path and b.get("ask"):
                store.broadcast({"type": "shell", "cmd": "spotlight", "arg": {"image": path}})
            return self._json(200, {"path": path})
        if p.startswith("store/"):
            a, aid = p[6:], b.get("id", "")
            if a == "install":
                return self._json(200, appstore.install(aid))
            if a == "remove":
                return self._json(200, appstore.remove(aid))
            if a == "open" and appstore.ID_RE.fullmatch(aid) and not DEV:
                try:
                    apps.launch(aid + ".desktop")
                except KeyError:                       # installed a moment ago; the app list hasn't caught up yet
                    subprocess.Popen(["flatpak", "run", aid], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return self._json(200, {"ok": True})
            if a == "open":
                return self._json(200, {"ok": True})
        if p == "install/start":
            return self._json(200, install.start(b))
        if p == "install/unlock":        # restart into memory mode so the internal disk it started from is free
            return self._json(200, install.unlock())
        if p == "install/restart":
            if not DEV:
                subprocess.Popen(["systemctl", "reboot"])
            return self._json(200, {"ok": True})
        if p == "setup/done":
            store.update("setup_done", True)
            whatsnew.seen()                                   # everything is new on a new computer: the tour shows it
            def after(tour=bool(b.get("tour")), pane=b.get("pane")):
                if pane in {i for i, *_ in SETTINGS_PANES}:
                    open_settings(pane)
                elif tour:
                    store.broadcast({"type": "shell", "cmd": "tour", "arg": None})
            threading.Timer(1.2, after).start()               # the welcome window closes first
            return self._json(200, {"ok": True})
        if p == "ai":
            return self._ai(b)
        return self._json(404, {"error": "not found"})

    def _ai(self, b):
        a = store.get("ai")
        if not a["enabled"]:
            return self._json(403, {"error": "ai_off"})
        if not a["model"] and not DEV:
            return self._json(409, {"error": "no_model"})
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        self.close_connection = True
        send = lambda obj: (self.wfile.write(f"data: {json.dumps(obj)}\n\n".encode()), self.wfile.flush())
        try:
            msgs, tools = ai_messages(b)
            if DEV:
                return dev_answer(b, tools, send)
            send({"state": "loading"})
            actions.converse(RUNNER + "/v1/chat/completions", TOKEN, msgs, send, tools)
            send({"done": True})
        except urllib.error.HTTPError as e:            # the runner explains (no model yet, AI turned off…)
            try:
                err = json.loads(e.read() or b"{}").get("error")
                msg = err.get("message") if isinstance(err, dict) else err
            except (ValueError, OSError, AttributeError):
                msg = None
            try:
                send({"error": msg or f"The AI couldn't answer ({e.code})."})
            except OSError:
                pass
        except OSError:
            try:
                send({"error": "The AI isn’t ready right now. Wait a moment and try again."})
            except OSError:
                pass

class Server(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        if isinstance(sys.exc_info()[1], (BrokenPipeError, ConnectionResetError)):
            return                                  # the page closed or reloaded mid-reply; nothing to report
        super().handle_error(request, client_address)

def search_files(q):
    """For the AI: files by name first, then by what's in them."""
    global _files, _files_at
    if time.time() - _files_at > 5:                  # a file made a moment ago must be found too
        _files, _files_at = scan_files(), time.time()
    words = [w for w in re.findall(r"\w+", q.lower()) if len(w) > 2] or [q.lower()]
    named = sorted((p for p in _files if not os.path.isdir(p) and not filesearch.private(p) and any(w in os.path.basename(p).lower() for w in words)),
                   key=lambda p: (-sum(w in os.path.basename(p).lower() for w in words), len(p)))
    best = [{"path": p} for p in named if all(w in os.path.basename(p).lower() for w in words)][:5]
    seen, out = set(), []
    for h in best + filesearch.find(q) + [{"path": p} for p in named[:6]]:
        if h["path"] not in seen:
            seen.add(h["path"])
            out.append(h)
    return out

actions.hooks.update(notify=notify, open_url=open_url, open_path=open_path, open_settings=open_settings, search_files=search_files, panes=lambda: SETTINGS_PANES,
                     open_app=lambda a: apps.launch(a["id"]), status=lambda: _status)
models.on_ready.append(lambda mid: filesearch._wake.set() if mid == "search" else None)

def calendar_notice(title, body, day):
    """A reminder. A click opens that day."""
    if DEV:
        return notify(title, body)
    def go():
        r = subprocess.run(["notify-send", "-a", "Calendar", "-i", "doodle-calendar", "-u", "critical", "-A", "default=Open", title, body], capture_output=True, text=True, timeout=86400, check=False)
        if r.stdout.strip() == "default":
            subprocess.Popen(["doodle-app", "calendar", day], start_new_session=True)
    threading.Thread(target=go, daemon=True).start()

def children():
    """How many children Family looks after (a guest account would be a way around it)."""
    try:
        return len(family.talk({"do": "children"}, 5)["children"])
    except (ValueError, KeyError, OSError):
        return 0

def login_once():
    """Little jobs at login, after the desktop is there."""
    for fn in (netapps.refresh, startup.start, nearby.start, versions.start, jobs.files_menu, pdfedit.files_menu, archive.files_menu, drop.files_menu, moverplus.at_login, whatsnew.at_login, reset.at_login):
        try:
            fn()
        except Exception as e:
            print(f"{fn.__module__}: {type(e).__name__}: {e}", flush=True)

def first_run():
    """Running from the USB stick: offer to install.  A new account: run setup until it's finished."""
    for _ in range(90):                                 # the bar and dock first, or the window opens partly under the bar
        if store._subs:
            break
        time.sleep(.5)
    time.sleep(2.5)
    live = store.is_live()
    if live and not (RUNTIME / "installer-shown").exists():
        (RUNTIME / "installer-shown").touch()
        threading.Thread(target=install.set_clock_from_place, daemon=True).start()
        subprocess.Popen(["doodle-app", "installer"], start_new_session=True)
    elif not live and not store.get("setup_done"):
        subprocess.Popen(["doodle-app", "setup"], start_new_session=True)

def main():
    if DEV:
        clip.seed_dev()
    RUNTIME.mkdir(parents=True, exist_ok=True)
    os.chmod(RUNTIME, 0o700)
    for name, val in (("token", TOKEN), ("port", str(PORT))):
        f, tmp = RUNTIME / name, RUNTIME / (name + ".tmp")
        tmp.write_text(val)
        os.chmod(tmp, 0o600)
        os.replace(tmp, f)                                   # never half-written
    if not DEV:                                              # after a crash: DoodleRunner still knows the old token
        subprocess.run(["systemctl", "--user", "--no-block", "try-restart", "doodlerunner.service"], check=False)
    def gone(*_):
        for name in ("token", "port"):                       # so nothing picks up a dead session's token
            try:
                (RUNTIME / name).unlink()
            except OSError:
                pass
        phoneplus.phoneweb.bye()
        os._exit(0)
    signal.signal(signal.SIGTERM, gone)
    signal.signal(signal.SIGINT, gone)
    apps.scan()
    capture.notify = access.hooks["notify"] = notify
    actions.hooks["job"] = start_job
    jobs.hooks["model"] = terminal.hooks["model"] = lambda: (RUNNER + "/v1/chat/completions", TOKEN)
    crash.hooks["notify"] = crash_notice
    crash.hooks["send"] = lambda d: bool(cloud.server()) if d is None else cloud.call("POST", "/crash", d, sign=False)
    backup.hooks.update(notify=notify, busy=lambda: store.get("low_power")["on"] or gaming.busy(), apply=lambda: (session.apply_all(), access.apply()), apps=lambda: [{"id": a["id"], "name": a["name"]} for a in appstore.installed()])
    family.hooks.update(open=open_settings)
    phoneplus.hooks.update(status=lambda: {**_status, **system.status()}, power=system.power_action, volume=actions.set_volume, brightness=actions.set_brightness, shot=lambda: capture.screenshot({"mode": "screen"}), ai=phone_ai)
    phone.hooks.update(open=open_settings, status=_status_now.set, copied_at=lambda: next((i.get("at", 0) for i in clip.items()), 0), clip=lambda: next((i["text"] for i in clip.items()[:1] if i["kind"] == "text"), ""))
    drop.hooks.update(open=open_settings, notify=notify)
    remotelock.hooks.update(lock_screen=lambda: (bio.pause_lock(), system.power_action("lock")), notify=notify)
    bio.hooks.update(remote_banner=remotelock.banner_text, remote_unlocked=remotelock.clear_active)
    help.hooks.update(open=open_settings, status=_status_now.set)
    themes.hooks.update(apply=lambda: (apps.forget_icons(), session.look(), store.broadcast({"type": "apps"}), store.broadcast({"type": "dock"})))
    builds.hooks.update(apply=lambda: (session.apply_all(), access.apply()), apps=lambda: [{"id": a["id"], "name": a["name"]} for a in appstore.installed()], made=lambda: [{"id": a["id"], "name": a["name"]} for a in dstore.here()["apps"]])
    palette.hooks["panes"] = lambda: SETTINGS_PANES
    smart.hooks.update(find=filesearch.find, index=filesearch._wake.set)
    filesearch.done.append(smart._wake.set)
    photos.hooks["wallpaper"] = lambda p: (store.update("theme", {"current": None}), store.update("look", {"wallpaper": p}), session.look())
    traces.hooks["recording"] = lambda: (capture.state()["sound"] or "") if capture.state()["recording"] else None
    notifs.hooks["sharing"] = lambda: help.state()["state"] == "watching" or bool(capture.state()["recording"])
    calendar_.hooks["notify"] = calendar_notice
    health.hooks.update(av=lambda: len(av.status()["quarantine"]), security=lambda: av.security(), backup=lambda: store.get("backup")["last"] or None if store.get("backup")["drive"] else None,
                        crashes=lambda: sum(1 for c in crash.state()["crashes"] if time.time() - c["at"] < 7 * 86400))
    guests.hooks["children"] = children
    nearby.hooks["notify"] = mover.hooks["notify"] = versions.hooks["notify"] = reset.hooks["notify"] = notify
    store.status_soon = _status_now.set
    sdk.AI_ASK, sdk.OPEN_URL = ai_app_ask, open_url
    for fn in (appstore.prefetch, smallapps.watcher, smallapps.downloads_watcher, apps.watcher, apps.window_watcher, file_indexer, status_loop, session.theme_clock, sdk.serve, shortcuts.watcher,
               focus.watcher, calendar_.watcher, daylight.watcher, passwords.watcher, energy.watcher, crash.watcher, backup.watcher, builds.watcher, gaming.watcher, phone.watcher, phonerelay.watcher, remotelock.watcher, family.watcher, family.child_watcher, traces.watcher, photos.watcher, pickup.watcher):
        threading.Thread(target=fn, daemon=True).start()
    models.resume_unfinished()
    if not DEV:
        threading.Thread(target=lambda: (session.apply_all(), access.apply()), daemon=True).start()
        threading.Thread(target=first_run, daemon=True).start()
        threading.Thread(target=printer_watcher, daemon=True).start()
        threading.Thread(target=filesearch.watcher, daemon=True).start()
        threading.Thread(target=notifs.watcher, daemon=True).start()
        threading.Thread(target=smart.watcher, daemon=True).start()
        threading.Thread(target=reach.watcher, daemon=True).start()
        threading.Thread(target=login_once, daemon=True).start()
    ThreadingHTTPServer.daemon_threads = True
    srv = Server(("127.0.0.1", PORT), H)
    print(f"doodled on http://127.0.0.1:{PORT}" + ("/dev.html  (a preview with a pretend computer; Ctrl+C stops it)" if DEV else ""), flush=True)
    srv.serve_forever()

if __name__ == "__main__":
    main()
