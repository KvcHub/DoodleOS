#!/usr/bin/env python3
"""The top bar with a picture for every DoodleOS website, the same on all of them.

   sites.py                                   writes it into the pages and styles that are kept as they are: SwitchToDoodleOS
                                              and the style sheets. Then run services/cloud/frame.py for the cloud.
   sites.py add DIR main|dev before|after SITE DEV SWITCH CLOUD
                                              publish-site.sh: puts it into every page of a built site. "after" the 2.0 launch
                                              every website has its own address (split.py), and Phone Connect is there too"""
import re
import sys
from pathlib import Path

HOST = {"site": "https://doodleos.kvchub.com", **{k: f"https://doodleos-{k}.kvchub.com" for k in ("switch", "academy", "cloud", "drop", "phone", "guides", "blog", "dev", "help")}}
# before the 2.0 launch these were folders of other sites
OLD = {"academy": HOST["site"] + "/academy", "drop": HOST["cloud"] + "/drop", "guides": HOST["site"] + "/docs", "blog": HOST["site"] + "/blog", "help": HOST["site"] + "/help"}
SCREEN = "M20 22q50-7 100 0 5 38-1 78-50 7-98 0-6-40-1-78z"
# name: (where, label, colour, ink lines)
ART = {
    "switch": ("{switch}/", "Switch", "M66 40q36-4 72 0 4 24 0 46-36 4-72 0-4-22 0-46z", "M58 32q36-4 72 0 4 24 0 46-36 4-72 0-4-22 0-46zM48 94q46-5 92 0M80 50v.1M108 50v.1M83 61q11 9 22 0M6 58q18-4 34 0M29 46l12 12-11 12"),
    "academy": ("{academy}/", "Academy", "M28 30q50-7 100 0 5 38-1 78-50 7-98 0-6-40-1-78z", SCREEN + "M59 43q-2 18 0 36 16-7 31-18-14-11-31-18z"),
    "account": ("{cloud}/", "Account", "M50 42c1-15 12-23 28-22 15 1 24 11 23 25-1 15-11 24-26 23-15-1-25-11-25-26z", "M42 36c1-15 12-23 28-22 15 1 24 11 23 25-1 15-11 24-26 23-15-1-25-11-25-26zM60 34v.1M76 34v.1M60 44q8 7 16 0M20 112c4-24 22-34 48-34s44 10 48 34"),
    "drop": ("{drop}/", "Drop", "M26 62L132 20 100 104 72 77z", "M19 56Q72 38 128 13 114 58 95 96 80 84 64 70 42 65 19 56zM64 70Q96 44 128 13M64 70l3 28 11-17"),
    "phone": ("{phone}/", "Phone", "M56 20q28-4 54 0 5 48 0 96-27 4-54 0-5-48 0-96z", "M48 13q28-4 54 0 5 48 0 96-27 4-54 0-5-48 0-96zM68 23h13M75 78C61 69 57 57 66 54c6-1 9 4 9 8 1-4 4-9 10-7 9 3 4 15-10 23z"),
    "guides": ("{guides}/", "Guides", "M82 38Q56 22 26 30 23 70 26 106 58 98 82 114 108 98 138 106 141 68 138 30 108 22 82 38z", "M74 30Q48 14 18 22 15 62 18 98 50 90 74 106 100 90 130 98 133 60 130 22 100 14 74 30zM74 30Q76 68 74 106M33 42q14-1 26 5M33 61q14-1 26 5M90 47q13-6 26-5M90 66q13-6 26-5"),
    "blog": ("{blog}/", "Blog", "M36 22q32-4 64 0 3 48 0 98-32 4-64 0-4-50 0-98z", "M28 14q32-4 64 0 3 48 0 98-32 4-64 0-4-50 0-98zM43 36q17-2 34 0M43 54q14-2 26 0M43 72q8-1 15 0M128 34L88 88l-7 20 19-11 41-53q-5-8-13-10z"),
    "dev": ("{dev}/", "Developers", "M28 30q50-7 100 0 5 38-1 78-50 7-98 0-6-40-1-78z", SCREEN + "M19 41q50-5 102 0M53 57L38 70l15 13M87 57l15 13-15 13M77 54L63 87"),
    "help": ("{help}/", "Help", "M28 28q50-9 100 0 9 32 1 64-24 7-54 5l-28 22 2-24q-13-1-20-5-9-32-1-62z", "M20 20q50-9 100 0 9 32 1 64-24 7-54 5l-28 22 2-24q-13-1-20-5-9-32-1-62zM57 41c0-14 27-15 28 0 1 11-14 11-14 22M71 75v.1"),
}


def drawing(name):
    return f'<svg class="dood" viewBox="0 0 150 130" aria-hidden="true"><path class="f" d="{ART[name][2]}"/><path class="o" d="{ART[name][3]}"/></svg>'


def strip(here="", phone=True, **to):
    """The pictures. `here` is the website they're on, which is marked."""
    at = {**HOST, **({} if phone else OLD), **to}
    mark = lambda k: "" if k != here else ' aria-current="true"' + (' data-go="home"' if k == "academy" else "")
    link = lambda k: f'<a href="{ART[k][0].format(**at)}"{mark(k)}>{drawing(k)}<span>{ART[k][1]}</span></a>'
    return '<!--sites--><nav class="sites" aria-label="All DoodleOS websites">' + "".join(link(k) for k in ART if phone or k != "phone") + "</nav><!--/sites-->"


def put(page, menu):
    """The page with the pictures in its top bar, after the logo."""
    page = re.sub(r"<!--sites-->.*?<!--/sites-->\n?", "", page, flags=re.S)
    def bar(m):
        t = re.sub(r'\s*<nav\b.*?</nav>|\s*<span class="grow"></span>', "", m.group(0), flags=re.S)
        return re.sub(r'(<a class="brand".*?</a>)', lambda b: b.group(1) + "\n    " + menu, t, count=1, flags=re.S)
    return re.sub(r'<header class="top".*?</header>', bar, page, count=1, flags=re.S)


CSS = """/*sites: website/sites.py writes this part*/
.top .wrap{height:76px}
.top .sites{display:flex;gap:0;margin:0 auto}
.top .sites a{display:grid;justify-items:center;align-content:center;gap:5px;min-width:67px;height:64px;padding:0 4px;border-radius:16px;font:600 12.5px/1 var(--f-ui,Inter,sans-serif);letter-spacing:0;color:var(--ink,#403A1B);text-decoration:none;white-space:nowrap}
.sites .dood{width:35px;height:30px;display:block;overflow:visible;fill:none;stroke-linecap:round;stroke-linejoin:round;transition:translate .25s cubic-bezier(.2,.8,.2,1),rotate .25s}
.sites .dood .o{stroke:#403A1B;stroke-width:7}.sites .dood .f{fill:#F5E636}
.sites a:hover .dood{translate:0 -3px;rotate:-4deg}
.sites a[aria-current] span{padding-bottom:4px;margin-bottom:-4px;box-shadow:inset 0 -3px #F5E636}
.sites a:focus-visible{outline:3px solid #403A1B;outline-offset:-3px}
/* narrow: the logo's row scrolls away and the pictures stay */
@media (max-width:1180px){
  .top{top:-54px}
  .top .wrap{flex-wrap:wrap;gap:0 14px;height:auto}
  .top .brand{height:54px;margin-right:auto}
  .top .sites{order:9;flex:none;width:100%;justify-content:space-between;overflow-x:auto;scrollbar-width:none}
  .top .sites::-webkit-scrollbar{display:none}
}
@media (max-width:680px){
  .top .sites{width:calc(100% + 40px);margin:0 -20px;padding:0 44px 0 10px;-webkit-mask:linear-gradient(90deg,#000 calc(100% - 52px),transparent);mask:linear-gradient(90deg,#000 calc(100% - 52px),transparent)}
  .top .sites a{flex:none;min-width:70px}
}
@media (prefers-reduced-motion:reduce){.sites .dood{transition:none}}
/*end sites*/"""


def write(p, text):
    if p.read_text(encoding="utf-8") != text:
        p.write_text(text, encoding="utf-8")
        print("updated", p)


if __name__ == "__main__":
    if sys.argv[1:2] == ["add"]:
        root, which, when = Path(sys.argv[2]), sys.argv[3], sys.argv[4]
        full = dict(zip(("site", "dev", "switch", "cloud"), (u.rstrip("/") for u in sys.argv[5:9])))
        n = 0
        for p in sorted(root.rglob("*.html")):
            rel, t = p.relative_to(root).as_posix(), p.read_text(encoding="utf-8")
            if rel.startswith(("phone/", "_")) or 'class="top"' not in t:
                continue
            here = "dev" if which == "dev" else {"academy": "academy", "docs": "guides", "blog": "blog"}.get(rel.split("/")[0]) or ("phone" if rel.startswith("phone-connect") else "help" if rel == "help.html" else "")
            p.write_text(put(t, strip(here, when == "after", **full)), encoding="utf-8")
            n += 1
        print(f"the bar with all websites: {n} pages")
    else:
        os_ = Path(__file__).resolve().parents[1]
        for f in ("website/public/style.css", "website/switch/site/style.css", "services/cloud/public/site.css", "website/public/academy/academy.css", "../promo/site-extras/public/academy/academy.css"):
            if not (os_ / f).exists():
                continue
            t = re.sub(r"\n*/\*sites:.*?/\*end sites\*/\n*", "\n", (os_ / f).read_text(encoding="utf-8"), flags=re.S)
            write(os_ / f, t.rstrip() + "\n\n" + CSS + "\n")
        p = os_ / "website/switch/site/index.html"
        write(p, put(p.read_text(encoding="utf-8"), strip("switch")))
