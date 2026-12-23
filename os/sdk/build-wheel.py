#!/usr/bin/env python3
"""Builds the SDK for Mac, Windows and other Linux systems: one Python wheel that runs on all of them.

  sdk/build-wheel.py OUTDIR      writes OUTDIR/doodle_sdk-<SDK_VERSION>-py3-none-any.whl and prints its path

Standard library only, and the same sources always give the same bytes. The version and the notary's address come from
packaging/release.conf. Inside, everything sits beside the command (see PORTABLE in bin/doodle-sdk):
  doodle_sdk/cli.py, doodlepkg.py, preview/, data/{templates,runtime,ui,notary-keys,notary.conf,SDK.md,VERSION}"""
import base64
import hashlib
import os
import re
import sys
import zipfile
from pathlib import Path

SDK = Path(__file__).resolve().parent
OS = SDK.parent
SKIP = {"__pycache__", ".DS_Store"}


def conf(name):
    path = os.environ.get("DOODLE_RELEASE_CONF") or OS / "packaging" / "release.conf"     # release-2.0.conf for 2.0
    m = re.search(rf"^{name}=(.*)$", Path(path).read_text(encoding="utf-8"), re.M)
    return m.group(1).strip() if m else ""


def tree(folder, to):
    for p in sorted(folder.rglob("*")):
        if p.is_file() and not SKIP & set(p.relative_to(folder).parts):
            yield f"{to}/{p.relative_to(folder).as_posix()}", p.read_bytes()


def contents(version):
    yield "doodle_sdk/__init__.py", b'"""Make apps for DoodleOS. The command is doodle-sdk (cli.py)."""\n'
    yield "doodle_sdk/__main__.py", b"import sys\nfrom doodle_sdk.cli import main\nsys.exit(main())\n"
    yield "doodle_sdk/cli.py", (SDK / "bin" / "doodle-sdk").read_bytes()
    yield "doodle_sdk/doodlepkg.py", (SDK / "lib" / "doodlepkg.py").read_bytes()
    yield from tree(SDK / "preview", "doodle_sdk/preview")
    yield from tree(SDK / "templates", "doodle_sdk/data/templates")
    yield from tree(SDK / "runtime", "doodle_sdk/data/runtime")
    ui = OS / "shell" / "ui"
    for name in ("kit.css", "kit.js"):
        yield f"doodle_sdk/data/ui/{name}", (ui / name).read_bytes()
    yield from tree(ui / "fonts", "doodle_sdk/data/ui/fonts")
    keys = sorted((SDK / "notary-keys").glob("*.pub"))
    notary = conf("NOTARY_URL")
    if notary and not keys:
        sys.exit("build-wheel: release.conf has NOTARY_URL but sdk/notary-keys/ has no public key")
    for k in keys:
        yield f"doodle_sdk/data/notary-keys/{k.name}", k.read_bytes()
    yield "doodle_sdk/data/notary.conf", f"url={notary}\n".encode()
    yield "doodle_sdk/data/SDK.md", (OS / "docs" / "SDK.md").read_bytes()
    yield "doodle_sdk/data/VERSION", f"{version}\n".encode()


def main():
    if len(sys.argv) != 2 or sys.argv[1].startswith("-"):
        sys.exit(__doc__)
    version = conf("SDK_VERSION")
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        sys.exit('build-wheel: SDK_VERSION in packaging/release.conf must look like "1.0.0"')
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    wheel = out / f"doodle_sdk-{version}-py3-none-any.whl"
    info = f"doodle_sdk-{version}.dist-info"
    site = conf("DEV_SITE_URL")
    files = dict(contents(version))
    files[f"{info}/METADATA"] = (
        f"Metadata-Version: 2.1\nName: doodle-sdk\nVersion: {version}\nSummary: Make apps for DoodleOS, on any computer\n"
        f"Home-page: {site}\nLicense: DoodleOS Personal License 1.0 (apps you make are yours)\nLicense-File: LICENSE\nRequires-Python: >=3.9\nRequires-Dist: cryptography>=41\nRequires-Dist: certifi\n"
        f"Description-Content-Type: text/markdown\n\nMake apps for DoodleOS with HTML, CSS and JavaScript. Guide: {site}\n").encode()
    files[f"{info}/licenses/LICENSE"] = (OS / "LICENSE").read_bytes()
    files[f"{info}/WHEEL"] = b"Wheel-Version: 1.0\nGenerator: doodleos\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
    files[f"{info}/entry_points.txt"] = b"[console_scripts]\ndoodle-sdk = doodle_sdk.cli:main\n"
    record = "".join(f"{n},sha256={base64.urlsafe_b64encode(hashlib.sha256(b).digest()).rstrip(b'=').decode()},{len(b)}\n"
                     for n, b in files.items())
    files[f"{info}/RECORD"] = (record + f"{info}/RECORD,,\n").encode()
    with zipfile.ZipFile(wheel, "w", zipfile.ZIP_DEFLATED) as z:
        for name, body in files.items():
            zi = zipfile.ZipInfo(name, (2020, 1, 1, 0, 0, 0))
            zi.compress_type, zi.create_system, zi.external_attr = zipfile.ZIP_DEFLATED, 3, 0o100644 << 16
            z.writestr(zi, body)
    print(wheel)


if __name__ == "__main__":
    main()
