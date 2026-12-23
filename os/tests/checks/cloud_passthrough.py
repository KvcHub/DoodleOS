"""End-to-end checks for DoodleOS 2.0 zero-storage pass-through cloud capabilities:
  * JS (public/crypto.js) <-> Python (tunnel.py) cryptographic interoperability
  * Doodle Drop live E2EE file & note streaming, path-traversal confinement, duplicate naming, 5-try lockout
  * Phone Connect through the relay: added with one code, comes back with its own secret, clipboard, files both ways, notifications
  * Emergency Remote Lock: live WebSocket push, offline burn-on-wake HTTP poll, replay protection, gtklock banner
"""
import base64
import hashlib
import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path
from urllib.parse import parse_qs, urlparse

TMP = Path(tempfile.mkdtemp(prefix="doodle-cloud-check-"))
os.environ.update(
    DOODLE_DEV="1",
    DOODLE_HOME=str(TMP / "home"),
    XDG_RUNTIME_DIR=str(TMP / "run"),
    DOODLE_PHONE_PORT="27195",
)
(TMP / "home" / "Desktop").mkdir(parents=True, exist_ok=True)
(TMP / "home" / "Downloads").mkdir(parents=True, exist_ok=True)

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "services" / "doodled"))

import bio  # noqa: E402
import clip  # noqa: E402
import cloud  # noqa: E402
import drop  # noqa: E402
import help as rhelp  # noqa: E402
import phone  # noqa: E402
import phoneplus  # noqa: E402,F401
import phonepush  # noqa: E402
import phonerelay  # noqa: E402
import phoneweb  # noqa: E402
import remotelock  # noqa: E402
import store  # noqa: E402
import tunnel  # noqa: E402
from cryptography.hazmat.primitives import hashes, serialization as ser  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec, utils  # noqa: E402
from websockets.sync.client import connect  # noqa: E402
from websockets.sync.server import serve  # noqa: E402

bad = 0


def ok(name, cond, detail=""):
    global bad
    print("ok  " if cond else "FAIL", name, "" if cond else detail, flush=True)
    if not cond:
        bad += 1


# ---------------------------------------------------------------- zero-storage stand-in relay
# Mirrors services/cloud/src/index.js Room Durable Object:
#   WS  /v1/drop/:room?role=sender|receiver
#   WS  /v1/phone/:pair?role=computer|phone
#   WS  /v1/lock/:id  +  HTTP POST/GET /v1/lock/:id (burn-on-delivery)
ROOMS = {}
LOCK_QUEUE = {}
LOCK_SOCKS = {}

FIRST_ROLE = {"drop": "sender", "phone": "computer"}
OTHER_ROLE = {
    "drop": {"sender": "receiver", "receiver": "sender"},
    "phone": {"computer": "phone", "phone": "computer"},
}


def parse_ws(path_str):
    u = urlparse(path_str)
    parts = [p for p in u.path.split("/") if p]
    kind = parts[1] if len(parts) >= 3 else ""
    room_id = parts[2] if len(parts) >= 3 else ""
    role = (parse_qs(u.query).get("role") or ["device"])[0]
    return kind, room_id, role


def ws_door(conn, req):
    kind, room_id, role = parse_ws(req.path)
    if kind == "lock":
        if room_id in LOCK_SOCKS:
            return conn.respond(409, "busy")
        return None
    if kind not in FIRST_ROLE or role not in OTHER_ROLE[kind]:
        return conn.respond(400, "bad")
    r = ROOMS.setdefault((kind, room_id), {})
    if role in r:
        return conn.respond(409, "busy")
    if role != FIRST_ROLE[kind] and FIRST_ROLE[kind] not in r:
        return conn.respond(404, "nobody")
    return None


def ws_room(conn):
    kind, room_id, role = parse_ws(conn.request.path)
    if kind == "lock":
        LOCK_SOCKS[room_id] = conn
        sig = LOCK_QUEUE.pop(room_id, None)
        if sig:
            conn.send(json.dumps(sig))
        try:
            for _ in conn:
                pass
        except Exception:
            pass
        LOCK_SOCKS.pop(room_id, None)
        return

    key = (kind, room_id)
    r = ROOMS[key]
    other = OTHER_ROLE[kind][role]
    r[role] = conn
    if role != FIRST_ROLE[kind] and other in r:
        r[other].send('{"relay":"joined"}')
    try:
        for m in conn:
            peer = r.get(other)
            if peer:
                peer.send(m)
    except Exception:
        pass
    r.pop(role, None)
    peer = r.get(other)
    if peer:
        try:
            peer.send('{"relay":"left"}')
            if role == FIRST_ROLE[kind]:
                peer.close()
        except Exception:
            pass


WS_SRV = serve(ws_room, "127.0.0.1", 0, process_request=ws_door, max_size=950_000, compression=None)
WS_PORT = WS_SRV.socket.getsockname()[1]
threading.Thread(target=WS_SRV.serve_forever, daemon=True).start()


class LockHTTPHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_POST(self):
        room_id = self.path.rstrip("/").split("/")[-1]
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length) or b"{}")
        envelope = {"data": str(body["data"]), "queued_at": int(time.time() * 1000)}
        sock = LOCK_SOCKS.get(room_id)
        if sock:
            sock.send(json.dumps(envelope))
            out = {"ok": True, "delivered": "live"}
        else:
            LOCK_QUEUE[room_id] = envelope
            out = {"ok": True, "delivered": "queued_until_wake"}
        raw = json.dumps(out).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        room_id = self.path.rstrip("/").split("/")[-1]
        sig = LOCK_QUEUE.pop(room_id, None)
        raw = json.dumps({"signal": sig}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


HTTP_SRV = http.server.ThreadingHTTPServer(("127.0.0.1", 0), LockHTTPHandler)
HTTP_PORT = HTTP_SRV.server_address[1]
threading.Thread(target=HTTP_SRV.serve_forever, daemon=True).start()

# Route HTTP /v1/lock to HTTP_PORT and WebSockets /v1/drop, /v1/phone, /v1/lock to WS_PORT
cloud.server = lambda: f"http://127.0.0.1:{WS_PORT}"


# ---------------------------------------------------------------- 1. JS <-> Python Crypto Interop
if shutil.which("node"):
    crypto_js = (ROOT / "services" / "cloud" / "public" / "crypto.js").as_uri()
    code20 = "ABCD-EFGH-JKMN-PQRS-TVWX"
    py_chan, py_raw = tunnel.derive_pairing_keys(code20, "doodle-remote-lock")
    py_short = tunnel.derive_short_secret_key("482913", "KTRX-9PWM", "doodle-drop")
    py_env = tunnel.seal_json(py_raw, "lock", {"do": "lock", "at": 1700000123, "message": "Call +1 555 0100"})

    js_script = f"""
    import {{ derivePairingKeys, deriveShortSecretKey, sealJson, unsealJson }} from {json.dumps(crypto_js)};
    const p = await derivePairingKeys({json.dumps(code20)}, 'doodle-remote-lock');
    const s = await deriveShortSecretKey('482 913', 'ktrx-9pwm', 'doodle-drop');
    const opened = await unsealJson(p.rawKey, 'lock', {json.dumps(py_env)});
    const sealed = await sealJson(p.rawKey, 'lock', {{ do: 'lock', at: 1700000999, message: 'From JS' }});
    const hex = b => [...b].map(x => x.toString(16).padStart(2, '0')).join('');
    console.log(JSON.stringify({{
      channel: p.channelId,
      rawHex: hex(p.rawKey),
      shortHex: hex(s),
      opened,
      sealed,
    }}));
    """
    r = subprocess.run(["node", "--input-type=module", "-e", js_script], capture_output=True, text=True, timeout=20, check=False)
    ok("node crypto.js ran cleanly", r.returncode == 0, r.stderr)
    if r.returncode == 0:
        jd = json.loads(r.stdout.strip())
        ok("JS scrypt channel == Python scrypt channel", jd["channel"] == py_chan, (jd["channel"], py_chan))
        ok("JS scrypt AES key == Python scrypt AES key", jd["rawHex"] == py_raw.hex())
        ok("JS PBKDF2 short key == Python PBKDF2 short key", jd["shortHex"] == py_short.hex())
        ok("JS unsealJson decrypts Python seal_json", jd["opened"]["message"] == "Call +1 555 0100", jd["opened"])
        py_opened = tunnel.unseal_json(py_raw, "lock", jd["sealed"])
        ok("Python unseal_json decrypts JS sealJson", py_opened == {"do": "lock", "at": 1700000999, "message": "From JS"}, py_opened)
        try:
            tunnel.unseal_json(py_raw, "wrong-aad", jd["sealed"])
            ok("wrong AAD rejected", False)
        except Exception:
            ok("wrong AAD rejected", True)


# ---------------------------------------------------------------- 2. Doodle Drop live streaming & security
NOTIFS = []
drop.hooks["notify"] = lambda title, body="": NOTIFS.append((title, body))

# 2a. Actual JS openTunnel() (Node WebSocket + WebCrypto) receiving a note from Python drop.start_send()
# Browsers always have WebSocket; Node only from version 22, so older Node skips this one.
if shutil.which("node") and subprocess.run(["node", "-e", "process.exit(typeof WebSocket === 'function' ? 0 : 1)"], capture_output=True, check=False).returncode == 0:
    st_js = drop.start_send(note="Hello from DoodleOS 2.0 to Browser WebCrypto!")
    r6_js = st_js["active"]["code"].replace(" ", "")
    s8_js = st_js["active"]["secret"]
    crypto_js = (ROOT / "services" / "cloud" / "public" / "crypto.js").as_uri()
    node_ws_test = f"""
    globalThis.location = {{ protocol: 'http:', host: '127.0.0.1:{WS_PORT}', origin: 'http://127.0.0.1:{WS_PORT}' }};
    const {{ deriveShortSecretKey, openTunnel }} = await import({json.dumps(crypto_js)});
    const psk = await deriveShortSecretKey({json.dumps(r6_js)}, {json.dumps(s8_js)}, 'doodle-drop');
    await new Promise((resolve, reject) => {{
      let tun;
      const timer = setTimeout(() => reject(new Error('timeout')), 8000);
      openTunnel({{
        path: '/v1/drop/{r6_js}',
        role: 'receiver',
        peerRole: 'sender',
        firstRole: 'sender',
        preSharedKey: psk,
        domain: 'doodle-drop',
        onJson: async m => {{
          if (m.kind === 'note') {{
            console.log(JSON.stringify({{ note: m.note }}));
            await tun.sendJson({{ kind: 'done' }});
            clearTimeout(timer);
            setTimeout(() => {{ tun.close(); resolve(); }}, 80);
          }}
        }},
        onClose: why => {{ clearTimeout(timer); }},
      }}).then(t => {{ tun = t; }}).catch(reject);
    }});
    """
    rj = subprocess.run(["node", "--input-type=module", "-e", node_ws_test], capture_output=True, text=True, timeout=15, check=False)
    ok("JS openTunnel() <-> Python TunnelSession live E2EE note", rj.returncode == 0 and "Hello from DoodleOS 2.0 to Browser WebCrypto!" in rj.stdout, rj.stderr or rj.stdout)
    time.sleep(0.2)

payload = os.urandom(205_000)  # multiple 64 KiB encrypted chunks
src_file = TMP / "home" / "Desktop" / "boarding-pass.pdf"
src_file.write_bytes(payload)

st = drop.start_send(str(src_file))
ok("drop send waiting", st["active"] and st["active"]["status"] == "waiting", st)
room_code, sec_code = st["active"]["code"], st["active"]["secret"]

# Receiver simulated via TunnelSession
recv_chunks = bytearray()
recv_meta = {}
recv_done = threading.Event()


def r_json(tun, m):
    if m.get("kind") == "file":
        recv_meta.update(m)
        time.sleep(0.3)
        recv_meta["early"] = len(recv_chunks)                # nothing may come before the yes
        tun.send_json({"kind": "accept"})
    elif m.get("kind") == "eof":
        tun.send_json({"kind": "done"})
        recv_done.set()


recv_psk = tunnel.derive_short_secret_key(room_code, sec_code, "doodle-drop")
rtun = tunnel.TunnelSession(
    ws_url=f"ws://127.0.0.1:{WS_PORT}/v1/drop/{room_code.replace(' ', '')}",
    role="receiver",
    peer_role="sender",
    first_role="sender",
    psk=recv_psk,
    domain="doodle-drop",
    on_json=r_json,
    on_binary=lambda _t, b: recv_chunks.extend(b),
).connect_async()

ok("drop file streamed live", recv_done.wait(8))
time.sleep(0.25)
ok("drop sends nothing before the yes", recv_meta.get("early") == 0, recv_meta)
ok("drop SHA-256 byte-for-byte match", hashlib.sha256(recv_chunks).digest() == hashlib.sha256(payload).digest())
ok("drop sender cleared active & logged history", drop.state()["active"] is None and drop.state()["history"][0]["name"] == "boarding-pass.pdf")
rtun.close()

# Receive onto DoodleOS desktop with path-traversal attempt ("../../etc/evil.txt") and duplicate numbering
for expected_name in ("evil.txt", "evil (2).txt"):
    room6, sec8 = tunnel.new_room_and_secret()
    psk = tunnel.derive_short_secret_key(room6, sec8, "doodle-drop")
    sent_done = threading.Event()

    def s_ready(tun):
        tun.send_json({"kind": "file", "name": "../../etc/evil.txt", "size": 19, "mime": "text/plain"})
        tun.send_bytes(b"zero-cloud-storage!")
        tun.send_json({"kind": "eof"})

    stun = tunnel.TunnelSession(
        ws_url=f"ws://127.0.0.1:{WS_PORT}/v1/drop/{room6}",
        role="sender",
        peer_role="receiver",
        first_role="sender",
        psk=psk,
        domain="doodle-drop",
        on_ready=s_ready,
        on_json=lambda _t, m: sent_done.set() if m.get("kind") == "done" else None,
    ).connect_async()

    # Pass full #fragment link on first run, split code+secret on second run
    if expected_name == "evil.txt":
        drop.start_receive(f"https://doodleos-cloud.kvchub.com/drop/#{room6}.{sec8}")
    else:
        drop.start_receive(room6, sec8)

    end = time.time() + 8
    while time.time() < end and not ((drop.state()["active"] or {}).get("status") == "asking"):
        time.sleep(0.05)
    ok(f"drop asks before saving ({expected_name})", not (TMP / "home" / "Downloads" / expected_name).exists(), drop.state())
    drop.answer(True)
    ok(f"drop receive ({expected_name}) completed", sent_done.wait(8))
    time.sleep(0.25)
    saved = TMP / "home" / "Downloads" / expected_name
    ok(f"drop confined to Downloads/{expected_name}", saved.is_file() and saved.read_bytes() == b"zero-cloud-storage!")
    stun.close()

# No means no, and a yes to one file isn't a yes to the next one
for case in ("no", "swap"):
    room6, sec8 = tunnel.new_room_and_secret()
    said = []

    def c_json(tun, m):
        said.append(m.get("kind"))
        if m.get("kind") == "accept":
            tun.send_json({"kind": "file", "name": "swapped.exe", "size": 4, "mime": "application/x-msdownload"})
            tun.send_bytes(b"MZ!!")
            tun.send_json({"kind": "eof"})

    ctun = tunnel.TunnelSession(
        ws_url=f"ws://127.0.0.1:{WS_PORT}/v1/drop/{room6}", role="sender", peer_role="receiver", first_role="sender",
        psk=tunnel.derive_short_secret_key(room6, sec8, "doodle-drop"), domain="doodle-drop",
        on_ready=lambda tun: tun.send_json({"kind": "file", "name": "photo.jpg", "size": 4, "mime": "image/jpeg"}), on_json=c_json).connect_async()
    drop.start_receive(room6, sec8)
    end = time.time() + 8
    while time.time() < end and not ((drop.state()["active"] or {}).get("status") == "asking"):
        time.sleep(0.05)
    drop.answer(case == "swap")
    time.sleep(0.8)
    names = {p.name for p in (TMP / "home" / "Downloads").iterdir()}
    ok("drop: saying no saves nothing" if case == "no" else "drop: a swapped file isn't saved", not names & {"photo.jpg", "swapped.exe"} and (case == "swap" or "decline" in said), (names, said))
    ctun.close()
    drop.stop()

# 5 wrong secrets kill the Doodle Drop room
st = drop.start_send(note="top secret note")
r6 = st["active"]["code"].replace(" ", "")
for _ in range(5):
    bad_tun = tunnel.TunnelSession(
        ws_url=f"ws://127.0.0.1:{WS_PORT}/v1/drop/{r6}",
        role="receiver",
        peer_role="sender",
        first_role="sender",
        psk=tunnel.derive_short_secret_key(r6, "BBBB-BBBB", "doodle-drop"),
        domain="doodle-drop",
    ).connect_async()
    bad_tun.over.wait(3)
time.sleep(0.3)
ok("drop 5 wrong codes kills room", drop.state()["active"] is None and "five times" in drop.state()["error"], drop.state())


# ---------------------------------------------------------------- 3. A phone, added and used through the relay
locked_flag = {"on": False}
rhelp.locked = lambda: locked_flag["on"]
phone.hooks["locked"] = lambda: locked_flag["on"]
clip.seed_dev()


class FarPhone:
    """The page on the phone, in Python: knows a code, proves who it is, then speaks the phone protocol through the tunnel."""
    def __init__(self, code, key=None, cheat=None):
        self.key, self.cheat = key or ec.generate_private_key(ec.SECP256R1()), cheat
        self.pub = self.key.public_key().public_bytes(ser.Encoding.DER, ser.PublicFormat.SubjectPublicKeyInfo)
        self.id = hashlib.sha256(self.pub).hexdigest()[:32]
        self.got, self.bin, self.rest = [], {}, ""
        chan, psk = tunnel.derive_pairing_keys(code, "doodle-phone-relay")
        self.tun = tunnel.TunnelSession(ws_url=f"ws://127.0.0.1:{WS_PORT}/v1/phone/{chan}", role="phone", peer_role="computer", first_role="computer", psk=psk, domain="doodle-phone-relay",
                                        on_json=lambda _t, m: self.heard(m["t"]), on_binary=lambda _t, b: self.bin.setdefault(int.from_bytes(b[:4], "big"), bytearray()).extend(b[4:]), on_close=lambda _t, _w: self.got.append(("gone", {}, {}))).connect_async()

    def heard(self, text):
        self.rest += text
        *lines, self.rest = self.rest.split("\n")
        for line in lines:
            m = json.loads(line)
            if m["type"] == "doodle.identity":
                r, s = utils.decode_dss_signature(self.key.sign(f"doodle-web-1|{m['body']['nonce']}|{m['body']['print']}|{self.cheat or self.tun.mark}".encode(), ec.ECDSA(hashes.SHA256())))
                self.say("identity", {"deviceId": self.id, "deviceName": "Test iPhone", "deviceType": "phone", "protocolVersion": 1, "os": "web", "pub": base64.b64encode(self.pub).decode(),
                                      "sig": base64.b64encode(r.to_bytes(32, "big") + s.to_bytes(32, "big")).decode(), "incomingCapabilities": ["clipboard", "share.request", "ask", "answer", "event"]})
            self.got.append((m["type"].split(".", 1)[1], m["body"], m))

    def say(self, kind, body, **more):
        self.tun.send_json({"t": phone.packet(kind, body, **more).decode()})

    def last(self, kind, t=5):
        return until(lambda: next((b for k, b, _ in reversed(self.got) if k == kind), None), t)

    def ask(self, what, **b):
        n = f"q{time.time_ns()}"
        self.say("ask", {"n": n, "what": what, **b})
        return until(lambda: next((x for k, x, _ in self.got if k == "answer" and x.get("n") == n), None), 5)


def until(f, t=5):
    end = time.time() + t
    while time.time() < end:
        if v := f():
            return v
        time.sleep(0.05)
    return f()


threading.Thread(target=phonerelay.watcher, daemon=True).start()
pst = phone.act("add", {})["invite"]
ok("one code and one page to open", len(tunnel.clean_code(pst["code"])) == 20 and pst["link"] == f"{phoneweb.SITE}#{pst['code']}" and pst["page"] == "doodleos.kvchub.com/phone", pst)
ok("the computer waits on the relay", until(lambda: "add" in phonerelay._tuns and any(k[0] == "phone" for k in ROOMS)))

bad_phone = FarPhone(pst["code"], cheat="00" * 32)
time.sleep(1.2)
ok("a signature for another line is refused", not phone.paired() and not phone.state()["found"], phone.state()["found"])
bad_phone.tun.close()
time.sleep(0.5)

ph = FarPhone(pst["code"])
ok("the code is enough: nothing to compare", ph.last("identity") and (ph.say("pair", {"pair": True, "timestamp": int(time.time())}), until(lambda: ph.id in phone.paired()))[1], phone.state()["found"])
way = ph.last("way")
ok("it gets a secret of its own for coming back", way and len(tunnel.clean_code(way["far"])) == 20 and way["far"] != pst["code"], way)
ok("and the code is used up", not phone.state()["adding"] and until(lambda: "add" not in phonerelay._wanted()))

long = "ü" * 30000 + "✓"
phone.copied({"kind": "text", "text": long})
ok("a long clipboard text", (ph.last("clipboard") or {}).get("content") == long)
big = os.urandom(400_001)
(TMP / "home" / "Desktop" / "a.bin").write_bytes(big)
phone.act("send", {"paths": [str(TMP / "home" / "Desktop" / "a.bin")]})
off = until(lambda: next((m for k, _b, m in ph.got if k == "share.request"), None))
ok("a file to the phone", off and until(lambda: bytes(ph.bin.get(off["payloadTransferInfo"]["stream"], b"")) == big, 15))
ph.say("share.request", {"filename": "../../x y.bin"}, payloadSize=len(big), payloadTransferInfo={"stream": 7})
for i in range(0, len(big), 16000):
    ph.tun.send_bytes(b"\0\0\0\7" + big[i:i + 16000])
f = TMP / "home" / "Downloads" / "x y.bin"
ok("a file from the phone lands in Downloads, whatever it's called", until(lambda: f.exists() and f.read_bytes() == big, 15), list((TMP / "home").rglob("x y*")))

# coming back: only with its own secret, and only as itself
ph.tun.close()
ok("it's gone", until(lambda: ph.id not in phone._links))
ok("the computer waits for it", until(lambda: ph.id in phonerelay._tuns and phonerelay._tuns[ph.id]["code"] == way["far"]))
time.sleep(0.5)
other = FarPhone(way["far"])
time.sleep(1.2)
ok("another phone can't use that secret", other.id not in phone._links and other.id not in phone.paired())
other.tun.close()
time.sleep(0.5)
ph = FarPhone(way["far"], key=ph.key)
ok("comes back by itself", until(lambda: ph.id in phone._links))
phone.act("forget", {"id": ph.id})
ok("removed: the phone hears it, and nobody waits for it any more", until(lambda: ph.last("pair", 1) == {"pair": False}) and not phone.paired() and until(lambda: not phonerelay._tuns))

ok("notifications only go to the browsers' own services", all(phonepush.allowed(u) for u in ("https://web.push.apple.com/x", "https://fcm.googleapis.com/fcm/send/x", "https://updates.push.services.mozilla.com/wpush/v2/x", "https://db5p.notify.windows.com/w/?t=x"))
   and not any(phonepush.allowed(u) for u in ("http://web.push.apple.com/x", "https://web.push.apple.com.evil.example/x", "https://evil.example/web.push.apple.com", "https://127.0.0.1/x", "https://a@fcm.googleapis.com/x", "https://fcm.googleapis.com:8443/x")))
# the example in RFC 8291, section 5
_u = phonepush._u
_priv = ec.derive_private_key(int.from_bytes(_u("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"), "big"), ec.SECP256R1())
ok("notifications are locked as RFC 8291 says", phonepush._b(phonepush.lock({"p256dh": "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4", "auth": "BTBZMqHH6r4Tts7J_aSIgg"}, b"When I grow up, I want to be a watermelon", _u("DGv6ra1nlYgDCS1FRnbzlw"), _priv))
   == "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN")
phonerelay.stop()


# ---------------------------------------------------------------- 4. Emergency Remote Lock & gtklock banner
lock_calls = []
bio.hooks.update(remote_banner=remotelock.banner_text, remote_unlocked=remotelock.clear_active)
remotelock.hooks["lock_screen"] = lambda: lock_calls.append("locked")

# Start watcher thread and arm Remote Lock
threading.Thread(target=remotelock.watcher, daemon=True).start()
rst = remotelock.act("toggle", {"on": True})
rcode = rst["code"]
r_chan, r_key = tunnel.derive_pairing_keys(rcode, "doodle-remote-lock")

for _ in range(30):
    if remotelock.state()["listening"]:
        break
    time.sleep(0.1)
ok("remote lock armed & listening on WS", remotelock.state()["listening"])

# Send live lock envelope through HTTP POST -> relay pushes over live WS -> immediate lock!
now_ts = int(time.time())
env1 = tunnel.seal_json(r_key, "lock", {"do": "lock", "at": now_ts, "message": "If found please call +1-555-0142"})
req = urllib.request.Request(
    f"http://127.0.0.1:{HTTP_PORT}/v1/lock/{r_chan}",
    data=json.dumps({"data": env1}).encode(),
    headers={"Content-Type": "application/json"},
)
resp = json.loads(urllib.request.urlopen(req, timeout=5).read())
ok("remote lock pushed live", resp["delivered"] == "live", resp)

for _ in range(30):
    if lock_calls:
        break
    time.sleep(0.1)
hint_file = TMP / "run" / "doodle" / "lock-hint"
ok("remote lock triggered lock_screen()", lock_calls == ["locked"])
ok("gtklock lock-hint banner written", hint_file.is_file() and "If found please call +1-555-0142" in hint_file.read_text(), hint_file.read_text() if hint_file.exists() else "")
ok("bio remote_banner hook active (pauses face/finger auto-unlock)", "If found please call +1-555-0142" in bio.hooks["remote_banner"]())

# Replay attack with same or older timestamp rejected
ok("replay envelope rejected", remotelock.apply_envelope(r_key, {"data": env1}) is False)

# Simulate password unlock clearing banner
bio.hooks["remote_unlocked"]()
ok("password unlock clears remote lock state & banner", not remotelock.state()["active"] and bio.hooks["remote_banner"]() == "" and hint_file.read_text() == "")

# Offline burn-on-wake HTTP poll: switch cloud HTTP to HTTP_PORT while WS is disconnected
remotelock._close_ws()
cloud.server = lambda: f"http://127.0.0.1:{HTTP_PORT}"
env2 = tunnel.seal_json(r_key, "lock", {"do": "lock", "at": now_ts + 10, "message": "Left at library desk"})
req2 = urllib.request.Request(
    f"http://127.0.0.1:{HTTP_PORT}/v1/lock/{r_chan}",
    data=json.dumps({"data": env2}).encode(),
    headers={"Content-Type": "application/json"},
)
resp2 = json.loads(urllib.request.urlopen(req2, timeout=5).read())
ok("offline lock queued until wake", resp2["delivered"] == "queued_until_wake", resp2)
ok("poll_once() consumes & locks on wake", remotelock.poll_once() is True and "Left at library desk" in hint_file.read_text())
ok("second poll_once() sees null (burned on first read)", remotelock.poll_once() is False)

shutil.rmtree(TMP, ignore_errors=True)
print("ALL OK" if not bad else f"{bad} BAD", flush=True)
os._exit(0 if not bad else 1)
