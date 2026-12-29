#!/usr/bin/env python3
"""The way in: collect the reader's Telegram messages into inbox.jsonl.

Runs all the time. It asks Telegram for messages and waits for the answer, so no port is open
here. If a call fails it stops, and systemd starts it again. It never opens a link and has no
Claude login. Messages from anyone but TELEGRAM_USER_ID are dropped unread.
TELEGRAM_BOT_TOKEN and TELEGRAM_USER_ID come from the environment.
"""
import json
import os
from datetime import datetime

import requests

import engine
import pause
import usage
from config import CFG, DATA_DIR, load_mix, read_json, today, write_json

MAX_TEXT = 2000
WAIT = 50   # seconds Telegram holds a request open while there is nothing new
COMMANDS = {   # Telegram's menu shows these too
    "list": "the messages waiting for the next paper, newest first",
    "undo": "delete the newest waiting message; /undo 2 deletes number 2 of /list",
    "sections": "the paper's sections, and how many articles each gets",
    "profile": "what the paper has learned about you",
    "status": "when the next paper is made, and which model made the last one",
    "pause": "stop the paper until /resume; /pause 3 skips the next 3 papers",
    "resume": "start the paper again",
    "model": "which AI makes the paper, and how to switch",
    "help": "this list (/commands does the same)",
}


def commands() -> dict:
    """Switching makes no sense with fewer than two AIs."""
    return {name: what for name, what in COMMANDS.items() if name != "model" or len(CFG["engines"]) > 1}


def help_text() -> str:
    no_ai = "This paper is made without AI, so it can't learn from messages yet. I keep what you send, for when you turn an AI on."
    return (("" if CFG["engines"] else no_ai + "\n\n")
            + "Send me anything you like or don't like, in your own words. The next paper takes it into account.\n\n"
            "- A link means: I find this interesting. Add a comment to say why.\n"
            "- Ask for more or less of something, such as \"less crypto\" or \"no sport\".\n"
            "- If /profile has something wrong, just tell me.\n\n"
            + "\n".join(f"/{name}: {what}" for name, what in commands().items())
            + "\n\nWhile the paper is paused it uses no AI, and I keep what you send for later.")


class TelegramError(Exception):
    """Never carries the address of a call, because that holds the token."""


def call(method: str, files: "dict | None" = None, **params):
    # With a file the parameters travel as form fields, otherwise as JSON.
    body = {"data": params, "files": files} if files else {"json": params}
    try:
        r = requests.post(f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}/{method}",
                          **body, timeout=WAIT + 20, allow_redirects=False)
        answer = r.json()
    except (requests.RequestException, ValueError) as e:
        raise TelegramError(f"{method}: {type(e).__name__}") from None
    if not answer.get("ok"):
        raise TelegramError(f"{method}: {r.status_code} {str(answer.get('description'))[:100]}")
    return answer["result"]


def text_of(message: dict) -> str:
    """The text or caption, plus addresses hidden behind words."""
    text = message.get("text") or message.get("caption") or ""
    hidden = [e["url"] for e in message.get("entities", []) + message.get("caption_entities", []) if e.get("url")]
    return "\n".join([text] + [u for u in hidden if u not in text]).strip()[:MAX_TEXT]


def show_profile() -> str:
    p = read_json("profile.json")
    if not p:
        return "Nothing learned yet. Share a few links first."
    parts = [p["summary"]]
    for title, items in (("More of", [e["topic"] for e in p["more"]]), ("Less of", [e["topic"] for e in p["less"]]),
                         ("Sites you like", p["sources"]), ("Your standing wishes", p["requests"])):
        if items:
            parts.append(title + ":\n" + "\n".join(f"- {i}" for i in items))
    return "\n\n".join(parts)[:4000]


def waiting() -> list[dict]:
    """Saved messages that the paper has not learned from yet, newest first."""
    path, learned = DATA_DIR / "inbox.jsonl", read_json("learned.json", {"last_id": 0})["last_id"]
    lines = path.read_text().splitlines() if path.exists() else []
    return [m for m in map(json.loads, reversed(lines)) if m["id"] > learned]


def short(m: dict) -> str:
    text = " ".join(m["text"].split())
    return text if len(text) <= 100 else text[:99] + "…"


def show_sections() -> str:
    mix = load_mix()
    now_and_then = [s for s in mix["sections"] if s["count"] and s.get("optional") and CFG["engines"]]
    shown = [s for s in mix["sections"] if s["count"] and not s.get("optional")]
    pages = [mix[n] for n in ("repo", "local", "backpage") if mix.get(n, {}).get("on") and (CFG["engines"] or n == "backpage")]
    lines = [f"{i}. {s['title']}: {s['count']} article{'s' if s['count'] > 1 else ''}. {s['brief'].split('. ')[0].strip('.')}."
             for i, s in enumerate((s for s in shown if "days" not in s), 1)]
    lines += [f"{i}. {p['title']}: one page" for i, p in enumerate((p for p in pages if "days" not in p), len(lines) + 1)]
    text = "Every day:\n" + "\n".join(lines)
    changing = [p for p in shown + pages if "days" in p]
    if changing:
        text += "\n\nBy weekday:\n" + "\n".join(
            f"{name}{' (today)' if i == today().weekday() else ''}: "
            + (", ".join(p["title"] for p in changing if name[:3].lower() in p["days"]) or "nothing extra")
            for i, name in enumerate(("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")))
    if now_and_then:
        text += "\n\nOnly when there is real news:\n" + "\n".join(f"- {s['title']}" for s in now_and_then)
    extra = []
    if mix.get("books", {}).get("count") and CFG["engines"]:
        extra.append(f"- {mix['books']['title']}: {mix['books']['count']} suggestions with ratings")
    papers = mix.get("headlines", {})
    if papers.get("per_paper"):
        extra.append(f"- {papers['title']}: " + ", ".join(f["paper"] for f in papers["feeds"] if f["on"]))
    text += "\n\nExtra pages:\n" + "\n".join(extra or ["- none"])
    if mix.get("max_words"):
        text += f"\n\nAt most about {mix['max_words']:,} words a day."
    text += "\n\nI can't change the sections myself. What you tell me here decides which articles go in them."
    return text.replace("the reader is", "you are").replace("the reader's", "your")[:4000]


def show_waiting() -> str:
    found = waiting()
    if not found:
        return "No messages are waiting for the next paper."
    return ("Waiting for the next paper:\n" + "\n".join(f"{i}. {short(m)}" for i, m in enumerate(found[:30], 1))
            + (f"\n…and {len(found) - 30} older" if len(found) > 30 else "") + "\n\n/undo 1 deletes number 1.")


def undo(number: int) -> str:
    found = waiting()
    if not found:
        return "Nothing to undo. If the paper has already learned something wrong from a message, just tell me."
    if not 1 <= number <= len(found):
        return "There is no message with that number. /list shows them."
    gone, path = found[number - 1], DATA_DIR / "inbox.jsonl"
    keep = [line for line in path.read_text().splitlines() if json.loads(line)["id"] != gone["id"]]
    part = path.with_suffix(".part")
    part.write_text("".join(line + "\n" for line in keep))
    part.replace(path)
    return f"Deleted, the paper will not use it: {short(gone)}"


def command(text: str) -> str:
    """Carry out a /command and return the answer."""
    name, *rest = text.split()
    name, now = name.split("@")[0].lower(), datetime.now(pause.ZONE)
    if name == "/profile":
        return show_profile()
    if name == "/sections":
        return show_sections()
    if name == "/list":
        return show_waiting()
    if name == "/undo" and (not rest or rest[0].isdecimal()):
        return undo(int(rest[0]) if rest else 1)
    if name == "/model" and "model" in commands():
        if rest and rest[0].lower() in engine.NAMES:
            engine.choose(rest[0].lower())
        return engine.describe() + "\n\n" + engine.help_text()
    if name == "/pause" and not rest:
        pause.pause(now, None)
    elif name == "/pause" and rest[0].isdecimal() and 1 <= int(rest[0]) <= 365:
        pause.pause(now, int(rest[0]))
    elif name == "/resume":
        pause.resume()
    elif name != "/status":
        return help_text()
    text = f"{pause.describe(now)}\n{engine.describe()}"
    return f"{text}\n\n{usage.describe()}" if name == "/status" and set(CFG["engines"]) - {"gemini"} else text


def collect() -> None:
    """Wait for new messages, save them and answer."""
    owner = int(os.environ["TELEGRAM_USER_ID"])
    state = read_json("telegram.json", {"next": 0})
    updates = call("getUpdates", offset=state["next"], timeout=WAIT, allowed_updates=["message"])
    saved = 0
    for u in updates:
        m = u.get("message") or {}
        mine = m.get("from", {}).get("id") == owner and m.get("chat", {}).get("type") == "private"
        text = text_of(m) if mine else ""
        reply = None
        if text.startswith("/"):
            reply = command(text)
        elif text:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            with (DATA_DIR / "inbox.jsonl").open("a") as f:
                f.write(json.dumps({"id": u["update_id"], "time": m["date"], "text": text}) + "\n")
            saved += 1
        elif mine:
            reply = "I can only read text and links."
        # Remember each message at once, so a crash cannot save it twice.
        write_json("telegram.json", {"next": u["update_id"] + 1})
        if reply:
            call("sendMessage", chat_id=owner, text=reply, link_preview_options={"is_disabled": True})
    if saved:
        call("sendMessage", chat_id=owner, text=f"Saved {saved}. "
             + ("The next paper takes it into account." if CFG["engines"] else "This paper is made without AI, so it changes nothing yet.")
             + " /undo deletes it.")
        print(f"inbox: saved {saved}")


if __name__ == "__main__":
    try:
        call("setMyCommands", scope={"type": "chat", "chat_id": int(os.environ["TELEGRAM_USER_ID"])},
             commands=[{"command": name, "description": what} for name, what in commands().items()])
        while True:
            collect()
    except TelegramError as e:
        raise SystemExit(f"inbox: {e}")
