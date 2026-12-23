"""Settings › About › "Check this computer": does everything in this machine work with DoodleOS?

It looks at what the kernel found, what has no driver and what asked for firmware that isn't there, and says it in plain
words. The report has no names, serial numbers or addresses in it, so it can go on the compatibility page as it is."""
import glob
import os
import platform
import re
import shutil
import subprocess
from pathlib import Path

import store

ISSUES = "https://github.com/KvcHub/DoodleOS/issues/new"

def _run(*a, timeout=15):
    try:
        return subprocess.run(a, capture_output=True, text=True, timeout=timeout, env={**os.environ, "LC_ALL": "C"}).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""

def _rd(p):
    try:
        return Path(p).read_text(errors="replace").strip("\0\n ")
    except OSError:
        return ""

def pci():
    """[{what, name, driver}] from `lspci -k -nn` (bridges and other parts nobody has to care about left out)."""
    out, cur = [], None
    for line in _run("lspci", "-k").splitlines():
        m = re.match(r"^\S+ ([^:]+): (.+)$", line)
        if m:
            cur = {"what": m.group(1), "name": re.sub(r"\s*\(rev .*\)$", "", m.group(2)), "driver": None}
            if not re.search(r"bridge|ISA|SMBus|Signal|Communication controller|RAM memory|System peripheral|Serial bus|Host|IOMMU|PIC|Encryption|Performance", cur["what"], re.I):
                out.append(cur)
        elif cur and "Kernel driver in use:" in line:
            cur["driver"] = line.split(":", 1)[1].strip()
    return out

def missing_firmware(log):
    """Firmware files the kernel asked for and didn't get. Optional ones it found another version of don't count."""
    miss = set()
    for line in log.splitlines():
        m = re.search(r"(?:Direct firmware load for|failed to load|firmware: failed to load) ([\w./-]+\.(?:bin|ucode|fw|hcd|sbin|mdt|pnvm|dat))", line, re.I)
        if m:
            miss.add(m.group(1))
    return sorted(f for f in miss if not re.search(r"regulatory|\.pnvm|iwl-debug", f))[:20]

def renderer():
    for a in (("eglinfo", "-B"), ("glxinfo", "-B")):
        m = re.search(r"OpenGL (?:compatibility profile )?renderer(?: string)?:\s*(.+)", _run(*a))
        if m:
            return m.group(1).strip()
    m = re.search(r"deviceName\s*=\s*(.+)", _run("vulkaninfo", "--summary"))
    return m.group(1).strip() if m else ""

def check():
    """[{id, name, state: ok|warn|bad|none, text}] and the computer's model."""
    if store.DEV:
        C = [("start", "Secure Boot", "ok", "On, and DoodleOS starts with it"), ("graphics", "Graphics", "ok", "AMD Radeon 780M"), ("wifi", "Wi-Fi", "ok", "Connected"),
             ("bluetooth", "Bluetooth", "ok", "Ready"), ("sound", "Sound", "ok", "Speakers and microphone found"), ("camera", "Camera", "ok", "Found"),
             ("battery", "Battery", "ok", "94% healthy"), ("sleep", "Sleep", "ok", "Deep sleep works here"), ("printer", "Printer", "none", "None yet"),
             ("firmware", "Firmware", "warn", "1 file is missing: i915/example.bin")]
        return {"model": "ThinkPad T14", "cpu": "AMD Ryzen 7 7840U", "checks": [dict(zip(("id", "name", "state", "text"), c)) for c in C]}
    import av
    import system
    res = []
    add = lambda i, n, s, t: res.append({"id": i, "name": n, "state": s, "text": t})
    devs = pci()
    of = lambda pat: [d for d in devs if re.search(pat, d["what"], re.I)]
    uefi = os.path.isdir("/sys/firmware/efi")
    sb = str((av.security() or {}).get("secure_boot"))
    add("start", "Starting up", "ok", ("Secure Boot is on, and DoodleOS starts with it" if sb in ("on", "True") else "UEFI, with Secure Boot off") if uefi else "Older start-up (BIOS)")

    gpus, r = of(r"VGA|3D|Display"), renderer()
    soft = "llvmpipe" in r.lower() or "software" in r.lower()
    name = gpus[0]["name"] if gpus else r
    if soft:
        add("graphics", "Graphics", "warn", (name or "Unknown") + ": drawn by the processor, so it's slow. The graphics card has no working driver.")
    elif any(not g["driver"] for g in gpus):
        add("graphics", "Graphics", "bad", "No driver for " + next(g["name"] for g in gpus if not g["driver"]))
    else:
        add("graphics", "Graphics", "ok", r or name or "Works")

    w = system.wifi_get()
    wifi_cards = [d for d in of(r"Network controller")]
    if w["available"]:
        add("wifi", "Wi-Fi", "ok", "Connected" if any(n["connected"] for n in w["networks"]) else f"Works ({len(w['networks'])} networks in reach)" if w["networks"] else "Found. No networks in reach.")
    elif wifi_cards:
        add("wifi", "Wi-Fi", "bad", "No driver for " + wifi_cards[0]["name"])
    else:
        add("wifi", "Wi-Fi", "none", "This computer has none")
    wired = of(r"Ethernet")
    if wired:
        bad = next((d for d in wired if not d["driver"]), None)
        add("wired", "Wired network", "bad" if bad else "ok", f"No driver for {bad['name']}" if bad else "Ready")
    bt = system.bt_get()
    add("bluetooth", "Bluetooth", "ok" if bt["available"] else "none", "Ready" if bt["available"] else "None found")

    s = system.sound_get()
    dummy = lambda l: [x for x in l if "dummy" not in (x["name"] or "").lower()]
    outs, ins = dummy(s["outputs"]), dummy(s["inputs"])
    cards = of(r"Audio|Multimedia")
    if outs:
        add("sound", "Sound", "ok" if ins else "warn", f"{outs[0]['name']}" + ("" if ins else ". No microphone found."))
    else:
        add("sound", "Sound", "bad" if cards else "none", "No speakers found" + (f" ({cards[0]['name']})" if cards else ""))
    add("camera", "Camera", "ok" if glob.glob("/dev/video*") else "none", "Found" if glob.glob("/dev/video*") else "None found")

    names = " ".join(_rd(p) for p in glob.glob("/sys/class/input/*/device/name")).lower()
    if "touchpad" in names or "trackpad" in names:
        add("touchpad", "Trackpad", "ok", "Found, with gestures")
    if "touchscreen" in names:
        add("touch", "Touch screen", "ok", "Found")

    import energy
    bats = energy.batteries()
    if bats:
        h = bats[0]["health"]
        add("battery", "Battery", "warn" if h and h < 60 else "ok", f"{h}% healthy" if h else "Found")
    mem = _rd("/sys/power/mem_sleep")
    if "mem" in _rd("/sys/power/state").split():
        add("sleep", "Sleep", "ok", "Deep sleep" if "[deep]" in mem else "Light sleep (the battery drains a little faster)")
    else:
        add("sleep", "Sleep", "none", "This computer can't sleep")
    if glob.glob("/sys/class/backlight/*"):
        add("brightness", "Screen brightness", "ok", "Can be changed")

    pr = system.printers_get()["printers"]
    add("printer", "Printer", "ok" if pr else "none", pr[0]["name"] if pr else "None found yet")

    fw = missing_firmware(_run("journalctl", "-k", "-b", "--no-pager", "-o", "cat", timeout=20))
    add("firmware", "Firmware", "warn" if fw else "ok", f"{len(fw)} file{'s are' if len(fw) > 1 else ' is'} missing: {', '.join(fw[:3])}" if fw else "Nothing missing")
    nodrv = [d for d in devs if not d["driver"] and d["name"] not in " ".join(c["text"] for c in res)]
    if nodrv:
        add("drivers", "Other parts", "warn", "No driver for " + ", ".join(d["name"] for d in nodrv[:3]))
    info = system.about_get()
    vendor = _rd("/sys/class/dmi/id/sys_vendor")
    family = _rd("/sys/class/dmi/id/product_version") if "lenovo" in vendor.lower() else ""
    model = " ".join(x for x in (vendor, family or info["model"]) if x and x.lower() not in ("to be filled by o.e.m.", "system manufacturer", "default string"))
    return {"model": model or info["model"] or "Unknown computer", "cpu": info["cpu"], "checks": res}

def report(d, notes=""):
    import system
    v = "preview" if store.DEV else system.about_get()["version"]
    mark = {"ok": "works", "warn": "works partly", "bad": "doesn't work", "none": "not there"}
    return "\n".join([f"**Computer:** {d['model']}", f"**Processor:** {d['cpu']}", f"**DoodleOS:** {v} ({platform.machine()}, Linux {platform.release()})", "",
                      "| Part | | |", "|:--|:--|:--|", *(f"| {c['name']} | {mark[c['state']]} | {c['text'].replace('|', '/')} |" for c in d["checks"])]
                     + (["", notes.strip()[:2000]] if notes.strip() else []))

def submit(b):
    """Opens the browser with the report filled in. The person reads it and sends it, or doesn't."""
    from urllib.parse import urlencode
    d = check()
    broken = [c["name"] for c in d["checks"] if c["state"] in ("bad", "warn")]
    if b.get("problem") and broken:   # something doesn't work: a bug report that says what, so it can be fixed
        title, labels = f"Not working on {d['model']}: {', '.join(broken)}", "hardware,bug"
    else:
        title, labels = f"Hardware: {d['model']}", "hardware"
    url = ISSUES + "?" + urlencode({"title": title, "labels": labels, "body": report(d, str(b.get("notes", "")))})
    if not store.DEV:
        subprocess.Popen(["xdg-open", url], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return {"ok": True}

def speaker_test(_b=None):
    if not store.DEV and shutil.which("pw-play"):
        for f in ("/usr/share/sounds/alsa/Front_Center.wav", "/usr/share/doodle/sounds/test.wav"):
            if os.path.exists(f):
                subprocess.Popen(["pw-play", f], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                break
    return {"ok": True}

GET = {"hardware": lambda q: (lambda d: {**d, "report": report(d)})(check())}
POST = {"hardware/submit": submit, "hardware/sound": speaker_test}
