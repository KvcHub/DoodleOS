"""The writing helper: select text anywhere, press Super + W, and have it fixed, shortened or translated on this computer.

It reads the selected text only when the shortcut is pressed, and asks once for every app ("Let the writing helper read
what you select in Mail?"). The answers are in Settings › AI."""
import subprocess
import time

import apps
import store

TERMINALS = {"foot", "footclient", "org.gnome.Terminal", "org.gnome.Console", "Alacritty", "kitty", "org.wezfurlong.wezterm"}
TASKS = {
    "fix": "Fix the spelling and grammar of this text. Keep its language, tone and layout. Reply with only the corrected text.",
    "shorten": "Make this text shorter and clearer, about half as long. Keep its language and everything important. Reply with only the new text.",
    "friendly": "Rewrite this text so it sounds warm and friendly. Keep its language and meaning. Reply with only the new text.",
    "formal": "Rewrite this text so it sounds polite and professional. Keep its language and meaning. Reply with only the new text.",
    "translate": "Translate this text into {lang}. Reply with only the translation.",
    "summarize": "Summarize this text in a few short bullet points, in its own language.",
    "explain": "Explain this text in simple words.",
    "custom": "Change this text as follows: {how}\nReply with only the new text.",
}
_front = {"id": None, "app": None}

def prompt(b):
    """The whole question for the model."""
    how = str(b.get("how") or "")[:500]
    return TASKS[b["task"]].format(lang=str(b.get("lang") or "English")[:40], how=how) + "\n\n" + str(b.get("prompt", ""))[:24000]

def _paste(*a):
    try:
        r = subprocess.run(["wl-paste", "-n", *a, "-t", "text"], capture_output=True, timeout=2, check=False)
        return r.stdout.decode("utf-8", errors="replace") if r.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""

def _key(win):
    """What the permission is remembered under: the app, not the window."""
    a = win.get("app")
    return a or ("window:" + (win.get("app_id") or "unknown"))[:120]

def _selected(win):
    t = _paste("--primary")
    if not t.strip() and win.get("app_id") not in TERMINALS:
        before = _paste()                       # some apps have no "selected text" to ask for: copy it instead
        apps.window_cmd("press", "c")
        time.sleep(0.35)
        now = _paste()
        t = now if now != before else ""
    return t[:24000]

def _answer(win, key, name):
    return {"text": _selected(win) if not store.DEV else "i think we shoud meet on tuesday, becuase wednesday dont work for me", "app": key, "name": name,
            "can_paste": win.get("app_id") not in TERMINALS, "language": store.get("writer")["language"]}

def open_(b=None):
    """Super + W. And Super + Shift + T: the same, for the translation window."""
    win = next((w for w in apps.windows() if w.get("activated") and not w.get("minimized") and not w.get("system")), None)
    if store.DEV and not win:
        win = {"id": 1, "app": "org.gnome.TextEditor.desktop", "app_id": "org.gnome.TextEditor", "title": "Letter"}
    if not win:
        arg = {"none": True}
    else:
        key = _key(win)
        a = apps.get(win.get("app") or "")
        name = a["name"] if a else (win.get("app_id") or "this app")
        _front.update(id=win.get("id"), app=key, win=win, name=name)
        ok = (store.get("writer")["apps"].get(key) or {}).get("allow")
        arg = _answer(win, key, name) if ok else {"refused": True, "name": name, "app": key} if ok is False else {"ask": True, "name": name, "app": key}
    store.broadcast({"type": "shell", "cmd": "translate" if (b or {}).get("translate") else "writer", "arg": arg})
    return {"ok": True}

def allow(b):
    """The person's answer about one app. Yes gives the text right away."""
    key = str(b.get("app", ""))[:200]
    if not key:
        raise ValueError("Which app?")
    if b.get("forget"):
        a = store.get("writer")["apps"]
        a.pop(key, None)
        store.update("writer", {"apps": None})   # a merge would keep the old entry
        store.update("writer", {"apps": a})
        return {"ok": True}
    name = _front.get("name") if key == _front.get("app") else str(b.get("name", key))[:80]
    store.update("writer", {"apps": {key: {"name": name, "allow": bool(b.get("allow"))}}})
    return _answer(_front["win"], key, name) if b.get("allow") and key == _front.get("app") else {"ok": True}

def paste(b):
    """Puts the new text where the old one is selected (it stays on the clipboard too)."""
    t = str(b.get("text", ""))
    if not t:
        raise ValueError("There is nothing to put in.")
    if store.DEV:
        store.broadcast({"type": "toast", "text": "Put in the text"})
        return {"ok": True}
    subprocess.run(["wl-copy"], input=t.encode(), timeout=5, check=False)
    time.sleep(0.45)                             # the panel closes, the app gets the keyboard back
    apps.window_cmd("press", "v")
    return {"ok": True}

def settings(b):
    v = {}
    if b.get("language"):
        v["language"] = str(b["language"])[:40]
    return store.update("writer", v)

POST = {"writer/open": open_, "writer/allow": allow, "writer/paste": paste, "writer/settings": settings}
