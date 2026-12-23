"""What the assistant remembers about you: short notes that you asked it to keep ("remember that my sister is called Mia").

They stay in one file on this computer. You see every one of them in Settings › AI, change it or throw it away there. Nothing is
remembered by itself: the AI has to ask with a card, like for everything else it changes."""
import json
import os
import re
import threading
import time
import uuid

import store

MOST, LONGEST = 100, 300
_lock = threading.Lock()

def _file():
    return store.DATA / "memory.json"

def notes():
    try:
        d = json.loads(_file().read_text())
        return [n for n in d if isinstance(n, dict) and n.get("text")]
    except (OSError, ValueError, TypeError):
        return []

def _save(ns):
    store.DATA.mkdir(parents=True, exist_ok=True)
    tmp = _file().with_suffix(".tmp")
    with os.fdopen(os.open(tmp, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "w") as f:
        json.dump(ns, f, ensure_ascii=False, indent=1)
    os.replace(tmp, _file())

def add(text):
    text = " ".join(str(text).split())[:LONGEST]
    if len(text) < 2:
        raise ValueError("What should I remember?")
    if re.search(r"\b(password|passwort|parola|pin code|cvv|credit card)\b", text, re.I) and re.search(r"\d|:", text):
        raise ValueError("Passwords and card numbers don't belong here. The Passwords app keeps them locked.")
    with _lock:
        ns = notes()
        if any(n["text"].lower() == text.lower() for n in ns):
            return text
        if len(ns) >= MOST:
            raise ValueError(f"There's room for {MOST} notes. Remove one in Settings › AI first.")
        _save(ns + [{"id": uuid.uuid4().hex[:12], "text": text, "at": time.time()}])
    store.broadcast({"type": "sys", "section": "memory"})
    return text

def find(text):
    """The notes that fit some words best (for "forget…")."""
    ws = [w for w in re.findall(r"\w+", text.lower()) if len(w) > 2]
    hits = [(sum(w in n["text"].lower() for w in ws), n) for n in notes()]
    best = max((h for h, _ in hits), default=0)
    return [n for h, n in hits if h == best] if best else []

def remove(ids):
    with _lock:
        _save([n for n in notes() if n["id"] not in ids])
    store.broadcast({"type": "sys", "section": "memory"})

def prompt():
    """What the AI is told at the start of a conversation."""
    if not store.get("memory")["on"]:
        return ""
    ns = notes()
    return "\n\nThe person asked you to remember these things about them. Use them only when they matter for the answer:\n" + "\n".join("- " + n["text"] for n in ns) if ns else ""

def state(_q=None):
    return {"on": store.get("memory")["on"], "notes": sorted(notes(), key=lambda n: -n.get("at", 0)), "most": MOST}

def act(a, b):
    if a == "switch":
        store.update("memory", {"on": bool(b.get("on"))})
    elif a == "add":
        add(b.get("text", ""))
    elif a == "remove":
        remove([str(b.get("id"))])
    elif a == "clear":
        with _lock:
            _save([])
    elif a == "edit":
        with _lock:
            t = " ".join(str(b.get("text", "")).split())[:LONGEST]
            _save([{**n, "text": t} if n["id"] == b.get("id") and t else n for n in notes()])
    else:
        raise ValueError("unknown action")
    return state()

SECTION = {"memory": (state, act)}
