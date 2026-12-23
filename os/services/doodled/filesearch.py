"""Finds files by what's in them.

Two ways, used together: by the words (SQLite's full-text index, works on every computer) and by the meaning (a small
model on this computer turns text into numbers; texts about the same thing get similar numbers, in many languages).
The second one downloads 121 MB and is off until the person turns it on in Settings › File Search.

Reading files happens in its own calm process (`python3 filesearch.py index`), which stops for low-power mode and can crash
on a strange file without taking the desktop along. The index is one file in Home that only this account can read, and it
goes nowhere."""
import json
import os
import re
import signal
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import store
import textof

CHUNK, OVERLAP, MOST_CHUNKS = 900, 120, 80
SKIP_DIRS = {"node_modules", "__pycache__", "venv", "target", "build", "dist", "site-packages", "Games", "Trash"}
_proc = None
_state = {"running": False, "done": 0, "total": 0, "files": 0, "meaning": 0}
_vec = {"stamp": None, "ids": None, "m": None}
_lock = threading.Lock()
_wake = threading.Event()

def db_path():
    return store.DATA / "search.db"

def connect(write=False):
    p = db_path()
    if write:
        p.parent.mkdir(parents=True, exist_ok=True)
        os.close(os.open(p, os.O_CREAT | os.O_RDWR, 0o600))
    elif not p.exists():
        return None
    c = sqlite3.connect(p if write else f"file:{p}?mode=ro", uri=not write, timeout=20)
    if write:
        c.executescript("""pragma journal_mode=wal; pragma synchronous=normal;
            create table if not exists files(path text primary key, mtime real, size integer, done integer default 0);
            create table if not exists chunks(id integer primary key, path text, n integer, text text, vec blob);
            create index if not exists chunks_path on chunks(path);
            create virtual table if not exists words using fts5(text, content='chunks', content_rowid='id', tokenize='unicode61 remove_diacritics 2');
            create trigger if not exists chunks_in after insert on chunks begin insert into words(rowid, text) values (new.id, new.text); end;
            create trigger if not exists chunks_out after delete on chunks begin insert into words(words, rowid, text) values ('delete', old.id, old.text); end;""")
    return c

def chunks(t):
    """Pieces of about a paragraph that overlap a little, cut where a sentence or line ends."""
    out, i = [], 0
    while i < len(t) and len(out) < MOST_CHUNKS:
        j = min(i + CHUNK, len(t))
        if j < len(t):
            cut = max(t.rfind(x, i + CHUNK // 2, j) for x in ("\n\n", ". ", "\n", "! ", "? "))
            j = cut + 1 if cut > 0 else j
        piece = t[i:j].strip()
        if len(piece) > 2:
            out.append(piece)
        if j >= len(t):
            break
        i = max(j - OVERLAP, i + 1)
    return out

# ---------------------------------------------------------------- the calm process
def wanted(skip):
    """{path: (mtime, size)} of every file in Home worth reading."""
    out, skip = {}, {str((store.HOME / s).resolve()) for s in skip}
    def walk(d, depth):
        if depth > 10 or len(out) >= 40000 or str(d) in skip:
            return
        try:
            with os.scandir(d) as it:
                for e in it:
                    if e.name.startswith(".") or e.name in SKIP_DIRS or e.is_symlink():
                        continue
                    if e.is_dir():
                        if not os.path.exists(os.path.join(e.path, ".git")):     # source code has its own search
                            walk(e.path, depth + 1)
                    elif textof.can(e.name):
                        s = e.stat()
                        if 0 < s.st_size <= textof.BIGGEST:
                            out[e.path] = (round(s.st_mtime, 2), s.st_size)
        except OSError:
            pass
    walk(str(store.HOME), 0)
    return out

def private(path):
    """In a folder the person told File Search to leave alone (Settings › File Search)?"""
    p = os.path.realpath(path)
    return any(p == s or p.startswith(s + os.sep) for s in (str((store.HOME / d).resolve()) for d in store.get("files_ai").get("skip") or []))

def embed(texts):
    """Numbers for texts, from the small model (DoodleRunner). Normal length 1, so a dot product says how alike they are."""
    import numpy as np
    run = Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp")) / "doodle"
    port, token = int((run / "port").read_text()) + 1, (run / "token").read_text().strip()
    req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/embeddings", data=json.dumps({"input": [t[:1500] for t in texts], "model": "search"}).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer " + token})
    with urllib.request.urlopen(req, timeout=300) as r:
        d = sorted(json.load(r)["data"], key=lambda x: x["index"])
    m = np.array([x["embedding"] for x in d], dtype=np.float32)
    return m / np.maximum(np.linalg.norm(m, axis=1, keepdims=True), 1e-9)

def embed_safely(texts):
    """Like embed, when one piece is too long for the model (it counts tokens, not letters): one by one, shorter and shorter."""
    import numpy as np
    from urllib.error import HTTPError
    try:
        return embed(texts)
    except HTTPError as e:
        if e.code not in (400, 413, 500):
            raise
    out = []
    for t in texts:
        for n in (1500, 700, 350, 150):
            try:
                out.append(embed([t[:n]])[0])
                break
            except HTTPError as e:
                if e.code not in (400, 413, 500):
                    raise
        else:
            out.append(None)                  # nothing can be done with this piece; words still find it
    size = next((len(v) for v in out if v is not None), 384)
    return [np.zeros(size, np.float32) if v is None else v for v in out]

def _say(**k):
    print(json.dumps(k), flush=True)

def index(meaning, skip):
    """Brings the index up to date, newest files first, then gives the pieces their numbers."""
    os.nice(15)
    c = connect(write=True)
    now, had = wanted(skip), {p: (m, s) for p, m, s in c.execute("select path, mtime, size from files")}
    for p in [p for p in had if p not in now]:
        c.execute("delete from chunks where path=?", (p,))
        c.execute("delete from files where path=?", (p,))
    todo = sorted((p for p, v in now.items() if had.get(p) != v), key=lambda p: -now[p][0])
    c.commit()
    for i, p in enumerate(todo):
        t = textof.text(p)
        c.execute("delete from chunks where path=?", (p,))
        c.executemany("insert into chunks(path, n, text) values (?, ?, ?)", [(p, n, x) for n, x in enumerate(chunks(t))])
        c.execute("insert or replace into files values (?, ?, ?, 1)", (p, *now[p]))
        if i % 25 == 24 or i == len(todo) - 1:
            c.commit()
            _say(done=i + 1, total=len(todo), what="read")
        time.sleep(0.01)
    if meaning:
        import numpy as np
        left = c.execute("select count(*) from chunks where vec is null").fetchone()[0]
        total, bad = left, 0
        while left and bad < 3:
            rows = c.execute("select id, path, text from chunks where vec is null order by id limit 16").fetchall()
            try:
                # The file's name says a lot about what a piece is about.
                v = embed_safely([os.path.splitext(os.path.basename(p))[0] + "\n" + t for _, p, t in rows])
            except (OSError, ValueError, KeyError) as e:
                bad += 1
                _say(error=str(e)[:200])
                time.sleep(5)
                continue
            c.executemany("update chunks set vec=? where id=?", [(x.astype(np.float16).tobytes(), r[0]) for x, r in zip(v, rows)])
            c.commit()
            bad = 0
            left -= len(rows)
            _say(done=total - left, total=total, what="meaning")
            time.sleep(0.15)                     # leaves room for whatever the person is doing
    elif meaning is False:                       # turned off: the numbers go. None (on battery): they stay, new ones wait
        c.execute("update chunks set vec=null where vec is not null")
        c.commit()
    c.execute("pragma wal_checkpoint(truncate)")
    c.close()

# ---------------------------------------------------------------- in doodled
def meaning_on():
    import models
    return bool(store.get("files_ai")["enabled"] and models.extra("search")["installed"])

def _counts():
    try:
        c = connect()
        if c:
            with c:
                _state["files"] = c.execute("select count(*) from files").fetchone()[0]
                _state["meaning"] = c.execute("select count(distinct path) from chunks where vec is not null").fetchone()[0]
            c.close()
    except sqlite3.Error:
        pass

def watcher():
    """Keeps the index fresh: a while after logging in, then every 10 minutes, or sooner when asked."""
    global _proc
    if store.DEV:
        return
    _wake.wait(45)
    while True:
        _wake.clear()
        import energy
        cfg = store.get("files_ai")
        if cfg["contents"] and not energy.saving():
            meaning = meaning_on()
            bats = energy.batteries()
            if meaning and bats and bats[0]["status"] == "Discharging" and bats[0]["pct"] < 50:
                meaning = None                   # words only for now; keeps what's there
            _run_index(meaning, cfg.get("skip") or [])
        _wake.wait(600)

def _run_index(meaning, skip):
    global _proc
    try:
        _proc = subprocess.Popen([sys.executable, __file__, "index", json.dumps({"meaning": bool(meaning), "keep": meaning is None, "skip": skip})],
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, start_new_session=True)
        _state.update(running=True, done=0, total=0)
        last = 0
        for line in _proc.stdout:
            try:
                _state.update(json.loads(line))
            except ValueError:
                continue
            if time.time() - last > 2:
                last = time.time()
                _counts()
                store.broadcast({"type": "filesearch", "state": dict(_state)})
        _proc.wait()
    except OSError as e:
        print(f"filesearch: {e}", flush=True)
    finally:
        _proc = None
        _state["running"] = False
        _counts()
        store.broadcast({"type": "filesearch", "state": dict(_state)})
        for f in done:
            f()

done = []                          # who wants to know that the index is fresh (smart folders)

def _stop():
    p = _proc
    if p and p.poll() is None:
        try:
            os.killpg(p.pid, signal.SIGTERM)
        except OSError:
            pass

def _matrix(c):
    """All the numbers in memory, read again when the index changed."""
    import numpy as np
    st = tuple(os.stat(f).st_mtime_ns if os.path.exists(f) else 0 for f in (db_path(), f"{db_path()}-wal"))
    with _lock:
        if _vec["stamp"] == st:
            return _vec["ids"], _vec["m"]
    ids, raw = [], []
    for i, v in c.execute("select id, vec from chunks where vec is not null"):
        ids.append(i)
        raw.append(v)
    m = np.frombuffer(b"".join(raw), dtype=np.float16).reshape(len(ids), -1).astype(np.float32) if ids else None
    with _lock:
        _vec.update(stamp=st, ids=ids, m=m)
    return ids, m

def _snippet(text, words, n=170):
    """The piece of text around the first word that was looked for."""
    t = " ".join(text.split())
    low = t.lower()
    at = min((i for i in (low.find(w) for w in words) if i >= 0), default=0)
    a = max(0, at - 50)
    a = t.rfind(" ", 0, a) + 1 if a else 0
    return ("…" if a else "") + t[a:a + n] + ("…" if a + n < len(t) else "")

def find(q, meaning=True, limit=10):
    """[{path, text, why}], best first."""
    q = str(q or "").strip()[:300]
    words = [w for w in re.findall(r"\w+", q.lower()) if len(w) > 1]
    if not words:
        return []
    if store.DEV:
        return [{"path": str(store.HOME / "Documents" / "Lease 2026.pdf"), "text": f"…pets are welcome up to 10 kg; tell the landlord about {words[-1]} in writing…", "why": "meaning"}]
    c = connect()
    if not c:
        return []
    best = {}                                    # path -> [score, chunk id, why]
    def add(ranked, why, weight):
        for rank, i in enumerate(ranked):
            row = c.execute("select path from chunks where id=?", (i,)).fetchone()
            if row:
                s = weight / (12 + rank)
                cur = best.get(row[0])
                if not cur:
                    best[row[0]] = [s, i, why]
                elif why != cur[2]:
                    cur[0] += s
    try:
        with c:
            small = [w for w in words if len(w) > 3] or words          # "what does my lease say about pets": the long words matter
            for expr, weight in ((" ".join(f'"{w}"*' for w in words), 1.4), (" OR ".join(f'"{w}"*' for w in small), 0.8)):
                try:
                    add([r[0] for r in c.execute("select rowid from words where words match ? order by bm25(words) limit 30", (expr,))], "words" if weight > 1 else "some words", weight)
                except sqlite3.OperationalError:
                    pass
            if meaning and meaning_on():
                try:
                    import numpy as np
                    ids, m = _matrix(c)
                    if ids:
                        v = embed([q])[0]
                        score = m @ v
                        top = np.argsort(-score)[:30]
                        # Any two texts are a bit alike. A real hit stands far out from this index's usual level; with few pieces
                        # there is no usual level yet, so a fixed one is used.
                        usual = float(score.mean() + 5.5 * score.std()) if len(ids) >= 300 else 0.62
                        floor = max(usual, float(score[top[0]]) - 0.09)
                        add([ids[k] for k in top if score[k] >= floor], "meaning", 1.2)
                except (OSError, ValueError, ImportError) as e:
                    print(f"filesearch: {type(e).__name__}: {e}", flush=True)
            out = []
            for p, (s, i, why) in sorted(best.items(), key=lambda kv: -kv[1][0]):
                if os.path.exists(p):
                    t = c.execute("select text from chunks where id=?", (i,)).fetchone()[0]
                    out.append({"path": p, "text": _snippet(t, words), "why": why})
                if len(out) >= limit:
                    break
            return out
    except sqlite3.Error as e:
        print(f"filesearch: {e}", flush=True)
        return []
    finally:
        c.close()

def state():
    import models
    _counts()
    return {**store.get("files_ai"), **_state, "model": models.extra("search")}

def act(a, b):
    import models
    if a == "set":
        v = {}
        if "contents" in b:
            v["contents"] = bool(b["contents"])
            if not v["contents"]:
                v["enabled"] = False
        if "enabled" in b:
            v["enabled"] = bool(b["enabled"])
            if v["enabled"] and not models.extra("search")["installed"]:
                models.download("search")
        if isinstance(b.get("skip"), list):
            v["skip"] = [str(s).strip().strip("/")[:200] for s in b["skip"] if str(s).strip().strip("/") and ".." not in str(s)][:50]
        store.update("files_ai", v)
        _stop()
        if v.get("contents") is False:
            _forget()
        _wake.set()
    elif a == "now":
        _wake.set()
    elif a == "forget":
        _stop()
        _forget()
        _wake.set()
    else:
        raise ValueError("unknown action")
    return state()

def _forget():
    for _ in range(30):
        if not _proc:
            break
        time.sleep(0.1)
    for f in (db_path(), f"{db_path()}-wal", f"{db_path()}-shm"):
        try:
            os.remove(f)
        except OSError:
            pass
    with _lock:
        _vec.update(stamp=None, ids=None, m=None)

GET = {"search/inside": lambda q: find(q.get("q", ""), limit=6)}
SECTION = {"files": (state, act)}

if __name__ == "__main__" and sys.argv[1:2] == ["index"]:
    _o = json.loads(sys.argv[2])
    index(None if _o["keep"] else _o["meaning"], _o["skip"])
