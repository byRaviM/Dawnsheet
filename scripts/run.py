#!/usr/bin/env python3
"""Everything in one program that stays on: the download page, a paper each day at "paper_time", and the
Telegram bot if you gave it a token. The Docker image runs this. Those who prefer cron or systemd can start
daily.sh, serve.py, inbox.py and report.py themselves instead.

At the very first start it makes a paper straight away, so that there is something to see.
"""
import os
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime

from config import CFG, CONFIG_FILE, DATA_DIR, ROOT, ZONE, read_json
from pause import PAPER_TIME

SCRIPTS = ROOT / "scripts"
LATEST = 6   # hours after paper_time in which a missed paper is still made, for a computer that was off


def paper_due(now: datetime) -> bool:
    """Is it time, and did today's run not start yet? run.json is written by daily.sh as its first step."""
    run = read_json("run.json", {})
    if not run and not (DATA_DIR / "paper.epub").exists():
        return True
    late = (now.hour * 60 + now.minute) - (PAPER_TIME.hour * 60 + PAPER_TIME.minute)
    return 0 <= late < LATEST * 60 and run.get("date") != str(now.date())


def start(*command: str) -> int:
    return subprocess.run(command, cwd=ROOT, env={**os.environ, "PYTHON": sys.executable}).returncode


def make_papers() -> None:
    tried = None
    while True:
        now = datetime.now(ZONE)
        if tried != now.date() and paper_due(now):
            tried = now.date()   # once a day, also if it fails or is paused
            print("making the paper; this takes a few minutes", flush=True)
            failed = start("sh", str(SCRIPTS / "daily.sh"))
            print("the paper failed; the lines above say why" if failed else "done", flush=True)
        time.sleep(20)


def keep(script: str, pause: int) -> None:
    """Run a script, and start it again a while after it ends."""
    while True:
        start(sys.executable, "-W", "ignore", str(SCRIPTS / script))
        time.sleep(pause)


def main() -> None:
    import serve
    print(f"settings: {CONFIG_FILE}, data: {DATA_DIR}\na paper every day at {CFG['paper_time']}, {CFG['timezone']} time, "
          f"made {'with ' + ', '.join(CFG['engines']) if CFG['engines'] else 'without AI'}", flush=True)
    jobs = [(make_papers, ())]
    if os.environ.get("TELEGRAM_BOT_TOKEN") and os.environ.get("TELEGRAM_USER_ID"):
        jobs += [(keep, ("inbox.py", 30)), (keep, ("report.py", 300))]
    for job, args in jobs:
        threading.Thread(target=job, args=args, daemon=True).start()
    serve.main()


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))   # Docker's way to say stop
    try:
        main()
    except KeyboardInterrupt:
        pass
