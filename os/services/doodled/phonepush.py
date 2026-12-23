"""A notification for a phone whose page isn't open: "a file is waiting", "where are you?". The phone's browser gives us an address at
its maker's push service (Apple, Google, Mozilla or Microsoft). This computer sends there directly, with a key of its own (VAPID, RFC 8292),
and what it says is locked for that one phone (RFC 8291), so the service can't read it. Nothing of ours is in between."""
import base64
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

import phone

HOSTS = ("web.push.apple.com", "fcm.googleapis.com", "updates.push.services.mozilla.com", ".push.apple.com", ".push.services.mozilla.com", ".notify.windows.com")
_mine = {}

def _b(d):
    return base64.urlsafe_b64encode(d).decode().rstrip("=")
def _u(s):
    return base64.urlsafe_b64decode(str(s) + "=" * (-len(str(s)) % 4))

def _key():
    """This computer's key for push services, made once."""
    from cryptography.hazmat.primitives import serialization as ser
    from cryptography.hazmat.primitives.asymmetric import ec
    with phone._lock:
        if not _mine:
            f = phone.DIR / "push.pem"
            try:
                k = ser.load_pem_private_key(f.read_bytes(), None)
            except (OSError, ValueError):
                k = ec.generate_private_key(ec.SECP256R1())
                phone.DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
                t = phone.DIR / ".push.tmp"
                t.touch(0o600)
                t.write_bytes(k.private_bytes(ser.Encoding.PEM, ser.PrivateFormat.PKCS8, ser.NoEncryption()))
                t.replace(f)
            _mine.update(key=k, pub=k.public_key().public_bytes(ser.Encoding.X962, ser.PublicFormat.UncompressedPoint))
        return _mine

def public():
    return _b(_key()["pub"])

def allowed(url):
    """Only the push services of the browsers: a phone can't make this computer call anything else."""
    u = urllib.parse.urlsplit(str(url))
    h = (u.hostname or "").lower()
    return u.scheme == "https" and u.port in (None, 443) and not u.username and any(h == x or x[0] == "." and h.endswith(x) for x in HOSTS)

def keep(x, b):
    """The phone allowed notifications: this is where they go."""
    s = {k: str(b.get(k) or "") for k in ("endpoint", "p256dh", "auth")}
    if len(s["endpoint"]) > 1000 or not allowed(s["endpoint"]) or len(_u(s["p256dh"])) != 65 or len(_u(s["auth"])) != 16:
        raise ValueError("not a push address")
    with phone._lock:
        st = phone._state()
        if x.id in st["phones"] and st["phones"][x.id].get("push") != s:
            st["phones"][x.id]["push"] = s
            phone._save(st)

def lock(s, text, salt=None, eph=None):
    """RFC 8291: only this browser can open it."""
    from cryptography.hazmat.primitives import hashes, serialization as ser
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    def hkdf(salt, key, info, n):
        return HKDF(algorithm=hashes.SHA256(), length=n, salt=salt, info=info).derive(key)
    theirs, salt, eph = _u(s["p256dh"]), salt or os.urandom(16), eph or ec.generate_private_key(ec.SECP256R1())
    ours = eph.public_key().public_bytes(ser.Encoding.X962, ser.PublicFormat.UncompressedPoint)
    shared = eph.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), theirs))
    ikm = hkdf(_u(s["auth"]), shared, b"WebPush: info\0" + theirs + ours, 32)
    return salt + (4096).to_bytes(4, "big") + bytes([len(ours)]) + ours + AESGCM(hkdf(salt, ikm, b"Content-Encoding: aes128gcm\0", 16)).encrypt(hkdf(salt, ikm, b"Content-Encoding: nonce\0", 12), text + b"\x02", None)

def ticket(url):
    """RFC 8292: says who sends, signed."""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec, utils
    u = urllib.parse.urlsplit(url)
    m = _b(b'{"typ":"JWT","alg":"ES256"}') + "." + _b(json.dumps({"aud": f"https://{u.netloc}", "exp": int(time.time()) + 12 * 3600, "sub": "https://doodleos.kvchub.com/"}).encode())
    r, v = utils.decode_dss_signature(_key()["key"].sign(m.encode(), ec.ECDSA(hashes.SHA256())))
    return f"vapid t={m}.{_b(r.to_bytes(32, 'big') + v.to_bytes(32, 'big'))}, k={public()}"

class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_a):
        return None

def send(i, title, body, kind="note"):
    """True: the push service took it. A phone that took the permission back is forgotten here."""
    s = (phone.paired(i) or {}).get("push")
    if not s or not allowed(s["endpoint"]):
        return False
    q = urllib.request.Request(s["endpoint"], data=lock(s, json.dumps({"title": title[:80], "body": body[:200], "kind": kind}).encode()), method="POST",
                               headers={"TTL": "900", "Urgency": "high", "Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream", "Authorization": ticket(s["endpoint"])})
    try:
        with urllib.request.build_opener(_Stay).open(q, timeout=15) as r:
            return 200 <= r.status < 300
    except urllib.error.HTTPError as e:
        if e.code in (404, 410):
            with phone._lock:
                st = phone._state()
                if st["phones"].get(i, {}).pop("push", None):
                    phone._save(st)
        print(f"phone: push: {e.code} {re.sub(r'[^ -~]', '', e.read(200).decode(errors='replace'))}", flush=True)
    except (OSError, ValueError) as e:
        print(f"phone: push: {type(e).__name__}", flush=True)
    return False
