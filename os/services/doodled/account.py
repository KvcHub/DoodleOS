"""Doodle Account: a name for reviews, for publishing apps, for parental controls and for remote help.

It carries no files and no settings: making another computer like this one is Sync (builds.py), straight from one to the other.
The password never leaves this computer (cloud.py)."""
import os
import re
import socket

import cloud
import store

def _device():
    if store.DEV:
        return "Preview"
    return (socket.gethostname().split(".")[0] or "A computer")[:60]

def _password(p):
    if len(p) < 10:
        raise ValueError("Use at least 10 characters. Three or four words in a row are easy to remember and hard to guess.")
    if len(set(p)) < 5 or p.lower() in ("password12", "1234567890", "qwertyuiop", "doodleos123"):
        raise ValueError("That password is too easy to guess.")

# ---------------------------------------------------------------- in and out
def create(b):
    user, pw = str(b.get("user", "")).strip().lower(), str(b.get("password", ""))
    if not re.fullmatch(r"[a-z][a-z0-9_]{2,19}", user):
        raise ValueError("A user name has 3 to 20 letters, digits or _, and starts with a letter.")
    _password(pw)
    master, rec = os.urandom(32), cloud.code()
    auth, enc = cloud.keys(user, pw)
    rauth, renc = cloud.keys(user, cloud.plain(rec), "recovery")
    r = cloud.call("POST", "/account/new", {"user": user, "auth": auth, "wrap": cloud.lock(enc, master, "master"), "rauth": rauth, "rwrap": cloud.lock(renc, master, "master"), "device": _device()}, sign=False)
    _begin(r["user"], r["token"], master)
    return {**state(), "recovery": rec}

def sign_in(b):
    user, pw = str(b.get("user", "")).strip().lower(), str(b.get("password", ""))
    if not user or not pw:
        raise ValueError("Type your user name and password.")
    auth, enc = cloud.keys(user, pw)
    r = cloud.call("POST", "/account/in", {"user": user, "auth": auth, "device": _device()}, sign=False)
    _begin(r["user"], r["token"], cloud.unlock(enc, r["wrap"], "master", raw=True))
    return state()

def recover(b):
    """Forgotten password: the recovery code opens the account and sets a new one. Other computers are signed out."""
    user, rec, pw = str(b.get("user", "")).strip().lower(), cloud.plain(b.get("code", "")), str(b.get("password", ""))
    _password(pw)
    rauth, renc = cloud.keys(user, rec, "recovery")
    master = cloud.unlock(renc, cloud.call("POST", "/account/recover", {"user": user, "rauth": rauth}, sign=False)["rwrap"], "master", raw=True)
    auth, enc = cloud.keys(user, pw)
    r = cloud.call("POST", "/account/recover", {"user": user, "rauth": rauth, "auth": auth, "wrap": cloud.lock(enc, master, "master"), "device": _device()}, sign=False)
    _begin(r["user"], r["token"], master)
    return state()

def _begin(user, token, master):
    cloud.save_me({"user": user, "token": token, "key": cloud.b64(master), "server": cloud.server()})
    store.broadcast({"type": "account"})
    import family
    family.ring_soon()

def sign_out(b=None):
    """Also works when the server can't be reached."""
    try:
        cloud.call("POST", "/account/out", {})
    except (cloud.Offline, cloud.Refused):
        pass
    _forget()
    return state()

def _forget():
    cloud.save_me(None)
    store.broadcast({"type": "account"})

def password(b):
    m = _me()
    _password(str(b.get("new", "")))
    old, _ = cloud.keys(m["user"], str(b.get("old", "")))
    auth, enc = cloud.keys(m["user"], str(b["new"]))
    cloud.call("POST", "/account/password", {"old": old, "auth": auth, "wrap": cloud.lock(enc, cloud.ub64(m["key"]), "master")})
    return {**state(), "said": "Your password is changed. Other computers have to sign in again."}

def delete(b):
    m = _me()
    auth, _ = cloud.keys(m["user"], str(b.get("password", "")))
    cloud.call("POST", "/account/delete", {"auth": auth})
    _forget()
    return state()

def _me():
    m = cloud.me()
    if not m:
        raise ValueError("Sign in first (Settings › Account).")
    return m

# ---------------------------------------------------------------- Settings
def state(_q=None):
    m = cloud.me()
    return {"cloud": bool(cloud.server()), "own": cloud.OWN.exists(), "server": cloud.server(), "user": m["user"] if m else None}

def devices(_q=None):
    try:
        return cloud.call("GET", "/account")
    except cloud.Refused as e:
        if e.status in (401, 403):                               # signed out from another computer, or the account is gone
            _forget()
        raise

def act(a, b):
    if a == "device_out":
        cloud.call("POST", "/account/out", {"id": str(b.get("id"))})
    else:
        fn = {"create": create, "in": sign_in, "out": sign_out, "recover": recover, "password": password, "delete": delete}.get(a)
        if not fn:
            raise ValueError("Unknown")
        return fn(b)
    return state()

GET = {"account/devices": devices}
SECTION = {"account": (state, act)}
POST = {"cloud/use": lambda b: cloud.use(b.get("url"))}
