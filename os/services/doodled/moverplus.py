"""Bring Your Things, the parts that aren't files: bookmarks of every browser go into Chromium, the wallpaper and the dark look come
along, and the apps from the other computer are looked up in the App Store."""
import contextlib
import json
import os
import plistlib
import re
import shutil
import sqlite3
import struct
import subprocess
import threading
import time
import uuid
from pathlib import Path

import store

CHROMIUM = Path(os.environ.get("DOODLE_CHROMIUM") or store.HOME / ".config/chromium")
NAMES = {"chrome": "Chrome", "edge": "Edge", "brave": "Brave", "vivaldi": "Vivaldi", "chromium": "Chromium", "opera": "Opera", "arc": "Arc", "safari": "Safari"}

# ---------------------------------------------------------------- reading bookmarks: {"bar": [...], "other": [...]}, each {name, url} or {name, children}
def _ok(u):
    return isinstance(u, str) and re.match(r"(https?|ftp|mailto):", u, re.I) and len(u) < 20000

def _chrome(p):
    def node(n):
        if n.get("type") == "url":
            return {"name": str(n.get("name") or ""), "url": n["url"]} if _ok(n.get("url")) else None
        return {"name": str(n.get("name") or ""), "children": [x for x in map(node, n.get("children") or []) if x]}
    r = json.loads(p.read_text(encoding="utf-8"))["roots"]
    part = lambda k: node(r[k])["children"] if isinstance(r.get(k), dict) else []
    return {"bar": part("bookmark_bar"), "other": part("other") + part("synced")}

def _sqlite(p):
    with contextlib.closing(sqlite3.connect(p)) as db:
        rows = db.execute("select b.id, b.type, b.parent, b.title, p.url, b.guid from moz_bookmarks b left join moz_places p on p.id = b.fk order by b.parent, b.position").fetchall()
    kids = {}
    for r in rows:
        kids.setdefault(r[2], []).append(r)
    def below(i, deep=0):
        out = []
        for id_, kind, _p, title, url, _g in kids.get(i, []) if deep < 40 else []:
            if kind == 1 and _ok(url):
                out.append({"name": title or url, "url": url})
            elif kind == 2:
                out.append({"name": title or "", "children": below(id_, deep + 1)})
        return out
    at = {r[5]: r[0] for r in rows}
    part = lambda g: below(at[g]) if g in at else []
    return {"bar": part("toolbar_____"), "other": part("menu________") + part("unfiled_____") + part("mobile______")}

def lz4(b, size):
    """Unpacks one LZ4 block: Firefox keeps its bookmark backups that way."""
    out, i = bytearray(), 0
    if size > 1 << 28:
        raise ValueError("too big")
    while i < len(b):
        t = b[i]
        i += 1
        n = t >> 4
        if n == 15:
            while True:
                x = b[i]
                i += 1
                n += x
                if x != 255:
                    break
        out += b[i:i + n]
        i += n
        if i >= len(b):
            break
        back = b[i] | b[i + 1] << 8
        i += 2
        n = t & 15
        if n == 15:
            while True:
                x = b[i]
                i += 1
                n += x
                if x != 255:
                    break
        n += 4
        if not 0 < back <= len(out) or len(out) + n > size:
            raise ValueError("broken")
        while n > 0:                                                 # it may repeat what it has just written
            piece = out[-back:][:n] if back >= n else (out[-back:] * (n // back + 1))[:n]
            out += piece
            n -= len(piece)
    return bytes(out)

def _backup(p):
    b = p.read_bytes()
    if b[:8] != b"mozLz40\0":
        raise ValueError("not a bookmark backup")
    r = json.loads(lz4(b[12:], struct.unpack("<I", b[8:12])[0]))
    def node(n):
        if n.get("uri"):
            return {"name": str(n.get("title") or n["uri"]), "url": n["uri"]} if _ok(n["uri"]) else None
        return {"name": str(n.get("title") or ""), "children": kids(n)} if n.get("typeCode") == 2 else None
    kids = lambda n: [x for x in map(node, n.get("children") or []) if x]
    top = {c.get("root"): kids(c) for c in r.get("children") or []}
    return {"bar": top.get("toolbarFolder", []), "other": top.get("bookmarksMenuFolder", []) + top.get("unfiledBookmarksFolder", []) + top.get("mobileFolder", [])}

def _safari(p):
    def node(n):
        if n.get("WebBookmarkType") == "WebBookmarkTypeLeaf":
            return {"name": str((n.get("URIDictionary") or {}).get("title") or n.get("URLString")), "url": n["URLString"]} if _ok(n.get("URLString")) else None
        return {"name": {"com.apple.ReadingList": "Reading List"}.get(n.get("Title"), str(n.get("Title") or "")), "children": kids(n)} if n.get("WebBookmarkType") == "WebBookmarkTypeList" else None
    kids = lambda n: [x for x in map(node, n.get("Children") or []) if x]
    out = {"bar": [], "other": []}
    for c in plistlib.loads(p.read_bytes()).get("Children") or []:
        if c.get("Title") == "BookmarksBar":
            out["bar"] = kids(c)
        elif c.get("Title") == "BookmarksMenu":
            out["other"] += kids(c)
        elif x := node(c):
            out["other"].append(x)
    return out

def count(l):
    return sum(count(x["children"]) if "children" in x else 1 for x in l)

def read(d):
    """[(browser, bookmarks)] of everything that arrived, fullest first."""
    out = []
    for p in sorted((d / "browser").glob("*/*")):
        b = p.parent.name
        for f, how in (("Bookmarks", _chrome), ("places.sqlite", _sqlite), ("backup.jsonlz4", _backup), ("Bookmarks.plist", _safari)):
            if (p / f).is_file():
                try:
                    r = how(p / f)
                except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError, sqlite3.Error, plistlib.InvalidFileException, RecursionError) as e:
                    print(f"mover: {b}/{p.name}/{f}: {type(e).__name__}: {e}", flush=True)
                    continue
                if count(r["bar"]) + count(r["other"]):
                    out.append((NAMES.get(b) or ("Firefox" if b.startswith("firefox") else b.capitalize()), r))
                    break
    return sorted(out, key=lambda x: -(count(x[1]["bar"]) + count(x[1]["other"])))

# ---------------------------------------------------------------- putting them into Chromium
def _open():
    """Is Chromium running? It writes its bookmarks from memory, so ours would be lost."""
    try:
        pid = int(os.readlink(CHROMIUM / "SingletonLock").rsplit("-", 1)[1])
        os.kill(pid, 0)
        return True
    except (OSError, ValueError, IndexError):
        return False

def bookmarks(d, info):
    found = read(d)
    if not found:
        return None
    n = sum(count(r["bar"]) + count(r["other"]) for _, r in found)
    if _open():
        (d / "bookmarks-wait").write_text(json.dumps(info), encoding="utf-8")
        _wait(d)
        return {"found": n, "wait": True}
    f = CHROMIUM / "Default/Bookmarks"
    try:
        all_ = json.loads(f.read_text(encoding="utf-8"))
        roots = all_["roots"]
        shutil.copy2(f, f.with_name("Bookmarks.before-move"))
    except FileNotFoundError:
        all_ = {"version": 1, "roots": {}}
        roots = all_["roots"]
    except (ValueError, KeyError):
        return {"found": n, "added": 0}
    now = str(int((time.time() + 11644473600) * 1_000_000))
    top = [0]
    def ids(x):
        if isinstance(x, dict):
            if str(x.get("id", "")).isdigit():
                top[0] = max(top[0], int(x["id"]))
            for c in x.get("children") or []:
                ids(c)
    for x in roots.values():
        ids(x)
    def new(**k):
        top[0] += 1
        return {"date_added": now, "date_last_used": "0", "guid": str(uuid.uuid4()), "id": str(top[0]), **k}
    folder = lambda name, kids: new(type="folder", name=name, date_modified=now, children=kids)
    for k, name in (("bookmark_bar", "Bookmarks bar"), ("other", "Other bookmarks"), ("synced", "Mobile bookmarks")):
        if not isinstance(roots.get(k), dict):
            roots[k] = folder(name, [])
    have = set()
    def urls(x):
        if x.get("url"):
            have.add(x["url"])
        for c in x.get("children") or []:
            urls(c)
    for k in ("bookmark_bar", "other", "synced"):
        urls(roots[k])
    added = [0]
    def put(l):
        out = []
        for x in l:
            if "children" in x:
                kids = put(x["children"])
                if kids:
                    out.append(folder(x["name"] or "Folder", kids))
            elif x["url"] not in have:
                have.add(x["url"])
                added[0] += 1
                out.append(new(type="url", name=x["name"], url=x["url"]))
        return out
    bar, other = roots["bookmark_bar"]["children"], roots["other"]["children"]
    for i, (name, r) in enumerate(found):
        if i == 0 and not bar:                                        # the browser used most looks the way it did
            bar += put(r["bar"])
            other += put(r["other"])
        else:
            kids = put(r["bar"] + r["other"])
            if kids:
                bar.append(folder(f"{name} ({info['name']})", kids))
    all_.pop("checksum", None)                                        # Chromium makes a new one
    if added[0]:
        f.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        t = f.with_name(".bookmarks-new")
        t.write_text(json.dumps(all_, indent=3, ensure_ascii=False), encoding="utf-8")
        t.chmod(0o600)
        t.replace(f)
        f.with_name("Bookmarks.bak").unlink(missing_ok=True)
        if len(bar):
            _show_bar(f.parent)
    (d / "bookmarks-wait").unlink(missing_ok=True)
    return {"found": n, "added": added[0], "from": [x for x, _ in found]}

def _show_bar(profile):
    """They used to see their bookmarks below the address, so they do here."""
    p = profile / "Preferences"
    try:
        v = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        v = {}
    except ValueError:
        return
    if isinstance(v.setdefault("bookmark_bar", {}), dict):
        v["bookmark_bar"].setdefault("show_on_all_tabs", True)
        t = p.with_name(".preferences-new")
        t.write_text(json.dumps(v), encoding="utf-8")
        t.chmod(0o600)
        t.replace(p)

_waiting = set()
def _wait(d):
    """Puts them in as soon as Chromium is closed."""
    if d in _waiting:
        return
    _waiting.add(d)
    def run():
        while _open():
            time.sleep(3)
        time.sleep(2)                                                 # it may be saving
        try:
            if not _open() and (d / "bookmarks-wait").exists():
                info = json.loads((d / "bookmarks-wait").read_text(encoding="utf-8"))
                r = bookmarks(d, info)
                import mover
                j = mover.S["job"]
                if j and j.get("result") and j.get("source") == d.name:
                    j["result"]["bookmarks"] = r
                    store.broadcast({"type": "mover"})
        except (OSError, ValueError) as e:
            print(f"mover: bookmarks: {e}", flush=True)
        finally:
            _waiting.discard(d)
        if (d / "bookmarks-wait").exists():
            _wait(d)
    threading.Thread(target=run, daemon=True).start()

def at_login():
    for f in (store.DATA / "mover").glob("*/bookmarks-wait"):
        _wait(f.parent)

# ---------------------------------------------------------------- the look
def look(d, info):
    """Only the first time: whoever copies again later may have changed it here meanwhile."""
    if (d / "look-done").exists():
        return None
    out = {}
    for p in sorted((d / "wallpaper").glob("wallpaper.*")):
        with p.open("rb") as f:
            head = f.read(16)
        ext = ".jpg" if head[:3] == b"\xff\xd8\xff" else ".png" if head[:8] == b"\x89PNG\r\n\x1a\n" else ".webp" if head[:4] == b"RIFF" and head[8:12] == b"WEBP" else None
        if ext and p.stat().st_size < 60 << 20:
            import mover
            to = mover._folder("Pictures") / f"Wallpaper from {re.sub(r'[/\\:*?<>|]', ' ', info['name'])}{ext}"
            to.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, to)
            to.chmod(0o644)
            store.update("look", {"wallpaper": str(to)})
            out["wallpaper"] = True
            break
    if info["dark"]:
        store.update("look", {"theme": "dark"})
        out["dark"] = True
    if not info["natural"]:
        store.update("input", {"natural_scroll": False})
        out["scroll"] = True
    (d / "look-done").touch()
    return out

# ---------------------------------------------------------------- the apps
HERE = r"^(google chrome|chromium|microsoft edge|safari|calculator|notes|photos|text ?edit|notepad|preview|terminal|app store|system settings)$"
APPS = [(a, b, c) for a, b, c in (l.rsplit("|", 2) for l in """
^(mozilla )?firefox|org.mozilla.firefox|Firefox
^brave|com.brave.Browser|Brave
^vivaldi|com.vivaldi.Vivaldi|Vivaldi
^opera( stable| browser)?( \\d|$)|com.opera.Opera|Opera
^(mozilla )?thunderbird|org.mozilla.Thunderbird|Thunderbird
^spotify|com.spotify.Client|Spotify
^discord|com.discordapp.Discord|Discord
^slack|com.slack.Slack|Slack
^telegram|org.telegram.desktop|Telegram
^signal( \\d|$)|org.signal.Signal|Signal
^zoom( workplace|\\.us|$| \\()|us.zoom.Zoom|Zoom
^whatsapp|com.rtosta.zapzap|ZapZap (for WhatsApp)
^microsoft teams|com.github.IsmaelMartinez.teams_for_linux|Teams for Linux
^(microsoft (office|365|word|excel|powerpoint)|libreoffice|openoffice|apache openoffice|pages$|numbers$|keynote$)|org.libreoffice.LibreOffice|LibreOffice
^onlyoffice|org.onlyoffice.desktopeditors|ONLYOFFICE
^vlc|org.videolan.VLC|VLC
^obs( studio|$)|com.obsproject.Studio|OBS Studio
^gimp|org.gimp.GIMP|GIMP
^(adobe )?photoshop|org.gimp.GIMP|GIMP
^(adobe illustrator|inkscape|affinity designer)|org.inkscape.Inkscape|Inkscape
^krita|org.kde.krita|Krita
^blender|org.blender.Blender|Blender
^audacity|org.audacityteam.Audacity|Audacity
^handbrake|fr.handbrake.ghb|HandBrake
^(kdenlive|imovie|adobe premiere|final cut|clipchamp)|org.kde.kdenlive|Kdenlive
^shotcut|org.shotcut.Shotcut|Shotcut
^(adobe lightroom|darktable|affinity photo)|org.darktable.Darktable|darktable
^steam$|com.valvesoftware.Steam|Steam
^epic games|com.heroicgameslauncher.hgl|Heroic Games Launcher
^gog galaxy|com.heroicgameslauncher.hgl|Heroic Games Launcher
^(minecraft|prism launcher)|org.prismlauncher.PrismLauncher|Prism Launcher (for Minecraft)
^roblox|org.vinegarhq.Sober|Sober (for Roblox)
^(microsoft )?visual studio code|com.visualstudio.code|Visual Studio Code
^vscodium|com.vscodium.codium|VSCodium
^sublime text|com.sublimetext.three|Sublime Text
^notepad\\+\\+|org.geany.Geany|Geany
^pycharm|com.jetbrains.PyCharm-Community|PyCharm
^intellij|com.jetbrains.IntelliJ-IDEA-Community|IntelliJ IDEA
^android studio|com.google.AndroidStudio|Android Studio
^arduino|cc.arduino.IDE2|Arduino IDE
^postman|com.getpostman.Postman|Postman
^github desktop|io.github.shiftey.Desktop|GitHub Desktop
^(docker desktop|podman desktop)|io.podman_desktop.PodmanDesktop|Podman Desktop
^filezilla|org.filezillaproject.Filezilla|FileZilla
^(qbittorrent)|org.qbittorrent.qBittorrent|qBittorrent
^([µu]torrent|bittorrent|transmission)|com.transmissionbt.Transmission|Transmission
^bitwarden|com.bitwarden.desktop|Bitwarden
^1password|com.onepassword.OnePassword|1Password
^keepass|org.keepassxc.KeePassXC|KeePassXC
^obsidian|md.obsidian.Obsidian|Obsidian
^joplin|net.cozic.joplin_desktop|Joplin
^(dropbox)|com.dropbox.Client|Dropbox
^(nextcloud)|com.nextcloud.desktopclient.nextcloud|Nextcloud
^anki|net.ankiweb.Anki|Anki
^calibre|com.calibre_ebook.calibre|calibre
^zotero|org.zotero.Zotero|Zotero
^geogebra|org.geogebra.GeoGebra|GeoGebra
^musescore|org.musescore.MuseScore|MuseScore
^freecad|org.freecad.FreeCAD|FreeCAD
^ultimaker cura|com.ultimaker.cura|UltiMaker Cura
^(prusaslicer|original prusa)|com.prusa3d.PrusaSlicer|PrusaSlicer
^bambu ?studio|com.bambulab.BambuStudio|Bambu Studio
^scratch( \\d|$)|org.turbowarp.TurboWarp|TurboWarp (for Scratch)
^plex( \\d|$)|tv.plex.PlexDesktop|Plex
^kodi|tv.kodi.Kodi|Kodi
^anydesk|com.anydesk.Anydesk|AnyDesk
^drawio|com.jgraph.drawio.desktop|draw.io
^stremio|com.stremio.Stremio|Stremio
^tor browser|org.torproject.torbrowser-launcher|Tor Browser
^(wireshark)|org.wireshark.Wireshark|Wireshark
^(godot)|org.godotengine.Godot|Godot
^(unity hub)|com.unity.UnityHub|Unity Hub
^(itunes|apple music)|org.gnome.Rhythmbox3|Rhythmbox (music)
^(adobe acrobat|foxit)|org.kde.okular|Okular (PDF)
""".strip().splitlines())]

def apps_for(info):
    import appstore
    have = {a["id"] for a in appstore.installed()}
    out, seen = [], set(have)
    here, unknown = [], []
    for n in info["apps"]:
        if re.match(HERE, n, re.I):
            continue
        hit = next((x for x in APPS if re.search(x[0], n, re.I)), None)
        if not hit:
            unknown.append(n)
        elif hit[1] in have:
            here.append(hit[2])
        elif hit[1] not in seen:
            seen.add(hit[1])
            out.append({"id": hit[1], "name": hit[2], "for": n})
    for i in info["flatpaks"]:
        if i not in seen:
            seen.add(i)
            out.append({"id": i, "name": next((x[2] for x in APPS if x[1] == i), i.rsplit(".", 1)[-1]), "for": ""})
    return {"get": out[:200], "here": sorted(set(here)), "other": len(unknown)}
