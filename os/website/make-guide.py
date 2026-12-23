#!/usr/bin/env python3
"""Turns the Markdown in docs/ into pages of the websites, so GitHub and the websites always say the same. publish-site.sh runs it.

    website/make-guide.py learn learn.html SOURCE_URL        the beginner's guide (docs/CODING.md) into the developer site's page
    website/make-guide.py docs OUT_DIR DEV_URL SOURCE_URL    the documentation: OUT_DIR/docs/, from website/docs.html and PAGES below
    website/make-guide.py news index.html                    the newest versions from docs/CHANGELOG.md into the home page

It knows the Markdown that these files use: headings, paragraphs, lists (also with code inside), tables, code, quotes, pictures and links."""
import html
import json
import posixpath
import re
import sys
from pathlib import Path

SITE = Path(__file__).resolve().parent
DOCS = SITE.parent / "docs"
PAGES = [     # the documentation: (group, [(address, Markdown file in docs/, name in the menu)])
    ("Get started", [("", "guide/start.md", "Start here"), ("install", "INSTALL.md", "Install DoodleOS"), ("first-steps", "guide/first-steps.md", "First steps")]),
    ("Use DoodleOS", [("desktop", "guide/desktop.md", "The desktop"), ("shortcuts", "guide/shortcuts.md", "Keyboard shortcuts"), ("apps", "guide/apps.md", "Apps"),
                      ("ai", "guide/ai.md", "The AI"), ("devices", "guide/devices.md", "Devices and printing"), ("settings", "guide/settings.md", "Every setting")]),
    ("Stay safe", [("security", "guide/security.md", "Security and privacy"), ("updates", "guide/updates.md", "Updates"),
                   ("troubleshooting", "guide/troubleshooting.md", "When something goes wrong")]),
    ("Make apps", [("sdk", "SDK.md", "SDK guide"), ("manifest", "guide/manifest.md", "doodle.json"), ("api", "guide/api.md", "window.doodle"),
                   ("linux-apps", "APPS.md", "Linux apps")]),
    ("More", [("terminal", "guide/terminal.md", "Terminal commands"), ("build", "guide/build.md", "Build DoodleOS"), ("changelog", "CHANGELOG.md", "Changelog"),
              ("links", "guide/links.md", "All websites")]),
]
ADDRESS = {file: "/docs/" + name for _, pages in PAGES for name, file, _ in pages}
LABEL = {"sh": "Terminal", "powershell": "PowerShell", "html": "HTML", "css": "CSS", "js": "JavaScript", "json": "JSON", "python": "Python", "ini": ".desktop file"}
COPY = ('<button class="copy" aria-label="Copy the code"><svg class="hd" viewBox="0 0 24 24" aria-hidden="true"><path d="M9.2 9.1q5.93-.79 11.7 0 .41 5.88 0 11.8-6.19 .58-11.7 0-.3-5.64 0-11.8zM5.2 15.1q-1.96-.06-2-2.1-.01-4 .1-8.2 .15-1.83 2-1.8 4.14-.35 8 .1 1.83 .19 1.8 2"/></svg></button>')
ITEM = re.compile(r"(\d+\. +|[*-] )")


def slug(text):
    return re.sub(r"[^\w\- ]", "", text.lower()).replace(" ", "-")


class Page:
    def __init__(self, source, md="CODING.md", docs="", learn=""):
        """md: the file in docs/ that this page shows; docs and learn: where the documentation and the beginner's guide are."""
        self.source, self.md, self.docs, self.learn, self.file = source.rstrip("/"), md, docs, learn, ""

    def link(self, to):
        if to.startswith("#"):
            return to, ""
        if not to.startswith("http"):
            path, _, part = to.partition("#")
            path = posixpath.normpath(posixpath.join("docs", posixpath.dirname(self.md), path))        # from os/
            page = path.removeprefix("docs/")
            part = f"#{part}" if part else ""
            if page == "CODING.md" and self.learn:
                to = self.learn + part
            elif page in ADDRESS:
                to = self.docs + ADDRESS[page] + part
                if not self.docs:
                    return to, ""
            else:
                to = f"{self.source}/blob/main/" + ("" if path == "LICENSE" else "os/") + path + part
        elif to.startswith("https://doodleos.kvchub.com/") and not self.docs:
            return to.removeprefix("https://doodleos.kvchub.com"), ""
        return to, ' target="_blank" rel="noopener"'

    def text(self, s):
        """Bold, code, links and keys inside a line."""
        kept = []

        def keep(h):
            kept.append(h)
            return f"\0{len(kept) - 1}\0"

        def a(words, to):
            to, new = self.link(to)
            return keep(f'<a href="{html.escape(to)}"{new}>') + words + keep("</a>")
        s = re.sub(r"`([^`]+)`", lambda m: keep(f"<code>{html.escape(m[1])}</code>"), s)
        s = re.sub(r"</?kbd>", lambda m: keep(m[0]), s)
        s = re.sub(r"<(https?://[^>]+)>", lambda m: a(m[1], m[1]), s)
        s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", lambda m: a(m[1], m[2]), s)
        s = re.sub(r"(?<![\w\"'\0])https?://[^\s<>\0)]*[^\s<>\0).,:;]", lambda m: a(m[0], m[0]), s)
        s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", html.escape(s, quote=False))
        s = re.sub(r"(?<!\w)\*(?=\S)([^*]+?)(?<=\S)\*(?!\w)", r"<i>\1</i>", s)
        return re.sub("\0(\\d+)\0", lambda m: kept[int(m[1])], s)

    def blocks(self, lines):
        out, i = [], 0
        while i < len(lines):
            ln = lines[i]
            if not ln.strip():
                i += 1
            elif ln.startswith("```"):
                end = next(j for j in range(i + 1, len(lines)) if lines[j].startswith("```"))
                label = self.file or LABEL.get(ln[3:].strip(), "")
                out.append(f'<div class="lrn-code"><span>{label}</span><pre>{html.escape(chr(10).join(lines[i + 1:end]))}</pre>{COPY}</div>')
                self.file, i = "", end + 1
            elif ln.startswith("    "):
                code = []
                while i < len(lines) and (lines[i].startswith("    ") or not lines[i].strip()):
                    code.append(lines[i][4:])
                    i += 1
                code = "\n".join(code).strip("\n")
                out.append(f'<div class="lrn-code"><pre>{html.escape(code)}</pre>{COPY}</div>')
            elif ln.startswith(">"):
                quote = []
                while i < len(lines) and lines[i].startswith(">"):
                    quote.append(re.sub("^> ?", "", lines[i]))
                    i += 1
                out.append(f"<blockquote>{self.blocks(quote)}</blockquote>")
            elif m := re.match(r"(#+) (.*)", ln):
                out.append(f'<h{len(m[1])} id="{slug(m[2])}">{self.text(m[2])}</h{len(m[1])}>')
                i += 1
            elif m := re.fullmatch(r"!\[([^\]]*)\]\(front/([\w.-]+)\)", ln):
                out.append(f'<img src="/img/{m[2]}" alt="{html.escape(m[1])}" width="1188" height="948">')
                i += 1
            elif ln.startswith("|"):
                rows = []
                while i < len(lines) and lines[i].startswith("|"):
                    rows.append([self.text(c.strip().replace("\\|", "|")) for c in re.split(r"(?<!\\)\|", lines[i].strip().strip("|"))])
                    i += 1
                out.append('<div class="lrn-tbl"><table><thead><tr>' + "".join(f'<th scope="col">{c}</th>' for c in rows[0]) + "</tr></thead><tbody>" +
                           "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows[2:]) + "</tbody></table></div>")
            elif m := ITEM.match(ln):
                tag, first, items = ("ol" if ln[0].isdigit() else "ul"), re.match(r"\d*", ln)[0], []
                while i < len(lines) and (m := ITEM.match(lines[i])):
                    w, item = len(m[1]), [lines[i][len(m[1]):]]
                    i += 1
                    while i < len(lines) and (lines[i].startswith(" " * w) or not lines[i].strip()):
                        item.append(lines[i][w:])
                        i += 1
                    while not item[-1].strip():
                        item.pop()
                    inner = self.blocks(item)
                    items.append("<li>" + (inner[3:-4] if inner.startswith("<p>") and inner.count("<p>") == 1 and inner.endswith("</p>") else inner) + "</li>")
                out.append(f"<{tag}{f' start={chr(34)}{first}{chr(34)}' if tag == 'ol' and first != '1' else ''}>" + "\n".join(items) + f"</{tag}>")
            else:
                para = []
                while i < len(lines) and lines[i].strip() and not re.match(r"```|#+ |\||!\[|> ", lines[i]) and not (para and ITEM.match(lines[i])):
                    para.append(lines[i].strip())
                    i += 1
                if m := re.match(r"\*\*`([\w.]+)`\*\* is ", para[0]):   # "**`app.js`** is what it does:" names the code below it
                    self.file = m[1]
                out.append(f"<p>{self.text(' '.join(para))}</p>")
        return "\n".join(out)


def build(md, page, eyebrow):
    """(the page's contents, the page)"""
    head, *parts = re.split(r"^## ", md, flags=re.M)
    title, intro = re.fullmatch(r"# (.*?)\n(.*)", head, re.S).groups()
    intro = re.sub(r"^\* \[.*\n", "", intro, flags=re.M)          # the list of chapters goes beside the guide
    toc, body = [], [f'<span class="eyebrow">{eyebrow}</span>\n<h1>{page.text(title)}</h1>', page.blocks(intro.split("\n")).replace("<p>", '<p class="lead">', 1)]
    for p in parts:
        name, _, rest = p.partition("\n")
        toc.append(f'<li><a href="#{slug(name)}">{page.text(name)}</a></li>')
        body.append(f'<section id="{slug(name)}">\n<h2>{page.text(name)}</h2>\n{page.blocks(rest.split(chr(10)))}\n</section>')
    return "\n".join(toc), "\n".join(body)


def learn(out, source):
    md = (DOCS / "CODING.md").read_text(encoding="utf-8")
    toc, body = build(md, Page(source, docs="%%SITE%%"), "Beginner’s guide")
    out.write_text(out.read_text(encoding="utf-8").replace("<!--toc-->", toc).replace("<!--guide-->", body), encoding="utf-8")


def plain(h):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<button.*?</button>|<[^>]+>", " ", h, flags=re.S))).strip()


def docs(out, dev, source):
    out = out / "docs"
    out.mkdir(parents=True, exist_ok=True)
    template, search = (SITE / "docs.html").read_text(encoding="utf-8"), []
    order = [(name, file, title, group) for group, pages in PAGES for name, file, title in pages]
    for n, (name, file, title, group) in enumerate(order):
        md = (DOCS / file).read_text(encoding="utf-8")
        toc, body = build(md, Page(source, file, learn=dev.rstrip("/") + "/learn"), group)
        menu = ""
        for g, pages in PAGES:
            menu += f"<b>{g}</b><ul>"
            for a, _, t in pages:
                here = a == name
                menu += f'<li><a href="/docs/{a}"{" class=on aria-current=page" if here else ""}>{t}</a>' + (f'<ul class="sub">{toc}</ul>' if here and toc else "") + "</li>"
            if g == "Make apps":
                menu += f'<li><a href="{dev.rstrip("/")}/learn" target="_blank" rel="noopener">Learn to code ↗</a></li>'
            menu += "</ul>"
        near = "".join(f'<a class="btn ghost" href="/docs/{order[m][0]}">{words}</a>' if 0 <= m < len(order) else "<span></span>"
                       for m, words in ((n - 1, "← " + order[n - 1][2]), (n + 1, order[n + 1][2] + " →" if n + 1 < len(order) else "")))
        about = plain(re.search(r"<p.*?</p>", body, re.S)[0])
        page = template
        for k, v in (("title", html.escape(title)), ("about", html.escape(about[:200])), ("address", "/docs/" + name), ("menu", menu), ("guide", body), ("near", near), ("file", f"{source.rstrip('/')}/blob/main/os/docs/{file}")):
            assert f"<!--{k}-->" in page, k
            page = page.replace(f"<!--{k}-->", v)
        (out / ((name or "index") + ".html")).write_text(page, encoding="utf-8")
        for part in re.split(r"(?=<section |<h3 )", body):
            head = re.match(r'<section id="([^"]+)">\s*<h2>(.*?)</h2>|<h3 id="([^"]+)">(.*?)</h3>', part, re.S)
            where, words = (head[1] or head[3], plain(head[2] or head[4])) if head else ("", "")
            search.append([f"/docs/{name}" + (f"#{where}" if where else ""), title, words, plain(part[head.end():] if head else part)])
    (out / "search.json").write_text(json.dumps(search, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def news(out):
    """The three newest versions, for the bottom of the home page."""
    page, cards = Page(""), []
    for name, rest in re.findall(r"^## (DoodleOS [\d.]+)\n(.*?)(?=^## |\Z)", (DOCS / "CHANGELOG.md").read_text(encoding="utf-8"), re.S | re.M)[:3]:
        date = rest.strip().split("\n")[0]
        points = re.findall(r"^\* (.*)$", rest, re.M)[:4]
        cards.append(f"<div><h3>{name}</h3><small>{date}</small><ul>" + "".join(f"<li>{page.text(p)}</li>" for p in points) + "</ul></div>")
    out.write_text(out.read_text(encoding="utf-8").replace("<!--news-->", "\n".join(cards)), encoding="utf-8")


if __name__ == "__main__":
    what, args = (sys.argv[1], sys.argv[2:]) if len(sys.argv) > 1 else ("", [])
    if (what, len(args)) not in (("learn", 2), ("docs", 3), ("news", 1)):
        sys.exit(__doc__)
    {"learn": learn, "docs": docs, "news": news}[what](Path(args[0]), *args[1:])
