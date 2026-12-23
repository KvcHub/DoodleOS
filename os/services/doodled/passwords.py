"""The Passwords app: one locked file on this computer, opened with one master password. Nothing goes online.

The file (passwords.vault) is AES-256-GCM; its key comes from the master password through scrypt, which makes guessing slow. While
it's open the key is only in this program's memory. It closes by itself after a while, and when the screen locks or the computer
sleeps. A copied password leaves the clipboard after 30 seconds and never gets into the clipboard history."""
import base64
import csv
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import string
import struct
import subprocess
import threading
import time
import uuid
from urllib.parse import parse_qs, unquote, urlparse

import bio
import clip
import store

N, R, P = 1 << 16, 8, 1                                     # scrypt: 64 MB and about a quarter of a second for every guess
CLEAR = 30
_lock = threading.RLock()
_open = {"key": None, "salt": None, "data": None, "at": 0.0}
_tries = {"n": 0, "until": 0.0}
_copied = {"hash": None}

def _file():
    return store.DATA / "passwords.vault"

def _key(pw, salt, n=N):
    return hashlib.scrypt(pw.encode(), salt=salt, n=n, r=R, p=P, maxmem=200 << 20, dklen=32)

def _aes(key):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    return AESGCM(key)

def _write(key, salt, data):
    nonce = os.urandom(12)
    c = _aes(key).encrypt(nonce, json.dumps(data, ensure_ascii=False).encode(), b"doodle-passwords-1")
    b64 = lambda b: base64.b64encode(b).decode()
    store.DATA.mkdir(parents=True, exist_ok=True)
    f, tmp = _file(), _file().with_suffix(".tmp")
    with os.fdopen(os.open(tmp, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "w") as o:
        json.dump({"v": 1, "kdf": "scrypt", "n": N, "salt": b64(salt), "nonce": b64(nonce), "data": b64(c)}, o)
        o.flush()
        os.fsync(o.fileno())
    if f.exists():
        os.replace(f, f.with_suffix(".before"))              # one step back, in case the disk fails while writing
    os.replace(tmp, f)

def _read(pw):
    d = json.loads(_file().read_text())
    salt, n = base64.b64decode(d["salt"]), int(d["n"])
    if not (1 << 14) <= n <= (1 << 18):
        raise ValueError("The file with your passwords is damaged.")
    key = _key(pw, salt, n)
    from cryptography.exceptions import InvalidTag
    try:
        return key, salt, json.loads(_aes(key).decrypt(base64.b64decode(d["nonce"]), base64.b64decode(d["data"]), b"doodle-passwords-1"))
    except InvalidTag:
        raise ValueError("That isn't the master password.")

def lock(_b=None):
    with _lock:
        was = _open["key"] is not None
        _open.update(key=None, salt=None, data=None)
    if was:
        store.broadcast({"type": "passwords", "unlocked": False})
    return state()

def _need():
    if _open["key"] is None:
        raise ValueError("Passwords is locked.")
    _open["at"] = time.time()
    return _open["data"]

def _save():
    _write(_open["key"], _open["salt"], _open["data"])

# ---------------------------------------------------------------- how good is a password?
COMMON = {"password", "123456", "12345678", "qwerty", "111111", "letmein", "iloveyou", "admin", "welcome", "monkey", "dragon", "abc123", "football", "passwort", "123456789", "1234567890"}

def strength(p):
    """0 (terrible) … 4 (great), from how many tries guessing it would take."""
    if not p:
        return 0
    low = p.lower()
    if low in COMMON or re.sub(r"[\d!.@#$]+$", "", low) in COMMON or len(set(p)) < 4:
        return 0
    size = sum(n for c, n in (("a-z", 26), ("A-Z", 26), ("0-9", 10)) if re.search(f"[{c}]", p)) + (32 if re.search(r"[^a-zA-Z0-9]", p) else 0)
    import math
    runs = sum(abs(ord(a) - ord(b)) <= 1 for a, b in zip(p, p[1:]))       # abcd, 1111
    words = len(re.findall(r"[a-zA-Z]{3,}", p))
    bits = (len(p) - runs * 0.8) * math.log2(size or 1)
    if words >= 4 and len(p) >= 18:
        bits = max(bits * 0.6, 60)
    return 0 if bits < 28 else 1 if bits < 45 else 2 if bits < 60 else 3 if bits < 80 else 4

WORDS = None
def _words():
    global WORDS
    if WORDS is None:
        try:
            from pathlib import Path
            WORDS = (Path(__file__).with_name("words.txt")).read_text().split()
        except OSError:
            WORDS = []
    return WORDS

def generate(b=None):
    b = b or {}
    n = max(8, min(int(b.get("length") or 20), 64))
    if b.get("words") and _words():
        k = max(3, min(int(b.get("count") or 5), 10))
        w = [secrets.choice(_words()) for _ in range(k)]
        i = secrets.randbelow(k)
        w[i] = w[i].capitalize() + str(secrets.randbelow(90) + 10)
        p = "-".join(w)
    else:
        sets = [string.ascii_lowercase, string.ascii_uppercase, string.digits] + (["!#%&*+-.:=?@_"] if b.get("symbols", True) else [])
        if b.get("clear", True):
            sets = ["".join(c for c in s if c not in "Il1O0o") for s in sets]
        out = [secrets.choice(s) for s in sets] + [secrets.choice("".join(sets)) for _ in range(n - len(sets))]
        secrets.SystemRandom().shuffle(out)
        p = "".join(out)
    return {"password": p, "strength": strength(p)}

# ---------------------------------------------------------------- one-time codes
def totp_parts(s):
    """A secret as sites show it, or the whole otpauth:// address of a QR code."""
    s = str(s or "").strip()
    d = {"digits": 6, "period": 30, "algo": "sha1"}
    if s.lower().startswith("otpauth://"):
        q = parse_qs(urlparse(s).query)
        s = q.get("secret", [""])[0]
        d.update(digits=int(q.get("digits", [6])[0]), period=int(q.get("period", [30])[0]), algo=q.get("algorithm", ["SHA1"])[0].lower())
    s = re.sub(r"[\s-]", "", s).upper().rstrip("=")
    if not s:
        return None
    if not re.fullmatch(r"[A-Z2-7]{8,200}", s) or d["algo"] not in ("sha1", "sha256", "sha512") or d["digits"] not in (6, 7, 8) or not 10 <= d["period"] <= 120:
        raise ValueError("That isn't a code key. It has only letters and the numbers 2 to 7.")
    return {**d, "secret": s}

def totp(t, now=None):
    now = time.time() if now is None else now
    s = t["secret"]
    h = hmac.new(base64.b32decode(s + "=" * (-len(s) % 8)), struct.pack(">Q", int(now // t["period"])), t["algo"]).digest()
    o = h[-1] & 15
    return {"code": str((struct.unpack(">I", h[o:o + 4])[0] & 0x7fffffff) % 10 ** t["digits"]).zfill(t["digits"]), "left": int(t["period"] - now % t["period"])}

# ---------------------------------------------------------------- what the app sees
def state(_q=None):
    with _lock:
        out = {"exists": _file().exists(), "unlocked": _open["key"] is not None, "lock_after": store.get("passwords")["lock_after"], "wait": max(0, int(_tries["until"] - time.time()))}
        if _open["key"] is None:
            out["finger"] = out["exists"] and bio.vault_ready()
            return out
        es = _open["data"]["entries"]
        seen = {}
        for e in es:
            seen.setdefault(e["password"], []).append(e["id"])
        out["entries"] = sorted(({"id": e["id"], "name": e["name"], "url": e["url"], "user": e["user"], "notes": e["notes"], "fav": e.get("fav", False), "at": e["at"], "totp": bool(e.get("totp")), "old": len(e.get("before", [])),
                                  "empty": not e["password"], "strength": strength(e["password"]), "reused": bool(e["password"]) and len(seen[e["password"]]) > 1} for e in es), key=lambda e: (not e["fav"], e["name"].lower()))
        return out

def _clean(b, old=None):
    o = old or {"id": uuid.uuid4().hex[:12], "password": "", "before": [], "notes": "", "url": "", "user": "", "name": "", "totp": None}
    t = lambda k, n: str(b.get(k, o.get(k) or ""))[:n].strip()
    e = {**o, "name": t("name", 120), "url": t("url", 500), "user": t("user", 200), "notes": str(b.get("notes", o["notes"]))[:5000], "fav": bool(b.get("fav", o.get("fav"))), "at": time.time()}
    if "password" in b:
        pw = str(b["password"])[:500]
        if o["password"] and pw != o["password"]:
            e["before"] = ([{"password": o["password"], "until": time.time()}] + o.get("before", []))[:5]
        e["password"] = pw
    if "totp" in b:
        e["totp"] = totp_parts(b["totp"])
    if not e["name"]:
        e["name"] = re.sub(r"^(https?://)?(www\.)?", "", e["url"]).split("/")[0]
    if not e["name"]:
        raise ValueError("Give it a name, like “Email”.")
    return e

def _find(i):
    e = next((e for e in _need()["entries"] if e["id"] == i), None)
    if not e:
        raise ValueError("That entry is gone.")
    return e

def copy(text):
    """Onto the clipboard for half a minute, and past the history."""
    if store.DEV:
        return
    h = hashlib.sha256(text.encode()).hexdigest()
    clip._ignore_next[0] = h[:20]
    subprocess.run(["wl-copy", "--type", "text/plain"], input=text.encode(), timeout=5, check=False)
    _copied["hash"] = h
    def clear():
        if _copied["hash"] != h:
            return
        _copied["hash"] = None
        try:
            now = subprocess.run(["wl-paste", "--no-newline", "--type", "text"], capture_output=True, timeout=5, check=False).stdout
            if hashlib.sha256(now).hexdigest() == h:
                subprocess.run(["wl-copy", "--clear"], timeout=5, check=False)
        except (OSError, subprocess.TimeoutExpired):
            pass
    t = threading.Timer(CLEAR, clear)
    t.daemon = True
    t.start()

COLS = {"name": ("name", "title", "account"), "url": ("url", "login_uri", "website", "web site", "login url"), "user": ("username", "login_username", "user name", "login name", "email", "user"), "password": ("password", "login_password"),
        "notes": ("note", "notes", "extra", "comments"), "totp": ("totp", "login_totp", "otpauth", "otp", "otpauth url")}

def from_csv(text):
    """The file browsers and other password apps export: Chrome, Firefox, Bitwarden, 1Password, KeePass, Apple."""
    rows = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    heads = {h.lower().strip(): h for h in rows.fieldnames or [] if h}
    use = {k: next((heads[n] for n in names if n in heads), None) for k, names in COLS.items()}
    if not use["password"]:
        raise ValueError("There are no passwords in that file. Export a CSV file from your browser or password app.")
    out = []
    for r in rows:
        g = {k: (r.get(h) or "").strip() for k, h in use.items() if h}
        if not (g.get("password") or g.get("totp")):
            continue
        try:
            totp_parts(g.get("totp"))
        except ValueError:
            g.pop("totp", None)
        try:
            out.append(_clean(g))
        except ValueError:
            out.append(_clean({**g, "name": g.get("user") or "No name"}))
    return out

def _finger():
    """Opens the vault with the key that waits for the finger since the master password was typed (bio.py)."""
    key = bio.vault_open()
    if key is None:
        return state()
    d = json.loads(_file().read_text())
    from cryptography.exceptions import InvalidTag
    try:
        data = json.loads(_aes(key).decrypt(base64.b64decode(d["nonce"]), base64.b64decode(d["data"]), b"doodle-passwords-1"))
    except InvalidTag:
        bio.vault_drop()
        raise ValueError("Type your master password this time.")
    with _lock:
        _tries.update(n=0, until=0)
        _open.update(key=key, salt=base64.b64decode(d["salt"]), data=data, at=time.time())
    return state()

def act(b):
    a = b.get("action")
    if a == "finger":                                            # waits for a person, so nothing else has to wait for it
        return _finger()
    with _lock:
        if a == "create":
            pw = str(b.get("password", ""))
            if _file().exists():
                raise ValueError("There is a vault already.")
            if len(pw) < 8 or strength(pw) < 1:
                raise ValueError("Choose a longer master password: it protects all the others.")
            salt = os.urandom(16)
            _open.update(key=_key(pw, salt), salt=salt, data={"entries": []}, at=time.time())
            _save()
            bio.vault_keep(_open["key"])
        elif a == "unlock":
            if time.time() < _tries["until"]:
                raise ValueError(f"Wait {int(_tries['until'] - time.time()) + 1} seconds, then try again.")
            if not _file().exists():
                raise ValueError("There's no vault yet.")
            try:
                key, salt, data = _read(str(b.get("password", "")))
            except ValueError:
                _tries["n"] += 1
                if _tries["n"] >= 5:
                    _tries["until"] = time.time() + min(300, 10 * 2 ** (_tries["n"] - 5))
                raise
            _tries.update(n=0, until=0)
            _open.update(key=key, salt=salt, data=data, at=time.time())
            bio.vault_keep(key)
        elif a == "lock":
            return lock()
        elif a == "settings":
            v = int(b.get("lock_after", 0))
            store.update("passwords", {"lock_after": v if v in (0, 1, 5, 15, 60) else 0})
        elif a == "closed":                                            # the window was closed (doodle-app tells us)
            if store.get("passwords")["lock_after"] == 0:
                return lock()
        elif a == "save":
            es = _need()["entries"]
            old = next((e for e in es if e["id"] == b.get("id")), None)
            e = _clean(b, old)
            _open["data"]["entries"] = [e if x["id"] == e["id"] else x for x in es] if old else es + [e]
            _save()
            return {**state(), "saved": e["id"]}
        elif a == "remove":
            _find(b.get("id"))
            _open["data"]["entries"] = [e for e in _open["data"]["entries"] if e["id"] != b["id"]]
            _save()
        elif a == "reveal":
            e = _find(b.get("id"))
            return {"password": e["password"], "before": e.get("before", []), "code": totp(e["totp"]) if e.get("totp") else None}
        elif a == "copy":
            e, what = _find(b.get("id")), b.get("what")
            copy({"user": e["user"], "password": e["password"], "code": totp(e["totp"])["code"] if e.get("totp") else ""}[what])
            return {"ok": True, "clear": CLEAR}
        elif a == "import":
            new = from_csv(str(b.get("text", "")))
            es = _need()["entries"]
            have = {(e["name"], e["user"], e["password"]) for e in es}
            add = []
            for e in new:
                k = (e["name"], e["user"], e["password"])
                if k not in have:
                    have.add(k)
                    add.append(e)
            es.extend(add)
            _save()
            return {**state(), "added": len(add), "same": len(new) - len(add)}
        elif a == "export":
            _need()
            _read(str(b.get("password", "")))                       # asked again: this makes a file that isn't locked
            s = io.StringIO()
            w = csv.writer(s)
            w.writerow(["name", "url", "username", "password", "notes", "totp"])
            for e in _open["data"]["entries"]:
                w.writerow([e["name"], e["url"], e["user"], e["password"], e["notes"], (e.get("totp") or {}).get("secret", "")])
            import phone
            f = phone.free_name(phone.downloads(), "Passwords.csv")
            with os.fdopen(os.open(f, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600), "w") as o:
                o.write(s.getvalue())
            return {"path": str(f)}
        elif a == "master":
            _need()
            _read(str(b.get("old", "")))
            pw = str(b.get("password", ""))
            if len(pw) < 8 or strength(pw) < 1:
                raise ValueError("Choose a longer master password: it protects all the others.")
            salt = os.urandom(16)
            _open.update(key=_key(pw, salt), salt=salt)
            _save()
            bio.vault_drop()                                         # the old key opens nothing any more
            bio.vault_keep(_open["key"])
            _file().with_suffix(".before").unlink(missing_ok=True)   # it could still be opened with the old one
        elif a == "erase":
            bio.vault_drop()
            _open.update(key=None, salt=None, data=None)
            for f in (_file(), _file().with_suffix(".before")):
                f.unlink(missing_ok=True)
        else:
            raise ValueError("unknown action")
    return state()

def watcher():
    """Locks by itself: after a while without use, and with the screen."""
    while True:
        time.sleep(5)
        if _open["key"] is None:
            continue
        away = time.time() - _open["at"] > (store.get("passwords")["lock_after"] or 5) * 60    # 0: when closed, or 5 minutes unused
        if not away and not store.DEV:
            import help as _help
            away = _help.locked()
        if away:
            lock()

# ---------------------------------------------------------------- filling in logins in Chromium
def _host(u):
    from urllib.parse import urlsplit
    u = (u or "").strip()
    try:
        h = (urlsplit(u if "://" in u else "https://" + u).hostname or "").lower()
    except ValueError:
        return ""
    return h[4:] if h.startswith("www.") else h

_SHARED_SUFFIXES = {
    "co.uk", "org.uk", "gov.uk", "ac.uk", "me.uk", "com.au", "net.au", "org.au", "edu.au",
    "co.nz", "co.jp", "ne.jp", "or.jp", "ac.jp", "com.br", "com.mx", "com.ar", "co.in",
    "co.za", "com.sg", "com.hk", "com.tw", "com.kr", "com.tr", "com.ua", "com.pl",
    "github.io", "gitlab.io", "vercel.app", "netlify.app", "pages.dev", "workers.dev",
    "web.app", "firebaseapp.com", "appspot.com", "herokuapp.com", "onrender.com",
    "hf.space", "fly.dev", "railway.app", "azurewebsites.net", "cloudfront.net", "s3.amazonaws.com",
}

def _same_site(here: str, saved: str) -> bool:
    if not saved or not ("." in saved or saved == "localhost"):
        return False
    if here == saved:
        return True
    if saved in _SHARED_SUFFIXES:
        return False
    return here.endswith("." + saved)

def browser(b):
    """From the DoodleOS Passwords extension (through /usr/lib/doodle/passwords-host). The address is the tab's, as
    Chromium gives it. Only logins saved for that site (or a part of it, like accounts.example.com for example.com)."""
    from urllib.parse import urlsplit
    page = str(b.get("url", ""))
    try:
        sp = urlsplit(page)
    except ValueError:
        raise ValueError("That page can't be filled in.") from None
    here = _host(page)
    if not here or not (sp.scheme == "https" or sp.scheme == "http" and here in ("localhost", "127.0.0.1")):
        raise ValueError("Logins are only filled in on secure (https) pages.")
    with _lock:
        if _open["key"] is None:
            return {"locked": True}
        found = [e for e in _open["data"]["entries"] if e.get("password") and _same_site(here, _host(e.get("url")))]
        if b.get("action") == "find":
            return {"logins": [{"id": e["id"], "name": e["name"], "user": e["user"]} for e in sorted(found, key=lambda e: (not e.get("fav"), e["name"].lower()))][:12]}
        e = next((e for e in found if e["id"] == b.get("id")), None)
        if not e:
            raise ValueError("That login isn't for this site.")
        _open["at"] = time.time()
        return {"user": e["user"], "password": e["password"]}

GET = {"passwords": state, "passwords/codes": lambda q: {"codes": {e["id"]: totp(e["totp"]) for e in (_open["data"] or {"entries": []})["entries"] if e.get("totp")}}}
POST = {"passwords": act, "passwords/generate": generate, "passwords/browser": browser}
