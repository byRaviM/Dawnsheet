#!/usr/bin/env python3
"""The download page: open it in the browser of an e-reader and tap the paper.

It serves two things, this page and today's paper, and only under an address with a secret code, such as
http://192.168.1.20:8090/k7w2x9qf. The code is made once and kept in the data folder. Delete page_code.txt for a new one.
The traffic is not encrypted, so this is for a home network. See docs/delivery.md.

The page has no scripts and hardly any styling, because the browsers of e-readers are old.
"""
import hmac
import os
import re
import secrets
import socket
import threading
import time
from datetime import date
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote

from config import CFG, DATA_DIR, read_json, today

LETTERS = "abcdefghjkmnpqrstuvwxyz23456789"   # without look-alikes: this is typed once on an e-reader
WRONG_WAIT = 1   # seconds; one wrong address at a time, so that guessing the code takes thousands of years
guessing = threading.Lock()

PAGE = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title><style>
body {{ font-family: Georgia, serif; color: #000; background: #fff; max-width: 38em; margin: 0 auto; padding: 1em; font-size: 120%; }}
h1 {{ text-align: center; border-bottom: 3px solid #000; padding-bottom: .3em; }}
p {{ line-height: 1.4; }}
.get {{ display: block; border: 3px solid #000; padding: 1em; margin: 1em 0; text-align: center; font-weight: bold; color: #000; text-decoration: none; }}
</style></head><body><h1>{title}</h1>{body}</body></html>"""


def code() -> str:
    """The secret part of the address."""
    path = DATA_DIR / "page_code.txt"
    if path.exists() and path.read_text().strip():
        return path.read_text().strip()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    made = "".join(secrets.choice(LETTERS) for _ in range(8))
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        f.write(made + "\n")
    return made


def paper_day() -> "str | None":
    """The date of the paper that is there now, which may be yesterday's."""
    editions = read_json("editions.json", [])
    return editions[0]["date"] if editions and (DATA_DIR / "paper.epub").exists() else None


def file_name(day: str) -> str:
    """With the date, so that a new paper is not taken for the one that is already on the device."""
    return " ".join(re.sub(r"[^\w -]+", "", CFG["paper_title"]).split()) + f" {day}.epub"


def page(secret: str) -> str:
    title, day = escape(CFG["paper_title"]), paper_day()
    if not day:
        return PAGE.format(title=title, body="<p>There is no paper yet. Run <code>scripts/daily.sh</code>, then open this page again.</p>")
    when = f"{date.fromisoformat(day):%A} {date.fromisoformat(day).day} {date.fromisoformat(day):%B %Y}"
    paper = read_json("paper.json", {})
    old = "" if day == str(today()) else "<p>Today's paper is not ready yet. This is the last one.</p>"
    size = f"{paper['articles']} articles, about {paper['minutes']} minutes of reading." if paper else ""
    titles = "".join(f"<p>{escape(e['title'])}<br><small>{escape(e['section'])}</small></p>"
                     for e in read_json("editions.json", []) if e["date"] == day)
    return PAGE.format(title=title, body=f"<p>{when}. {size}</p>{old}<a class='get' href='/{secret}/{quote(file_name(day))}'>"
                                         f"Download the paper</a>{titles}")


class Handler(BaseHTTPRequestHandler):
    server_version, sys_version = "Dawnsheet", ""
    timeout = 30   # seconds, for a client that says nothing

    def answer(self, status: int, kind: str, body: bytes, **headers) -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Robots-Tag", "noindex")
        for name, value in headers.items():
            self.send_header(name.replace("_", "-"), value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_GET(self) -> None:
        secret, parts = code(), self.path.split("?")[0].strip("/").split("/")
        if not hmac.compare_digest(parts[0].encode(), secret.encode()):
            with guessing:
                time.sleep(WRONG_WAIT)
            return self.answer(404, "text/plain", b"Not found\n")
        day = paper_day()
        if len(parts) == 1:
            return self.answer(200, "text/html; charset=utf-8", page(secret).encode())
        # Any name under the code gives today's paper: an e-reader may still show yesterday's page.
        if len(parts) == 2 and parts[1].endswith(".epub") and day:
            plain = " ".join(file_name(day).encode("ascii", "ignore").decode().split())
            # Only "filename": Kobos have been reported to stumble over the newer "filename*" beside it.
            return self.answer(200, "application/epub+zip", (DATA_DIR / "paper.epub").read_bytes(),
                               Content_Disposition=f'attachment; filename="{plain}"')
        self.answer(404, "text/plain", b"Not found\n")

    do_HEAD = do_GET

    def log_message(self, form: str, *args) -> None:
        """Without addresses, because they hold the code. And without Docker's own health check."""
        if self.client_address[0] == "127.0.0.1" and args[1:2] == ("404",):
            return
        print(f"{self.log_date_time_string()} {getattr(self, 'command', '')} {args[1] if len(args) > 1 else ''}", flush=True)


def own_address() -> str:
    """This computer's address on the home network. Nothing is sent: the system only picks a way out."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


def link() -> str:
    """The address to open. A container does not know the address of the computer it runs on."""
    host = "ADDRESS-OF-THIS-COMPUTER" if os.environ.get("DAWNSHEET_IN_DOCKER") else own_address()
    base = CFG["page_url"].rstrip("/") or f"http://{host}:{CFG['page_port']}"
    return f"{base}/{code()}"


def main() -> None:
    server = ThreadingHTTPServer((CFG["page_host"], CFG["page_port"]), Handler)
    server.daemon_threads = True
    print(f"Open this in the browser of your e-reader:\n\n    {link()}\n", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
