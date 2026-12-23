"""Emoji and symbols (Super + .): pick one, and it's typed into the window in front.

The pictures' names come from Unicode (shell/ui/emoji.json). It goes in through the clipboard, and what was copied before comes
back right after."""
import subprocess
import time

import apps
import clip
import store

RECENT = 32

def state(_q=None):
    return store.get("emoji")

def put(b):
    ch = str(b.get("char", ""))
    if not 0 < len(ch) <= 24:
        raise ValueError("Pick one first.")
    name = str(b.get("base") or ch)[:24]
    r = [name] + [x for x in store.get("emoji")["recent"] if x != name]
    store.update("emoji", {"recent": r[:RECENT]})
    if store.DEV:
        store.broadcast({"type": "toast", "text": f"Typed {ch}"})
        return {"ok": True}
    before = next(iter(clip.items()), None)
    # marked like a password manager's copies: it doesn't push anything out of the clipboard history
    p = subprocess.Popen(["wl-copy", "--type", "text/plain;charset=utf-8"], stdin=subprocess.PIPE)
    p.communicate(ch.encode(), timeout=5)
    time.sleep(0.3)                                          # the panel closes, the app gets the keyboard back
    front = apps.front() or {}
    if front.get("app_id") in ("foot", "footclient"):
        return {"ok": True, "copied": True}                  # a terminal pastes with other keys: it's on the clipboard
    apps.window_cmd("press", "v")
    if before and not b.get("keep"):
        time.sleep(0.5)
        try:
            clip.use(before["id"])
            first = next(iter(clip.items()), None)
            if first and first.get("text") == ch:
                clip.delete(first["id"])
        except (KeyError, OSError, subprocess.SubprocessError):
            pass
    return {"ok": True}

def settings(b):
    t = int(b.get("tone", 0))
    return store.update("emoji", {"tone": t if 0 <= t <= 5 else 0})

GET = {"emoji": state}
POST = {"emoji": put, "emoji/settings": settings}
