#!/usr/bin/env python3
"""The morning message: tells the reader by Telegram that the paper is ready, or what went wrong.

daily.sh calls `report.py note STEP STATUS` after each step, with the step's output on stdin. That
goes into run.json. Without arguments this runs every few minutes in the
morning, and sends one message a day as soon as the outcome is known. With "pickup_file" set, "ready"
means that a book server took this very paper: the file names the paper's checksum. A paper that never
started is noticed at the deadline. With "send_file", the paper itself follows as an EPUB.
"""
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

import engine
from config import CFG, DATA_DIR, read_json, sections, today, write_json
from inbox import TelegramError, call
from pause import PAPER_TIME, ZONE, paused

LONGEST_RUN = timedelta(minutes=45)   # the service itself stops after 40
DEADLINE = timedelta(hours=1)         # after PAPER_TIME
PICKUP = timedelta(minutes=15)        # how long the library may take after the run
NEEDED = ("interests", "curate", "build")   # without these there is no paper
STEPS = {"learn": "Learning from your messages", "interests": "Reading your books and GitHub activity",
         "curate": "Choosing the articles", "repo": "The GitHub page", "local": "The local page",
         "backpage": "The Back Page", "books": "The book suggestions", "build": "Making the paper"}
TEXTS = {
    "ready": "Your paper is ready. {how}\n{articles}, about {minutes} minutes of reading.",
    "thin": "Your paper is ready, but thin: {articles}, about {minutes} minutes of reading. {how}",
    "failed": "No new paper today. This step failed: {step}.\nThe reason: {reason}\n\nYesterday's paper is still on your Kobo.",
    "halfway": "No new paper today. It stopped halfway, after this step: {step}.\n\nYesterday's paper is still on your Kobo.",
    "not_started": "No new paper today: it did not start.\n\nYesterday's paper is still on your Kobo.",
    "not_delivered": "Today's paper was made, but it did not reach your library. Yesterday's paper is still on your Kobo.",
    "other_ai": "{first} failed, so {other} helped out. The reason: {reason}",
    "file": "For your phone: tap the file and open it in a reading app, such as KOReader.",
}


def reason_of(status: int, output: str) -> str:
    """The last line a failed step printed, in a form that fits in a message."""
    if status == 124:
        return "it took too long"
    if status >= 128:
        return "the server stopped it, perhaps because it ran out of memory"
    lines = [" ".join(line.split()) for line in output.splitlines() if line.strip()]
    return re.sub(r"^(\d{4}-\d\d-\d\d [\d:]+ )?([\w.]*(Error|Exception|Failure|Expired): )?", "", lines[-1])[:300] if lines else "no reason given"


def note(step: str, status: int, output: str) -> None:
    now = datetime.now(ZONE).isoformat()
    if step == "start":
        write_json("run.json", {"date": str(today()), "started": now, "ended": None, "last": None, "failed": {}})
        return
    run = read_json("run.json")
    if step == "end":
        run["ended"] = now
    else:
        run["last"] = step
        run["failed"].pop(step, None)   # a second try may succeed
        if status:
            run["failed"][step] = reason_of(status, output)
    write_json("run.json", run)


def in_library() -> bool:
    """Has the book server taken this very file?"""
    if not CFG["pickup_file"]:
        return True
    state = json.loads(Path(os.path.expandvars(CFG["pickup_file"])).expanduser().read_text())
    paper = Path(CFG["handoff_dir"]) / "morning-paper.epub"
    return (not state.get("refused") and paper.exists()
            and hashlib.sha256(paper.read_bytes()).hexdigest() == state.get("sha256"))


def how() -> str:
    """What the reader has to do, which depends on how the paper travels."""
    return "Sync your Kobo and tap it." if CFG["handoff_dir"] else "Open the download page on your Kobo."


def ready() -> str:
    paper, planned = read_json("paper.json"), sum(s["count"] for s in sections() if not s.get("optional"))
    count = paper["articles"]
    articles = f"{count} of {planned} articles" if count < planned else f"{count} article{'s' if count > 1 else ''}"
    parts = [TEXTS["thin" if count < 0.7 * planned else "ready"].format(articles=articles, minutes=paper["minutes"], how=how())]
    parts += paper["notes"]
    parts += [f"{STEPS.get(step, step)} failed: {reason}" for step, reason in read_json("run.json")["failed"].items()]
    used = read_json("used.json", {})
    if used.get("failed") and used.get("helper"):
        parts.append(TEXTS["other_ai"].format(first=engine.NAMES[engine.current()], other=engine.NAMES[used["helper"]],
                                              reason=used["failed"]))
    return "\n\n".join(parts)


def outcome(now: datetime) -> "str | None":
    """Today's message, or None while there is nothing to say yet."""
    run, late = read_json("run.json", {}), now >= datetime.combine(now.date(), PAPER_TIME, ZONE) + DEADLINE
    if run.get("date") != str(now.date()):
        return TEXTS["not_started"] if late and not paused(now.date()) else None
    if not run["ended"]:
        stuck = now - datetime.fromisoformat(run["started"]) > LONGEST_RUN
        return TEXTS["halfway"].format(step=STEPS.get(run["last"], "the start")) if stuck else None
    for step in NEEDED:
        if step in run["failed"]:
            return TEXTS["failed"].format(step=STEPS[step], reason=run["failed"][step])
    if run["last"] != "build":
        return TEXTS["halfway"].format(step=STEPS.get(run["last"], "the start"))
    if in_library():
        return ready()
    waited = now - datetime.fromisoformat(run["ended"]) > PICKUP
    return TEXTS["not_delivered"] if late and waited else None


def send(text: str) -> None:
    call("sendMessage", chat_id=int(os.environ["TELEGRAM_USER_ID"]), text=text[:4000], disable_notification=True,
         link_preview_options={"is_disabled": True})


def made(now: datetime) -> bool:
    """Is there a paper of today, and is it the one in the library?"""
    run = read_json("run.json", {})
    return (run.get("date") == str(now.date()) and bool(run["ended"]) and run["last"] == "build"
            and not any(step in run["failed"] for step in NEEDED) and in_library())


def send_paper(day: str) -> None:
    """The paper as a file. The date in its name keeps the reading app from taking it for yesterday's."""
    paper = (DATA_DIR / "paper.epub").read_bytes()
    call("sendDocument", files={"document": (f"{CFG['paper_title']} {day}.epub", paper, "application/epub+zip")},
         chat_id=int(os.environ["TELEGRAM_USER_ID"]), caption=TEXTS["file"], disable_notification="true")


def main(now: datetime) -> None:
    sent, day = read_json("report.json", {}), str(now.date())
    text = outcome(now) if sent.get("paper") != day else None
    if text:   # without a sound, because it is early
        send(text)
        sent["paper"] = day
        write_json("report.json", sent)
        print(f"told the reader: {text.splitlines()[0]}")
    # Last and on its own: if this fails, the messages are out already and only the file is tried again.
    if CFG["send_file"] and sent.get("file") != day and made(now):
        send_paper(day)
        sent["file"] = day
        write_json("report.json", sent)
        print("sent the paper as a file")


if __name__ == "__main__":
    if sys.argv[1:2] == ["note"]:
        note(sys.argv[2], int(sys.argv[3]), "" if sys.argv[2] in ("start", "end") else sys.stdin.read())
    else:
        try:
            main(datetime.now(ZONE))
        except TelegramError as e:   # the next run tries again
            raise SystemExit(f"report: {e}")
