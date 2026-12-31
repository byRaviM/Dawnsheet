"""Settings shared by the scripts: config.json over DEFAULTS, plus the section mix.

config.json is found through DAWNSHEET_CONFIG, else in the repo root. Relative paths in it count from its own folder.
Secrets are read only from the environment; docs/settings.md lists them.
"""
import json
import os
import tempfile
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent

DEFAULTS = {
    "data_dir": "~/dawnsheet-data",
    "paper_title": "The Morning Paper",
    "paper_tagline": "All the Reads Worth Your Time",
    "book_title": "The Morning Paper",     # the one book that is refreshed daily
    "book_author": "Daily edition",
    "mix_file": str(ROOT / "mix.json"),
    "fonts_dir": str(ROOT / "fonts"),
    "masthead_font": "UnifrakturMaguntia-Book.ttf",
    "serif_bold_font": "PT_Serif-Web-Bold.ttf",
    "serif_regular_font": "PT_Serif-Web-Regular.ttf",
    "github_user": "",                     # whose public activity the paper may follow; empty: nobody's
    "timezone": "UTC",                     # decides the date of the paper, such as "Europe/Paris"
    "engines": [],                         # the AIs that may be used, the default first; see engine.py. Empty: no AI
    "languages": "English",                # what the reader reads, as told to the editor
    "paper_time": "05:30",                 # when daily.sh is started, in that time zone; for the bot's messages
    "pictures": False,                     # print the pictures of the articles, in colour
    "claude_bin": "claude",
    "claude_model": "sonnet",
    "gemini_bin": str(ROOT / "bin/agy"),
    "gemini_model": "gemini-4-neon-high",
    "claude-api_model": "claude-sonnet-5-6",
    "api_url": "",                         # for "api": such as "http://localhost:11434/v1"
    "api_model": "",                       # for "api": the name that provider uses
    "min_book_ratings": 20,                # a suggested book needs this many ratings at Open Library
    "min_words": 250,                      # shorter pages are paywall stubs or blurbs
    "repeat_days": 400,                    # do not print the same article again within this
    "per_source": 25,                      # articles offered per feed. Lower keeps the question short enough for Gemini if a mix has many feeds
    "handoff_dir": "",                     # where the book server picks up morning-paper.epub
    "pickup_file": "",                     # {"sha256": ...} of the paper that server took; may hold $VARIABLES
    "send_file": False,                    # the bot also sends the paper itself, to read on a phone
    "page_host": "0.0.0.0",                # where serve.py listens: every network this computer is on
    "page_port": 8090,
    "page_url": "",                        # how your e-reader reaches it, if that differs, such as "http://192.168.1.20:8090"
    "books_file": "",                      # JSON list of books in progress, written by the book server side
}


CONFIG_FILE = Path(os.environ.get("DAWNSHEET_CONFIG") or ROOT / "config.json").expanduser().resolve()
PATHS = ("data_dir", "mix_file", "fonts_dir", "handoff_dir", "books_file")


def load(path: Path = CONFIG_FILE) -> dict:
    cfg = dict(DEFAULTS)
    if path.exists():
        cfg.update({k: v for k, v in json.loads(path.read_text()).items() if not k.startswith("_")})
    for name in PATHS:
        if cfg[name]:
            cfg[name] = str(path.parent / Path(cfg[name]).expanduser())   # an absolute path stays as it is
    return cfg


CFG = load()
DATA_DIR = Path(CFG["data_dir"]).expanduser()
ZONE = ZoneInfo(CFG["timezone"])


def load_mix() -> dict:
    return json.loads(Path(CFG["mix_file"]).expanduser().read_text())


def today() -> date:
    """The date of the paper, in the reader's time zone. DAWNSHEET_DATE=YYYY-MM-DD makes the paper of another day."""
    fixed = os.environ.get("DAWNSHEET_DATE")
    return date.fromisoformat(fixed) if fixed else datetime.now(ZONE).date()


def due(part: dict) -> bool:
    """Is this section or page in today's paper? Without "days" it is in every paper."""
    return "days" not in part or ("mon", "tue", "wed", "thu", "fri", "sat", "sun")[today().weekday()] in part["days"]


def may_be_empty(s: dict) -> bool:
    """Weekday sections, and "optional" ones, which appear only when there is real news."""
    return "days" in s or bool(s.get("optional"))


def page_due(name: str) -> bool:
    """The same for a page outside the sections, such as "repo". Only the back page can be made without AI."""
    part = load_mix().get(name, {})
    return bool(part.get("on")) and due(part) and bool(CFG["engines"] or name == "backpage")


def sections() -> list[dict]:
    """Today's sections. Whether an optional one has real news takes a judgement, so without AI it stays out."""
    return [s for s in load_mix()["sections"] if s["count"] and due(s) and (CFG["engines"] or not s.get("optional"))]


def read_json(name: str, default=None):
    path = DATA_DIR / name
    return json.loads(path.read_text()) if path.exists() else default


def write_json(name: str, data) -> None:
    """Replace a file in the data folder atomically."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=DATA_DIR, prefix=name + ".")
    with os.fdopen(fd, "w") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    os.replace(tmp, DATA_DIR / name)
