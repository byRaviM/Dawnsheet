#!/usr/bin/env python3
"""Pausing the paper. As a script: exit status 0 if today's paper must be skipped.

pause.json is {"until": "YYYY-MM-DD"}, the date of the first paper after the pause, or
{"until": null} for a pause without an end. If this check itself fails, the paper is made.
"""
import sys
from datetime import date, datetime, time, timedelta

from config import CFG, ZONE, read_json, write_json

PAPER_TIME = time.fromisoformat(CFG["paper_time"])


def paused(day: date) -> bool:
    state = read_json("pause.json")
    return bool(state) and (state["until"] is None or day < date.fromisoformat(state["until"]))


def next_slot(now: datetime) -> date:
    """The day of the next paper, paused or not."""
    return now.date() + timedelta(days=now.time() >= PAPER_TIME)


def pause(now: datetime, papers: int | None) -> None:
    """Skip this many papers, or all of them until resume()."""
    write_json("pause.json", {"until": papers and (next_slot(now) + timedelta(days=papers)).isoformat()})


def resume() -> None:
    write_json("pause.json", None)


def describe(now: datetime) -> str:
    slot = next_slot(now)
    if not paused(slot):
        return f"The paper is on. The next one is made on {slot:%A %d %B} at {PAPER_TIME:%H:%M}."
    until = read_json("pause.json")["until"]
    if until is None:
        return "The paper is paused until you send /resume. No AI use until then. I still save your links."
    return (f"The paper is paused. The next one is made on {date.fromisoformat(until):%A %d %B} "
            f"at {PAPER_TIME:%H:%M}, or sooner if you send /resume. No AI use until then. I still save your links.")


if __name__ == "__main__":
    if not paused(datetime.now(ZONE).date()):
        sys.exit(1)
    print("paused: no paper today")
