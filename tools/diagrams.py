#!/usr/bin/env python3
"""Draw the diagrams of the documentation, light and dark, as SVG and PNG.

    python tools/diagrams.py [folder with Geist-Variable.woff2 and GeistMono-Variable.woff2]

Each function below is one diagram. Change it and run this again. The pictures are made with a browser, through
Playwright for Node. Without that, only the SVG files in the temporary folder are made, and their place is shown.
The two fonts are in the npm package "geist" (SIL Open Font License). Without them a system font is used.
"""
import base64
import subprocess
import sys
import tempfile
from html import escape
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "docs/images"
LIGHT = {"paper": "#f5f5f5", "ink": "#2d3142", "muted": "#4f5d75", "link": "#2e5aa8", "line": "#4f5d75", "rule": "rgba(45,49,66,0.15)",
         "own": ("#ffffff", "#2d3142"), "key": ("#f1e7e4", "#bf4520"), "device": ("#e4e6ea", "#5a6580"), "outside": ("#eeefef", "#b0b3b8")}
DARK = {"paper": "#2d3142", "ink": "#f5f5f5", "muted": "#bfc0c0", "link": "#739fdf", "line": "#bfc0c0", "rule": "rgba(245,245,245,0.18)",
        "own": ("#393e50", "#e6e6e6"), "key": ("#4a3f48", "#f08a59"), "device": ("#424961", "#8f9bb8"), "outside": ("#33384a", "#7a8090")}
SANS, MONO = "font-family=\"Geist, 'Segoe UI', system-ui, sans-serif\"", "font-family=\"'Geist Mono', ui-monospace, monospace\""


class Drawing:
    def __init__(self, width: int, height: int, title: str, colors: dict):
        self.width, self.height, self.title, self.c, self.parts = width, height, title, colors, []

    def text(self, x, y, words, size=12, color="muted", mono=True, weight=400, anchor="middle"):
        self.parts.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{self.c[color]}" '
                          f'text-anchor="{anchor}" {MONO if mono else SANS}>{escape(words)}</text>')

    def frame(self, x, y, w, h, title):
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="none" stroke="{self.c["muted"]}" '
                          f'stroke-opacity="0.6" stroke-dasharray="5,5"/>')
        self.text(x + 20, y + 28, title, 14, "muted", False, 600, "start")

    def box(self, x, y, w, h, title, lines=(), kind="own", dashed=False):
        fill, stroke = self.c[kind]
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{fill}" stroke="{stroke}"'
                          f'{" stroke-dasharray=" + chr(34) + "4,4" + chr(34) if dashed else ""}/>')
        top = y + h / 2 - (20 * len(lines)) / 2 + 5
        self.text(x + w / 2, top, title, 16, "ink", False, 600)
        for i, line in enumerate(lines, 1):
            self.text(x + w / 2, top + 2 + 19 * i, line)

    def arrow(self, *points, label="", at=None, link=False, anchor="middle"):
        color, path = "link" if link else "line", " L".join(f"{x},{y}" for x, y in points)
        self.parts.append(f'<path d="M{path}" fill="none" stroke="{self.c[color]}" stroke-width="1.4" marker-end="url(#{color})"/>')
        if label:
            x, y = at or ((points[0][0] + points[-1][0]) / 2, (points[0][1] + points[-1][1]) / 2 - 10)
            self.text(x, y, label, 12, color, anchor=anchor)

    def legend(self, *items):
        y = self.height - 36
        self.parts.append(f'<path d="M40,{y - 26} H{self.width - 40}" stroke="{self.c["rule"]}"/>')
        x = 40
        for kind, words in items:
            fill, stroke = self.c[kind.removesuffix("-dashed")]
            dash = ' stroke-dasharray="4,4"' if kind.endswith("-dashed") else ""
            self.parts.append(f'<rect x="{x}" y="{y - 12}" width="20" height="16" rx="4" fill="{fill}" stroke="{stroke}"{dash}/>')
            self.text(x + 30, y, words, 12, anchor="start")
            x += 30 + 7.4 * len(words) + 34

    def svg(self, fonts: str) -> str:
        heads = "".join(f'<marker id="{n}" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto">'
                        f'<polygon points="0 0, 8 3, 0 6" fill="{self.c[n]}"/></marker>' for n in ("line", "link"))
        return (f'<svg viewBox="0 0 {self.width} {self.height}" width="{self.width}" height="{self.height}" xmlns="http://www.w3.org/2000/svg">'
                f'<title>{escape(self.title)}</title><style>{fonts}</style><defs>{heads}</defs>'
                f'<rect width="100%" height="100%" fill="{self.c["paper"]}"/>{"".join(self.parts)}</svg>')


def how_it_works(c):
    d = Drawing(1024, 608, "How a paper is made", c)
    d.box(436, 40, 200, 72, "An AI, or none", ["your choice"], "outside", True)
    d.box(728, 40, 200, 72, "Telegram bot", ["your links and comments"], "outside", True)
    d.frame(252, 152, 732, 352, "On your computer, every morning")
    d.box(40, 208, 160, 96, "News sites", ["the feeds you pick"], "outside")
    d.box(280, 208, 132, 96, "Collect", ["what is new"])
    d.box(460, 208, 152, 96, "Choose", ["for each section"], "key")
    d.box(748, 208, 160, 96, "Your taste", ["updated daily"])
    d.box(436, 376, 200, 96, "Fetch", ["the full text of", "the chosen articles"])
    d.box(280, 376, 132, 96, "Make", ["one EPUB"])
    d.box(748, 376, 160, 96, "Extra pages", ["puzzles, book tips"])
    d.arrow((828, 472), (828, 484), (346, 484), (346, 472))
    d.box(40, 376, 160, 96, "Your e-reader", ["tap to download"], "device")
    d.arrow((200, 256), (280, 256), label="titles", at=(226, 246), link=True)
    d.arrow((412, 256), (460, 256))
    d.arrow((748, 256), (612, 256), label="what you like", at=(680, 246))
    d.arrow((536, 112), (536, 208), link=True)
    d.arrow((828, 112), (828, 208), link=True)
    d.arrow((536, 304), (536, 376), label="your paper's articles", at=(548, 344), anchor="start")
    d.arrow((436, 424), (412, 424))
    d.arrow((280, 424), (200, 424), link=True)
    d.legend(("own", "on your computer"), ("key", "where the AI helps"), ("device", "your device"), ("outside", "outside"), ("outside-dashed", "optional"))
    return d


def what_leaves(c):
    d = Drawing(1024, 640, "What leaves your computer", c)
    d.box(40, 216, 232, 136, "Dawnsheet", ["on your computer", "keeps your taste, messages", "and papers"], "key")
    rows = [("News sites", ["see your address, the pages you fetch, and the name Dawnsheet"], False),
            ("The AI you choose", ["article titles and summaries, your taste, books and GitHub activity", "full texts only for three optional parts"], True),
            ("Telegram", ["what you write to the bot and what it answers", "the paper, if you want it on your phone"], True),
            ("Open Library, Hacker News, GitHub", ["titles of suggested books, search words, your GitHub name"], True),
            ("The makers of Dawnsheet", ["nothing: no accounts, no statistics"], None)]
    for i, (title, lines, optional) in enumerate(rows):
        y = 32 + i * 104
        d.box(400, y, 584, 84, title, lines, "outside", bool(optional))
        if optional is not None:
            d.arrow((272, 284), (336, 284), (336, y + 42), (400, y + 42), link=True)
        else:
            d.text(368, y + 47, "✕", 16)
    d.legend(("key", "your computer"), ("outside", "always"), ("outside-dashed", "only if you turn it on"))
    return d


def delivery(c):
    d = Drawing(1024, 440, "Which way fits you", c)
    d.box(372, 32, 280, 64, "Where do you read?", (), "key")
    ways = [("On a Kobo, or another", "e-reader with a browser", "Download page", ["open it, tap the paper", "nothing else changes"], False),
            ("On an e-reader that syncs", "with your own book server", "Folder", ["the paper lands in a folder", "your server picks it up"], False),
            ("On a phone or tablet", "", "Telegram", ["the bot sends the file", "open it in a reading app"], False),
            ("On a Kobo with", "Google Drive or Dropbox", "Cloud folder", ["planned", "not built yet"], True)]
    for i, (one, two, title, lines, planned) in enumerate(ways):
        x = 40 + i * 240
        d.arrow((512, 96), (512, 124), (x + 112, 124), (x + 112, 152))
        d.text(x + 112, 174, one, 13, "ink", False)
        d.text(x + 112, 193, two, 13, "ink", False)
        d.arrow((x + 112, 206), (x + 112, 240))
        d.box(x, 240, 224, 104, title, lines, "outside" if planned else "own", planned)
    d.legend(("own", "built"), ("outside-dashed", "planned"))
    return d


def learning(c):
    d = Drawing(1024, 440, "How the paper learns your taste", c)
    d.box(40, 72, 200, 104, "You", ["“more about space”", "or just a link"], "device")
    d.box(304, 72, 200, 104, "Bot", ["saves the message", "and opens nothing"])
    d.box(568, 72, 200, 104, "Next morning", ["the AI reads messages", "and what links are about"])
    d.box(568, 240, 200, 104, "Taste profile", ["more of, less of,", "sites, standing wishes"], "key")
    d.box(304, 240, 200, 104, "Choosing", ["breaks ties between", "good articles"])
    d.box(40, 240, 200, 104, "Your paper", ["stays broad: news by", "importance, one surprise"], "device")
    d.arrow((240, 124), (304, 124), link=True)
    d.arrow((504, 124), (568, 124))
    d.arrow((668, 176), (668, 240))
    d.arrow((568, 292), (504, 292))
    d.arrow((304, 292), (240, 292), link=True)
    d.arrow((140, 240), (140, 176), label="you react", at=(152, 212), anchor="start")
    d.box(824, 240, 160, 104, "/profile", ["shows it to you", "you correct it"], "outside")
    d.arrow((768, 292), (824, 292), link=True)
    d.legend(("device", "you"), ("own", "on your computer"), ("key", "kept, and yours to correct"), ("outside", "in Telegram"))
    return d


def code_map(c):
    d = Drawing(1024, 620, "Map of the code", c)
    d.box(40, 32, 944, 56, "run.py stays on: starts daily.sh once a day, the page and the bot")
    d.frame(40, 128, 944, 172, "daily.sh, one step after the other. Each reads and writes JSON files in the data folder")
    steps = [("learn", ["taste"]), ("interests", ["books, GitHub"]), ("curate", ["feeds, choice"]),
             ("repo, local", ["backpage, books"]), ("build", ["texts, EPUB"])]
    for i, (name, lines) in enumerate(steps):
        x = 64 + i * 184
        d.box(x, 184, 160, 88, name, lines, "key" if name == "curate" else "own")
        if i:
            d.arrow((x - 24, 228), (x, 228))
    d.box(40, 344, 296, 88, "engine.py", ["asks the AIs in “engines”, in turn", "answer.py checks the answer"])
    d.box(364, 344, 296, 88, "web.py", ["the only way to a web page", "public addresses only, with limits"])
    d.box(688, 344, 296, 88, "serve.py, inbox.py, report.py", ["the download page", "the Telegram bot"])
    d.arrow((512, 88), (512, 128))
    for x, words, more in ((40, "To add a source", "mix.json, no code"), (364, "To add an AI", "a module with ask(), and engine.py"),
                           (688, "To add a way of delivery", "after hand_over() in build.py")):
        d.box(x, 464, 296, 64, words, [more], "outside")
    d.legend(("own", "code"), ("key", "where articles are chosen"), ("outside", "where to start"))
    return d


DIAGRAMS = {"how-it-works": how_it_works, "what-leaves": what_leaves, "delivery": delivery, "learning": learning, "code-map": code_map}
RENDER = """const {chromium} = require('playwright'); const fs = require('fs');
(async () => { const b = await chromium.launch(); const p = await b.newPage({deviceScaleFactor: 2});
for (const f of process.argv.slice(1)) { const [svg, png] = f.split('=');
await p.setContent('<body style="margin:0">' + fs.readFileSync(svg, 'utf8')); await p.evaluate(() => document.fonts.ready);
await p.locator('svg').screenshot({path: png}); } await b.close(); })()"""


def main() -> None:
    fonts = ""
    if sys.argv[1:]:
        for family, file in (("Geist", "Geist-Variable.woff2"), ("Geist Mono", "GeistMono-Variable.woff2")):
            data = base64.b64encode((Path(sys.argv[1]) / file).read_bytes()).decode()
            fonts += f"@font-face{{font-family:'{family}';font-weight:100 900;src:url(data:font/woff2;base64,{data})}}"
    folder = Path(tempfile.mkdtemp())
    jobs = []
    for name, draw in DIAGRAMS.items():
        for colors, ending in ((LIGHT, ""), (DARK, "-dark")):
            svg = folder / f"{name}{ending}.svg"
            svg.write_text(draw(colors).svg(fonts), encoding="utf-8")
            jobs.append(f"{svg}={OUT / (svg.stem + '.png')}")
    print(f"SVG files: {folder}")
    subprocess.run(["node", "-e", RENDER, "--", *jobs], check=True)


if __name__ == "__main__":
    main()
