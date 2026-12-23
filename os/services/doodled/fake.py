"""Development stand-in for system.py: realistic data, changes kept in memory.
Used only when DOODLE_DEV=1 (e.g. previewing the UI on a Mac)."""
import copy

import session
import store

S = {
    "wifi": {"available": True, "on": True, "online": True, "connections": [],
             "networks": [{"ssid": "Home Sweet Home", "signal": 86, "secure": True, "connected": True, "saved": True},
                          {"ssid": "Cafe Guest", "signal": 61, "secure": False, "connected": False, "saved": False},
                          {"ssid": "Neighbour-5G", "signal": 38, "secure": True, "connected": False, "saved": False}]},
    "bluetooth": {"available": True, "on": True, "scanning": False,
                  "devices": [{"mac": "AA:BB:CC:11:22:33", "name": "Headphones", "paired": True, "connected": True, "icon": "audio-headphones", "battery": 72},
                              {"mac": "AA:BB:CC:44:55:66", "name": "Keyboard", "paired": True, "connected": False, "icon": "input-keyboard", "battery": None}]},
    "sound": {"startup": True, "outputs": [{"id": 40, "name": "Speakers", "default": True}, {"id": 41, "name": "Headphones", "default": False}],
              "inputs": [{"id": 50, "name": "Built-in microphone", "default": True}],
              "volume": 0.55, "muted": False, "in_volume": 0.8, "in_muted": False,
              "apps": [{"key": "chromium.desktop", "name": "Chromium", "icon": "chromium", "ids": [70], "volume": 0.9, "muted": False}, {"key": "spotify", "name": "Music", "icon": "", "ids": [71], "volume": 0.35, "muted": False}]},
    "display": {"outputs": [{"name": "eDP-1", "label": "Built-in display", "enabled": True, "scale": 1.5, "transform": "normal", "x": 0, "y": 0, "builtin": True,
                             "modes": [{"w": 2560, "h": 1600, "hz": 60.0, "current": True, "preferred": True}, {"w": 1920, "h": 1200, "hz": 60.0, "current": False, "preferred": False}]}],
                "brightness": 70, "night_light": False, "night_temp": 4000, "night_when": "fixed", "night_from": "19:00", "night_to": "07:00", "tone": 6500, "sunset": True},
    "power": {"batteries": [{"pct": 83, "status": "Discharging", "health": 94, "cycles": 112, "minutes": 312, "watts": 7.4, "limit": 100, "model": None}], "profile": "balanced",
              "profiles": ["power-saver", "balanced", "performance"]},
    "time": {"timezone": "Europe/Istanbul", "ntp": True, "synced": True,
             "zones": ["America/New_York", "America/Los_Angeles", "Europe/London", "Europe/Berlin", "Europe/Istanbul", "Asia/Tokyo", "Australia/Sydney", "UTC"]},
    "region": {"language": "en_US.UTF-8", "installed": ["en_US.utf8", "C.utf8"],
               "available": ["de_DE.UTF-8", "en_GB.UTF-8", "en_US.UTF-8", "es_ES.UTF-8", "fr_FR.UTF-8", "ja_JP.UTF-8", "tr_TR.UTF-8"],
               "layouts": [{"id": "us", "name": "English (US)"}, {"id": "gb", "name": "English (UK)"}, {"id": "de", "name": "German"},
                           {"id": "fr", "name": "French"}, {"id": "tr", "name": "Turkish"}]},
    "users": {"me": "alex", "users": [{"name": "alex", "full": "Alex", "admin": True, "me": True, "avatar": False},
                                      {"name": "sam", "full": "Sam", "admin": False, "me": False, "avatar": False}]},
    "storage": {"disks": [{"device": "/dev/nvme0n1p3", "fs": "btrfs", "size": 512e9, "used": 141e9, "free": 371e9, "mount": "/"}],
                "breakdown": [{"name": "AI models", "bytes": 5.15e9}, {"name": "Pictures", "bytes": 3.2e9}, {"name": "Documents", "bytes": 1.1e9},
                              {"name": "Caches", "bytes": 0.9e9}, {"name": "Downloads", "bytes": 0.6e9}], "scanning": False},
    "updates": {"job": {"state": "done", "result": {"system": [{"name": "firefox-esr", "version": "140.6", "kind": "security"}], "apps": ["org.gimp.GIMP"], "count": 2}},
                "install": None, "last_check": None, "undo": {"name": "2026-12-01_101500-before-update", "when": 1764584100}, "undo_job": None},
    "about": {"name": "Alex's Laptop", "os": "DoodleOS 2.0", "version": "2.0", "kernel": "6.12.48", "arch": "x86_64",
              "cpu": "AMD Ryzen 7 7840U", "cores": 16, "memory": 16e9, "model": "ThinkPad T14", "gpu": "AMD Radeon 780M"},
    "printers": {"printers": [{"id": "Office_Printer", "name": "Office Printer", "added": False, "chosen": True}, {"id": "Old_Laser", "name": "Old Laser", "added": True, "chosen": False}], "jobs": [], "ready": True, "manager": True},
    "defaults": {"current": {"browser": "chromium.desktop", "files": "org.gnome.Nautilus.desktop", "text": "org.gnome.TextEditor.desktop"},
                 "choices": {"browser": [{"id": "chromium.desktop", "name": "Chromium", "icon": "chromium"}],
                             "files": [{"id": "org.gnome.Nautilus.desktop", "name": "Files", "icon": "org.gnome.Nautilus"}],
                             "text": [{"id": "org.gnome.TextEditor.desktop", "name": "Text Editor", "icon": "org.gnome.TextEditor"}],
                             "mail": [], "images": [], "video": [], "music": [], "pdf": []}},
    "compat": {"wine": False, "darling": False, "steam": False, "job": None},
    "notifications": {"dnd": False},
}

def get(section):
    if section == "input":
        return {**store.get("input"), "touchpad": True}
    d = copy.deepcopy(S[section])
    if section == "power":
        d.update(store.get("power"))
    if section == "time":
        d.update({k: store.get("look")[k] for k in ("clock_24h", "show_seconds")})
    if section == "region":
        d.update({"layout": store.get("input")["layout"], "variant": ""})
    if section == "compat":
        d.update(store.get("compat"))
    return d

def act(section, a, x):
    s = S.get(section)
    if section == "wifi":
        if a == "toggle": s["on"] = bool(x.get("on"))
        if a == "open_share":
            import system; system.share_uri(x.get("address", ""), x.get("kind", "smb"))
        if a == "connect":
            for n in s["networks"]:
                n["connected"] = n["ssid"] == x["ssid"]
                n["saved"] = n["saved"] or n["connected"]
        s["online"] = s["on"] and any(n.get("connected") for n in s["networks"])   # so previews can be offline too
    elif section == "bluetooth":
        if a == "toggle": s["on"] = bool(x.get("on"))
        for d in s["devices"]:
            if d["mac"] == x.get("mac"):
                if a == "connect": d.update(paired=True, connected=True)
                if a == "disconnect": d["connected"] = False
                if a == "forget": s["devices"].remove(d)
    elif section == "sound":
        key = "in_" if x.get("input") else ""
        if a == "volume": s[key + "volume"] = float(x["value"])
        if a == "startup": s["startup"] = bool(x.get("on"))
        if a == "mute": s[key + "muted"] = not s[key + "muted"] if "on" not in x else bool(x["on"])
        for p in s["apps"]:
            if p["ids"] == x.get("ids"):
                if a == "app_volume": p.update(volume=float(x["value"]), muted=False)
                if a == "app_mute": p["muted"] = bool(x.get("on"))
        if a == "default":
            for d in s["outputs"] + s["inputs"]:
                if d["id"] == x["id"]: d["default"] = True
    elif section == "display":
        if a == "brightness": s["brightness"] = int(x["value"])
        if a == "night_light": store.update("display", {k: x[k] for k in x if k.startswith("night") or k == "tone"}); s.update({k: x[k] for k in x if k.startswith("night") or k == "tone"})
        if a == "apply":
            for o in s["outputs"]:
                if o["name"] == x["name"]:
                    if x.get("scale"): o["scale"] = float(x["scale"])
                    if x.get("mode"):
                        for m in o["modes"]: m["current"] = f'{m["w"]}x{m["h"]}' in x["mode"]
    elif section == "power":
        if a == "profile": s["profile"] = x["value"]
        if a == "settings": store.update("power", {k: v for k, v in x.items() if k in store.DEFAULTS["power"]})
    elif section == "time":
        if a == "timezone": s["timezone"] = x["value"]
        if a == "ntp": s["ntp"] = bool(x["on"])
        if a == "clock": store.update("look", {k: x[k] for k in ("clock_24h", "show_seconds") if k in x})
    elif section == "region":
        if a == "language": s["language"] = x["value"]
        if a == "layout": store.update("input", {"layout": x["value"]})
    elif section == "input":
        store.update("input", {k: v for k, v in x.items() if k in store.DEFAULTS["input"]})
    elif section == "users":
        if a == "add": s["users"].append({"name": x["name"], "full": x.get("full") or x["name"], "admin": bool(x.get("admin")), "me": False, "avatar": False})
        if a == "delete": s["users"] = [u for u in s["users"] if u["name"] != x["name"]]
        if a == "admin":
            for u in s["users"]:
                if u["name"] == x["name"]: u["admin"] = bool(x["on"])
    elif section == "about":
        if a == "rename": s["name"] = x["value"]
    elif section == "compat":
        if a == "install_wine": s["wine"] = True
        if a == "remove_wine": s["wine"] = False
        if a == "settings": store.update("compat", {"ask_every_time": bool(x.get("ask_every_time"))})
    elif section == "notifications" and a == "set":
        s.update(store.update("notifications", {k: x[k] for k in ("history", "quiet_sharing", "history_skip") if k in x}))
    elif section == "notifications":
        s["dnd"] = bool(x.get("on")); store.update("notifications", {"dnd": s["dnd"]})
    elif section == "printers":
        if a == "test": s["jobs"].append({"id": f"{x['id']}-{len(s['jobs']) + 1}", "printer": x["id"].replace("_", " ")})
        if a == "choose":
            for pr in s["printers"]: pr["chosen"] = pr["id"] == x["id"]
        if a == "cancel": s["jobs"] = [j for j in s["jobs"] if j["id"] != x["id"]]
    elif section == "defaults":
        s["current"][x["kind"]] = x["app"]
    store.broadcast({"type": "status"})
    return get(section)

def status():
    w = S["wifi"]
    net = next((n for n in w["networks"] if n["connected"]), None)
    return {"net": {"type": "wifi", "name": net["ssid"], "signal": net["signal"], "wifi_on": w["on"]} if net and w["on"] else {"wifi_on": w["on"]},
            "bt": S["bluetooth"]["on"], "volume": S["sound"]["volume"], "muted": S["sound"]["muted"],
            "battery": S["power"]["batteries"][0], "dnd": S["notifications"]["dnd"], "brightness": S["display"]["brightness"]}

def shortcuts():
    return session.shortcuts_list()
