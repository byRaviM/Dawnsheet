#!/usr/bin/env python3
"""Let Claude and Gemini choose from the same articles, and print both choices. Changes nothing."""
import time

import claude
import curate
import gemini
from config import read_json, sections


def main() -> None:
    mix, liked = sections(), curate.taste()
    interests = read_json("interests.json", {"books": [], "github": {}})
    curate.ask = claude.ask
    candidates = curate.gather(mix, curate.search_phrases(mix, interests, liked))
    print(f"{len(candidates)} candidates")
    for name, ask in (("Claude", claude.ask), ("Gemini", gemini.ask)):
        curate.ask, start = ask, time.time()
        picks = curate.choose(mix, candidates, interests, liked)
        print(f"\n=== {name}, {time.time() - start:.0f} s, {len(picks)} picks")
        for s in mix:
            for p in [p for p in picks if p["section"] == s["id"]][:s["count"]]:
                print(f"{s['id']} | {p['title']} | {p['url']} | {p['why']}")


if __name__ == "__main__":
    main()
