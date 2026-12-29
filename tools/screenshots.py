#!/usr/bin/env python3
"""Take the README's pictures from the sample paper. Needs Playwright for Node.

    python tools/screenshots.py
"""
import base64
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs/images"
SHOOT = """const {chromium} = require('playwright');
(async () => { const b = await chromium.launch(); const [style, ...jobs] = process.argv.slice(1);
const css = require('fs').readFileSync(style, 'utf8');
const p = await b.newPage({viewport: {width: 632, height: 840}, deviceScaleFactor: 1.5});
for (const j of jobs) { const [url, png] = j.split('='); await p.goto(url); if (!url.includes('frontpage') && !url.includes('page.html')) await p.addStyleTag({content: css});
await p.evaluate(() => document.fonts.ready); await p.screenshot({path: png}); }
const m = await b.newPage({viewport: {width: 900, height: 170}, deviceScaleFactor: 2});
for (const [color, name] of [['#111', 'logo'], ['#f5f5f5', 'logo-dark']]) {
await m.setContent(`<style>${css}</style><body style="margin:0;padding:0;background:transparent"><div style="font:110px Masthead;color:${color};text-align:center;line-height:170px">Dawnsheet</div>`);
await m.evaluate(() => document.fonts.ready); await m.screenshot({path: `OUTDIR/${name}.png`, omitBackground: true}); }
const s = await b.newPage({viewport: {width: 1280, height: 640}}), front = require('fs').readFileSync('OUTDIR/front-page.png').toString('base64');
await s.setContent(`<style>${css}</style><body style="margin:0;padding:0;background:#f5f5f5;color:#111;height:640px;overflow:hidden;position:relative">
<div style="position:absolute;left:80px;top:165px;width:640px"><div style="font:118px Masthead;line-height:150px">Dawnsheet</div>
<div style="font:34px/1.4 Text,serif;margin-top:14px">Your own newspaper, on your e-reader, every morning.</div>
<div style="font:24px/1.4 Text,serif;margin-top:22px;color:#4f5d75">Free, open source, runs on your own computer</div></div>
<img src="data:image/png;base64,${front}" style="position:absolute;left:770px;top:60px;width:440px;border:1px solid #999">`);
await s.evaluate(() => document.fonts.ready); await s.screenshot({path: 'OUTDIR/social.png'});
await b.close(); })()"""


def font(family: str, file: str) -> str:
    data = base64.b64encode((ROOT / "fonts" / file).read_bytes()).decode()
    return f"@font-face{{font-family:'{family}';src:url(data:font/ttf;base64,{data})}}"


def main() -> None:
    folder = Path(tempfile.mkdtemp())
    subprocess.run([sys.executable, "-W", "ignore", ROOT / "tools/sample_paper.py", folder], check=True)
    with zipfile.ZipFile(folder / "paper.epub") as z:
        z.extractall(folder / "book")
    page = ("import sys; sys.path.insert(0, sys.argv[1]); import serve, pathlib; "
            "pathlib.Path(sys.argv[2]).write_text(serve.page('code'))")
    subprocess.run([sys.executable, "-c", page, ROOT / "scripts", folder / "page.html"], check=True,
                   env={"DAWNSHEET_CONFIG": str(folder / "config.json"), "PATH": "/usr/bin:/bin"})
    css = (font("Masthead", "UnifrakturMaguntia-Book.ttf") + font("Text", "PT_Serif-Web-Regular.ttf")
           + "body{font:21px/1.5 Text,serif;margin:36px 44px} h1{font-size:34px;line-height:1.2}")
    (folder / "style.css").write_text(css)
    book = folder / "book/EPUB"
    jobs = [f"file://{book / file}={OUT / png}" for file, png in (
        ("frontpage.xhtml", "front-page.png"), ("art_1.xhtml", "article.png"), ("backpage.xhtml", "back-page.png"),
        ("../../page.html", "download-page.png"))]
    subprocess.run(["node", "-e", SHOOT.replace("OUTDIR", str(OUT)), "--", folder / "style.css", *jobs], check=True)


if __name__ == "__main__":
    main()
