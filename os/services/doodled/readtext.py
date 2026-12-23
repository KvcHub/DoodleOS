"""Copy text from a picture (Super + Shift + O): drag over any words on the screen, also in photos and videos, and they're copied.
Tesseract reads them, on this computer. The picture is never saved."""
import re
import subprocess
from pathlib import Path

import capture
import store
import system

DATA = Path("/usr/share/tesseract-ocr/5/tessdata")
# the system's language -> tesseract's name for it, with the name people know
LANGS = {"en": ("eng", "English"), "de": ("deu", "German"), "fr": ("fra", "French"), "es": ("spa", "Spanish"), "it": ("ita", "Italian"), "pt": ("por", "Portuguese"), "tr": ("tur", "Turkish"), "nl": ("nld", "Dutch"), "pl": ("pol", "Polish"),
         "sv": ("swe", "Swedish"), "da": ("dan", "Danish"), "nb": ("nor", "Norwegian"), "fi": ("fin", "Finnish"), "cs": ("ces", "Czech"), "hu": ("hun", "Hungarian"), "ro": ("ron", "Romanian"), "ru": ("rus", "Russian"), "uk": ("ukr", "Ukrainian"),
         "el": ("ell", "Greek"), "ar": ("ara", "Arabic"), "he": ("heb", "Hebrew"), "hi": ("hin", "Hindi"), "ja": ("jpn", "Japanese"), "ko": ("kor", "Korean"), "zh": ("chi-sim", "Chinese (simplified)"), "zt": ("chi-tra", "Chinese (traditional)"), "vi": ("vie", "Vietnamese"), "id": ("ind", "Indonesian")}

def installed():
    if store.DEV:
        return ["eng"]
    return sorted(p.stem for p in DATA.glob("*.traineddata") if p.stem not in ("osd", "equ"))

def _use():
    """English and the languages that were chosen (else the system's own). More languages make it slower and less sure."""
    import os
    have = installed()
    want = [l.replace("-", "_") for l in store.get("ocr")["languages"]] or [LANGS.get(os.environ.get("LANG", "en")[:2], ("eng",))[0].replace("-", "_")]
    out = [l for l in want if l in have]
    return "+".join(out + (["eng"] if "eng" in have and "eng" not in out else [])) or "eng"

def prepare(ppm):
    """A grey picture with dark letters on a light ground and a border: what the reader likes best."""
    import numpy as np
    m = re.match(rb"P6\s+(\d+)\s+(\d+)\s+255\s", ppm)
    if not m:
        raise ValueError("The picture couldn't be read.")
    w, h = int(m[1]), int(m[2])
    a = np.frombuffer(ppm, np.uint8, w * h * 3, m.end()).reshape(h, w, 3).astype(np.float32) @ np.array([0.299, 0.587, 0.114], np.float32)
    lo, hi = np.percentile(a, 1), np.percentile(a, 99)
    a = np.clip((a - lo) * 255 / max(hi - lo, 12), 0, 255)
    if np.median(a) < 115:                                     # light letters on dark
        a = 255 - a
    a = np.pad(a, 16, constant_values=float(np.median(a))).astype(np.uint8)
    return b"P5 %d %d 255\n" % (a.shape[1], a.shape[0]) + a.tobytes()

def tidy(t):
    t = t.replace("\x0c", "").replace("\r", "")
    t = re.sub(r"[ \t]+\n", "\n", re.sub(r"[ \t]{2,}", " ", t))
    t = re.sub(r"(?<=\w)[-­]\n(?=[a-z])", "", t)            # a word that was split at the end of the line
    return re.sub(r"\n{3,}", "\n\n", t).strip()

def read(b):
    """{"rect": [x, y, w, h]} on the screen -> the words, copied."""
    if store.DEV:
        return {"text": "Lemon cake\n200 g flour\n3 eggs\nthe juice of 2 lemons", "copied": True}
    if not Path("/usr/bin/tesseract").exists():
        raise ValueError("The part that reads text isn't installed. Get the newest update in Settings › Software Update.")
    geo = capture._rect({"mode": "area", "rect": b.get("rect")})
    import time
    time.sleep(0.25)                                         # the toolbar goes away first
    w, h = (int(v) for v in geo.split(" ")[1].split("x"))
    scale = "3" if w * h < 400_000 else "2" if w * h < 2_500_000 else "1"
    r = subprocess.run(["grim", "-t", "ppm", "-s", scale, "-g", geo, "-"], capture_output=True, timeout=20, check=False)
    if r.returncode:
        raise ValueError("The screen couldn't be read.")
    lines = h / 22
    t = subprocess.run(["tesseract", "-", "-", "-l", _use(), "--psm", "7" if lines < 1.6 else "6" if lines < 4 else "3", "--oem", "1"], input=prepare(r.stdout), capture_output=True, timeout=90, check=False, env={"OMP_THREAD_LIMIT": "4", "PATH": "/usr/bin:/bin"})
    text = tidy(t.stdout.decode("utf-8", "replace"))
    if text:
        subprocess.run(["wl-copy"], input=text.encode(), timeout=5, check=False)
    return {"text": text, "copied": bool(text)}

def state(_q=None):
    have = installed()
    return {"languages": [{"id": t, "name": n, "installed": t.replace("-", "_") in have} for t, n in LANGS.values()], "chosen": store.get("ocr")["languages"], "using": _use()}

def act(a, b):
    i = str(b.get("id", ""))
    if a != "language" or i not in [t for t, _n in LANGS.values()]:
        raise ValueError("unknown language")
    ch = [x for x in store.get("ocr")["languages"] if x != i]
    if b.get("on"):
        if i.replace("-", "_") not in installed() and not store.DEV:
            system.admin("ocr-language", i)
        ch.append(i)
    store.update("ocr", {"languages": ch[-3:]})
    return state()

SECTION = {"ocr": (state, act)}
POST = {"readtext": read}
