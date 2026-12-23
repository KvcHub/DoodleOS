"""Turns settings into the session's config files: labwc (windows, keyboard,
trackpad, shortcuts), GTK appearance, idle/lock timers and night light."""
import os
import re
import signal
import subprocess
import time
from xml.sax.saxutils import escape, quoteattr

import effects
import store

LABWC = store.HOME / ".config" / "labwc"

# Super = the Windows/Command key. Every shortcut is listed in Settings > Keyboard.
SHORTCUTS = [
    ("W-space", "doodlectl spotlight", "Search (Spotlight)"),
    ("C-space", "doodlectl spotlight", None),
    ("W-a", "doodlectl launchpad", "All apps (Launchpad)"),
    ("F4", "doodlectl launchpad", None),
    ("W-v", "doodlectl clipboard", "Clipboard history"),
    ("W-c", "doodlectl control-center", "Control Center"),
    ("W-l", "loginctl lock-session", "Lock screen"),
    ("W-e", "doodlectl open-default files", "Files"),
    ("W-t", "doodlectl open-default terminal", "Terminal"),
    ("W-Return", "doodlectl open-default terminal", None),
    ("W-b", "doodlectl open-default browser", "Web browser"),
    ("W-comma", "doodle-app settings", "Settings"),
    ("W-p", "doodlectl print", "Print"),
    ("W-S-s", "doodlectl capture", "Screenshot or recording (area, window or screen)"),
    ("Print", "doodlectl screenshot screen", "Screenshot of the screen"),
    ("W-S-r", "doodlectl record", "Start or stop a screen recording"),
    ("W-w", "doodlectl writer", "Writing helper for the selected text"),
    ("W-S-space", "doodlectl voice", "Voice control"),
    ("W-A-s", "doodlectl reader", "Screen reader on or off"),
    ("W-z", "doodlectl snap", "Window layouts"),
    ("W-S-p", "doodlectl small", "Small window that stays on top"),
    ("W-Tab", "doodlectl workspaces", "Workspaces"),
    ("W-k", "doodlectl palette", "Commands: everything in one list"),
    ("W-n", "doodlectl notifications", "Notifications"),
    ("W-period", "doodlectl emoji", "Emoji and symbols"),
    ("W-S-t", "doodlectl translate", "Translate the selected text"),
    ("W-S-o", "doodlectl read-text", "Copy text from a picture"),
    ("W-S-c", "doodlectl captions", "Live captions on or off"),
    ("W-S-a", "doodlectl ask-screen", "Ask AI about the screen"),
    ("W-d", "doodlectl show-desktop", "Show desktop"),
    ("XF86AudioRaiseVolume", "doodlectl volume up", None),
    ("XF86AudioLowerVolume", "doodlectl volume down", None),
    ("XF86AudioMute", "doodlectl volume mute", None),
    ("XF86AudioMicMute", "doodlectl mic-mute", None),
    ("XF86MonBrightnessUp", "doodlectl brightness up", None),
    ("XF86MonBrightnessDown", "doodlectl brightness down", None),
    ("XF86AudioPlay", "playerctl play-pause", None),
    ("XF86AudioNext", "playerctl next", None),
    ("XF86AudioPrev", "playerctl previous", None),
]
APP_SHORTCUTS = []     # (keys, command) of apps made for DoodleOS: shortcuts.py fills it in
WINDOW_KEYS = [
    ("A-Tab", "NextWindow", {}, "Switch windows"), ("A-S-Tab", "PreviousWindow", {}, None),
    ("A-F4", "Close", {}, "Close window"), ("W-q", "Close", {}, None),
    ("W-m", "Iconify", {}, "Minimize window"), ("W-Up", "ToggleMaximize", {}, "Maximize window"),
    ("W-Left", "SnapToEdge", {"direction": "left"}, "Window to left half"),
    ("W-Right", "SnapToEdge", {"direction": "right"}, "Window to right half"),
    ("W-Down", "UnSnap", {}, "Window back to its size"),
    ("W-A-Left", "SnapToRegion", {"region": "top-left"}, "Window to top left quarter"),
    ("W-A-Up", "SnapToRegion", {"region": "top-right"}, "Window to top right quarter"),
    ("W-A-Down", "SnapToRegion", {"region": "bottom-left"}, "Window to bottom left quarter"),
    ("W-A-Right", "SnapToRegion", {"region": "bottom-right"}, "Window to bottom right quarter"),
    ("W-C-Left", "GoToDesktop", {"to": "left", "wrap": "no"}, "Workspace to the left"),
    ("W-C-Right", "GoToDesktop", {"to": "right", "wrap": "no"}, "Workspace to the right"),
    ("W-C-S-Left", "SendToDesktop", {"to": "left", "wrap": "no"}, "Move window one workspace left"),
    ("W-C-S-Right", "SendToDesktop", {"to": "right", "wrap": "no"}, "Move window one workspace right"),
    *[(f"W-{n}", "GoToDesktop", {"to": str(n)}, "Workspaces 1 to 9" if n == 1 else None) for n in range(1, 10)],
    ("W-f", "ToggleFullscreen", {}, "Full screen"),
    ("W-plus", "ZoomIn", {}, "Zoom in (magnifier)"), ("W-minus", "ZoomOut", {}, "Zoom out"),
]

# Places a window can snap to: Super + Z shows them, and dragging a window with Shift held drops it into one.
REGIONS = {
    "left": (0, 0, 50, 100), "right": (50, 0, 50, 100),
    "top-left": (0, 0, 50, 50), "top-right": (50, 0, 50, 50), "bottom-left": (0, 50, 50, 50), "bottom-right": (50, 50, 50, 50),
    "third-left": (0, 0, 33, 100), "third-middle": (33, 0, 34, 100), "third-right": (67, 0, 33, 100),
    "wide-left": (0, 0, 67, 100), "wide-right": (33, 0, 67, 100), "top": (0, 0, 100, 50), "bottom": (0, 50, 100, 50), "middle": (15, 8, 70, 84),
}
# labwc has no way to be told what to do from outside, except keys. doodled presses these (doodle-windows, a virtual
# keyboard) when somebody clicks a layout or moves a window to a workspace. Nobody has to know them.
_HIDDEN = "abcdefghijklmnopqrstuvwxyz"
HIDDEN_KEYS = {cmd: f"W-C-A-{k}" for cmd, k in zip(
    [*(f"snap:{r}" for r in REGIONS), *(f"send:{n}" for n in range(1, 10)), "corner:start", "corner:end"], _HIDDEN)}
HIDDEN_KEYS.update({"small:on": "W-C-A-S-a", "small:off": "W-C-A-S-b", "small:fit": "W-C-A-S-d", "small:back": "W-C-A-S-e", "keep:top": "W-C-A-S-c"})      # the letters ran out: these have Shift too
HIDDEN_KEYS.update({"screen2:add": "W-C-A-S-f", "screen2:remove": "W-C-A-S-g"})     # Second Screen: an extra screen that only a tablet shows
SCREEN2 = "DOODLE-2"
VIDEO = ("Picture in picture", "Picture-in-Picture")          # what browsers call their small video window
SMALL = (72, 68, 27, 30)          # where the small window goes, in percent

# labwc shows a window that's on top everywhere, but clicking it jumps to the workspace it came from. One that is also on
# every workspace doesn't do that. The catch: labwc takes "on top" away from those each time the workspace changes, so
# doodled gives it back then (desk.workspace_changed, "keep:top"). One toggle for one change, always in pairs.
TOP = '<action name="ToggleAlwaysOnTop"/><action name="ToggleOmnipresent"/>'

def top_ids():
    return [i for r in store.get("window_rules") if r.get("top") for i in r.get("ids", [])]

def _hidden_xml():
    out = []
    for cmd, key in HIDDEN_KEYS.items():
        kind, _, v = cmd.partition(":")
        if kind == "small":
            place = '<action name="SnapToRegion" region="small"/>' if v in ("on", "fit") else '<action name="UnSnap"/>'
            out.append(f'    <keybind key="{key}">{place}{TOP if v in ("on", "off") else ""}</keybind>')
            continue
        if kind == "screen2":
            out.append(f'    <keybind key="{key}"><action name="{'VirtualOutputAdd' if v == 'add' else 'VirtualOutputRemove'}" output_name="{SCREEN2}"/></keybind>')
            continue
        if kind == "keep":
            q = ['tiled_region="small"', *(f'title="{t}"' for t in VIDEO), *(f"identifier={quoteattr(str(i))}" for i in top_ids())]
            out.append(f'    <keybind key="{key}"><action name="ForEach">{"".join(f'<query omnipresent="yes" {x}/>' for x in q)}<then><action name="ToggleAlwaysOnTop"/></then></action></keybind>')
            continue
        act = {"snap": f'name="SnapToRegion" region="{v}"', "send": f'name="SendToDesktop" to="{v}" follow="no"',
               "corner": 'name="WarpCursor" to="window" x="0" y="0"' if v == "start" else 'name="WarpCursor" to="window" x="-1" y="-1"'}[kind]
        out.append(f'    <keybind key="{key}"><action {act}/></keybind>')
    return "\n".join(out)

def _rules_xml():
    """Settings › Window Rules. And the small video window of browsers always stays on top."""
    out = [f'    <windowRule title="{t}">{TOP}</windowRule>' for t in VIDEO]
    for r in store.get("window_rules"):
        acts = [TOP] if r.get("top") else ['<action name="ToggleOmnipresent"/>'] if r.get("all") else []        # before the workspace, see TOP
        if r.get("ws"):
            acts.append(f'<action name="SendToDesktop" to="{int(r["ws"])}" follow="yes"/>')
        if r.get("bar") is False:
            acts.append('<action name="SetDecorations" decorations="none"/>')
        if r.get("place") == "max":
            acts.append('<action name="Maximize"/>')
        elif r.get("place") == "full":
            acts.append('<action name="ToggleFullscreen"/>')
        elif r.get("place") in REGIONS:
            acts.append(f'<action name="SnapToRegion" region="{r["place"]}"/>')
        out += [f'    <windowRule identifier={quoteattr(str(i))}>{"".join(acts)}</windowRule>' for i in r.get("ids", []) if acts]
    return "\n".join(out)

VOICE = "/usr/lib/doodle/whisper/whisper-cli"     # voice control's engine, a package of its own: no engine, no promises

def shortcuts_list():
    names = {"W": "Super", "A": "Alt", "C": "Ctrl", "S": "Shift", "comma": ",", "period": ".", "Return": "Enter", "plus": "+", "minus": "−",
             "Left": "←", "Right": "→", "Up": "↑", "Down": "↓", "Print": "Print Screen"}
    pretty = lambda k: "Super + 1 … 9" if k == "W-1" else " + ".join(names.get(x, x[:1].upper() + x[1:]) for x in k.split("-"))
    return [{"keys": pretty(k), "what": d} for k, _, d in SHORTCUTS if d and (d != "Voice control" or os.path.exists(VOICE))] + \
           [{"keys": pretty(k), "what": d} for k, _, _, d in WINDOW_KEYS if d]

def dark_now():
    t = store.get("look")["theme"]
    if t in ("light", "dark"):
        return t == "dark"
    import daylight
    return daylight.is_dark(store.get("look"), place())          # "auto": light during the day, dark at night

def rc_xml():
    inp = store.get("input")
    yn = lambda b: "yes" if b else "no"
    keys = "\n".join(f'    <keybind key="{k}"><action name="Execute" command={quoteattr(c)}/></keybind>' for k, c in [(k, c) for k, c, _ in SHORTCUTS] + APP_SHORTCUTS)
    til = store.get("tiling")
    def then(a, args):
        """After a snap with the keys: offer the other windows for the rest of the screen (desk.py)."""
        place = args.get("direction") or args.get("region")
        return f'<action name="Execute" command="doodlectl assist {place}"/>' if til.get("assist", True) and a.startswith("SnapTo") else ""
    wkeys = "\n".join(f'    <keybind key="{k}"><action name="{a}"' + "".join(f' {n}="{v}"' for n, v in args.items()) + f"/>{then(a, args)}</keybind>"
                      for k, a, args, _ in WINDOW_KEYS)
    theme = "DoodleOS-Dark" if dark_now() else "DoodleOS-Light"
    count = max(1, min(int(til["workspaces"]), 9))
    names = "".join(f"<name>{escape(str((til['names'] + [''] * 9)[i])[:24] or f'Workspace {i + 1}')}</name>" for i in range(count))
    regions = "".join(f'<region name="{n}" x="{x}%" y="{y}%" width="{w}%" height="{h}%"/>' for n, (x, y, w, h) in [*REGIONS.items(), ("small", SMALL)])
    return f"""<?xml version="1.0"?>
<!-- Generated by DoodleOS Settings. Changes made here are overwritten. -->
<labwc_config>
  <core><gap>{max(0, min(int(til["gap"]), 32))}</gap><reuseOutputMode>yes</reuseOutputMode></core>
  <placement><policy>cascade</policy></placement>
  <animations><duration>{effects.move_ms()}</duration></animations>
  <gestures><enabled>{yn(inp.get('gestures', True))}</enabled><command>doodlectl gesture</command></gestures>
  <theme>
    <name>{theme}</name>
    <icon>Adwaita</icon>
    <cornerRadius>12</cornerRadius>
    <dropShadows>{yn(effects.get()['level'] == 'full')}</dropShadows>
    <titlebar><layout>icon:iconify,max,close</layout><showTitle>yes</showTitle></titlebar>
    <font place="ActiveWindow"><name>Inter</name><size>10</size><weight>bold</weight></font>
    <font place="InactiveWindow"><name>Inter</name><size>10</size><weight>normal</weight></font>
    <font place="MenuItem"><name>Inter</name><size>10</size></font>
    <font place="OnScreenDisplay"><name>Inter</name><size>10</size></font>
  </theme>
  <windowSwitcher show="yes" preview="yes" outlines="yes">
    <fields><field content="identifier" width="25%"/><field content="title" width="75%"/></fields>
  </windowSwitcher>
  <snapping><range>{12 if til["edges"] else 0}</range><overlay enabled="yes"/><topMaximize>yes</topMaximize></snapping>
  <regions>{regions}</regions>
  <windowRules>
{_rules_xml()}
  </windowRules>
  <desktops><popupTime>700</popupTime><names>{names}</names></desktops>
  <resistance><screenEdgeStrength>16</screenEdgeStrength></resistance>
  <focus><followMouse>no</followMouse><raiseOnFocus>no</raiseOnFocus></focus>
  <keyboard>
    <numlock>on</numlock>
    <repeatRate>{int(inp["repeat_rate"])}</repeatRate>
    <repeatDelay>{int(inp["repeat_delay"])}</repeatDelay>
{keys}
{wkeys}
{_hidden_xml()}
  </keyboard>
  <mouse><default/></mouse>
  <libinput>
    <device category="touchpad">
      <naturalScroll>{yn(inp["natural_scroll"])}</naturalScroll>
      <tap>{yn(inp["tap_to_click"])}</tap>
      <tapButtonMap>lrm</tapButtonMap>
      <middleEmulation>yes</middleEmulation>
      <disableWhileTyping>yes</disableWhileTyping>
      <pointerSpeed>{float(inp["pointer_speed"]):.2f}</pointerSpeed>
    </device>
    <device category="default">
      <pointerSpeed>{float(inp["pointer_speed"]):.2f}</pointerSpeed>
    </device>
  </libinput>
  <menu><ignoreButtonReleasePeriod>250</ignoreButtonReleasePeriod></menu>
</labwc_config>
"""

def environment():
    inp = store.get("input")
    return "\n".join([
        f"XKB_DEFAULT_LAYOUT={inp['layout']}", f"XKB_DEFAULT_VARIANT={inp['variant']}",
        "XKB_DEFAULT_OPTIONS=compose:ralt", "XCURSOR_THEME=Adwaita", f"XCURSOR_SIZE={int(store.get('access')['cursor'])}",
        "XDG_CURRENT_DESKTOP=DoodleOS:wlroots", "XDG_SESSION_DESKTOP=doodleos",
        "MOZ_ENABLE_WAYLAND=1", "QT_QPA_PLATFORM=wayland;xcb", "GDK_BACKEND=wayland,x11",
        "SDL_VIDEODRIVER=wayland,x11", "ELECTRON_OZONE_PLATFORM_HINT=auto", "_JAVA_AWT_WM_NONREPARENTING=1", ""])

def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text)
    os.replace(tmp, path)

def labwc():
    """Write labwc config from settings and tell the running compositor to reload it."""
    if store.DEV:
        return
    _write(LABWC / "rc.xml", rc_xml())
    _write(LABWC / "environment", environment())
    pid = os.environ.get("LABWC_PID")
    if pid and pid.isdigit():
        try:
            os.kill(int(pid), signal.SIGHUP)
        except OSError:
            pass

def _q(*args):
    try:
        subprocess.run(args, capture_output=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        pass

GNOME = {"yellow": (48, 0.9), "orange": (28, 0.9), "red": (4, 0.8), "pink": (335, 0.6), "purple": (285, 0.5), "blue": (214, 0.75), "teal": (190, 0.6), "green": (120, 0.4)}

def gnome_accent(c):
    """Apps made for GNOME only know nine names for colours: the nearest one."""
    import colorsys
    h, _l, s = colorsys.rgb_to_hls(*(int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)))
    if s < 0.35:
        return "slate" if abs(h * 360 - 45) > 40 else "yellow"
    return min(GNOME, key=lambda n: min(abs(GNOME[n][0] - h * 360), 360 - abs(GNOME[n][0] - h * 360)))

def look():
    """Apply appearance to GTK/libadwaita apps and window decorations."""
    if store.DEV:
        return
    lk = store.get("look")
    dark = dark_now()
    _q("gsettings", "set", "org.gnome.desktop.interface", "color-scheme", "prefer-dark" if dark else "prefer-light")
    _q("gsettings", "set", "org.gnome.desktop.interface", "gtk-theme", "Adwaita-dark" if dark else "Adwaita")
    _q("gsettings", "set", "org.gnome.desktop.interface", "accent-color", gnome_accent(lk["accent"]))
    a = lk["accent"]
    _write(LABWC / "themerc-override", f"menu.items.active.bg.color: {a}\nsnapping.overlay.region.bg.color: {a}55\nsnapping.overlay.edge.bg.color: {a}55\n"
                                       f"snapping.overlay.region.border.color: {a}\nsnapping.overlay.edge.border.color: {a}\n")
    _q("gsettings", "set", "org.gnome.desktop.interface", "text-scaling-factor", "1.15" if lk["text_size"] == "large" else "1.0")
    _q("gsettings", "set", "org.gnome.desktop.interface", "enable-animations", "false" if lk["reduce_motion"] else "true")
    _q("gsettings", "set", "org.gnome.desktop.interface", "font-name", "Inter 10")
    _q("gsettings", "set", "org.gnome.desktop.a11y.interface", "high-contrast", "true" if lk["high_contrast"] else "false")
    _q("makoctl", "mode", "-a" if dark else "-r", "dark")
    labwc()

def idle():
    if not store.DEV:
        _q("systemctl", "--user", "restart", "doodle-idle.service")

def night_light():
    if store.DEV:
        return
    args = night_args(store.get("display"))
    _write(store.CONF / "nightlight.env", f'ARGS="{args or ""}"\n')
    _q("systemctl", "--user", "restart" if args else "stop", "doodle-nightlight.service")

TONES = {"warmer": 5200, "standard": 6500, "cooler": 7600}       # Settings › Displays › Colour tone, for the whole day

def place():
    """Roughly where this is, for the sunset: the weather's place, or else the time zone's own city (a file on this computer)."""
    p = store.get("weather").get("place")
    if p and "lat" in p:
        return float(p["lat"]), float(p["lon"])
    try:
        tz = os.path.realpath("/etc/localtime").split("zoneinfo/")[1]
        for line in open("/usr/share/zoneinfo/zone1970.tab", encoding="utf-8"):
            f = line.rstrip("\n").split("\t")
            if len(f) > 2 and f[2] == tz:
                m = re.match(r"([+-])(\d{2})(\d{2})(?:\d{2})?([+-])(\d{3})(\d{2})", f[1])
                return (int(m[2]) + int(m[3]) / 60) * (-1 if m[1] == "-" else 1), (int(m[5]) + int(m[6]) / 60) * (-1 if m[4] == "-" else 1)
    except (OSError, IndexError, TypeError):
        pass
    return None

def night_args(d):
    """What wlsunset gets, or None when the screen shows its own colours all day."""
    tone = max(3000, min(int(d.get("tone", 6500)), 9000))
    warm = min(max(2000, min(int(d["night_temp"]), 6000)), tone - 1)
    if not d["night_light"]:
        return None if tone == 6500 else f"-T {tone} -t {tone - 1} -S 07:00 -s 19:00"
    if d.get("night_when") == "always":
        return f"-T {warm + 1} -t {warm} -S 07:00 -s 19:00"
    here = place() if d.get("night_when") == "sunset" else None
    if here and abs(here[0]) < 66:                       # nearer the poles the sun may not set at all: the hours count there
        return f"-T {tone} -t {warm} -l {here[0]:.1f} -L {here[1]:.1f}"
    ok = lambda t, other: t if re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(t)) else other
    return f"-T {tone} -t {warm} -S {ok(d.get('night_to'), '07:00')} -s {ok(d.get('night_from'), '19:00')}"

def theme_clock():
    """In 'auto' appearance, switch light/dark at the two times, or with the sun."""
    last = None
    while True:
        cur = dark_now()
        if cur != last:
            if last is not None:
                look()
                store.broadcast({"type": "look", "look": effects.look()})
            last = cur
        time.sleep(20)

def apply_all():
    """Called at login: make the session match the saved settings."""
    look()
    night_light()
    for name, o in (store.get("display").get("outputs") or {}).items():
        args = ["wlr-randr", "--output", name]
        if o.get("enabled") is False:
            args.append("--off")
        else:
            for k, flag in (("mode", "--mode"), ("scale", "--scale"), ("transform", "--transform")):
                if o.get(k):
                    args += [flag, str(o[k])]
            if "x" in o and "y" in o:
                args += ["--pos", f"{int(o['x'])},{int(o['y'])}"]
        _q(*args)
