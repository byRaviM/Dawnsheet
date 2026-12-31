#!/usr/bin/env python3
"""Make the sample paper from examples/sample: no internet, no AI, no copyright worries.

    python tools/sample_paper.py [folder]

Writes paper.epub to the folder, or to sample-paper/. Copy it to your e-reader to see how a paper looks there.
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "examples/sample"
SITE = "https://example.org/"


def main(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    articles = json.loads((SAMPLE / "articles.json").read_text())
    mix = {"sections": [{"id": a["section"], "title": a["section"], "count": 1, "max_age_days": 1, "brief": "", "feeds": []} for a in articles],
           "backpage": {"title": "The Back Page", "on": True}}
    (folder / "mix.json").write_text(json.dumps(mix))
    (folder / "config.json").write_text(json.dumps({"data_dir": ".", "mix_file": "mix.json", "min_words": 100, "pictures": True,
                                                    "paper_tagline": "A Sample, Not the News"}))
    os.environ["DAWNSHEET_CONFIG"] = str(folder / "config.json")
    sys.path.insert(0, str(ROOT / "scripts"))
    import backpage
    import build
    from config import today, write_json

    def fetch(url: str, timeout: int = 30) -> bytes:
        name = url.removeprefix(SITE)
        if not name.isdecimal():
            return (SAMPLE / name).read_bytes()
        a = articles[int(name)]
        image = f'<meta property="og:image" content="{SITE}{a["image"]}">' if a.get("image") else ""
        return (f'<html lang="en"><head><title>{a["title"]}</title>{image}<meta property="article:published_time" content="{today()}">'
                f'</head><body><article><h1>{a["title"]}</h1>{"".join(f"<p>{p}</p>" for p in a["text"])}</article></body></html>').encode()
    build.fetch = build.pictures.fetch = fetch
    for old in ("printed.json", "swapped.json", "edition.txt", "backpage_state.json"):
        (folder / old).unlink(missing_ok=True)
    write_json("picks.json", [{"id": i, "section": a["section"], "url": f"{SITE}{i}", "title": a["title"], "why": a["why"], "event": ""}
                              for i, a in enumerate(articles)])
    backpage.main()
    if build.main():
        raise SystemExit("the sample paper failed")
    return folder / "paper.epub"


if __name__ == "__main__":
    print(main(Path(sys.argv[1] if sys.argv[1:] else "sample-paper").resolve()))
