"""Settings › App Permissions: what every app may use, in one place, and switches to take it away.

Three kinds of apps, three ways to hold them:
  * App Store apps (Flatpak) run in a sandbox. Camera and location go through the desktop's own permission list; files,
    sound, internet and devices are holes in the sandbox that an override closes for this person.
  * .doodle apps ask DoodleOS (sdk.py), and Windows and downloaded programs ask when they need something (perms.py).
  * Programs from Debian have no sandbox. Saying so is better than a switch that does nothing."""
import configparser
import io
import re
import subprocess

import apps
import perms
import sdk
import store

TEXT = {"camera": "Camera", "microphone": "Microphone and sound", "location": "Location", "files": "Your files", "network": "Internet",
        "devices": "All devices", "screen": "See the screen", "background": "Run in the background"}
APP_RE = re.compile(r"^[A-Za-z][\w-]*(\.[\w-]+)+$")
WIDE = ("host", "host-os", "host-etc", "home", "~", "/", "/home")

def _run(*a, timeout=15):
    try:
        return subprocess.run(a, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None

def _out(*a):
    r = _run(*a)
    return r.stdout if r and r.returncode == 0 else ""

def parse(text):
    """{section: {key: value}} from what `flatpak info --show-permissions` prints."""
    c = configparser.RawConfigParser(strict=False, delimiters=("=",))
    c.optionxform = str
    try:
        c.read_file(io.StringIO(text))
    except configparser.Error:
        return {}
    return {s: dict(c.items(s)) for s in c.sections()}

def _list(d, key):
    """The things a list allows: "a;b;!c;" without the ones a later "!x" takes back."""
    on = []
    for x in (d.get("Context", {}).get(key) or "").split(";"):
        x = x.strip()
        if x.startswith("!"):
            on = [y for y in on if y.split(":")[0] != x[1:].split(":")[0]]
        elif x:
            on.append(x)
    return on

def holes(d):
    """What the app's own sandbox lets through: {kind: True} for the ones in TEXT."""
    files, dev, sock = _list(d, "filesystems"), _list(d, "devices"), _list(d, "sockets")
    out = {"network": "network" in _list(d, "shared"), "microphone": "pulseaudio" in sock, "devices": "all" in dev,
           "files": [f for f in files if not f.startswith(("xdg-run", "xdg-config", "xdg-data", "xdg-cache", "/run", "~/.", "/tmp", "/etc", "/sys", "/var"))]}
    return out

def where(files):
    """"home;xdg-download:ro" in words."""
    names = {"host": "everything", "home": "your whole home folder", "xdg-download": "Downloads", "xdg-documents": "Documents", "xdg-pictures": "Pictures", "xdg-music": "Music",
             "xdg-videos": "Videos", "xdg-desktop": "Desktop", "xdg-public-share": "Public", "/media": "USB drives", "/mnt": "other disks", "/run/media": "USB drives"}
    out = []
    for f in files:
        p, _, how = f.partition(":")
        n = names.get(p) or names.get(p.split("/")[0]) or p
        if p in ("host", "/"):
            return "everything" + (", only to look" if how == "ro" else "")
        out.append(n + (" (only to look)" if how == "ro" else ""))
    return ", ".join(dict.fromkeys(out))

# ---- the desktop's own list (the portals ask once and remember it there)
def _portal(table, what):
    """{app: "yes"/"no"/…} from the permission store."""
    t = _out("gdbus", "call", "--session", "--dest", "org.freedesktop.impl.portal.PermissionStore", "--object-path", "/org/freedesktop/impl/portal/PermissionStore",
             "--method", "org.freedesktop.impl.portal.PermissionStore.Lookup", table, what)
    return {a: v.split("'")[1] if "'" in v else "" for a, v in re.findall(r"'([^']*)': \[([^\]]*)\]", t)}

def _portal_set(table, what, app, answer):
    r = _run("gdbus", "call", "--session", "--dest", "org.freedesktop.impl.portal.PermissionStore", "--object-path", "/org/freedesktop/impl/portal/PermissionStore",
             "--method", "org.freedesktop.impl.portal.PermissionStore.SetPermission", table, "true", what, app, f"['{answer}']")
    if not r or r.returncode:
        raise ValueError("That couldn't be changed.")

FAKE = {"com.spotify.Client": "[Context]\nshared=network;ipc;\nsockets=x11;pulseaudio;\ndevices=dri;\nfilesystems=xdg-music:ro;xdg-pictures:ro;\n",
        "org.gimp.GIMP": "[Context]\nshared=ipc;\nsockets=x11;wayland;\ndevices=dri;\nfilesystems=host;\n",
        "us.zoom.Zoom": "[Context]\nshared=network;ipc;\nsockets=x11;pulseaudio;\ndevices=all;\nfilesystems=xdg-download;\n"}
_fake = {}

def _flatpaks():
    if store.DEV:
        return [(i, i.split(".")[-1], parse(t)) for i, t in FAKE.items()]
    out = []
    for line in _out("flatpak", "list", "--app", "--columns=application,name").splitlines():
        i, _, n = line.partition("\t")
        if APP_RE.match(i.strip()):
            out.append((i.strip(), n.strip() or i, parse(_out("flatpak", "info", "-M", i.strip()))))
    return sorted(dict((x[0], x) for x in out).values(), key=lambda x: x[1].lower())

def listing(_q=None):
    cam = {"us.zoom.Zoom": "yes"} if store.DEV else _portal("devices", "camera")
    loc = {} if store.DEV else _portal("location", "location")
    back = {} if store.DEV else _portal("background", "background")
    out = []
    for i, name, base in _flatpaks():
        own = holes(base)
        now = holes(parse(_out("flatpak", "override", "--user", "--show", i))) if not store.DEV else {}
        off = _fake.get(i, {}) if store.DEV else _closed(i)
        items = []
        def add(kind, on, text="", **k):
            items.append({"kind": kind, "name": TEXT[kind], "on": bool(on), "text": text, **k})
        if i in cam:
            add("camera", cam[i] == "yes" if not store.DEV else not off.get("camera"), "Asked for it" if cam[i] == "yes" else "Asked for it, you said no")
        if own["devices"]:
            add("devices", not off.get("devices"), "Also the camera and game controllers, without asking")
        if own["microphone"]:
            add("microphone", not off.get("microphone"), "Playing sound and recording can’t be switched separately")
        if i in loc:
            add("location", loc[i] not in ("NONE", "no", ""), "")
        if own["files"]:
            add("files", not off.get("files"), f"Without asking: {where(own['files'])}" if not off.get("files") else "Only files you pick")
        if own["network"]:
            add("network", not off.get("network"))
        if i in back:
            add("background", back[i] == "yes")
        a = apps.get(i + ".desktop") or {}
        out.append({"id": i, "kind": "store", "name": a.get("name") or name, "icon": a.get("icon") or i, "items": items, "changed": bool(off) or bool(now.get("files"))})
    for a in sdk.listing():
        out.append({"id": a["app"], "kind": "doodle", "name": a["name"], "icon": a["id"], "verified": a["verified"], "changed": True,
                    "items": [{"kind": p["name"], "name": p["text"], "on": p["state"] == "granted", "text": p["purpose"] + (" · Asks the first time" if p["state"] == "prompt" else ""), "fixed": p["name"] == "files"} for p in a["perms"]]})
    for k, p in perms.listing():
        out.append({"id": k, "kind": "program", "name": p["name"], "icon": "application-x-executable", "changed": True, "what": {"windows": "Windows app", "mac": "Mac app"}.get(p["kind"], "Program"),
                    "items": [{"kind": x, "name": {"net": "Internet", "docs": "Documents", "devices": "Camera", "mic": "Microphone", "x11": "Older display system"}[x], "on": x in p["allow"], "text": "" if x in p["allow"] or x in p.get("deny", []) else "Asks the first time"} for x in ("net", "docs", "devices", "mic", "x11")]})
    open_ = 0 if store.DEV else len([a for a in apps.all_apps() if not (a.get("path") or "").startswith(("/var/lib/flatpak", str(store.HOME) + "/.local/share/flatpak")) and not a["id"].startswith("doodle")])
    return {"apps": out, "unsandboxed": open_}

# What closes a hole, and what opens it again (removing our own line from the override).
CLOSE = {"network": ["--unshare=network"], "microphone": ["--nosocket=pulseaudio"], "devices": ["--nodevice=all"],
         "files": []}
OPEN = {"network": ["--share=network"], "microphone": ["--socket=pulseaudio"], "devices": ["--device=all"]}

def _closed(app):
    """The holes this person's override closes."""
    c = parse(_out("flatpak", "override", "--user", "--show", app)).get("Context", {})
    has = lambda key, v: v in [x.strip() for x in (c.get(key) or "").split(";")]
    return {k: True for k, yes in (("network", has("shared", "!network")), ("microphone", has("sockets", "!pulseaudio")), ("devices", has("devices", "!all")),
                                   ("files", any(x.strip().startswith("!") for x in (c.get("filesystems") or "").split(";")))) if yes}

def _set_store(app, kind, on):
    if kind in ("camera", "location", "background"):
        _portal_set({"camera": "devices"}.get(kind, kind), kind, app, {"location": "EXACT"}.get(kind, "yes") if on else {"location": "NONE"}.get(kind, "no"))
        return
    if kind == "files":
        own = holes(parse(_out("flatpak", "info", "-M", app)))["files"]
        args = [(f"--filesystem={f}" if on else f"--nofilesystem={f.partition(':')[0]}") for f in own]
    else:
        args = (OPEN if on else CLOSE)[kind]
    r = _run("flatpak", "override", "--user", *args, app) if args else None
    if not r or r.returncode:
        raise ValueError("That couldn't be changed." + (f" ({r.stderr.strip()[:120]})" if r and r.stderr else ""))

def change(b):
    app, kind, on = str(b.get("app", "")), str(b.get("kind", "")), bool(b.get("on"))
    if app.startswith("doodle:"):
        if kind == "files":
            raise ValueError("Apps made for DoodleOS only get files you pick.")
        sdk.answer(app, kind, on)
    elif re.fullmatch(r"[0-9a-f]{24}", app):
        d = perms.load()
        if app not in d or kind not in perms.KINDS:
            raise ValueError("No such program.")
        perms.decide(app, kind, on)
    else:
        if not APP_RE.match(app) or kind not in TEXT:
            raise ValueError("No such app.")
        if store.DEV:
            _fake.setdefault(app, {})
            _fake[app].pop(kind, None) if on else _fake[app].update({kind: True})
        else:
            _set_store(app, kind, on)
    return listing()

def reset(b):
    """Back to how the app came: our override goes, and the desktop asks again for the camera and the location."""
    app = str(b.get("app", ""))
    if app.startswith("doodle:"):
        sdk.reset(app)
    elif re.fullmatch(r"[0-9a-f]{24}", app):
        perms.revoke(app)
    elif APP_RE.match(app):
        if store.DEV:
            _fake.pop(app, None)
        else:
            _run("flatpak", "override", "--user", "--reset", app)
            _run("flatpak", "permission-reset", app)
    return listing()

SECTION = {"appperms": (listing, lambda _a, b: reset(b) if b.get("action") == "reset" else change(b))}
