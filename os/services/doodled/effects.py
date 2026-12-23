"""How much the desktop moves and shines. "auto" looks at the computer once: an old one gets the light look by itself, so
windows open at once instead of stuttering. low-power mode and "Reduce motion" turn the movement off too."""
import glob
import os
from pathlib import Path

import store

_seen = None

def slow(cpus=None, mem=None, gpu=None):
    """(True, why) when soft movement would stutter here. A drawing chip counts most: without one the processor paints everything."""
    if gpu is None:
        gpu = bool(glob.glob("/dev/dri/renderD*"))
    if mem is None:
        try:
            mem = int(next(l for l in Path("/proc/meminfo").read_text().splitlines() if l.startswith("MemTotal")).split()[1]) / 1e6
        except (OSError, StopIteration, ValueError, IndexError):
            mem = 8
    cpus = cpus or os.cpu_count() or 4
    if not gpu:
        return True, "This computer has no graphics chip that DoodleOS can use."
    if mem < 3:
        return True, "This computer has little memory."
    if cpus < 3 and mem < 6:
        return True, "This computer has a small processor."
    return False, ""

def get():
    """{"level": "full" or "light", "setting", "why"}"""
    global _seen
    want = store.get("look").get("effects", "auto")
    if want in ("full", "light"):
        return {"level": want, "setting": want, "why": ""}
    if _seen is None:
        _seen = (False, "") if store.DEV else slow()
    return {"level": "light" if _seen[0] else "full", "setting": "auto", "why": _seen[1]}

def look(v=None):
    """The look as the pages get it."""
    import session
    e = get()
    return {**(v or store.get("look")), "dark": session.dark_now(), "light": e["level"] == "light", "light_why": e["why"]}

def move_ms():
    """How long a window takes to open, in milliseconds. 0: at once."""
    if store.get("look")["reduce_motion"] or get()["level"] == "light" or store.get("low_power")["on"]:
        return 0
    return 180
