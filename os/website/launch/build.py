#!/usr/bin/env python3
"""Builds a site for deploying with worker.js:  build.py [--name WORKER --host HOST --plain --early DIR] SITE_DIR [LAUNCH_DIR] OUT_DIR

SITE_DIR is the site as it is now. LAUNCH_DIR (optional) holds the files that replace or join it at the launch moment;
they go to /_launch/ and stay hidden until then (files that are the same as now are left out). --plain: files only,
no web pages (the update source). --early DIR: the same for an earlier moment (EARLY in worker.js), in /_early/.
Every .mp4 is also cut into pieces for worker.js. Then:
  npx wrangler deploy -c OUT_DIR/wrangler.json"""
import json
import shutil
import sys
from pathlib import Path

PIECE = 6 * 1024 * 1024
LIMIT = 25 * 1024 * 1024                     # the file hosting takes nothing bigger
HERE = Path(__file__).resolve().parent

args = sys.argv[1:]
name, host, plain, early = "doodleos-site", "doodleos.kvchub.com", False, None
while args and args[0] in ("--name", "--host", "--plain", "--early"):
    if args[0] == "--plain":
        plain, args = True, args[1:]
        continue
    if args[0] == "--name":
        name = args[1]
    elif args[0] == "--early":
        early = Path(args[1])
    else:
        host = args[1]
    args = args[2:]
site, launch, out = Path(args[0]), (Path(args[1]) if len(args) == 3 else None), Path(args[-1])
if out.exists():
    shutil.rmtree(out)
pub = out / "site"
shutil.copytree(site, pub, ignore=shutil.ignore_patterns(".DS_Store", "_launch", "_early", "_v"))
GATES = ("/_launch/", "/_early/")
for prefix, staged in (("_launch", launch), ("_early", early)):
    if not staged:
        continue
    for f in sorted(staged.rglob("*")):
        if not f.is_file() or f.name == ".DS_Store":
            continue
        rel = f.relative_to(staged)
        now = pub / rel
        if now.is_file() and now.read_bytes() == f.read_bytes():
            continue
        (pub / prefix / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, pub / prefix / rel)

videos, first = {}, {"/_launch/*", "/_early/*", "/_v/*"}
for f in sorted(pub.rglob("*")):
    if not f.is_file():
        continue
    rel = "/" + f.relative_to(pub).as_posix()
    if f.stat().st_size > LIMIT:
        sys.exit(f"{rel} is bigger than 25 MiB: the file hosting won't take it")
    if rel.startswith("/_v/"):
        continue
    if f.suffix == ".mp4":
        data = f.read_bytes()
        pieces = "/_v" + rel
        for i in range(0, len(data), PIECE):
            p = pub / pieces.lstrip("/") / str(i // PIECE)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data[i:i + PIECE])
        videos[rel] = {"size": len(data), "pieces": pieces}
        gate = next((g for g in GATES if rel.startswith(g)), None)
        if gate:                                          # (/_launch/* and /_early/* are in the list already)
            first.add(rel[len(gate) - 1:])
        else:
            first.add(rel)
    elif any(rel.startswith(g) for g in GATES):           # a page that changes at a moment: the worker answers for it
        p = rel[rel.index("/", 1):]
        first.add(p)
        if p.endswith(".html"):
            first.add(p[:-5])
            if p.endswith("/index.html"):
                first.add(p[:-10])
                if len(p) > 11:
                    first.add(p[:-11])

# addresses that lead to another website from the moment on (split.py writes them): the worker sends people there
moved = []
if launch and (launch / "_redirects").is_file():
    for line in (launch / "_redirects").read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            a, b = line.split()[:2]
            moved.append([a, b])
    for a, _ in moved:
        if a.endswith("/*"):
            first = {p for p in first if not p.startswith(a[:-1])}
    first |= {a for a, _ in moved}

# Cloudflare takes at most 100 rules: past 90, a folder with many changed pages gets one rule for all of it ("/blog/*").
# The Worker answers the unchanged ones in it from the files, as before; it only costs a Worker run each.
if len(first) > 90:
    groups = {}
    for p in first:
        parts = p.strip("/").split("/")
        if len(parts) >= 2 and not p.startswith(("/_launch/", "/_early/", "/_v/")):
            groups.setdefault("/" + parts[0], []).append(p)
    for folder, ps in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        if len(first) <= 90:
            break
        if len(ps) > 3:
            first = {p for p in first if not p.startswith(folder + "/")} | {folder + "/*"}
if len(first) > 100:
    sys.exit(f"{len(first)} Worker rules: Cloudflare takes at most 100")

shutil.copy(HERE / "worker.js", out / "worker.js")
(out / "videos.json").write_text(json.dumps(videos, indent=1))
(out / "moved.json").write_text(json.dumps(moved, indent=1))
conf = {
    "name": name,
    "main": "worker.js",
    "compatibility_date": "2026-12-01",
    "assets": {"directory": "site", "binding": "ASSETS", "run_worker_first": sorted(first),
               **({} if plain else {"not_found_handling": "404-page", "html_handling": "auto-trailing-slash"})},
    "routes": [{"pattern": host, "custom_domain": True}],
    "workers_dev": False,
    "preview_urls": False,                  # a version that isn't live yet (settle.sh upload) must not get its own address
}
(out / "wrangler.json").write_text(json.dumps(conf, indent=1))
print(f"{out}: {sum(1 for _ in pub.rglob('*') if _.is_file())} files, videos {list(videos)}, worker first for {len(first)} paths")
