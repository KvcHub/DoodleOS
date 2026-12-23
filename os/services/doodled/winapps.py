"""Windows programs in Launchpad. An installer runs in a private home of its own (doodle-open), so its start menu ends up there too.
Wine writes a .desktop file for every entry of it; this makes one for the real desktop that starts the program in the same home."""
import re
import shlex
import shutil
from pathlib import Path

import store

BOXES = store.DATA / "sandboxes"
MINE = store.HOME / ".local" / "share" / "applications"
JUNK = re.compile(r"uninst|remove |readme|license|licence|release notes|documentation|website|web site|homepage|help$|manual", re.I)

def shortcut(line):
    r"""env WINEPREFIX="…" wine C:\\\\ProgramData\\\\…\\\\App.lnk -> C:\ProgramData\…\App.lnk"""
    line = line.replace("\\\\", "\\")                              # the .desktop file doubles every backslash once more
    try:
        w = shlex.split(line)
    except ValueError:
        return None
    return next((x for x in w if re.match(r"[A-Za-z]:\\", x)), None)

def found():
    """{our file name: text of the .desktop file}"""
    out = {}
    if not BOXES.is_dir():
        return out
    for box in BOXES.iterdir():
        share = box / "home" / ".local" / "share"
        if box.is_symlink() or not (share / "applications" / "wine").is_dir():
            continue
        share_real = share.resolve()
        for f in (share / "applications" / "wine").rglob("*.desktop"):
            if f.is_symlink() or not f.resolve().is_relative_to(share_real) or f.stat().st_size > 20_000:
                continue
            e = dict(l.split("=", 1) for l in f.read_text("utf-8", "replace").splitlines() if "=" in l)
            name, sc = " ".join(e.get("Name", "").split())[:80], shortcut(e.get("Exec", ""))
            if not name or not sc or JUNK.search(name) or not re.fullmatch(r"[^\"`$%\n]{4,400}", sc):
                continue
            base = "win-" + box.name[-12:] + "-" + (re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-").lower() or "app")
            icon = "application-x-executable"
            pics = sorted((p for p in (share / "icons").rglob(re.sub(r"[^\w.-]", "", e.get("Icon", "")) + ".png") if not p.is_symlink() and p.resolve().is_relative_to(share_real)), key=lambda p: p.stat().st_size) if e.get("Icon") else []
            if pics and pics[-1].stat().st_size < 2_000_000:
                to = store.DATA / "winicons" / (base + ".png")
                to.parent.mkdir(parents=True, exist_ok=True)
                if not to.exists():
                    shutil.copyfile(pics[-1], to)
                icon = str(to)
            arg = sc.replace("\\", "\\\\\\\\")                            # once for the quotes, once for the file
            cls = re.sub(r"[^\w. -]", "", e.get("StartupWMClass", "")).strip()
            out[base + ".desktop"] = (f"[Desktop Entry]\nType=Application\nName={name}\nComment=Windows program\nExec=doodle-open --box {box.name} \"{arg}\"\nIcon={icon}\n"
                                      f"Categories=Wine;\nX-DoodleOS-Box={box.name}\n" + (f"StartupWMClass={cls}\n" if cls else ""))
    return out

def refresh():
    """True when something came or went."""
    new, changed = found(), False
    for p in MINE.glob("win-*.desktop"):
        if p.name not in new and "X-DoodleOS-Box=" in p.read_text("utf-8", "replace"):
            p.unlink()
            (store.DATA / "winicons" / (p.stem + ".png")).unlink(missing_ok=True)
            changed = True
    for n, t in new.items():
        p = MINE / n
        if not p.exists() or p.read_text("utf-8", "replace") != t:
            MINE.mkdir(parents=True, exist_ok=True)
            p.write_text(t, encoding="utf-8")
            changed = True
    return changed
