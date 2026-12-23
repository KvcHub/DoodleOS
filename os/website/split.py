#!/usr/bin/env python3
"""Takes the built main site apart, so every part is a website of its own that can be changed and published alone:

   doodleos-phone     Doodle Phone Connect: what it is, help, privacy, and the page phones open (/app/)
   doodleos-academy   the video lessons            doodleos-guides   the documentation
   doodleos-blog      the blog                     doodleos-help     help and known issues
   doodleos-drop      Doodle Drop (its page is in services/cloud/public/drop; what it sends goes through the cloud)

   split.py BUILT_MAIN OUT_FOLDER [BUILT_DEV]      BUILT_MAIN loses those parts; OUT_FOLDER/phone, …/academy and so on appear

Each one gets its own copy of the styles, fonts and scripts it uses, so a change in one can't break another. The old
addresses keep working: BUILT_MAIN/_redirects sends them on (computers with DoodleOS 2.0 use doodleos.kvchub.com/phone)."""
import json
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sites

SITE, CLOUD = sites.HOST["site"], sites.HOST["cloud"]
NAMES = ("phone", "academy", "guides", "blog", "help", "drop")
FOLDER = {"docs": ("guides", "/"), "blog": ("blog", "/"), "academy": ("academy", "/"), "phone": ("phone", "/app/")}
PAGE = {"/help": ("help", "/"), "/phone-connect": ("phone", "/"), "/phone-connect-support": ("phone", "/support"), "/phone-connect-privacy": ("phone", "/privacy")}
OS = Path(__file__).resolve().parents[1]


def moved(path):
    """Where a path of the main site lives now: (site, path there), or None if it stays."""
    p, tail = re.match(r"([^?#]*)(.*)", path, re.S).groups()
    q = re.sub(r"(/index)?\.html$", lambda m: "/" if m.group(1) else "", p)
    if q in PAGE:
        return PAGE[q][0], PAGE[q][1] + tail
    m = re.match(r"/([a-z]+)(?:/(.*))?$", q, re.S)
    if m and m.group(1) in FOLDER and not (m.group(1) == "phone" and m.group(2) is None and "." in p):
        site, root = FOLDER[m.group(1)]
        return site, root + (m.group(2) or "") + tail
    return None


def address(url, here, absolute=False):
    """The same link as seen from the website `here`."""
    if url.startswith(CLOUD + "/drop"):
        url = url[len(CLOUD) + 5:].lstrip("/")
        return ("/" if here == "drop" and not absolute else sites.HOST["drop"] + "/") + url
    full = url == SITE or url.startswith((SITE + "/", SITE + "?", SITE + "#"))
    path = (url[len(SITE):] or "/") if full else url
    if not path.startswith("/") or path.startswith("//"):
        return url
    to = moved(path)
    if to:
        return to[1] if to[0] == here and not full and not absolute else sites.HOST[to[0]] + to[1]
    if full or here in ("main", "dev"):
        return url
    return path if is_file(path) else SITE + path


def is_file(path):       # a style, a script, a picture or a font: every website has its own copy
    return bool(re.search(r"\.(css|js|svg|png|jpg|webp|woff2|mp4|json|webmanifest)$", urlsplit(path).path))


def rewrite(text, here, kind):
    if kind == ".html":
        def tag(m):              # only real tags: the guides also show code
            keep = bool(re.search(r'rel="canonical"|property="og:', m.group(0)))
            return re.sub(r'((?:href|src|poster|content|action)=")([^"]*)"', lambda a: a.group(1) + address(a.group(2), here, keep) + '"', m.group(0))
        text = re.sub(r"<[a-zA-Z][^<>]*>", tag, text)
    elif kind in (".js", ".json"):
        text = re.sub(r"""(["'`])(/(?!/)[A-Za-z0-9_#][^"'`\s\\<>]*|/)\1""", lambda m: m.group(0) if m.group(2) == "/" or (not moved(m.group(2)) and not re.match(r"/(#|hardware|press|install/)", m.group(2))) else m.group(1) + address(m.group(2), here) + m.group(1), text)
    # addresses written out in the text or the data
    return re.sub(re.escape(SITE) + r"/(?:docs|blog|academy|help|phone[a-z-]*)\b[^\s\"'<>)`\\]*|" + re.escape(CLOUD) + r"/drop\b[^\s\"'<>)`\\]*", lambda m: address(m.group(0), here), text)


def uses(folder, here, src):
    """Copies in what the pages ask for (and what those files ask for), from the built main site."""
    todo, seen = [p for p in folder.rglob("*") if p.suffix in (".html", ".css", ".js")], set()
    while todo:
        f = todo.pop()
        t = f.read_text(encoding="utf-8", errors="ignore")
        base = "/" + f.parent.relative_to(folder).as_posix().strip(".") + "/"
        found = [u for tag in re.findall(r"<[a-zA-Z][^<>]*>", t) for u in re.findall(r'(?:href|src|poster)="([^"#?]+)"', tag)] if f.suffix == ".html" else re.findall(r"""url\(["']?([^"')]+)""", t) if f.suffix == ".css" else re.findall(r"""["'`](/[^"'`\s]+\.[a-z0-9]+)["'`]|from ['"]([^'"]+)['"]""", t)
        for u in found:
            u = "".join(u) if isinstance(u, tuple) else u
            if re.match(r"[a-z]+:|//|#", u) or not is_file(u):
                continue
            rel = u if u.startswith("/") else (base + u).replace("//", "/")
            rel = "/" + str(Path("/" + rel.lstrip("/"))).lstrip("/")
            to = folder / rel.lstrip("/")
            if rel in seen or to.exists():
                continue
            seen.add(rel)
            if (src / rel.lstrip("/")).is_file():
                to.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src / rel.lstrip("/"), to)
                if to.suffix in (".js", ".css"):
                    if to.suffix == ".js":
                        to.write_text(rewrite(to.read_text(encoding="utf-8"), here, ".js"), encoding="utf-8")
                    todo.append(to)
            elif f.suffix == ".html":
                sys.exit(f"split: {here}{base}{f.name} uses {rel}, which isn't in the main site")


def main(built, out, dev=None):
    src = out / "_main"                                    # the untouched copy everything is taken from
    out.mkdir(parents=True, exist_ok=True)
    if src.exists():
        shutil.rmtree(src)
    shutil.copytree(built, src, ignore=shutil.ignore_patterns("v", "p", "_v"))
    entries = re.findall(r"<url><loc>(.*?)</loc>(.*?)</url>", (src / "sitemap.xml").read_text(encoding="utf-8"), re.S)
    rules = (src / "_headers").read_text(encoding="utf-8")
    blocks = dict((b.split("\n", 1)[0].strip(), b.split("\n", 1)[1].rstrip()) for b in re.split(r"\n(?=/)", rules.strip()) if "\n" in b)

    for name in NAMES:
        d = out / name
        if d.exists():
            shutil.rmtree(d)
        d.mkdir()
        if name == "drop":
            c = OS / "services/cloud/public"
            shutil.copy2(c / "drop/index.html", d / "index.html")
            shutil.copy2(c / "drop/drop.js", d / "drop.js")
            t = (d / "index.html").read_text(encoding="utf-8").replace('src="/drop/drop.js"', 'src="/drop.js"')
            t = re.sub(r'(href=")(/(?:family/|lock/|help/|publish/|settings/)?)"', lambda m: m.group(1) + CLOUD + m.group(2) + '"', t)       # the account pages
            t = re.sub(r'\s*<a class="back".*?</a>', "", t)
            (d / "index.html").write_text(t, encoding="utf-8")
            uses(d, name, c)
        else:
            for folder, (site, root) in FOLDER.items():
                if site == name and (built / folder).is_dir():
                    shutil.move(str(built / folder), str(d / root.strip("/")) if root != "/" else str(out / "_part"))
                    if root == "/":
                        shutil.rmtree(d)
                        (out / "_part").rename(d)
            for page, (site, to) in PAGE.items():
                if site == name:
                    shutil.move(str(built / (page[1:] + ".html")), str(d / ("index.html" if to == "/" else to[1:] + ".html")))
            shutil.copy2(src / "404.html", d / "404.html")
        app = d / "app"                                    # the page phones open uses nothing from outside its folder
        for f in sorted(d.rglob("*")):
            if f.suffix in (".html", ".js", ".json") and app not in f.parents:
                f.write_text(rewrite(f.read_text(encoding="utf-8"), name, f.suffix), encoding="utf-8")
        if name != "drop":
            if (src / "docs/search.json").exists() and not (d / "search.json").exists():
                (d / "search.json").write_text(rewrite((src / "docs/search.json").read_text(encoding="utf-8"), name, ".json"), encoding="utf-8")
            uses(d, name, src)
            for f in d.rglob("*.js"):                      # the search looks through the guides: from its own copy
                if app not in f.parents:
                    t = f.read_text(encoding="utf-8")
                    f.write_text(t.replace(sites.HOST["guides"] + "/search.json", "/search.json"), encoding="utf-8")
        shutil.copy2(src / "favicon.svg", d / "favicon.svg")
        if name == "drop":
            shutil.copy2(src / "404.html", d / "404.html")
            f = d / "404.html"
            f.write_text(rewrite(f.read_text(encoding="utf-8"), name, ".html"), encoding="utf-8")
            keep = {p.relative_to(d) for p in d.rglob("*") if p.is_file()}
            uses(d, name, src)
            for p in d.rglob("*.js"):
                if p.relative_to(d) not in keep:
                    p.write_text(p.read_text(encoding="utf-8").replace(sites.HOST["guides"] + "/search.json", "/search.json"), encoding="utf-8")
            (d / "search.json").write_text(rewrite((src / "docs/search.json").read_text(encoding="utf-8"), name, ".json"), encoding="utf-8")
        head = "/*\n" + blocks["/*"]
        if name == "phone":
            head += "".join(f"\n\n{p}\n{blocks['/phone/*']}" for p in ("/app/*", "/_launch/app/*"))
        if name == "drop":
            head = head.replace("style-src 'self'", "style-src 'self' 'unsafe-inline'").replace("img-src 'self' data:", "img-src 'self' blob: data:").replace("connect-src 'self'", f"connect-src 'self' {CLOUD.replace('https:', 'wss:')}").replace("strict-origin-when-cross-origin", "no-referrer")
        (d / "_headers").write_text(head + "\n", encoding="utf-8")

    # what stays: links to the parts that moved, the old addresses, and a sitemap for each
    for f in sorted(built.rglob("*")):
        if f.suffix in (".html", ".js", ".txt", ".json") and f.is_file() and "install" not in f.relative_to(built).parts[:1]:
            f.write_text(rewrite(f.read_text(encoding="utf-8"), "main", f.suffix), encoding="utf-8")
    (built / "search.json").write_text(rewrite((src / "docs/search.json").read_text(encoding="utf-8"), "main", ".json"), encoding="utf-8")
    for f in built.rglob("*.js"):
        t = f.read_text(encoding="utf-8")
        f.write_text(t.replace(sites.HOST["guides"] + "/search.json", "/search.json"), encoding="utf-8")
    if dev:
        for f in sorted(dev.rglob("*")):
            if f.suffix in (".html", ".js"):
                f.write_text(rewrite(f.read_text(encoding="utf-8"), "dev", f.suffix), encoding="utf-8")
    H, L = sites.HOST, []
    for page, (site, to) in PAGE.items():
        L += [f"{page} {H[site]}{to} 302", f"{page}.html {H[site]}{to} 302"]
    for folder, (site, root) in FOLDER.items():
        L += [f"/{folder} {H[site]}{root} 302", f"/{folder}/* {H[site]}{root}:splat 302"]
    (built / "_redirects").write_text("\n".join(L) + "\n", encoding="utf-8")
    (built / "_headers").write_text("\n\n".join(f"{p}\n{b}" for p, b in blocks.items() if "/phone/" not in p) + "\n", encoding="utf-8")
    robots = "\n".join(l for l in (src / "robots.txt").read_text(encoding="utf-8").splitlines() if not l.startswith("Sitemap:"))
    for name, d in [("main", built)] + [(n, out / n) for n in NAMES]:
        host = SITE if name == "main" else H[name]
        mine = [(u, x) for u, x in ((address(u, "main", True), x) for u, x in entries) if u.startswith(host + "/")]
        if name == "drop":
            mine = [(host + "/", "<changefreq>monthly</changefreq><priority>0.8</priority>")]
        (d / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "".join(f"  <url><loc>{u}</loc>{x}</url>\n" for u, x in mine) + "</urlset>\n", encoding="utf-8")
        maps = [host] if name != "main" else [SITE] + [H[n] for n in NAMES] + [CLOUD]
        (d / "robots.txt").write_text(robots.rstrip() + "\n" + "".join(f"Sitemap: {m}/sitemap.xml\n" for m in maps), encoding="utf-8")
        print(f"{name:8} {len(mine):3} pages, {sum(1 for p in d.rglob('*') if p.is_file())} files")
    shutil.rmtree(src)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve() if len(sys.argv) > 3 else None)
