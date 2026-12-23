"""Talking to the DoodleOS cloud (services/cloud): accounts, apps for the App Store, themes, family messages, crash reports.

Which server: /etc/doodleos/cloud.conf (url=…), or an address of your own with `doodlectl cloud http://…`. Without one every
feature that needs it says so, and everything else works as always.

Locking things: the password never leaves this computer. It's turned into two keys; one signs in, the other opens the
master key, and the master key locks family messages. The server only ever sees locked text."""
import base64
import hashlib
import json
import os
import re
import secrets
import urllib.error
import urllib.request
from pathlib import Path

import store

FILE = store.CONF / "account.json"          # who is signed in on this computer (only this person can read it)
OWN = store.CONF / "cloud-server"
NONE = "The DoodleOS cloud isn't open yet. It comes with a later update."

class Offline(ValueError):
    pass

class Refused(ValueError):
    def __init__(self, status, message, data=None):
        super().__init__(message)
        self.status, self.data = status, data or {}

def server():
    if OWN.exists():
        try:
            raw = OWN.read_text().strip()
            if raw.lower() == "off":
                return ""
            m = re.search(r"^(?:url=)?(https?://[^\s]+)\s*$", raw, re.M)
            if m:
                return m.group(1).rstrip("/")
        except OSError:
            pass
    try:
        m = re.search(r"^(?:url=)?(https?://[^\s]+)\s*$", Path("/etc/doodleos/cloud.conf").read_text(), re.M)
        if m:
            return m.group(1).rstrip("/")
    except OSError:
        pass
    return ""

def use(url):
    """`doodlectl cloud ADDRESS` (or "off" to disable, "default" to restore default): another server, like one you run yourself."""
    url = str(url or "").strip().rstrip("/")
    if url.lower() == "off":
        store.CONF.mkdir(parents=True, exist_ok=True, mode=0o700)
        with os.fdopen(os.open(OWN, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            f.write("off\n")
    elif url in ("", "default"):
        OWN.unlink(missing_ok=True)
    else:
        local = re.match(r"^http://(localhost|127\.0\.0\.1|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.|[\w-]+\.local)", url)
        if not url.startswith("https://") and not local:
            raise ValueError("Use an https:// address (http:// only for a computer on your own network).")
        store.CONF.mkdir(parents=True, exist_ok=True, mode=0o700)
        with os.fdopen(os.open(OWN, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            f.write(url + "\n")
    return {"server": server()}

def me():
    try:
        return json.loads(FILE.read_text())
    except (OSError, ValueError):
        return None

def save_me(d):
    if d is None:
        FILE.unlink(missing_ok=True)
        return
    FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_suffix(".tmp")
    fd = os.open(tmp, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(d, f)
    os.replace(tmp, FILE)

def call(method, path, body=None, sign=True, raw=False, kind="application/json", timeout=20, token=None):
    """One request. Refused has the server's own words, Offline when nobody answers."""
    base = server()
    if not base:
        raise Offline(NONE)
    head = {"User-Agent": "DoodleOS"}
    t = token or ((me() or {}).get("token") if sign else None)
    if t:
        head["Authorization"] = "Bearer " + t
    data = None
    if body is not None:
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        head["Content-Type"] = kind
    req = urllib.request.Request(f"{base}/v1{path}", data=data, headers=head, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            b = r.read(20_000_000)
            return b if raw else json.loads(b or b"{}")
    except urllib.error.HTTPError as e:
        try:
            d = json.loads(e.read() or b"{}")
        except ValueError:
            d = {}
        raise Refused(e.code, d.get("error") or f"The server said no ({e.code}).", d)
    except (OSError, ValueError):
        raise Offline("The DoodleOS cloud can't be reached. Check your internet connection.")

# ---------------------------------------------------------------- locks
def b64(b):
    return base64.b64encode(b).decode()

def ub64(t):
    return base64.b64decode(t)

def keys(user, secret, what="password"):
    """(sign-in key, unlocking key). Slow on purpose: guessing passwords costs an attacker 32 MB and a tenth of a second each."""
    k = hashlib.scrypt(secret.encode(), salt=hashlib.sha256(f"doodleos|{what}|{user.lower().strip()}".encode()).digest(), n=2**15, r=8, p=1, maxmem=2**27, dklen=64)
    return b64(k[:32]), k[32:]

def lock(key, data, name=""):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    n = os.urandom(12)
    return b64(n + AESGCM(key).encrypt(n, data if isinstance(data, bytes) else json.dumps(data).encode(), name.encode()))

def unlock(key, text, name="", raw=False):
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    b = ub64(text)
    try:
        d = AESGCM(key).decrypt(b[:12], b[12:], name.encode())
    except InvalidTag:
        raise ValueError("That couldn't be opened: it was locked with another key.")
    return d if raw else json.loads(d)

LETTERS = "ABCDEFGHJKMNPQRSTVWXYZ23456789"       # nothing that looks like something else

def code(n=24, group=4):
    c = "".join(secrets.choice(LETTERS) for _ in range(n))
    return "-".join(c[i:i + group] for i in range(0, n, group))

def plain(c):
    """A code the way it's used: typed with or without dashes, in small letters, with an O for a 0."""
    return re.sub(r"[^A-Z0-9]", "", str(c).upper())
