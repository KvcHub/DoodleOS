"""Zero-knowledge pass-through cryptography and WebSocket tunnel engine for DoodleOS Cloud.

Matches os/services/cloud/public/crypto.js byte-for-byte:
  * 20-character pairing codes -> scrypt(N=16384, r=8, p=1, dklen=48) -> (32-hex channel, 32-byte key)
  * Short room + 8-letter codes -> PBKDF2-HMAC-SHA256(200,000 rounds) -> 32-byte key
  * Mutual-authenticated ECDH P-256 + HMAC-SHA256 + directional AES-256-GCM WebSocket framing ('J' JSON, 'B' binary)
  * Standalone 12-byte IV + AES-256-GCM JSON envelopes with domain AAD
"""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import subprocess
import threading

LETTERS = "ABCDEFGHJKMNPQRSTVWXYZ23456789"
PBKDF2_ROUNDS = 200_000
CRYPTO_BIN = os.environ.get("DOODLE_CRYPTO_BIN", "/usr/lib/doodle/doodle-crypto")


def _rust_crypto(cmd: str, payload: dict) -> dict | None:
    bin_path = os.environ.get("DOODLE_CRYPTO_BIN", CRYPTO_BIN)
    if not bin_path or not (os.path.isfile(bin_path) and os.access(bin_path, os.X_OK)):
        return None
    try:
        proc = subprocess.run(
            [bin_path, cmd],
            input=json.dumps(payload).encode(),
            capture_output=True,
            timeout=5,
            check=False,
        )
    except OSError:
        return None
    if proc.returncode != 0:
        raise ValueError(proc.stderr.decode(errors="replace").strip() or "Cryptographic check failed.")
    return json.loads(proc.stdout.decode())


def clean_code(raw) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(raw or "").upper())


def new_code20() -> str:
    chars = "".join(secrets.choice(LETTERS) for _ in range(20))
    return "-".join(chars[i:i + 4] for i in range(0, 20, 4))


def new_room_and_secret() -> tuple[str, str]:
    room = f"{secrets.randbelow(10**6):06d}"
    secret = "".join(secrets.choice(LETTERS) for _ in range(8))
    return room, secret


def derive_pairing_keys(code20: str, domain_salt: str) -> tuple[str, bytes]:
    res = _rust_crypto("pairing-keys", {"code": str(code20 or ""), "salt": str(domain_salt or "")})
    if res is not None:
        return str(res["channel"]), base64.b64decode(res["key_b64"])
    c = clean_code(code20)
    if len(c) != 20:
        raise ValueError("The code has 20 letters and digits.")
    dk = hashlib.scrypt(c.encode(), salt=domain_salt.encode(), n=16384, r=8, p=1, dklen=48)
    return dk[:16].hex(), dk[16:]


def derive_short_secret_key(room6: str, secret8: str, domain: str) -> bytes:
    res = _rust_crypto("short-key", {"room": str(room6 or ""), "secret": str(secret8 or ""), "domain": str(domain or "")})
    if res is not None:
        return base64.b64decode(res["key_b64"])
    r = re.sub(r"\D", "", str(room6 or ""))
    s = clean_code(secret8)
    if len(r) != 6 or len(s) != 8:
        raise ValueError("The code has six digits and eight letters.")
    return hashlib.pbkdf2_hmac("sha256", s.encode(), f"{domain}|{r}".encode(), PBKDF2_ROUNDS, dklen=32)


def seal_json(raw_key: bytes, aad: str, obj: dict) -> str:
    res = _rust_crypto("seal-json", {"key_b64": base64.b64encode(raw_key).decode(), "aad": aad or "", "data": json.dumps(obj)})
    if res is not None:
        return str(res["envelope"])
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    iv = os.urandom(12)
    ct = AESGCM(raw_key).encrypt(iv, json.dumps(obj).encode(), aad.encode() if aad else b"")
    return base64.b64encode(iv + ct).decode()


def unseal_json(raw_key: bytes, aad: str, b64_text: str) -> dict:
    res = _rust_crypto("unseal-json", {"key_b64": base64.b64encode(raw_key).decode(), "aad": aad or "", "envelope": str(b64_text or "")})
    if res is not None:
        return json.loads(res["data"])
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    raw = base64.b64decode(b64_text)
    if len(raw) < 29:
        raise ValueError("Truncated encrypted envelope.")
    pt = AESGCM(raw_key).decrypt(raw[:12], raw[12:], aad.encode() if aad else b"")
    return json.loads(pt.decode())


def qr_svg_data_url(link: str) -> str | None:
    if not link:
        return None
    try:
        svg = subprocess.run(
            ["qrencode", "-t", "SVG", "-m", "1", "-o", "-", link],
            capture_output=True,
            timeout=4,
            check=False,
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        svg = b""
    return "data:image/svg+xml;base64," + base64.b64encode(svg).decode() if svg else None


def make_proof(psk: bytes, role: str, first_pub: bytes, second_pub: bytes) -> bytes:
    return hmac.new(psk, f"{role}|".encode() + first_pub + second_pub, hashlib.sha256).digest()


class TunnelBox:
    """Directional AES-256-GCM channel with monotonic 12-byte big-endian sequence nonces."""

    def __init__(self, shared: bytes, first_pub: bytes, second_pub: bytes, psk: bytes, domain: str, my_role: str, peer_role: str):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        mk = lambda r: AESGCM(hmac.new(psk, f"{domain}|{r}".encode() + shared + first_pub + second_pub, hashlib.sha256).digest())
        self.send_aead = mk(my_role)
        self.recv_aead = mk(peer_role)
        self.out_count = 0
        self.in_count = 0

    def lock(self, payload: bytes) -> bytes:
        self.out_count += 1
        return self.send_aead.encrypt(self.out_count.to_bytes(12, "big"), payload, b"")

    def unlock(self, frame: bytes) -> bytes:
        self.in_count += 1
        return self.recv_aead.decrypt(self.in_count.to_bytes(12, "big"), frame, b"")


class TunnelSession:
    """Live E2EE pass-through WebSocket session over DoodleOS Cloud Durable Object rooms."""

    def __init__(
        self,
        *,
        ws_url: str,
        role: str,
        peer_role: str,
        first_role: str,
        psk: bytes,
        domain: str,
        persist_when_peer_leaves: bool = False,
        on_ready=None,
        on_json=None,
        on_binary=None,
        on_peer_left=None,
        on_close=None,
    ):
        self.ws_url = ws_url
        self.role = role
        self.peer_role = peer_role
        self.first_role = first_role
        self.am_first = role == first_role
        self.psk = psk
        self.domain = domain
        self.persist_when_peer_leaves = persist_when_peer_leaves
        self.on_ready = on_ready
        self.on_json = on_json
        self.on_binary = on_binary
        self.on_peer_left = on_peer_left
        self.on_close = on_close

        self.ws = None
        self.box: TunnelBox | None = None
        self.mark = ""                                        # the same on both sides only if nobody sits in between
        self.priv = None
        self.my_pub = b""
        self.peer_pub = b""
        self.wrong = 0
        self.over = threading.Event()
        self.write_lock = threading.Lock()
        self.close_reason = ""

    def connect_async(self):
        from websockets.sync.client import connect
        sep = "&" if "?" in self.ws_url else "?"
        url = f"{self.ws_url}{sep}role={self.role}"
        try:
            self.ws = connect(url, open_timeout=15, max_size=950_000, user_agent_header="DoodleOS", compression=None)
        except Exception as e:
            s = str(e)
            if "409" in s:
                raise ValueError("That room or code is already in use.")
            if "404" in s:
                raise ValueError("Nobody is waiting on that code yet. Start the sender first, or check the code.")
            if "429" in s:
                raise ValueError("Too many tries. Wait a few minutes and try again.")
            raise ValueError("The DoodleOS cloud can't be reached. Check your internet connection.")

        if not self.am_first:
            self._gen_ephemeral()
            self.ws.send(json.dumps({"pub": base64.b64encode(self.my_pub).decode()}))

        t = threading.Thread(target=self._listen_loop, daemon=True)
        t.start()
        return self

    def _gen_ephemeral(self):
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
        self.priv = ec.generate_private_key(ec.SECP256R1())
        self.my_pub = self.priv.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)

    def send_json(self, obj: dict):
        with self.write_lock:
            if self.box and self.ws and not self.over.is_set():
                self.ws.send(self.box.lock(b"J" + json.dumps(obj).encode()))

    def send_bytes(self, chunk: bytes):
        with self.write_lock:
            if self.box and self.ws and not self.over.is_set():
                self.ws.send(self.box.lock(b"B" + bytes(chunk)))

    def close(self, reason: str = ""):
        if reason and not self.close_reason:
            self.close_reason = reason
        self.over.set()
        self.box = None
        ws = self.ws
        if ws:
            threading.Thread(target=self._quiet_close, args=(ws,), daemon=True).start()

    @staticmethod
    def _quiet_close(ws):
        try:
            ws.close()
        except Exception:
            pass

    def _listen_loop(self):
        try:
            for msg in self.ws:
                if self.over.is_set():
                    break
                if isinstance(msg, str):
                    self._handle_plain(json.loads(msg))
                elif self.box:
                    pt = self.box.unlock(msg)
                    tag, body = pt[:1], pt[1:]
                    if tag == b"J" and self.on_json:
                        self.on_json(self, json.loads(body.decode()))
                    elif tag == b"B" and self.on_binary:
                        self.on_binary(self, body)
        except Exception as e:
            if not self.over.is_set() and "ConnectionClosed" not in type(e).__name__:
                self.close_reason = self.close_reason or "The encrypted connection broke."
        finally:
            self.over.set()
            self.box = None
            self._quiet_close(self.ws)
            if self.on_close:
                self.on_close(self, self.close_reason)

    def _handle_plain(self, d: dict):
        from cryptography.hazmat.primitives.asymmetric import ec
        if d.get("relay") == "joined":
            return
        if d.get("relay") == "left":
            if self.persist_when_peer_leaves or (self.am_first and self.box is None):
                self.box = None
                self.priv = None
                self.peer_pub = b""
                if self.on_peer_left:
                    self.on_peer_left(self)
                return
            self.close_reason = self.close_reason or "The other device disconnected."
            self.close()
            return
        if "no" in d:
            self.close_reason = str(d["no"])[:200]
            self.close()
            return

        if "pub" in d and not self.box:
            self.peer_pub = base64.b64decode(d["pub"])
            if self.am_first:
                self._gen_ephemeral()
                self.ws.send(json.dumps({"pub": base64.b64encode(self.my_pub).decode()}))
            else:
                first_pub, second_pub = self.peer_pub, self.my_pub
                my_proof = make_proof(self.psk, self.role, first_pub, second_pub)
                self.ws.send(json.dumps({"proof": base64.b64encode(my_proof).decode()}))
            return

        if "proof" in d and self.priv and self.peer_pub and not self.box:
            first_pub = self.my_pub if self.am_first else self.peer_pub
            second_pub = self.peer_pub if self.am_first else self.my_pub
            expected = make_proof(self.psk, self.peer_role, first_pub, second_pub)
            got = base64.b64decode(d["proof"])
            if not hmac.compare_digest(got, expected):
                if self.am_first:
                    self.wrong += 1
                    self.priv = None
                    self.peer_pub = b""
                    self.ws.send(json.dumps({
                        "no": "That isn't the right code." if self.wrong < 5 else "Too many wrong codes. Ask for a new one."
                    }))
                    if self.wrong >= 5:
                        self.close("Somebody typed a wrong code five times, so the room was closed.")
                    return
                self.close("That isn't the right code.")
                return

            shared = self.priv.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), self.peer_pub))
            if self.am_first:
                my_proof = make_proof(self.psk, self.role, first_pub, second_pub)
                self.ws.send(json.dumps({"proof": base64.b64encode(my_proof).decode()}))

            self.box = TunnelBox(shared, first_pub, second_pub, self.psk, self.domain, self.role, self.peer_role)
            self.mark = hashlib.sha256(first_pub + second_pub).hexdigest()
            self.priv = None
            if self.on_ready:
                threading.Thread(target=self.on_ready, args=(self,), daemon=True).start()
