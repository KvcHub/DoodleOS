"""Archives (.tar.gz and the other tar files): see what's inside, take the files out safely, and make a .tar.gz from files.

The page (shell/apps/archive) shows it. Looking inside and taking files out happen in a process of their own
(`python3 archive.py list|extract`, JSON in, JSON out) with a time limit, because an archive is a stranger's file.
Taking files out uses Python's "data" filter: nothing lands outside the new folder, no links pointing out of it,
no device files, no set-user-ID bits. Whatever it refuses is left out and counted, never written.
The files go into a hidden folder first and get their real name only when everything is out, so a half-done
folder never shows up. Making a .tar.gz is the same: it's called name.tar.gz only once it's complete."""
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import uuid
import zlib
from pathlib import Path, PurePosixPath

try:
    import store
except ImportError:      # the reading process runs isolated (python3 -I) and doesn't need it
    store = None

EXT = (".tar.gz", ".tgz", ".tar.xz", ".txz", ".tar.bz2", ".tbz2", ".tbz", ".tar")
MOST_SHOWN = 3000          # entries the page lists (all are counted)
MOST_ENTRIES = 500_000     # more than this is refused: nobody needs half a million files from one archive
LOOK_SECONDS = 90
KEEP_FREE = 200_000_000    # taking files out stops before the disk gets this full
BUILD = {"configure", "makefile", "cmakelists.txt", "meson.build", "setup.py", "pyproject.toml", "cargo.toml",
         "package.json", "go.mod", "build.gradle", "pom.xml", "autogen.sh", "configure.ac", "makefile.am"}
README = re.compile(r"(read ?me|install)(\.(md|txt|rst|markdown))?", re.I)
LIBDIRS = {"lib", "lib64", "libexec", "share", "include", "node_modules", "site-packages", "__pycache__", ".git"}

def stem(name):
    low = name.lower()
    for e in EXT:
        if low.endswith(e) and len(name) > len(e):
            return name[: -len(e)]
    return Path(name).stem or name

def unique(folder, name, suffix=""):
    """name, then 'name 2', 'name 3'… whichever isn't taken in folder."""
    n, i = Path(folder) / f"{name}{suffix}", 2
    while n.exists() or n.is_symlink():
        n, i = Path(folder) / f"{name} {i}{suffix}", i + 1
    return n

# ================================================================ the process that reads the archive
def _filtered(m, dest):
    try:
        return tarfile.data_filter(m, dest)
    except tarfile.FilterError:
        return None

def list_(d):
    path, dest = d["path"], "/nonexistent/doodle-archive-check"
    out = {"entries": [], "count": 0, "files": 0, "folders": 0, "size": 0, "unsafe": [], "unsafe_count": 0,
           "programs": [], "build": [], "readme": None, "tops": [], "complete": True}
    end = time.monotonic() + d.get("seconds", LOOK_SECONDS - 10)
    tops = {}
    try:
        tf = tarfile.open(path, "r:*")
    except (tarfile.TarError, OSError, EOFError):
        return {"sorry": "This isn't an archive that can be opened, or it's broken."}
    try:
        with tf:
            for m in tf:
                out["count"] += 1
                if out["count"] > MOST_ENTRIES:
                    return {"sorry": f"There are more than {MOST_ENTRIES:,} things in this archive. That's too many to take out here."}
                name = re.sub(r"^(\./)+", "", m.name) or m.name
                parts = PurePosixPath(name.lstrip("/")).parts
                if _filtered(m, dest) is None:
                    out["unsafe_count"] += 1
                    if len(out["unsafe"]) < 20:
                        out["unsafe"].append(m.name[:300])
                    continue
                if parts and parts[0] != ".":
                    tops[parts[0]] = tops.get(parts[0], False) or m.isdir() or len(parts) > 1
                if m.isdir():
                    out["folders"] += 1
                elif m.isfile():
                    out["files"] += 1
                    out["size"] += m.size
                    depth, base = len(parts), parts[-1].lower() if parts else ""
                    if depth <= 2 and base in BUILD:
                        out["build"].append(name)
                    if (m.mode & 0o111 and depth <= 3 and not LIBDIRS & {p.lower() for p in parts[:-1]}
                            and not re.search(r"\.(so(\.\d+)*|a|o|py|pl|rb|txt|md|json|xml|html?|css|js|png|svg|jpg)$", base)) \
                            or base.endswith(".appimage"):
                        out["programs"].append(name)
                    if out["readme"] is None and depth <= 2 and README.fullmatch(base) and m.size < 4_000_000:
                        f = tf.extractfile(m)
                        if f:
                            t = f.read(24_000).decode("utf-8", "replace")
                            out["readme"] = {"name": name, "text": t, "more": m.size > 24_000}
                if len(out["entries"]) < MOST_SHOWN:
                    out["entries"].append({"name": name, "size": m.size if m.isfile() else None, "dir": m.isdir(),
                                           "link": m.linkname[:300] if m.issym() or m.islnk() else None})
                if time.monotonic() > end:
                    out["complete"] = False
                    break
    except (tarfile.TarError, OSError, EOFError, zlib.error) as e:
        if not out["count"]:
            return {"sorry": f"This isn't an archive that can be opened, or it's broken. ({str(e)[:100]})"}
        out["broken"] = f"The archive is cut off or damaged after {out['count']:,} items. ({str(e)[:100]})"
    out["tops"] = [{"name": k, "dir": v} for k, v in list(tops.items())[:50]]
    top = next(iter(tops), "").lower()
    out["programs"] = sorted(out["programs"], key=lambda p: (PurePosixPath(p).name.lower() not in (top, Path(path).name.lower().split(".")[0]),
                                                            p.count("/"), "/bin/" not in f"/{p}", len(p)))[:6]
    return out

def extract(d):
    """Takes everything out into a new folder next to the archive (or into d['into'])."""
    path, into = d["path"], Path(d["into"])
    try:
        tf = tarfile.open(path, "r:*")
    except (tarfile.TarError, OSError, EOFError):
        return {"sorry": "This archive can't be opened, or it's broken."}
    tmp = Path(tempfile.mkdtemp(prefix=".taking-out-", dir=into))
    budget = shutil.disk_usage(into).free - KEEP_FREE
    n = {"files": 0, "skipped": 0, "bytes": 0}

    def keep(m, dest):
        x = _filtered(m, dest)
        if x is None:
            n["skipped"] += 1
            return None
        if x.isfile():
            n["files"] += 1
            n["bytes"] += x.size
            if n["bytes"] > budget:
                raise OSError(28, "full")
        return x
    try:
        with tf:
            tf.extractall(tmp, filter=keep)
    except OSError as e:
        shutil.rmtree(tmp, ignore_errors=True)
        if e.errno == 28:
            return {"sorry": f"There isn't enough free space in {into.name or into} for everything in this archive."}
        return {"sorry": f"Taking the files out stopped: {e.strerror or e}"}
    except (tarfile.TarError, EOFError, zlib.error) as e:
        shutil.rmtree(tmp, ignore_errors=True)
        return {"sorry": f"The archive is broken, so its files couldn't all be taken out. ({str(e)[:100]})"}
    inside = os.listdir(tmp)
    if len(inside) == 1 and (tmp / inside[0]).is_dir() and not (tmp / inside[0]).is_symlink():
        final = unique(into, inside[0])          # it has one folder at the top: that folder, not a folder in a folder
        os.rename(tmp / inside[0], final)
        os.rmdir(tmp)
    else:
        final = unique(into, stem(Path(path).name))
        os.rename(tmp, final)
    os.chmod(final, 0o755)                       # mkdtemp made it private; a normal folder from here on
    return {"folder": str(final), **n}

# ================================================================ in doodled
_jobs, _lock = {}, threading.Lock()
HERE = Path(__file__).resolve()

def _run(cmd, d, seconds):
    r = subprocess.run([sys.executable, "-I", str(HERE), cmd], input=json.dumps(d).encode(), capture_output=True, timeout=seconds,
                       env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": str(store.HOME)})
    try:
        o = json.loads(r.stdout)
    except ValueError:
        print("archive:", r.stderr[-600:].decode(errors="replace"), flush=True)
        raise ValueError("Something in this archive couldn't be handled.") from None
    if "sorry" in o:
        raise ValueError(o["sorry"])
    return o

def _path(p):
    f = Path(os.path.expanduser(str(p or "")))
    if not f.is_absolute():
        f = store.HOME / f
    f = f.resolve()
    if not f.is_file():
        raise ValueError("That file isn't there any more.")
    return f

def _where(p):
    p = str(p)
    h = str(store.HOME)
    return "Home" + p[len(h):].replace("/", " › ") if p == h or p.startswith(h + "/") else p.replace("/", " › ").lstrip(" ›")

def _into(f):
    """The archive's own folder if we may write there, otherwise Downloads."""
    if os.access(f.parent, os.W_OK):
        return f.parent
    d = store.HOME / "Downloads"
    d.mkdir(parents=True, exist_ok=True)
    return d

def look(q):
    if not q.get("path"):
        return {"recent": recent()}
    f = _path(q["path"])
    try:
        i = _run("list", {"path": str(f)}, LOOK_SECONDS)
    except subprocess.TimeoutExpired:
        raise ValueError("Looking inside took too long. The archive may be huge or broken.") from None
    into = _into(f)
    root = i["tops"][0]["name"] if len(i["tops"]) == 1 and i["tops"][0]["dir"] else None
    goes = unique(into, root) if root else unique(into, stem(f.name))
    return {**i, "path": str(f), "name": f.name, "folder": _where(f.parent), "packed": f.stat().st_size,
            "into": _where(goes), "elsewhere": into != f.parent}

def recent():
    out, end = [], time.time() + 2
    for d in ("Downloads", "Desktop", "Documents"):
        for r, ds, fs in os.walk(store.HOME / d):
            ds[:] = [x for x in ds if not x.startswith(".")][:60]
            for f in fs:
                if f.lower().endswith(EXT) and not f.startswith("."):
                    try:
                        s = os.stat(os.path.join(r, f))
                        out.append((s.st_mtime, os.path.join(r, f), s.st_size))
                    except OSError:
                        pass
            if time.time() > end:
                break
    return [{"path": p, "name": os.path.basename(p), "folder": _where(os.path.dirname(p)), "size": s, "at": t}
            for t, p, s in sorted(out, reverse=True)[:12]]

def _job(kind, text, work):
    jid = uuid.uuid4().hex[:12]
    with _lock:
        for k in [k for k, v in _jobs.items() if v["state"] != "working" and time.time() - v["at"] > 3600]:
            _jobs.pop(k)
        _jobs[jid] = {"id": jid, "kind": kind, "state": "working", "text": text, "at": time.time()}

    def go():
        try:
            r = {"state": "done", **work()}
        except subprocess.TimeoutExpired:
            r = {"state": "failed", "error": "It took too long and was stopped."}
        except (ValueError, OSError) as e:
            r = {"state": "failed", "error": str(e)}
        with _lock:
            _jobs[jid].update(r)
        store.broadcast({"type": "archive", "job": jid})
    threading.Thread(target=go, daemon=True).start()
    return jid

def job(q):
    with _lock:
        j = _jobs.get(str(q.get("id")))
        if not j:
            raise ValueError("That's finished and forgotten. Open the file again.")
        return {**j, "seconds": round(time.time() - j["at"])}

def _make(paths):
    """Packs the files into one .tar.gz next to them. Returns the job and the name it will get."""
    fs = []
    for p in paths:
        f = Path(os.path.abspath(os.path.expanduser(str(p))))
        if not (f.exists() or f.is_symlink()):
            raise ValueError(f"“{f.name}” isn't there any more.")
        fs.append(f)
    if not fs:
        raise ValueError("Pick some files or folders first.")
    parent = fs[0].parent
    if any(f.parent != parent for f in fs):
        raise ValueError("Pick files from one folder at a time.")
    into = parent if os.access(parent, os.W_OK) else _into(fs[0])
    name = stem(fs[0].name) if len(fs) == 1 and fs[0].is_file() else fs[0].name
    name = name if len(fs) == 1 else f"{name} and {len(fs) - 1} more"
    out = unique(into, name, ".tar.gz")

    def work():
        end = time.time() + 5
        before = sum(_size(f, end) for f in fs)
        tmp = into / f".{out.name}.part-{uuid.uuid4().hex[:6]}"
        try:
            r = subprocess.run(["tar", "--create", "--gzip", "--file", str(tmp), "--directory", str(parent), "--", *[f.name for f in fs]],
                               capture_output=True, timeout=4 * 3600, env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"})
            if r.returncode not in (0, 1) or not tmp.exists():          # 1: a file changed while it was read; the rest is in
                raise ValueError("The .tar.gz couldn't be made: " + (r.stderr.decode(errors="replace").strip().splitlines() or ["tar failed"])[-1][:200])
            final = unique(into, name, ".tar.gz")
            os.rename(tmp, final)
            return {"path": str(final), "name": final.name, "size": final.stat().st_size, "before": before,
                    "folder": _where(into), "changed": r.returncode == 1}
        finally:
            if tmp.exists():
                tmp.unlink()
    return _job("make", f"Making {out.name}", work), out

def _size(f, end=None):
    end = end or time.time() + 3
    if f.is_symlink() or not f.is_dir():
        try:
            return f.lstat().st_size
        except OSError:
            return 0
    t = 0
    for r, _ds, fs in os.walk(f):
        for x in fs:
            try:
                t += os.lstat(os.path.join(r, x)).st_size
            except OSError:
                pass
        if time.time() > end:
            break
    return t

def post(b):
    a = b.get("action")
    if a == "extract":
        f = _path(b.get("path"))
        into = _into(f)
        return {"job": _job("extract", f"Taking the files out of {f.name}",
                            lambda: (lambda r: {**r, "shown": _where(r["folder"])})(_run("extract", {"path": str(f), "into": str(into)}, 4 * 3600)))}
    if a == "make":
        jid, out = _make(b.get("paths") or [])
        if b.get("open_window") and not store.DEV:
            subprocess.Popen(["doodle-app", "archive", f"job:{jid}"], start_new_session=True)
        return {"job": jid, "name": out.name}
    if a == "show":                      # Files, with this one picked out
        p = Path(str(b.get("path") or ""))
        if not p.is_absolute() or not (p.exists() or p.is_symlink()):
            raise ValueError("That isn't there any more.")
        if not store.DEV:
            subprocess.Popen(["nautilus", "--select", str(p)], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"ok": True}
    raise ValueError("Unknown action")

def files_menu():
    """Files: right-click › Scripts › Compress to a .tar.gz file. (Not "…to .tar.gz": Files takes a name ending in .gz
    for an archive, not a script, and leaves it out of the menu.)"""
    d = store.HOME / ".local/share/nautilus/scripts"
    f = d / "Compress to a .tar.gz file"
    want = '#!/bin/sh\n[ $# -gt 0 ] || exit 0\nexec doodlectl archive-make "$@"\n'
    try:
        old = d / "Compress to .tar.gz"            # test builds of 22 Dec 2026 used this name
        if not store.DEV and old.is_file() and old.read_text() == want:
            old.unlink()
        if not store.DEV and (not f.exists() or f.read_text() != want):
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(want)
            f.chmod(0o755)
    except OSError as e:
        print(f"archive: {e}", flush=True)

GET = {"archive": look, "archive/job": job}
POST = {"archive": post}

if __name__ == "__main__":
    print(json.dumps({"list": list_, "extract": extract}[sys.argv[1]](json.load(sys.stdin))))
