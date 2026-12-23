"""The documentation on the website: every page, every link and every heading, made from docs/*.md."""
import html
import importlib.util
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "services" / "doodled"))
sys.path.insert(0, str(ROOT / "sdk" / "lib"))
spec = importlib.util.spec_from_file_location("make_guide", ROOT / "website" / "make-guide.py")
guide = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guide)


class DocsSite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        guide.docs(Path(cls.tmp.name), "https://dev.example", "https://src.example")
        cls.pages = {p.stem: p.read_text(encoding="utf-8") for p in (Path(cls.tmp.name) / "docs").glob("*.html")}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_every_file_has_a_page(self):
        shown = {f for _, pages in guide.PAGES for _, f, _ in pages}
        self.assertEqual({"guide/" + p.name for p in (ROOT / "docs" / "guide").glob("*.md")}, {f for f in shown if f.startswith("guide/")})
        self.assertEqual(len(self.pages), len(shown))

    def test_no_link_inside_a_link(self):
        for name, page in self.pages.items():
            with self.subTest(page=name):
                self.assertIsNone(re.search(r"<a [^>]*>(?:(?!</a>).)*<a ", page, re.S))

    def test_every_link_leads_somewhere(self):
        learn = {guide.slug(h) for h in re.findall(r"^#+ (.*)", (ROOT / "docs" / "CODING.md").read_text(encoding="utf-8"), re.M)}
        for name, page in self.pages.items():
            for to in re.findall(r'href="([^"]+)"', page):
                with self.subTest(page=name, link=to):
                    path, _, part = html.unescape(to).partition("#")
                    if path.startswith("/docs/") or not path:
                        other = self.pages[(path.removeprefix("/docs/") or "index") if path else name]
                        if part:
                            self.assertIn(f'id="{part}"', other)
                    elif path.startswith("https://src.example/blob/main/"):
                        file = path.removeprefix("https://src.example/blob/main/")
                        self.assertTrue(file == "LICENSE" or (ROOT / file.removeprefix("os/")).exists())
                    elif path.startswith("https://dev.example/learn") and part:
                        self.assertIn(part, learn)

    def test_no_markdown_is_left_over(self):
        for name, page in self.pages.items():
            text = re.sub(r"<pre>.*?</pre>|<code>.*?</code>|<head>.*?</head>", "", page, flags=re.S)
            self.assertNotRegex(text, r"\*\*|\]\(|```|<!--|\0|^\|", name)
            self.assertEqual(len(re.findall(r"<h1>", page)), 1, name)
            for h in ("table", "section", "ul", "ol", "li", "b", "i", "a", "div", "blockquote"):
                self.assertEqual(len(re.findall(rf"<{h}[ >]", page)), page.count(f"</{h}>"), f"{name}: <{h}>")

    def test_search_finds_every_page(self):
        index = json.loads((Path(self.tmp.name) / "docs" / "search.json").read_text(encoding="utf-8"))
        self.assertEqual({x[0].split("#")[0] for x in index}, {"/docs/" + n for _, pages in guide.PAGES for n, _, _ in pages})

    def test_the_facts_match_the_code(self):
        import doodlepkg
        import session
        import models
        read = lambda f: (ROOT / "docs" / "guide" / f).read_text(encoding="utf-8")
        keys = read("shortcuts.md").lower()
        for s in session.shortcuts_list():
            self.assertIn(s["what"].split(" (")[0].lower(), keys)
        man = read("manifest.md")
        for name in (*doodlepkg.PERMISSIONS, *doodlepkg.PRIVACY_KINDS):
            self.assertIn(f"| `{name}` |", man)
        ai = read("ai.md")
        for m in models.CATALOG:
            self.assertIn(f"| {m['name']} | {m['model'][2] / 1e9:.1f} GB | {m['ram_gb']} GB |", ai)
        nav = (ROOT / "shell" / "apps" / "settings" / "settings.js").read_text(encoding="utf-8").split("const KEYWORDS")[0]
        settings = read("settings.md")
        for title in re.findall(r"\['\w+', '([^']+)', '\w+'\]", nav):
            self.assertIn(f"\n### {title}\n", settings)
        conf = (ROOT / "packaging" / "release.conf").read_text()
        log = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertIn(f"\n## DoodleOS {re.search(r'^VERSION=(.+)', conf, re.M)[1]}\n", log)
        self.assertIn(f"| {re.search(r'^SDK_VERSION=(.+)', conf, re.M)[1]} |", log)


if __name__ == "__main__":
    unittest.main()
