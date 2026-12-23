"""Live captions (Super + Shift + C): what's said in any video, call or game, as text at the bottom of the screen. For people who
hear badly, loud places, and languages you don't speak (it can put everything into English).

The same engine as voice control (whisper.cpp) listens to what the computer plays, or to the microphone. Nothing is saved: the
sound lives for a few seconds in memory, the words until the captions go away."""
import os
import re
import subprocess
import threading
import time
import wave
from pathlib import Path

import models
import store
import voice

RATE = voice.RATE
LONGEST, PAUSE, STEP = 9.0, 0.55, 1.6                        # a line ends after so many seconds, or at a pause; how often it's read again
_lock = threading.Lock()
_now = {"on": False, "proc": None, "thread": None, "error": ""}

def state(_q=None):
    c = store.get("captions")
    return {**c, "on": _now["on"], "error": _now["error"], "engine": store.DEV or os.path.exists(voice.ENGINE), "ready": store.DEV or bool(voice.model() and os.path.exists(voice.ENGINE)), "size_mb": round(models.extra("voice")["size"] / 1e6), "job": models.extra("voice")["job"]}

def _say(**k):
    store.broadcast({"type": "captions", "on": _now["on"], **k})

def junk(t):
    """Whisper makes things up when there's only music or silence."""
    s = re.sub(r"[\W_]+", " ", t).strip().lower()
    return not s or s in {"you", "thank you", "thanks for watching", "thank you for watching", "bye", "the end", "music", "subtitles by the amara org community", "subs by www zeoranger co uk"} or len(set(s.split())) == 1 and len(s.split()) > 3

def split(raw, rate=RATE):
    """Where the line ends: (bytes up to the pause, is it finished). The quietest place when nobody pauses for long."""
    n = rate // 20 * 2                                       # 50 ms
    lv = [voice._level(raw[i:i + n]) for i in range(0, len(raw) - n + 1, n)]
    if not lv:
        return 0, False
    limit = max(sorted(lv)[len(lv) // 10] * 2.2, 140)
    quiet = 0
    heard = False
    for k, x in enumerate(lv):
        if x > limit:
            heard, quiet = True, 0
        else:
            quiet += 1
            if heard and quiet * 0.05 >= PAUSE and k * 0.05 > 1.2:
                return (k - quiet // 2) * n, True
    if len(lv) * 0.05 >= LONGEST:
        last = range(len(lv) * 2 // 3, len(lv) - 4)
        return min(last, key=lambda i: lv[i] + lv[i + 1]) * n, True
    return len(raw), False

def words(raw, model, cfg):
    w = Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp")) / "doodle" / f"captions-{threading.get_ident()}.wav"
    with wave.open(str(w), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes(raw + b"\0" * max(RATE // 2, int(RATE * 2.2) - len(raw)))
    try:
        r = subprocess.run([voice.ENGINE, "-m", model, "-f", str(w), "-l", cfg["language"] if re.fullmatch(r"[a-z]{2,3}|auto", cfg["language"]) else "auto", "-nt", "-np", "-nf", "-sns", "-ac", "0", *(["-tr"] if cfg["translate"] else []),
                            "-t", str(max(2, min(6, (os.cpu_count() or 4) // 2)))], capture_output=True, text=True, timeout=40, check=False)
    except subprocess.TimeoutExpired:
        return ""
    finally:
        w.unlink(missing_ok=True)
    t = " ".join(re.sub(r"\[[^\]]*\]|\([^)]*\)|\*[^*]*\*|♪", " ", r.stdout).split())
    return "" if junk(t) else t

def _run(p, model):
    buf, lock = bytearray(), threading.Lock()
    def reader():
        while True:
            d = p.stdout.read(RATE // 10 * 2)
            if not d:
                return
            with lock:
                buf.extend(d)
                if len(buf) > RATE * 2 * 40:                 # the computer is too slow for it: skip ahead, don't lag behind
                    del buf[:len(buf) - RATE * 2 * 12]
    threading.Thread(target=reader, daemon=True).start()
    lines, at, empty = [], 0.0, time.time()
    while _now["proc"] is p and p.poll() is None:
        time.sleep(0.15)
        if time.time() - at < STEP:
            continue
        with lock:
            raw = bytes(buf)
        if len(raw) < RATE:
            continue
        if voice._level(raw[-RATE * 4:]) < 30:               # silence: nothing to read, and the old lines go after a while
            with lock:
                del buf[:max(0, len(buf) - RATE)]
            if lines and time.time() - empty > 6:
                lines = []
                _say(lines=[], partial="")
            continue
        end, done = split(raw)
        at = time.time()
        t = words(raw[:end], model, store.get("captions")) if end > RATE // 2 else ""
        if _now["proc"] is not p:
            break
        empty = time.time()
        if done:
            with lock:
                del buf[:end]
            lines = (lines + [t])[-3:] if t else lines
            _say(lines=lines, partial="")
        else:
            _say(lines=lines, partial=t)
    if _now["proc"] is p:
        _now.update(proc=None, on=False, error="The sound couldn't be listened to.")
        _say(lines=[], partial="")

def start():
    if store.DEV:
        _now["on"] = True
        def pretend():
            for t in ("This is what live captions look like.", "Every video, call and game gets them,", "and nothing leaves this computer."):
                if _now["on"]:
                    _say(lines=[t], partial="")
                    time.sleep(2)
        threading.Thread(target=pretend, daemon=True).start()
        _say(lines=[], partial="")
        return
    m = voice.model()
    if not os.path.exists(voice.ENGINE):
        raise ValueError("The part that listens isn't installed. Get the newest update in Settings › Software Update.")
    if not m:
        raise ValueError("The speech model has to be downloaded first. It's in Settings › Accessibility.")
    dev = "@DEFAULT_SOURCE@" if store.get("captions")["source"] == "mic" else "@DEFAULT_MONITOR@"
    with _lock:
        p = subprocess.Popen(["parec", f"--device={dev}", "--rate", str(RATE), "--channels", "1", "--format", "s16le", "--raw", "--latency-msec=100", "--client-name=Live captions"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        _now.update(on=True, proc=p, error="")
        threading.Thread(target=_run, args=(p, m["path"]), daemon=True).start()
    _say(lines=[], partial="")

def stop():
    with _lock:
        p = _now["proc"]
        _now.update(on=False, proc=None)
        if p and p.poll() is None:
            p.terminate()
    _say(lines=[], partial="")

def toggle(b=None):
    on = (b or {}).get("on")
    stop() if (_now["on"] if on is None else not on) else start()
    return state()

def settings(b):
    v = {k: b[k] for k, ok in (("source", ("computer", "mic")), ("size", ("small", "medium", "large")), ("translate", (True, False))) if b.get(k) in ok and k in b}
    if re.fullmatch(r"[a-z]{2,3}|auto", str(b.get("language", ""))):
        v["language"] = b["language"]
    store.update("captions", v)
    if _now["on"] and "source" in v:
        stop()
        start()
    _say()
    return state()

GET = {"captions": state}
POST = {"captions/toggle": toggle, "captions": settings}
