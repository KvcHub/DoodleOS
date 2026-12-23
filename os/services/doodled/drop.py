"""Doodle Drop: a file or a bit of text from one screen to another, with a code.

Encrypted on the way (ECDH P-256 + AES-256-GCM) and passed straight through the relay room (`wss://<cloud>/v1/drop/<room>`)
to a browser (/drop/) or another DoodleOS computer; the cloud keeps nothing. A file only comes once the person receiving it
said yes: the sender sends its name and size, waits for {"kind": "accept"} (or "decline"), and only then the file.
"""
import mimetypes
import os
import re
import subprocess
import threading
import time
from pathlib import Path

import cloud
import phone
import store
import tunnel

CHUNK = 64 * 1024
MAX_DROP_BYTES = 2 * 1024**3  # 2 GiB safety ceiling
_lock = threading.RLock()
_cur = None
_history = []  # recent transfers in this session only (in RAM)
_last_err = ""
hooks = {"open": lambda pane: None, "notify": lambda title, body="": None}


def _safe_filename(raw: str) -> str:
    base = os.path.basename(str(raw or "").replace("\\", "/"))
    base = re.sub(r"[\x00-\x1f/\\]+", "_", base).strip().lstrip(".")
    return (base[:180] or "doodle-drop.bin")


def _unique_download_path(name: str) -> Path:
    dl = store.HOME / "Downloads"
    dl.mkdir(parents=True, exist_ok=True)
    safe = _safe_filename(name)
    stem, ext = os.path.splitext(safe)
    cand = dl / safe
    n = 2
    while cand.exists():
        cand = dl / f"{stem} ({n}){ext}"
        n += 1
    return cand


def _parse_code_or_link(code: str, secret: str = "") -> tuple[str, str]:
    text = f"{code or ''} {secret or ''}".strip()
    m = re.search(r"#?(\d{3}\s*\d{3})\s*[-.·:\s]*\s*([A-Za-z0-9]{4}[-\s]*[A-Za-z0-9]{4})", text)
    if m:
        return re.sub(r"\D", "", m.group(1)), tunnel.clean_code(m.group(2))
    r = re.sub(r"\D", "", str(code or ""))
    s = tunnel.clean_code(secret)
    if len(r) != 6 or len(s) != 8:
        raise ValueError("That code isn’t complete. It looks like 482 913 KTRX-9PWM.")
    return r, s


def _changed():
    store.broadcast({"type": "drop", "drop": state()})


class DropJob:
    def __init__(self, way: str, room: str, secret: str, path: Path | None = None, note: str = ""):
        self.way = way  # "send" | "recv"
        self.room = room
        self.secret = secret
        self.path = path
        self.note = note[:20_000]
        self.name = path.name if path else ("Note" if note else "")
        self.size = path.stat().st_size if path else len(self.note.encode())
        self.done_bytes = 0
        self.pct = 0
        self.status = "waiting" if way == "send" else "connecting"
        self.since = time.time()
        self.tun: tunnel.TunnelSession | None = None
        self.qr: str | None = None
        self.link: str | None = None

        self._tmp_path: Path | None = None
        self._tmp_fp = None
        self._final_path: Path | None = None
        self._recv_note = ""
        self.accepted = False          # receiving: the person said yes to the file
        self._eof = False              # receiving: all of it is here (an older sender doesn't wait for the yes)

    def start(self):
        base = cloud.server()
        if not base:
            raise ValueError("Doodle Drop opens together with the DoodleOS cloud.")
        ws_base = re.sub(r"^http", "ws", base)
        psk = tunnel.derive_short_secret_key(self.room, self.secret, "doodle-drop")
        if self.way == "send":
            self.link = f"{base}/drop/#{self.room}-{self.secret}"
            self.qr = tunnel.qr_svg_data_url(self.link)

        self.tun = tunnel.TunnelSession(
            ws_url=f"{ws_base}/v1/drop/{self.room}",
            role="sender" if self.way == "send" else "receiver",
            peer_role="receiver" if self.way == "send" else "sender",
            first_role="sender",
            psk=psk,
            domain="doodle-drop",
            on_ready=self._on_ready,
            on_json=self._on_json,
            on_binary=self._on_binary,
            on_close=self._on_close,
        ).connect_async()
        if self.way == "send":
            threading.Thread(target=self._watch_idle, daemon=True).start()

    def _watch_idle(self):
        while self.tun and not self.tun.over.wait(5):
            if self.status in ("waiting", "asking") and time.time() - self.since > 900:
                self.tun.close("Nobody took it for 15 minutes, so it stopped.")
                return

    def _on_ready(self, tun: tunnel.TunnelSession):
        self.status = "connected"
        _changed()
        if self.way != "send":
            return
        try:
            if self.path:
                mime = mimetypes.guess_type(self.path.name)[0] or "application/octet-stream"
                tun.send_json({"kind": "file", "name": self.path.name, "mime": mime, "size": self.size, "note": self.note, "ask": 1})
                self.status = "asking"                       # the file goes once they said yes (_on_json "accept")
                _changed()
            else:
                tun.send_json({"kind": "note", "note": self.note})
                self.pct = 100
                self.status = "finishing"
                _changed()
        except OSError as e:
            tun.close(f"Could not send: {e}")

    def _stream(self, tun: tunnel.TunnelSession):
        self.status = "streaming"
        _changed()
        try:
            last_push = 0.0
            with open(self.path, "rb") as fp:
                while not tun.over.is_set():
                    buf = fp.read(CHUNK)
                    if not buf:
                        break
                    tun.send_bytes(buf)
                    self.done_bytes += len(buf)
                    self.pct = min(100, round(self.done_bytes * 100 / max(1, self.size)))
                    now = time.time()
                    if now - last_push > 0.2:
                        last_push = now
                        _changed()
            tun.send_json({"kind": "eof"})
            self.status = "finishing"
            _changed()
        except OSError as e:
            tun.close(f"Could not read the file: {e}")

    def _on_json(self, tun: tunnel.TunnelSession, msg: dict):
        kind = msg.get("kind")
        if self.way == "send" and kind == "accept" and self.status == "asking":
            threading.Thread(target=self._stream, args=(tun,), daemon=True).start()
            return
        if self.way == "send" and kind == "decline":
            tun.close("They said no to the file.")
            return
        if self.way == "send" and kind == "done":
            self._complete()
            tun.close()
            return
        if self.way != "recv":
            return

        if kind == "note":
            self._recv_note = str(msg.get("note") or "")[:20_000]
            self.name = "Encrypted note"
            self.pct = 100
            tun.send_json({"kind": "done"})
            self._complete()
            tun.close()
        elif kind == "file":
            if self._tmp_path or self.accepted:               # one yes is for one file: a second name can't ride along
                tun.close("The other side tried to send something else.")
                return
            sz = int(msg.get("size") or 0)
            if sz < 0 or sz > MAX_DROP_BYTES:
                tun.close("That file is larger than the 2 GB live stream limit.")
                return
            self.name = _safe_filename(msg.get("name") or "doodle-drop.bin")
            self.size = sz
            self._recv_note = str(msg.get("note") or "")[:20_000]
            tmp = store.HOME / ".cache" / "doodle-drop"           # not in Downloads until the person said yes
            tmp.mkdir(parents=True, exist_ok=True, mode=0o700)
            self._tmp_path = tmp / f"{self.room}-{os.getpid()}.part"
            self._tmp_fp = open(self._tmp_path, "wb")
            self.status = "asking"
            hooks["notify"]("Doodle Drop", f"Save {self.name}? Open Doodle Drop to say yes or no.")
            _changed()
        elif kind == "eof" and self._tmp_fp:
            self._tmp_fp.close()
            self._tmp_fp = None
            self._eof = True
            if self.accepted:
                self._save(tun)

    def _save(self, tun: tunnel.TunnelSession):
        dest = _unique_download_path(self.name)
        os.replace(self._tmp_path, dest)
        self._tmp_path = None
        self._final_path = dest
        self.name = dest.name
        self.pct = 100
        tun.send_json({"kind": "done"})
        self._complete()
        tun.close()

    def answer(self, yes: bool):
        """Receiving: the person's yes or no to the file."""
        if self.way != "recv" or self.status != "asking" or not self.tun:
            return
        if not yes:
            self.tun.send_json({"kind": "decline"})
            self.tun.close("")
            return
        self.accepted = True
        self.status = "streaming"
        self.tun.send_json({"kind": "accept"})
        _changed()
        if self._eof:
            self._save(self.tun)

    def _on_binary(self, tun: tunnel.TunnelSession, chunk: bytes):
        if self.way != "recv" or not self._tmp_fp:
            return
        if self.done_bytes + len(chunk) > MAX_DROP_BYTES:
            tun.close("Stream exceeded maximum size.")
            return
        self._tmp_fp.write(chunk)
        self.done_bytes += len(chunk)
        if self.size > 0:
            self.pct = min(100, round(self.done_bytes * 100 / self.size))
        _changed()

    def _complete(self):
        global _cur
        with _lock:
            self.status = "done"
            item = {
                "way": self.way,
                "name": self.name,
                "size": self.size,
                "path": str(self._final_path or self.path or ""),
                "note": self._recv_note if self.way == "recv" else self.note,
                "at": time.time(),
            }
            _history.insert(0, item)
            del _history[10:]
            if _cur is self:
                _cur = None
        if self.way == "recv":
            hooks["notify"]("Doodle Drop arrived", f"{self.name} is in Downloads." if self._final_path else "Encrypted note received.")
        else:
            hooks["notify"]("Doodle Drop sent", f"{self.name} arrived end-to-end.")
        _changed()

    def _cleanup_partial(self):
        if self._tmp_fp:
            try:
                self._tmp_fp.close()
            except OSError:
                pass
            self._tmp_fp = None
        if self._tmp_path:
            self._tmp_path.unlink(missing_ok=True)
            self._tmp_path = None

    def _on_close(self, _tun, why: str):
        global _cur, _last_err
        self._cleanup_partial()
        with _lock:
            if self.status != "done" and _cur is self:
                _cur = None
                if why:
                    _last_err = why
        _changed()


def start_send(path_str: str = "", note: str = "", open_pane: bool = False):
    global _cur, _last_err
    p = None
    if path_str:
        p = Path(path_str).expanduser().resolve()
        if not p.is_file():
            raise ValueError("Choose a regular file to send.")
    elif not note.strip():
        picked = phone.pick() if not store.DEV else []
        if not picked:
            raise ValueError("No file picked.")
        p = Path(picked[0]).resolve()
        if not p.is_file():
            raise ValueError("Choose a regular file to send.")

    stop()
    room, secret = tunnel.new_room_and_secret()
    job = DropJob("send", room, secret, path=p, note=note.strip())
    _last_err = ""
    job.start()
    with _lock:
        _cur = job
    _changed()
    if open_pane:
        hooks["open"]("drop")
    return state()


def start_receive(code: str, secret: str = ""):
    global _cur, _last_err
    room, sec = _parse_code_or_link(code, secret)
    stop()
    job = DropJob("recv", room, sec)
    _last_err = ""
    job.start()
    with _lock:
        _cur = job
    _changed()
    return state()


def answer(yes: bool):
    with _lock:
        c = _cur
    if c:
        c.answer(yes)
    return state()


def stop():
    global _cur
    with _lock:
        c, _cur = _cur, None
    if c and c.tun:
        c.tun.close()
        c._cleanup_partial()
    _changed()
    return state()


def state(_q=None):
    with _lock:
        c = _cur
        hist = list(_history)
        err = _last_err
    base = cloud.server()
    return {
        "cloud": bool(base),
        "page": f"{base}/drop/" if base else None,
        "active": {
            "way": c.way,
            "status": c.status,
            "name": c.name,
            "size": c.size,
            "pct": c.pct,
            "code": f"{c.room[:3]} {c.room[3:]}",
            "secret": f"{c.secret[:4]}-{c.secret[4:]}",
            "link": c.link,
            "qr": c.qr,
        } if c else None,
        "history": hist,
        "error": err,
    }


def act(a: str, b: dict):
    if a == "send":
        return start_send(str(b.get("path") or ""), str(b.get("note") or ""), bool(b.get("open_pane")))
    if a == "receive":
        return start_receive(str(b.get("code") or ""), str(b.get("secret") or ""))
    if a in ("accept", "decline"):
        return answer(a == "accept")
    if a == "stop":
        return stop()
    if a == "clear":
        global _last_err
        with _lock:
            _history.clear()
            _last_err = ""
        _changed()
        return state()
    raise ValueError("Unknown action")


def files_menu():
    """Files: right-click › Scripts › Send with Doodle Drop."""
    f = store.HOME / ".local" / "share" / "nautilus" / "scripts" / "Send with Doodle Drop"
    want = '#!/bin/sh\nexec doodlectl drop-send "$@"\n'
    try:
        if not store.DEV and (not f.exists() or f.read_text() != want):
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(want)
            f.chmod(0o755)
    except OSError as e:
        print(f"drop: {e}", flush=True)


SECTION = {"drop": (state, act)}
