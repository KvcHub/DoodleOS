#!/usr/bin/env python3
"""Gives every page of the cloud the same top bar and footer as doodleos.kvchub.com, so it reads as one site.
Run it after changing a page or the links: python3 frame.py"""
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "website"))
import sites          # the menu that shows every DoodleOS website, in the top bar

SITE, DEV, SWITCH, DROP, GUIDES, BLOG = (sites.HOST[k] for k in ("site", "dev", "switch", "drop", "guides", "blog"))
SOURCE = "https://github.com/KvcHub/DoodleOS"
GH = '<svg class="hd" viewBox="0 0 24 24" aria-hidden="true"><path class="hf" transform="translate(2.3 2.3)" d="M4.4 9.6Q4.1 5.31 4.6 2.8q3.01 .16 4.7 2.6 2.41-.32 5.7 0 2.3-2.41 4.6-2.6 .81 2.43 .2 6.7c.55 1.23 .88 3.6 1 4.9-1.01 3.46-4.41 6.04-8.8 6.3s-8.2-2.3-8.7-6.3c.26-1.72 .26-3.52 1.1-4.8z"/><path d="M4.4 9.6Q4.1 5.31 4.6 2.8q3.01 .16 4.7 2.6 2.41-.32 5.7 0 2.3-2.41 4.6-2.6 .81 2.43 .2 6.7c.55 1.23 .88 3.6 1 4.9-1.01 3.46-4.41 6.04-8.8 6.3s-8.2-2.3-8.7-6.3c.26-1.72 .26-3.52 1.1-4.8zM8.6 12v1.1M15.5 12v1.1M9.4 15.1q1.1 2.1 2.7.3 1.5 1.8 2.7-.4"/></svg>'

HEADER = f'''<div class="festive-bar" role="region" aria-label="Holiday greeting"><span class="festive-bar-in"><span class="festive-pill"><svg class="hd xmas" viewBox="0 0 24 24" aria-hidden="true"><path class="hf" transform="translate(2.6 1.7)" d="M12.1 2.7q2.42 3.65 4.7 5.8-1.13 .25-2.4 .4 2.36 2.15 4.3 4.5-1.18 .74-2.7 .5 1.39 2.24 4.3 3.9-8.18 .43-16.5 .1 2.88-2.04 4.4-4.1-1.37 .03-2.7-.4 2.7-1.6 4.3-4.6-1.41 .08-2.4-.4 3.16-2.12 4.7-5.7z"/><path d="M12.1 2.7q2.42 3.65 4.7 5.8-1.13 .25-2.4 .4 2.36 2.15 4.3 4.5-1.18 .74-2.7 .5 1.39 2.24 4.3 3.9-8.18 .43-16.5 .1 2.88-2.04 4.4-4.1-1.37 .03-2.7-.4 2.7-1.6 4.3-4.6-1.41 .08-2.4-.4 3.16-2.12 4.7-5.7zM10.9 18.3q.29 1.77-.1 3.1 1.09 .12 2.5 0-.05-1.78 0-3.2"/></svg> Happy Holidays</span><span>Warm winter wishes from DoodleOS</span></span></div>
<header class="top">
  <div class="wrap">
    <a class="brand" href="{SITE}/" aria-label="DoodleOS home"><img src="/img/logo.svg" alt="" width="28" height="28">DoodleOS</a>
    <a class="gh" href="{SOURCE}" target="_blank" rel="noopener" aria-label="DoodleOS on GitHub" title="DoodleOS on GitHub">{GH}</a>
    <a class="btn sun small" href="{SITE}/#download">Download</a>
  </div>
</header>'''

FOOTER = f'''<footer class="site-foot">
  <div class="wrap">
    <div>
      <a class="brand" href="{SITE}/"><img src="/img/logo.svg" alt="" width="30" height="30">DoodleOS</a>
      <p class="about">A friendly, free operating system built on Debian 13.</p>
    </div>
    <div><h4>Your account</h4><ul><li><a href="/">Doodle Account</a></li><li><a href="/family/">Family</a></li><li><a href="/lock/">Lock a lost computer</a></li><li><a href="{DROP}/">Doodle Drop</a></li><li><a href="/help/">Help somebody</a></li><li><a href="/publish/">For developers</a></li><li><a href="/settings/">Settings</a></li></ul></div>
    <div><h4>Get it</h4><ul><li><a href="{SITE}/#download">Download</a></li><li><a href="{GUIDES}/install">Install guide</a></li><li><a href="{SITE}/hardware">Will it work on my computer?</a></li><li><a href="{SWITCH}/">Moving from Windows or a Mac</a></li><li><a href="{sites.HOST["help"]}">Help and known issues</a></li></ul></div>
    <div><h4>Learn</h4><ul><li><a href="{GUIDES}/">Documentation</a></li><li><a href="{BLOG}/">Blog</a></li><li><a href="{DEV}/">Developers</a></li><li><a href="{SOURCE}" target="_blank" rel="noopener">Source code on GitHub</a></li><li><a href="{GUIDES}/links">All websites</a></li></ul></div>
  </div>
</footer>'''

def frame(p):
    t = p.read_text(encoding="utf-8")
    if 'class="top"' not in t or p.name == "soon.html":       # (the countdown page stays as it is until the moment)
        return False
    t = re.sub(r'(<div class="festive-bar".*?</div>\s*)?<header class="top">.*?</header>', lambda m: HEADER, t, count=1, flags=re.S)
    t = re.sub(r'<footer\b.*?</footer>', lambda m: FOOTER, t, count=1, flags=re.S) if "<footer" in t else t.replace("</body>", FOOTER + "\n</body>", 1)
    if "/site.css" not in t:
        t = t.replace('<link rel="stylesheet" href="/cloud.css">', '<link rel="stylesheet" href="/cloud.css">\n  <link rel="stylesheet" href="/site.css">', 1)
    t = sites.put(t, sites.strip("drop" if p.parent.name == "drop" else "account", cloud=""))
    p.write_text(t, encoding="utf-8")
    return True

if __name__ == "__main__":
    here = Path(__file__).parent / "public"
    shutil.copyfile(here.parents[2] / "website/public/js/doodle.js", here / "doodle.js")      # the menu on phones, from the main site
    for p in sorted(here.rglob("*.html")):
        print(("framed  " if frame(p) else "skipped ") + str(p.relative_to(here)))
