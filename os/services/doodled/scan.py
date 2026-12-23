"""Scanning: paper to PDF or pictures, in Documents/Scans. SANE talks to the scanner (USB, or over Wi-Fi without a driver);
Tesseract can put the words behind the picture, so the PDF can be searched."""
import json
import re
import subprocess
import threading
import time
import uuid
from pathlib import Path

import readtext
import store

MODES = {"color": ("Color", "24bit Color", "Color - 16 Million Colors"), "gray": ("Gray", "Grayscale", "True Gray", "8-bit Gray"), "line": ("Lineart", "Black & White", "Binary", "Gray", "Grayscale")}
PAPER = {"a4": (210, 297), "letter": (215.9, 279.4), "a5": (148, 210), "photo": (100, 150), "all": None}
_jobs = {"state": "", "error": "", "proc": None}
_pages = []          # [{"id", "file"}] of the scan that's being put together
_found = {"at": 0.0, "list": []}

def _dir():
    d = store.DATA / "scan"
    d.mkdir(parents=True, exist_ok=True, mode=0o700)
    return d

def devices(q=None):
    if store.DEV:
        return {"devices": [{"id": "airscan:e0:Canon TS5300", "name": "Canon TS5300", "kind": "flatbed"}]}
    if time.time() - _found["at"] > 60 or (q or {}).get("again"):
        try:
            r = subprocess.run(["scanimage", "-f", "%d\t%v\t%m\t%t%n"], capture_output=True, text=True, timeout=40, check=False).stdout
        except FileNotFoundError:
            raise ValueError("The scanner part isn't installed. Get the newest update in Settings › Software Update.")
        except subprocess.TimeoutExpired:
            r = ""
        out, seen = [], set()
        for l in r.splitlines():
            p = l.split("\t")
            if len(p) < 4 or p[0].startswith("v4l") or "virtual device" in p[3] and not p[0].startswith("test"):
                continue
            name = f"{p[1]} {p[2]}".replace("_", " ").replace("ESCL ", "").replace("WSD ", "").strip()
            key = re.sub(r"\W", "", p[2].lower())
            if key not in seen:                                # the same one through two drivers
                seen.add(key)
                out.append({"id": p[0], "name": name, "kind": p[3]})
        _found.update(at=time.time(), list=out)
    return {"devices": _found["list"]}

def options(dev):
    """What this scanner can do, out of `scanimage --help`."""
    t = subprocess.run(["scanimage", "-d", dev, "-A"], capture_output=True, text=True, timeout=40, check=False).stdout
    g = lambda k: (re.search(rf"^\s+(?:-\w, )?--{k}(?:\[=\([^)]*\)\])?[ =]([^\[\n]+)", t, re.M) or [None, ""])[1].strip()
    res = g("resolution")
    nums = [int(x) for x in re.findall(r"\d+", res)]
    if ".." in res and len(nums) >= 2:
        nums = [x for x in (75, 100, 150, 200, 300, 600, 1200) if nums[0] <= x <= nums[1]]
    area = [float(m[1]) if (m := re.search(rf"^\s+-{k} 0?[\d.]*\.\.([\d.]+)mm", t, re.M)) else 0 for k in "xy"]
    return {"modes": g("mode").split("|") if g("mode") else [], "resolutions": sorted(set(nums)), "sources": [s for s in g("source").split("|") if s] if g("source") else [], "area": area}

_opts = {}

def info(q):
    dev = str(q.get("id", ""))
    if store.DEV:
        return {"modes": ["Color", "Gray"], "resolutions": [100, 200, 300, 600], "sources": ["Flatbed", "ADF"], "area": [216, 297]}
    if not any(d["id"] == dev for d in _found["list"]):
        raise ValueError("That scanner isn't there any more.")
    _opts[dev] = _opts.get(dev) or options(dev)
    return _opts[dev]

def pages(_q=None):
    return {"pages": [{"id": p["id"], "at": p["at"]} for p in _pages], "state": _jobs["state"], "error": _jobs["error"]}

def _tell():
    store.broadcast({"type": "scan", **pages()})

def start(b):
    if _jobs["state"]:
        raise ValueError("It's scanning already.")
    dev = str(b.get("id", ""))
    if store.DEV:
        _pages.append({"id": uuid.uuid4().hex[:12], "file": None, "at": time.time()})
        _tell()
        return pages()
    o = info({"id": dev})
    dpi = int(b.get("dpi", 300))
    dpi = min(o["resolutions"] or [dpi], key=lambda x: abs(x - dpi))
    cmd = ["scanimage", "-d", dev, "--format=jpeg", "--resolution", str(dpi)]
    mode = next((m for w in MODES.get(b.get("mode"), MODES["color"]) for m in o["modes"] if m.lower() == w.lower()), None)
    if mode:
        cmd += ["--mode", mode]
    feeder = next((s for s in o["sources"] if re.search(r"adf|feeder", s, re.I)), None)
    flat = next((s for s in o["sources"] if re.search(r"flatbed|platen|normal", s, re.I)), None)
    many = bool(b.get("feeder") and feeder)
    if many or flat:
        cmd += ["--source", feeder if many else flat]
    size = PAPER.get(b.get("paper", "a4"))
    if size and o["area"][0]:
        cmd += ["-x", str(min(size[0], o["area"][0])), "-y", str(min(size[1], o["area"][1] or size[1]))]
    threading.Thread(target=_scan, args=(cmd, many), daemon=True).start()
    _jobs.update(state="scanning", error="")
    _tell()
    return pages()

def _add(f):
    _pages.append({"id": uuid.uuid4().hex[:12], "file": f, "at": time.time()})

def _scan(cmd, many):
    d, stamp = _dir(), uuid.uuid4().hex[:8]
    err = ""
    try:
        if many:
            p = subprocess.Popen([*cmd, f"--batch={d}/{stamp}-%03d.jpg"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        else:
            out = open(d / f"{stamp}-001.jpg", "wb")
            p = subprocess.Popen(cmd, stdout=out, stderr=subprocess.PIPE, text=True)
            out.close()
        _jobs["proc"] = p
        err = p.communicate(timeout=900)[1] or ""
        got = [f for f in sorted(d.glob(f"{stamp}-*.jpg")) if f.stat().st_size > 500]
        for f in got:
            _add(f)
        if not got and _jobs["state"] == "scanning":
            _jobs["error"] = "The paper tray is empty." if "out of documents" in err else "The scanner is busy, or its lid is open." if re.search(r"busy|cover", err, re.I) else \
                "The scanner didn't answer. Is it on?" if re.search(r"I/O|open of device|Invalid argument", err) else "Scanning didn't work: " + (err.strip().splitlines() or ["no picture came"])[-1][:200]
    except (OSError, subprocess.TimeoutExpired) as e:
        _jobs["error"] = f"Scanning didn't work: {e}"
    _jobs.update(state="", proc=None)
    _tell()

def stop(_b=None):
    p = _jobs["proc"]
    _jobs["state"] = "stopping" if p else ""
    if p:
        p.terminate()
    return pages()

def picture(q):
    if store.DEV:
        return (b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 210 297"><rect width="210" height="297" fill="#fff"/><g fill="#777">' + b"".join(b'<rect x="22" y="%d" width="%d" height="4"/>' % (30 + i * 12, 160 - i * 37 % 50) for i in range(18)) + b"</g></svg>"), "image/svg+xml"
    f = next((p["file"] for p in _pages if p["id"] == q.get("id")), None)
    if not f:
        raise ValueError("That page is gone.")
    return Path(f).read_bytes(), "image/jpeg"

def edit(b):
    """Pages in another order, turned, or thrown away: {"order": [id…]}, {"remove": id}, {"turn": id}, {"clear": true}"""
    if b.get("order"):
        rank = {i: n for n, i in enumerate(b["order"])}
        _pages.sort(key=lambda p: rank.get(p["id"], 999))
    for p in [p for p in _pages if b.get("clear") or p["id"] == b.get("remove")]:
        _pages.remove(p)
        if p["file"]:
            Path(p["file"]).unlink(missing_ok=True)
    t = next((p for p in _pages if p["id"] == b.get("turn")), None)
    if t and t["file"]:
        import gi
        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import GdkPixbuf
        new, dpi = str(t["file"]) + ".new", str(jpeg(Path(t["file"]).read_bytes())[3] or 300)
        GdkPixbuf.Pixbuf.new_from_file(str(t["file"])).rotate_simple(GdkPixbuf.PixbufRotation.CLOCKWISE).savev(new, "jpeg", ["quality", "x-dpi", "y-dpi"], ["92", dpi, dpi])
        Path(new).replace(t["file"])
        t["id"] = uuid.uuid4().hex[:12]                       # a new picture: pages show it again
    return pages()

def jpeg(b):
    """(width, height, colours, dots per inch) of a JPEG."""
    i, dpi = 2, 0
    while i < len(b) - 9:
        if b[i] != 0xFF:
            i += 1
            continue
        m, n = b[i + 1], int.from_bytes(b[i + 2:i + 4], "big")
        if m == 0xE0 and b[i + 4:i + 8] == b"JFIF":
            u, d = b[i + 11], int.from_bytes(b[i + 12:i + 14], "big")
            dpi = d if u == 1 else round(d * 2.54) if u == 2 else 0
        if 0xC0 <= m <= 0xCF and m not in (0xC4, 0xC8, 0xCC):
            return int.from_bytes(b[i + 7:i + 9], "big"), int.from_bytes(b[i + 5:i + 7], "big"), b[i + 9], dpi
        i += 2 + n
    raise ValueError("That isn't a picture.")

def pdf(files):
    """The pages as a PDF: the pictures go in as they are."""
    out, at = bytearray(b"%PDF-1.5\n%\xe2\xe3\xcf\xd3\n"), []
    def obj(body):
        at.append(len(out))
        out.extend(b"%d 0 obj\n" % len(at) + body + b"\nendobj\n")
    n = len(files)
    obj(b"<< /Type /Catalog /Pages 2 0 R >>")
    obj(b"<< /Type /Pages /Count %d /Kids [%s] >>" % (n, b" ".join(b"%d 0 R" % (3 + i * 3) for i in range(n))))
    for i, f in enumerate(files):
        d = Path(f).read_bytes()
        w, h, c, dpi = jpeg(d)
        pw, ph = w * 72 / (dpi or 300), h * 72 / (dpi or 300)
        k = 3 + i * 3
        obj(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %.2f %.2f] /Contents %d 0 R /Resources << /XObject << /P %d 0 R >> >> >>" % (pw, ph, k + 1, k + 2))
        s = b"q %.2f 0 0 %.2f 0 0 cm /P Do Q" % (pw, ph)
        obj(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(s), s))
        obj(b"<< /Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace /%s /BitsPerComponent 8 /Filter /DCTDecode /Length %d >>\nstream\n" % (w, h, b"DeviceGray" if c == 1 else b"DeviceRGB", len(d)) + d + b"\nendstream")
    x = len(out)
    out.extend(b"xref\n0 %d\n0000000000 65535 f \n" % (len(at) + 1) + b"".join(b"%010d 00000 n \n" % a for a in at) + b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(at) + 1, x))
    return bytes(out)

def save(b):
    """{"name", "kind": pdf|jpg, "words": true} -> the file in Documents/Scans."""
    if not _pages:
        raise ValueError("Scan something first.")
    d = store.HOME / "Documents" / "Scans"
    d.mkdir(parents=True, exist_ok=True)
    stem = re.sub(r"[/\x00-\x1f]", " ", str(b.get("name", ""))).strip(" .")[:80] or time.strftime("Scan %Y-%m-%d %H.%M")
    def free(name, ext):
        p, n = d / f"{name}.{ext}", 2
        while p.exists():
            p, n = d / f"{name} ({n}).{ext}", n + 1
        return p
    files = [p["file"] for p in _pages]
    if store.DEV:
        return {"path": str(free(stem, b.get("kind", "pdf"))), "words": False}
    words = False
    if b.get("kind") == "jpg":
        for i, f in enumerate(files):
            p = free(stem if len(files) == 1 else f"{stem} {i + 1}", "jpg")
            p.write_bytes(Path(f).read_bytes())
    else:
        p = free(stem, "pdf")
        if b.get("words") and Path("/usr/bin/tesseract").exists():
            _jobs["state"] = "reading"
            _tell()
            l = _dir() / "list.txt"
            l.write_text("\n".join(map(str, files)))
            r = subprocess.run(["tesseract", str(l), str(p.with_suffix("")), "-l", readtext._use(), "pdf"], capture_output=True, text=True, timeout=900, check=False)
            words = r.returncode == 0 and p.exists()
            _jobs["state"] = ""
        if not words:
            p.write_bytes(pdf(files))
    edit({"clear": True})
    _tell()
    return {"path": str(p), "name": p.name, "folder": str(d), "words": words}

GET = {"scan/devices": devices, "scan/info": info, "scan": pages}
POST = {"scan/start": start, "scan/stop": stop, "scan/edit": edit, "scan/save": save}
