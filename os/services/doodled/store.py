"""Settings store and live-event hub shared by all doodled modules."""
import copy
import json
import os
import queue
import threading
from pathlib import Path

HOME = Path(os.environ.get("DOODLE_HOME") or Path.home())
CONF = HOME / ".config" / "doodle"
DATA = HOME / ".local" / "share" / "doodle"
DEV = os.environ.get("DOODLE_DEV") == "1"   # development on a non-DoodleOS machine: no system commands

def is_live() -> bool:
    """True only when running from the live USB / ISO session (not an installed computer)."""
    if DEV:
        return False
    if os.path.isdir("/run/live/medium") or os.path.exists("/run/live/overlay"):
        return True
    try:
        return "boot=live" in Path("/proc/cmdline").read_text().split()
    except OSError:
        return False

DEFAULTS = {
    "look": {"theme": "auto", "text_size": "normal", "high_contrast": False, "reduce_motion": False, "effects": "auto",
             "wallpaper": "glow", "accent": "#F5E636", "clock_24h": False, "show_seconds": False, "dark_when": "fixed", "dark_from": "19:00", "dark_to": "07:00"},
    "dock": {"pinned": ["org.gnome.Nautilus.desktop", "chromium.desktop", "org.gnome.TextEditor.desktop",
                        "doodle-store.desktop", "foot.desktop", "doodle-settings.desktop"],
             "size": 52, "autohide": False, "position": "bottom"},
    "ai": {"enabled": True, "model": None, "vision": True, "idle_unload": 120, "history": True,
           "apps_may_use_ai": True},
    "clipboard": {"enabled": True, "keep": 200, "forget_after_hours": 0, "ignore_secrets": True},
    "power": {"lock_after_min": 5, "screen_off_min": 10, "sleep_after_min": 30, "lock_on_sleep": True},
    "input": {"natural_scroll": True, "tap_to_click": True, "gestures": True, "pointer_speed": 0.0, "repeat_rate": 30,
              "repeat_delay": 400, "layout": "us", "variant": ""},
    "display": {"night_light": False, "night_temp": 4000, "night_when": "fixed", "night_from": "19:00", "night_to": "07:00", "tone": 6500, "outputs": {}},
    "notifications": {"dnd": False, "history": True, "history_skip": [], "quiet_sharing": True},
    "compat": {"ask_every_time": False},
    "antivirus": {"realtime": True},
    "tiling": {"workspaces": 4, "names": [], "gap": 0, "edges": True, "assist": True},
    "corners": {"tl": "none", "tr": "none", "bl": "none", "br": "none"},
    "window_rules": [],
    "capture": {"mode": "area", "sound": "none", "delay": 0, "pointer": False},
    "focus": {"active": None, "until": 0, "auto": None, "modes": [
        {"id": "work", "name": "Work", "icon": "file", "quiet": True, "allow": [], "hide": [], "schedule": None},
        {"id": "gaming", "name": "Gaming", "icon": "game", "quiet": True, "allow": [], "hide": [], "schedule": None}]},
    "low_power": {"on": False, "auto": True, "at": 20},
    "reach": {"on": False, "edge": "right", "allow": False, "in": [], "out": None},
    "widgets": {"on": True, "items": []},
    "weather": {"place": None, "unit": "c"},
    "actions": {"enabled": True, "small_free": False},
    "photos": {"smart": False},
    "files_ai": {"enabled": False, "contents": True, "skip": []},
    "writer": {"language": "English", "apps": {}},
    "voice": {"enabled": True, "language": "auto", "model": None},
    "backup": {"drive": None, "every": "day", "folders": ["Documents", "Pictures", "Music", "Videos", "Desktop", "Downloads"], "last": 0, "keep": 12},
    "phone": {"on": False, "door": False, "notifications": True, "clipboard": True, "files": True, "media": True, "input": True, "messages": True, "photos": True, "control": True, "ai": True, "browse": False, "walk": False, "pickup": True, "away": True, "commands": []},
    "remote_lock": {"on": False, "code": "", "last_at": 0, "active": False, "message": ""},
    "gaming": {"overlay": False, "auto_focus": True, "performance": True},
    "theme": {"icons": "", "current": None, "before": None},
    "access": {"cursor": 24, "reader": False, "zoom": 2.0},
    "developer": {"on": False},
    "crash": {"always": False},
    "palette": {"recent": []},
    "memory": {"on": True},
    "smart": {"folders": []},
    "slideshow": {"on": False, "folder": None, "every": "30min", "shuffle": True},
    "passwords": {"lock_after": 0},
    "nearby": {"on": False},
    "captions": {"source": "computer", "size": "medium", "translate": False, "language": "auto"},
    "camera": {"on": False, "source": "webcam", "device": None, "mirror": True, "zoom": 1.0, "brightness": 0, "contrast": 0, "look": "none", "background": "none", "size": "720p"},
    "ocr": {"languages": []},
    "whatsnew": {"seen": None},
    "emoji": {"recent": [], "tone": 0},
    "setup_done": False,
}

_lock = threading.Lock()
_settings = None

def _merge(d, base):
    out = copy.deepcopy(base)
    for k, v in (d or {}).items():
        out[k] = _merge(v, out[k]) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out

def settings():
    global _settings
    with _lock:
        if _settings is None:
            try:
                _settings = _merge(json.loads((CONF / "settings.json").read_text()), DEFAULTS)
            except (OSError, ValueError):
                _settings = copy.deepcopy(DEFAULTS)
            if not DEV and not is_live():
                pinned = _settings.get("dock", {}).get("pinned")
                if isinstance(pinned, list) and "doodle-installer.desktop" in pinned:
                    _settings["dock"]["pinned"] = [x for x in pinned if x != "doodle-installer.desktop"]
        return copy.deepcopy(_settings)

def reload():
    """Forget the cached settings so the next read comes from disk (used by other processes, e.g. DoodleRunner)."""
    global _settings
    with _lock:
        _settings = None

def get(section):
    return settings().get(section)

def replace(section, values):
    """Like update, but what isn't in values goes back to the default instead of staying."""
    global _settings
    settings()
    with _lock:
        _settings[section] = copy.deepcopy(DEFAULTS.get(section, {}))
    return update(section, values)

def update(section, values):
    """Merge values into a settings section, save atomically, and tell every surface."""
    global _settings
    settings()
    with _lock:
        cur = _settings.get(section)
        _settings[section] = _merge(values, cur) if isinstance(cur, dict) else values
        CONF.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            os.chmod(CONF, 0o700)
        except OSError:
            pass
        tmp = CONF / f"settings.json.tmp.{os.getpid()}"
        with os.fdopen(os.open(tmp, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            f.write(json.dumps(_settings, indent=1))
        os.replace(tmp, CONF / "settings.json")
        new = copy.deepcopy(_settings[section])
    broadcast({"type": "settings", "section": section, "value": new})
    if section == "look":
        import effects
        broadcast({"type": "look", "look": effects.look(new)})
    return new

# ---------- events (Server-Sent Events to every open surface) ----------
_subs = set()
_sub_lock = threading.Lock()

def subscribe():
    q = queue.Queue(maxsize=500)
    with _sub_lock:
        _subs.add(q)
    return q

def unsubscribe(q):
    with _sub_lock:
        _subs.discard(q)

status_soon = None      # doodled sets it: look at the system's status now instead of in a few seconds

def broadcast(event):
    if event == {"type": "status"} and status_soon:
        status_soon()
    data = json.dumps(event)
    with _sub_lock:
        for q in list(_subs):
            try:
                q.put_nowait(data)
            except queue.Full:
                _subs.discard(q)
                q.over = True      # a stuck client: its connection is closed (doodled._events), and it connects again
