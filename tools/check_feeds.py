#!/usr/bin/env python3
"""Which feeds of the mix answer, how fresh they are, and whether their articles come through whole.

    python tools/check_feeds.py [mix.json]

Opens a few articles of every feed. Changes nothing.
"""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build  # noqa: E402
import curate  # noqa: E402

build.log = lambda message: None


def test(job: tuple[str, str]) -> str:
    section, url = job
    try:
        items = curate.read_feed(url)
    except Exception as e:
        return f"{section} | {url} | FAILS {type(e).__name__}: {str(e)[:60]}"
    ages = [(time.time() - i["time"]) / 86400 for i in items if i["time"]]
    fresh = "/".join(str(sum(a <= days for a in ages)) for days in (7, 30, 365))
    found = []
    for i in items[:3]:
        try:
            words = f"{build._text_words(build.extract_article(i['url'])['html'])} words"
        except Exception as e:
            words = str(e)[:30]
        found.append(f"\"{i['title'][:45]}\": {words}")
    return f"{section} | {url} | {len(items)} items, in 7/30/365 days: {fresh} | " + "; ".join(found)


if __name__ == "__main__":
    mix = json.loads(Path(sys.argv[1] if sys.argv[1:] else ROOT / "mix.json").read_text())
    with ThreadPoolExecutor(8) as pool:
        for line in pool.map(test, [(s["id"], url) for s in mix["sections"] for url in s["feeds"]]):
            print(line, flush=True)
