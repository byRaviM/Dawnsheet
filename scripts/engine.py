"""Which AI makes the paper. Only those in the "engines" setting are ever used; an empty list means no AI.

The reader picks one with /model, saved in engine.json. If it fails, the next one in the list takes over, so
there is still a paper. used.json says what was used last.
A question that is not answered can take 5 minutes, and the whole run may take 40. So after GIVE_UP failures on
one day, the next one gets the other questions straight away.
"""
import time

import claude
import claude_api
import gemini
import openai_api
from config import CFG, read_json, today, write_json

NAMES = {"claude": "Claude", "gemini": "Gemini", "claude-api": "Claude's API", "api": "Your own AI"}
MODULES = {"claude": claude, "gemini": gemini, "claude-api": claude_api, "api": openai_api}
GIVE_UP = 2


def current() -> "str | None":
    chosen = read_json("engine.json", {}).get("engine")
    return chosen if chosen in CFG["engines"] else next(iter(CFG["engines"]), None)


def choose(name: str) -> None:
    if name not in CFG["engines"]:
        return
    write_json("engine.json", {"engine": name})
    write_json("used.json", {})   # a fresh start for a model that failed


def ask(system: str, prompt: str, schema: dict) -> dict:
    first = current()
    if not first:
        raise RuntimeError("this paper is made without AI")
    used = read_json("used.json", {})
    if used.get("date") != str(today()):
        used = {"date": str(today()), "failures": 0, "failed": None, "helper": None}
    others = [name for name in CFG["engines"] if name != first]
    names = others if others and used["failures"] >= GIVE_UP else [first] + others
    for i, name in enumerate(names):
        start = time.monotonic()
        try:
            answer = MODULES[name].ask(system, prompt, schema)
            if name != first:
                used["helper"] = name
            write_json("used.json", {**used, "engine": name})
            print(f"{NAMES[name]} answered in {time.monotonic() - start:.0f} s, to a question of {len(prompt):,} characters")
            return answer
        except Exception as e:  # whatever went wrong, the paper matters more
            failed = f"{e}"[:300] or type(e).__name__
            if name == first:
                used |= {"failures": used["failures"] + 1, "failed": failed}
            if i + 1 == len(names):
                write_json("used.json", {**used, "engine": None, "failed": used["failed"] or failed})
                raise
            print(f"{NAMES[name]} failed, using {NAMES[names[i + 1]]}: {failed}")


def describe() -> str:
    name, used = current(), read_json("used.json", {})
    if not name:
        return "The paper is made without AI, from the newest articles."
    text = f"{NAMES[name]} ({CFG[name + '_model']}) makes the paper."
    if used.get("failed"):
        took_over = f" and {NAMES[used['helper']]} took over" if used.get("helper") else ""
        text += f"\nLast time {NAMES[name]} failed{took_over}. The reason: {used['failed']}"
    return text


def help_text() -> str:
    return " or ".join(f"/model {name}" for name in CFG["engines"]) + " switches."
