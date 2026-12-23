"""Settings › Fonts: every font on this computer, how it looks, and adding your own with a click.

Your fonts live in ~/.local/share/fonts. What came with DoodleOS can't be removed here: apps count on it."""
import os
import re
import struct
import subprocess
import zipfile
from pathlib import Path

import store

MINE = store.HOME / ".local/share/fonts"
KINDS = (".ttf", ".otf", ".ttc", ".otc", ".woff2", ".woff")
FAKE = [("Inter", "/usr/share/fonts/opentype/inter/Inter.ttc", "Regular", "en|tr"), ("DejaVu Sans", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "Book", "en|ru"), ("Noto Sans", "/usr/share/fonts/truetype/noto/NotoSans.ttf", "Regular", "en|el"),
        ("DejaVu Sans Mono", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", "Book", "en")]

def listing(_q=None):
    fams = {}
    if store.DEV:
        rows = [[a, b, c, "100" if "Mono" in a else "0", d] for a, b, c, d in FAKE] + [[p.stem.replace("-", " "), str(p), "Regular", "0", "en"] for p in (MINE.glob("*") if MINE.is_dir() else [])]
    else:
        out = subprocess.run(["fc-list", "--format", "%{family[0]}\t%{file}\t%{style[0]}\t%{spacing}\t%{lang}\n"], capture_output=True, text=True, timeout=20, check=False).stdout
        rows = [l.split("\t") for l in out.splitlines() if l.count("\t") == 4]
    for fam, file, style, spacing, lang in rows:
        if not fam or fam.startswith("."):
            continue
        f = fams.setdefault(fam, {"name": fam, "styles": [], "files": [], "mine": False, "mono": False, "latin": False})
        f["styles"].append(style)
        if file not in f["files"]:
            f["files"].append(file)
        f["mine"] |= file.startswith(str(MINE) + "/")
        f["mono"] |= spacing == "100"
        f["latin"] |= "en" in lang.split("|")
    out = [{"name": f["name"], "styles": len(set(f["styles"])), "mine": f["mine"], "mono": f["mono"], "latin": f["latin"]} for f in fams.values()]
    return {"fonts": sorted(out, key=lambda f: (not f["mine"], f["name"].lower())), "system": store.get("look").get("font") or "Inter"}

def names(data):
    """The family name inside a font file (TrueType, OpenType, collection); None when it isn't one. Nothing in it is run."""
    try:
        at = 0
        if data[:4] == b"ttcf":
            at = struct.unpack(">I", data[12:16])[0]
        if data[at:at + 4] not in (b"\0\1\0\0", b"OTTO", b"true"):
            return None
        for i in range(struct.unpack(">H", data[at + 4:at + 6])[0]):
            tag, _, off, size = struct.unpack(">4sIII", data[at + 12 + i * 16:at + 28 + i * 16])
            if tag == b"name":
                t = data[off:off + size]
                n, base = struct.unpack(">HH", t[2:6])
                found = {}
                for k in range(n):
                    pid, _e, _l, nid, ln, o = struct.unpack(">6H", t[6 + k * 12:18 + k * 12])
                    if nid in (1, 16):
                        raw = t[base + o:base + o + ln]
                        found.setdefault((nid, pid), raw.decode("utf-16-be" if pid in (0, 3) else "latin-1", "replace"))
                for key in ((16, 3), (1, 3), (16, 1), (1, 1), (16, 0), (1, 0)):
                    if found.get(key):
                        return found[key].strip()[:100]
        return None
    except (struct.error, IndexError):
        return None

def add(files):
    """[(name, bytes)] -> the families that were added. A .zip may hold many (that's how fonts are usually downloaded)."""
    todo = []
    for n, data in files:
        if data[:4] == b"PK\3\4":
            import io
            try:
                with zipfile.ZipFile(io.BytesIO(data)) as z:
                    for i in z.infolist()[:2000]:
                        if i.filename.lower().endswith(KINDS) and "__MACOSX" not in i.filename and i.file_size < 60_000_000:
                            todo.append((os.path.basename(i.filename), z.read(i)))
            except (zipfile.BadZipFile, RuntimeError, NotImplementedError):
                raise ValueError(f"“{n}” can’t be opened.")
        else:
            todo.append((os.path.basename(n), data))
    got = []
    for n, data in todo:
        fam = names(data) or (Path(n).stem if data[:4] in (b"wOF2", b"wOFF") else None)
        if not fam or not n.lower().endswith(KINDS):
            continue
        d = MINE / (re.sub(r"[^\w .-]", "", fam).strip(" .") or "Fonts")
        d.mkdir(parents=True, exist_ok=True)
        (d / re.sub(r"[^\w .+()-]", "_", n)).write_bytes(data)
        got.append(fam)
    if not got:
        raise ValueError("There was no font in that. Fonts end in .ttf or .otf, or come in a .zip.")
    _fresh()
    return sorted(set(got))

def _fresh():
    if not store.DEV:
        subprocess.run(["fc-cache", str(MINE)], capture_output=True, timeout=120, check=False)
    store.broadcast({"type": "sys", "section": "fonts"})

def act(a, b):
    if a == "remove":
        want = str(b.get("name", ""))
        files = [str(p) for p in MINE.rglob("*") if p.suffix.lower() in KINDS and p.is_file() and (names(p.read_bytes()) or p.stem) == want]
        if not files:
            raise ValueError("That font came with DoodleOS, so it stays.")
        for f in files:
            os.unlink(f)
            try:
                os.rmdir(os.path.dirname(f))
            except OSError:
                pass
        _fresh()
    else:
        raise ValueError("unknown action")
    return listing()

SECTION = {"fonts": (listing, act)}
