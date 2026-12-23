"""Battery and power: low-power mode, how healthy the battery is, how it went over the last day, and which apps use it.

Linux doesn't measure power per app. What it does know is how much processor time each program took, and how fast the
battery drained meanwhile. Each app gets its share of that. Settings calls it an estimate, because it is one."""
import glob
import json
import os
import re
import threading
import time
from pathlib import Path

import apps
import store

TICK = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100
KEEP = 24 * 3600
_lock = threading.RLock()
_log = {"battery": [], "apps": {}}     # battery: [time, percent, charging]; apps: hour → {name: share of battery used}
_before = {}                            # what low-power mode changed, to put back

def _file():
    return store.DATA / "energy.json"

def _rd(p, default=None):
    try:
        return Path(p).read_text().strip()
    except OSError:
        return default

def _num(p):
    v = _rd(p)
    return int(v) if v and re.fullmatch(r"-?\d+", v) else None

def batteries():
    out = []
    for b in sorted(glob.glob("/sys/class/power_supply/BAT*")):
        full, design = _num(f"{b}/energy_full") or _num(f"{b}/charge_full"), _num(f"{b}/energy_full_design") or _num(f"{b}/charge_full_design")
        now, rate = _num(f"{b}/energy_now") or _num(f"{b}/charge_now"), _num(f"{b}/power_now") or _num(f"{b}/current_now")
        status = _rd(f"{b}/status", "Unknown")
        left = None
        if rate and abs(rate) > 1000 and now is not None and full:
            hours = now / abs(rate) if status == "Discharging" else (full - now) / abs(rate) if status == "Charging" else None
            left = round(hours * 60) if hours is not None and 0 < hours < 60 else None
        watts = abs(_num(f"{b}/power_now") or 0) / 1e6 or None
        if watts is None and _num(f"{b}/current_now") and _num(f"{b}/voltage_now"):
            watts = abs(_num(f"{b}/current_now")) * _num(f"{b}/voltage_now") / 1e12
        out.append({"pct": _num(f"{b}/capacity") or 0, "status": status, "health": min(100, round(100 * full / design)) if full and design else None,
                    "cycles": _num(f"{b}/cycle_count") or None, "minutes": left, "watts": round(watts, 1) if watts else None,
                    "limit": _num(f"{b}/charge_control_end_threshold"), "model": _rd(f"{b}/model_name")})
    return out

# ---------------------------------------------------------------- which app is it?
def _app_of(pid, cgroup, exe_names):
    m = re.search(r"app-flatpak-([\w.-]+?)-\d+\.scope", cgroup)
    if m:
        a = apps.get(m.group(1) + ".desktop")
        return a["name"] if a else m.group(1)
    try:
        exe = os.readlink(f"/proc/{pid}/exe").removesuffix(" (deleted)")
    except OSError:
        return None
    if exe in exe_names:
        return exe_names[exe]
    base = os.path.basename(exe)
    if base == "llama-server":
        return "Built-in AI"
    if base in ("labwc", "Xwayland") or "WebKitWebProcess" in base and "doodle" in cgroup:
        return "Screen and desktop"
    if "doodle" in cgroup or base.startswith("doodle"):
        return "DoodleOS"
    return None

def _cpu_times():
    names = {a["bin"]: a["name"] for a in apps.all_apps() if a.get("bin")}
    out = {}
    uid = os.getuid()
    parent = {}
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            if os.stat(f"/proc/{d}").st_uid != uid:
                continue
            with open(f"/proc/{d}/stat") as f:
                s = f.read()
            rest = s[s.rindex(")") + 2:].split()
            with open(f"/proc/{d}/cgroup") as f:
                cg = f.read()
        except (OSError, ValueError):
            continue
        parent[d] = rest[1]
        out[d] = [int(rest[11]) + int(rest[12]), _app_of(d, cg, names)]
    for d, v in out.items():                       # helpers belong to the app that started them
        p, hops = parent.get(d), 0
        while not v[1] and p in out and hops < 12:
            v[1], p, hops = out[p][1], parent.get(p), hops + 1
    return out

def _sample(prev, pct_before, bats):
    cur = _cpu_times()
    used = {}
    for pid, (t, name) in cur.items():
        d = t - prev.get(pid, (0, None))[0] if pid in prev else 0
        if d > 0:
            name = name or "Everything else"
            used[name] = used.get(name, 0) + d
    total = sum(used.values())
    b = bats[0] if bats else None
    if b:
        with _lock:
            _log["battery"].append([int(time.time()), b["pct"], b["status"] == "Charging"])
            if total and b["status"] == "Discharging":
                drop = max(0.0, pct_before - b["pct"]) if pct_before is not None else 0
                weight = drop or 0.02                # between two whole percents something is still used
                hour = str(int(time.time() // 3600))
                h = _log["apps"].setdefault(hour, {})
                for n, d in used.items():
                    h[n] = round(h.get(n, 0) + weight * d / total, 4)
            cut = time.time() - KEEP
            _log["battery"] = [x for x in _log["battery"] if x[0] > cut]
            _log["apps"] = {k: v for k, v in _log["apps"].items() if int(k) * 3600 > cut - 3600}
            try:
                store.DATA.mkdir(parents=True, exist_ok=True)
                tmp = _file().with_suffix(".tmp")
                tmp.write_text(json.dumps(_log))
                os.replace(tmp, _file())
            except OSError:
                pass
    return cur, b["pct"] if b else None

def usage():
    """[{name, pct}], the last 24 hours; together they make 100."""
    if store.DEV:
        return [{"name": "Chromium", "pct": 41}, {"name": "Screen and desktop", "pct": 22}, {"name": "Built-in AI", "pct": 17}, {"name": "Files", "pct": 8}, {"name": "Everything else", "pct": 12}]
    tot = {}
    with _lock:
        for h in _log["apps"].values():
            for n, v in h.items():
                tot[n] = tot.get(n, 0) + v
    s = sum(tot.values())
    return [{"name": n, "pct": round(100 * v / s)} for n, v in sorted(tot.items(), key=lambda kv: -kv[1]) if v / s >= 0.01][:12] if s else []

def history():
    if store.DEV:
        now = int(time.time())
        return [[now - (95 - i) * 900, max(8, round(96 - i * 1.4)) if i < 60 else min(83, 12 + (i - 60) * 3), i >= 60] for i in range(96)]
    with _lock:
        b = _log["battery"]
        step = max(1, len(b) // 240)
        return b[::step] + (b[-1:] if len(b) % step else [])

# ---------------------------------------------------------------- low-power mode
def low_power(on, by="you"):
    """Slower processor, dimmer screen, calm animations, and big jobs (file search, backup) wait."""
    import session
    import system
    cur = store.get("low_power")
    if cur["on"] == on:
        return
    store.update("low_power", {"on": on, "by": by if on else None})
    if not store.DEV:
        if on:
            _before.clear()
            _before["profile"] = system.quiet("powerprofilesctl", "get").strip()
            system.quiet("powerprofilesctl", "set", "power-saver")
            bl = system.quiet("brightnessctl", "-m", "-c", "backlight").strip().split(",")
            if len(bl) > 3:
                _before["bright"] = int(bl[3].rstrip("%"))
                if _before["bright"] > 45:
                    system.quiet("brightnessctl", "-q", "-c", "backlight", "set", f"{max(35, _before['bright'] - 25)}%")
        else:
            prof = _before.get("profile") or "balanced"
            system.quiet("powerprofilesctl", "set", "balanced" if prof == "power-saver" else prof)
            if _before.get("bright"):
                system.quiet("brightnessctl", "-q", "-c", "backlight", "set", f"{_before['bright']}%")
            _before.clear()
        session.look()
    store.broadcast({"type": "low-power", "on": on})
    store.broadcast({"type": "status"})

def saving():
    """True while big background jobs should wait: low-power mode, or a game is running."""
    import gaming
    return bool(store.get("low_power")["on"]) or gaming.busy()

def watcher():
    if store.DEV:
        return
    try:
        saved = json.loads(_file().read_text())
        _log.update(battery=list(saved["battery"]), apps=dict(saved["apps"]))
    except (OSError, ValueError, KeyError, TypeError):
        pass
    time.sleep(15)
    try:
        prev = _cpu_times()
    except OSError:
        return
    pct, off_once = None, False
    while True:
        time.sleep(60)
        try:
            bats = batteries()
            prev, pct = _sample(prev, pct, bats)
            if not bats:
                continue
            b, cfg = bats[0], store.get("low_power")
            low = b["status"] == "Discharging" and b["pct"] <= int(cfg["at"])
            if not low:
                off_once = False
            if cfg["auto"] and low and not cfg["on"] and not off_once:
                low_power(True, "battery")
                import capture
                if capture.notify:
                    capture.notify("Low-power mode is on", f"{b['pct']}% left. It turns off again when you plug in.")
            elif cfg["on"] and cfg.get("by") == "battery" and b["status"] in ("Charging", "Full", "Not charging"):
                low_power(False)
            off_once = off_once or (low and not store.get("low_power")["on"])
        except Exception as e:
            print(f"energy: {type(e).__name__}: {e}", flush=True)

def extra():
    """What Settings › Battery & Power shows on top of system.power_get()."""
    tune = "battery" if store.DEV else _rd("/run/doodleos/power-tune")
    return {"low_power": store.get("low_power"), "usage": usage(), "history": history(), "tune": tune}

def act(a, x):
    import system
    if a == "low_power":
        low_power(bool(x.get("on")))
    elif a == "low_power_auto":
        v = {}
        if "auto" in x:
            v["auto"] = bool(x["auto"])
        if x.get("at") in (10, 20, 30, 40):
            v["at"] = x["at"]
        store.update("low_power", v)
    elif a == "power_tune":
        if not store.DEV:
            system.admin("power-tune", "on" if x.get("on") else "off")
    elif a == "charge_limit":
        v = int(x.get("value", 100))
        if v not in (80, 100):
            raise ValueError("Charge to 80 or 100.")
        if not store.DEV:
            system.admin("charge-limit", str(v))
