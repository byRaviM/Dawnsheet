#!/usr/bin/env python3
"""Step 2e. Write backpage.json: the page that closes the paper, on the days mix.json gives.

Up to three kinds take turns: a sudoku technique, a puzzle and a debate motion. The first two come
from existing collections in backpage/, with the answers of their authors, so no model makes or
solves a puzzle. Only the debate motion is written by the model. If that fails, a puzzle comes instead.
"""
import json

from config import CFG, ROOT, page_due, read_json, today, write_json
from curate import clean
from engine import ask

FOLDER = ROOT / "backpage"
FILES = {"sudoku": "sudoku.json", "puzzle": "puzzles.json"}


def kinds() -> list[str]:
    """The sudoku collection has a licence of its own and is not part of this repository."""
    return [kind for kind, file in FILES.items() if (FOLDER / file).exists()] + (["debate"] if CFG["engines"] else [])


def collection(kind: str) -> list[dict]:
    return json.loads((FOLDER / FILES[kind]).read_text())


def debate(past: list[str]) -> dict:
    string = {"type": "string"}
    points = {"type": "array", "minItems": 3, "maxItems": 3, "items": {
        "type": "object", "required": ["point", "reply"], "properties": {"point": string, "reply": string}}}
    told = ask(
        "You set motions for a British Parliamentary debating society.",
        "Write one motion for a curious adult to think about over coffee: a real dilemma with good arguments on both "
        "sides, about society, technology, ethics, culture or everyday life. No party politics, no current news, no "
        f"motion about one named person or group. Not on the subject of these: {past or 'nothing yet'}.\n\n'motion' starts with 'This house'. "
        "'context' says in two or three sentences what is at stake. Then give three arguments for the government side "
        "and three for the opposition. Each has a 'point' of 30 to 50 words and a 'reply', the strongest answer to it, "
        "of 20 to 40 words. Argue from reasons: no figures, studies or quotations. Plain text.",
        {"type": "object", "required": ["motion", "context", "government", "opposition"], "properties": {
            "motion": string, "context": string, "government": points, "opposition": points}})
    side = lambda s: [{k: clean(p[k], 600) for k in ("point", "reply")} for p in told[s]]
    return {"title": clean(told["motion"], 200), "context": clean(told["context"], 800),
            "government": side("government"), "opposition": side("opposition")}


def main() -> None:
    state = read_json("backpage_state.json", {"turn": 0, "sudoku": 0, "puzzle": 0, "motions": [], "day": ""})
    if not page_due("backpage"):
        write_json("backpage.json", None)
        return
    if state["day"] == str(today()) and read_json("backpage.json"):
        return   # a second paper on the same day keeps its page
    write_json("backpage.json", None)
    kind, page = kinds()[state["turn"] % len(kinds())], None
    if kind == "debate":
        try:
            page = debate(state["motions"])
            state["motions"] = (state["motions"] + [page["title"]])[-40:]
        except Exception as e:  # whatever went wrong, there is always a puzzle
            print(f"no debate motion, a puzzle instead: {e}")
            kind = "puzzle"
    if not page:
        found = collection(kind)
        page = found[state[kind] % len(found)]
        state[kind] += 1
    write_json("backpage.json", {"kind": kind, **page})
    write_json("backpage_state.json", {**state, "turn": state["turn"] + 1, "day": str(today())})
    print(f"back page: {kind}, {page['title']}")


if __name__ == "__main__":
    main()
