"""What the paper uses: tokens per step, and the meters of a Claude plan, in usage.json.

Gemini's program does not tell. The meters count everything on the plan, not only the paper, and come in whole percentages.
"""
import sys
from datetime import date
from pathlib import Path

from config import read_json, today, write_json

DAYS = 60
STEPS = {"learn": "your messages", "curate": "choosing articles", "repo": "GitHub page", "books": "book suggestions",
         "local": "local page", "backpage": "debate motion", "build": "counter-argument"}


def record(result: dict, windows: dict) -> None:
    used, step = result["usage"], Path(sys.argv[0]).stem
    days = read_json("usage.json", {})
    day = days.setdefault(str(today()), {"steps": {}, "meters": {}})
    s = day["steps"].setdefault(step, {"calls": 0, "read": 0, "written": 0})
    s["calls"] += 1
    s["read"] += sum(used.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
    s["written"] += used.get("output_tokens") or 0
    for name, w in windows.items():
        if w.get("utilization") is not None:
            percent = round(w["utilization"] * 100)
            day["meters"][name] = [day["meters"].get(name, [percent])[0], percent]   # first and last of the day
    write_json("usage.json", {d: days[d] for d in sorted(days)[-DAYS:]})


def save(result: dict, windows: "dict | None" = None) -> None:
    """The same, but counting must never cost the paper."""
    try:
        record(result, windows or {})
    except Exception as e:
        print(f"usage not saved: {type(e).__name__}: {e}")


def describe() -> str:
    days = read_json("usage.json", {})
    if not days:
        return "AI use: not measured yet. The next paper is the first."
    when = max(days)
    steps, meters = days[when]["steps"], days[when]["meters"]
    size = {n: s["read"] + s["written"] for n, s in steps.items()}
    lines = [f"AI use for the paper of {date.fromisoformat(when):%-d %B}: {sum(size.values()):,} tokens in "
             f"{sum(s['calls'] for s in steps.values())} requests."]
    lines += [f"- {STEPS.get(n, n)}: {size[n]:,}" for n in sorted(size, key=size.get, reverse=True)]
    shown = [f"{title} {meters[n][0]}% to {meters[n][1]}%"
             for n, title in (("five_hour", "five-hour limit"), ("seven_day", "week")) if n in meters]
    if shown:
        lines.append(f"Your plan's meters went from: {', '.join(shown)}. They count everything you do with Claude.")
    return "\n".join(lines)
