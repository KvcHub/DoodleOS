"""On-device AI models: catalog, download (resumable, checksum-verified), delete, choose.

Models are Liquid AI LFM2 1.2B (text-only, tiny for Chromebooks/low-RAM PCs) and
Google Gemma 4 (Apache 2.0) GGUF files from Hugging Face, which need no account
to download. DoodleRunner reads the chosen model from settings.
"""
import hashlib
import http.client
import json
import os
import threading
import time
import urllib.error
import urllib.request

import store

DIR = store.DATA / "models"
HF = "https://huggingface.co"
CATALOG = [
    {"id": "lfm2-1.2b", "name": "LFM2 1.2B", "ram_gb": 2, "speed": "Instant",
     "desc": "Tiny and very fast. Best for Chromebooks and 4 GB computers (text only).",
     "model": ("LiquidAI/LFM2-1.2B-GGUF", "LFM2-1.2B-Q4_K_M.gguf", 730_893_248)},
    {"id": "gemma-4-e2b", "name": "Gemma 4 E2B", "ram_gb": 6, "speed": "Fastest",
     "desc": "Smallest. Good for 8 GB computers and Raspberry Pi.",
     "model": ("ggml-org/gemma-4-E2B-it-GGUF", "gemma-4-E2B-it-Q4_0.gguf", 2_840_000_000),
     "vision": ("ggml-org/gemma-4-E2B-it-GGUF", "mmproj-gemma-4-E2B-it-Q8_0.gguf", 560_000_000)},
    {"id": "gemma-4-e4b", "name": "Gemma 4 E4B", "ram_gb": 8, "speed": "Fast",
     "desc": "The best balance for most computers.",
     "model": ("ggml-org/gemma-4-E4B-it-GGUF", "gemma-4-E4B-it-Q4_0.gguf", 4_590_000_000),
     "vision": ("ggml-org/gemma-4-E4B-it-GGUF", "mmproj-gemma-4-E4B-it-Q8_0.gguf", 560_000_000)},
    {"id": "gemma-4-12b", "name": "Gemma 4 12B", "ram_gb": 16, "speed": "Medium",
     "desc": "Smarter answers. Needs 16 GB of memory.",
     "model": ("google/gemma-4-12B-it-qat-q4_0-gguf", "gemma-4-12b-it-qat-q4_0.gguf", 6_980_000_000),
     "vision": ("google/gemma-4-12B-it-qat-q4_0-gguf", "mmproj-gemma-4-12b-it-qat-q4_0.gguf", 180_000_000)},
    {"id": "gemma-4-26b-a4b", "name": "Gemma 4 26B-A4B", "ram_gb": 24, "speed": "Fast for its size",
     "desc": "Big-model quality that still runs quickly. Needs 24 GB of memory.",
     "model": ("unsloth/gemma-4-26B-A4B-it-GGUF", "gemma-4-26B-A4B-it-UD-IQ4_XS.gguf", 13_600_000_000),
     "vision": ("unsloth/gemma-4-26B-A4B-it-GGUF", "mmproj-BF16.gguf", 1_190_000_000)},
    {"id": "gemma-4-31b", "name": "Gemma 4 31B", "ram_gb": 32, "speed": "Slowest",
     "desc": "The most capable. Needs 32 GB of memory and a good GPU to feel quick.",
     "model": ("unsloth/gemma-4-31B-it-GGUF", "gemma-4-31B-it-IQ4_XS.gguf", 16_370_000_000),
     "vision": ("unsloth/gemma-4-31B-it-GGUF", "mmproj-BF16.gguf", 1_200_000_000)},
]
# Small models for other things than talking, downloaded when the person turns the feature on (file search, voice).
EXTRAS = [
    {"id": "search", "name": "File search", "model": ("bartowski/granite-embedding-107m-multilingual-GGUF", "granite-embedding-107m-multilingual-Q8_0.gguf", 121_020_096)},
    {"id": "voice", "name": "Voice", "model": ("ggerganov/whisper.cpp", "ggml-base-q5_1.bin", 59_707_625)},
    {"id": "voice-better", "name": "Voice, more exact", "model": ("ggerganov/whisper.cpp", "ggml-small-q5_1.bin", 190_085_487)},
    {"id": "photos", "name": "Photo search", "model": ("Xenova/clip-vit-base-patch32", "onnx/vision_model_quantized.onnx", 89_117_001), "vision": ("Xenova/clip-vit-base-patch32", "onnx/text_model_quantized.onnx", 64_504_507)},
]
on_ready = []       # told the id of every model that has arrived
_jobs = {}          # id -> {"done":bytes, "total":bytes, "state":"downloading|verifying|error|done", "error":..}
_cancel = set()
_lock = threading.Lock()

def ram_gb():
    try:
        with open("/proc/meminfo") as f:
            return int(f.readline().split()[1]) / 1048576
    except OSError:
        return 16.0

def recommended():
    """The best model for this computer's memory."""
    r = ram_gb()
    if r < 5.5 or (os.cpu_count() or 4) <= 2: return "lfm2-1.2b"   # Chromebooks and low-RAM computers
    if r < 7.5: return "gemma-4-e2b"
    if (os.cpu_count() or 4) <= 4: return "gemma-4-e2b"    # small processors (N100 mini PCs): the big ones answer too slowly
    if r < 20: return "gemma-4-e4b"
    if r < 28: return "gemma-4-12b"
    return "gemma-4-26b-a4b"

def _path(entry, part):
    return DIR / entry["id"] / entry[part][1]

def _wanted(entry):
    """Marks a download that should finish, even after a restart or log-out ("activate" inside: use it when done)."""
    return DIR / entry["id"] / ".wanted"

# Network trouble (Wi-Fi drops, a server hiccup) is waited out; a full disk or a bad file is not.
_NET_ERRORS = (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException)
_RETRY_WAITS = (5, 15, 30, 60, 120, 300)

def installed(m):
    return _path(m, "model").is_file()

def _find(mid):
    return next((x for x in CATALOG + EXTRAS if x["id"] == mid), None)

def _bytes(m):
    return sum(m[p][2] for p in ("model", "vision") if p in m)

def extra(mid):
    """{id, size, installed, path, job} of one of the small models."""
    m = _find(mid)
    job = _jobs.get(mid)
    ok = installed(m) or (store.DEV and (job or {}).get("state") == "done")
    return {"id": mid, "size": _bytes(m), "installed": ok, "path": str(_path(m, "model")) if ok else None, "job": dict(job) if job and job["state"] != "done" else None}

def state():
    active = store.get("ai").get("model")
    out = []
    for m in CATALOG:
        size = _bytes(m)
        job = _jobs.get(m["id"])
        out.append({"id": m["id"], "name": m["name"], "desc": m["desc"], "speed": m["speed"], "ram_gb": m["ram_gb"],
                    "size": size, "installed": installed(m), "active": m["id"] == active,
                    "fits": ram_gb() + 0.5 >= m["ram_gb"], "job": dict(job) if job else None})
    try:
        free = os.statvfs(store.HOME).f_bavail * os.statvfs(store.HOME).f_frsize
    except OSError:
        free = None
    return {"models": out, "active": active, "recommended": recommended(), "ram_gb": round(ram_gb(), 1),
            "free_bytes": free}

def active_paths():
    """For DoodleRunner: (model file, vision file or None) of the chosen model."""
    mid = store.get("ai").get("model")
    m = next((x for x in CATALOG if x["id"] == mid), None)
    if not m or not installed(m):
        return None, None
    v = _path(m, "vision")
    return str(_path(m, "model")), (str(v) if v.is_file() and store.get("ai").get("vision") else None)

def _meta(repo, name):
    """Size and sha256 from the Hugging Face API, to verify what we download."""
    with urllib.request.urlopen(f"{HF}/api/models/{repo}?blobs=true", timeout=30) as r:
        d = json.load(r)
    for s in d.get("siblings", []):
        if s["rfilename"] == name:
            lfs = s.get("lfs") or {}
            return s.get("size") or lfs.get("size"), lfs.get("sha256")
    raise RuntimeError(f"{name} not found in {repo}")

def _fetch(mid, repo, name, dest, done_before, total):
    size, sha = _meta(repo, name)
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    have = part.stat().st_size if part.exists() else 0
    if size and have > size:
        part.unlink()
        have = 0
    if not size or have < size:
        req = urllib.request.Request(f"{HF}/{repo}/resolve/main/{name}", headers={"Range": f"bytes={have}-"} if have else {})
        with urllib.request.urlopen(req, timeout=60) as r, open(part, "ab" if have and r.status == 206 else "wb") as f:
            if r.status != 206:
                have = 0
            last = 0
            while chunk := r.read(1 << 20):
                if mid in _cancel:
                    raise InterruptedError
                f.write(chunk)
                have += len(chunk)
                _jobs[mid]["done"] = done_before + have
                if time.time() - last > 0.5:
                    last = time.time()
                    store.broadcast({"type": "model", "id": mid, "job": dict(_jobs[mid])})
    if sha:
        _jobs[mid]["state"] = "verifying"
        store.broadcast({"type": "model", "id": mid, "job": dict(_jobs[mid])})
        h = hashlib.sha256()
        with open(part, "rb") as f:
            while b := f.read(1 << 22):
                h.update(b)
        if h.hexdigest() != sha:
            part.unlink()
            raise RuntimeError("download was damaged; please try again")
    part.replace(dest)
    _jobs[mid]["state"] = "downloading"
    return size or have

def _download(m, activate):
    mid = m["id"]
    total = _bytes(m)
    _jobs[mid] = {"done": 0, "total": total, "state": "downloading", "error": None}
    try:
        _wanted(m).parent.mkdir(parents=True, exist_ok=True)
        _wanted(m).write_text("activate" if activate else "")
    except OSError:
        pass
    try:
        got = 0
        for part in (p for p in ("model", "vision") if p in m):
            repo, name, _ = m[part]
            dest = _path(m, part)
            if dest.is_file():
                got += dest.stat().st_size
                continue
            for wait in (*_RETRY_WAITS, None):
                try:
                    got += _fetch(mid, repo, name, dest, got, total)
                    break
                except _NET_ERRORS:
                    if wait is None:
                        raise
                    for _ in range(wait):           # stays cancellable while it waits
                        if mid in _cancel:
                            raise InterruptedError
                        time.sleep(1)
        _jobs[mid].update(state="done", done=total)
        _wanted(m).unlink(missing_ok=True)
        for fn in on_ready:
            fn(mid)
        if m in CATALOG and (activate or not store.get("ai").get("model")):
            choose(mid)
    except InterruptedError:
        _jobs[mid].update(state="cancelled")
        _wanted(m).unlink(missing_ok=True)
    except Exception as e:                      # network errors, disk full, bad checksum
        _jobs[mid].update(state="error", error=str(e))
    finally:
        _cancel.discard(mid)
        store.broadcast({"type": "model", "id": mid, "job": dict(_jobs[mid])})
        store.broadcast({"type": "models"})

def download(mid, activate=False):
    m = _find(mid)
    if not m:
        raise KeyError(mid)
    with _lock:
        if _jobs.get(mid, {}).get("state") in ("downloading", "verifying"):
            return
        _cancel.discard(mid)                    # an old "stop" (or a delete) doesn't stop a new download
        if store.DEV:
            threading.Thread(target=_fake_download, args=(m, activate), daemon=True).start()
        else:
            threading.Thread(target=_download, args=(m, activate), daemon=True).start()

def cancel(mid):
    _cancel.add(mid)

def resume_unfinished():
    """Downloads cut short by a restart, a log-out or a long outage carry on by themselves."""
    if store.DEV:
        return
    for m in CATALOG + EXTRAS:
        w = _wanted(m)
        if w.exists():
            try:
                activate = w.read_text().strip() == "activate"
            except OSError:
                activate = False
            download(m["id"], activate)

def delete(mid):
    m = _find(mid)
    if not m:
        raise KeyError(mid)
    cancel(mid)
    for part in (p for p in ("model", "vision") if p in m):
        f = _path(m, part)
        for p in (f, f.with_suffix(f.suffix + ".part")):
            p.unlink(missing_ok=True)
    _wanted(m).unlink(missing_ok=True)
    _jobs.pop(mid, None)
    if store.get("ai").get("model") == mid:
        other = next((x["id"] for x in CATALOG if installed(x)), None)
        store.update("ai", {"model": other})
    store.broadcast({"type": "models"})

def choose(mid):
    m = next((x for x in CATALOG if x["id"] == mid), None)
    if not m or not (installed(m) or store.DEV):
        raise KeyError(mid)
    store.update("ai", {"model": mid})
    store.broadcast({"type": "models"})

def _fake_download(m, activate):
    """Development only: pretend to download so the UI can be previewed."""
    mid, total = m["id"], _bytes(m)
    _jobs[mid] = {"done": 0, "total": total, "state": "downloading", "error": None}
    for i in range(1, 41):
        if mid in _cancel:
            _jobs[mid]["state"] = "cancelled"
            _cancel.discard(mid)
            break
        time.sleep(0.1)
        _jobs[mid]["done"] = total * i // 40
        store.broadcast({"type": "model", "id": mid, "job": dict(_jobs[mid])})
    else:
        p = _path(m, "model")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"dev")
        _jobs[mid]["state"] = "done"
        if m in CATALOG and (activate or not store.get("ai").get("model")):
            choose(mid)
    store.broadcast({"type": "model", "id": mid, "job": dict(_jobs[mid])})
    store.broadcast({"type": "models"})
