"""The articles' own pictures, for a reader with a colour screen. On with "pictures" in config.json.

Only photos and drawings that belong to the text are kept, made small enough for a daily file.
A picture that fails is left out: it never costs the article.
"""
import html as html_lib
import re
import warnings
from io import BytesIO
from urllib.parse import urljoin, urlparse

import lxml.html
from ebooklib import epub
from PIL import Image

from web import FetchError, fetch

SIZE, QUALITY = (1100, 1400), 78     # the screen is 1264 by 1680, in colour half that
PER_ARTICLE, PER_PAPER = 6, 6_000_000
MIN_WIDTH, MIN_HEIGHT = 400, 200     # smaller ones are icons, portraits and thumbnails of other articles
MAX_PIXELS = 50_000_000
MAX_FETCHES = 15                     # per article


def load(url: str) -> "Image.Image | None":
    """The picture in RGB, or None if it can't be had or is not worth printing."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            im = Image.open(BytesIO(fetch(url, timeout=10)))
            w, h = im.size
            if w < MIN_WIDTH or h < MIN_HEIGHT or w * h > MAX_PIXELS or not 0.3 < w / h < 3.5:
                return None
            im.draft("RGB", SIZE)
            im.thumbnail(SIZE)
            if im.mode in ("RGBA", "LA", "P"):
                im = im.convert("RGBA")
                paper = Image.new("RGBA", im.size, "white")
                im = Image.alpha_composite(paper, im)
            return im.convert("RGB")
    except (FetchError, OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return None


def look(im: Image.Image) -> bytes:
    return im.convert("L").resize((12, 12)).tobytes()


def alike(a: bytes, b: bytes) -> bool:
    """The same picture, perhaps in another size."""
    return sum(abs(x - y) for x, y in zip(a, b)) / len(a) < 8


def file_name(url: str) -> str:
    """The name of the file without its size, which stays the same when a site crops a picture.
    A short one, such as "image" or "1200", says too little: then with its folder."""
    path = re.sub(r"(-\d+x\d+|-scaled|-e\d+)+$", "", urlparse(url).path.lower().rsplit(".", 1)[0])
    name = path.rsplit("/", 1)[-1]
    return name if len(name) > 7 else path


def place(book, number: int, art: dict, used: int) -> tuple[str, int]:
    """The article's HTML with its pictures in the book, and the bytes used so far in this paper."""
    tree = lxml.html.fromstring(art["html"])
    seen, names, kept, fetches = [], set(), 0, 0

    def add(src: str) -> "str | None":
        nonlocal kept, used, fetches
        try:
            url = urljoin(art["url"], src)
            base = file_name(url)
        except ValueError:       # a malformed address
            return None
        if kept == PER_ARTICLE or fetches == MAX_FETCHES or url.lower().endswith(".svg") or base in names:
            return None
        fetches += 1
        im = load(url)
        if not im or any(alike(look(im), s) for s in seen):
            return None
        buf = BytesIO()
        im.save(buf, "JPEG", quality=QUALITY, optimize=True)
        if used + buf.tell() > PER_PAPER:
            return None
        seen.append(look(im))
        names.add(base)
        used += buf.tell()
        kept += 1
        name = f"images/art_{number}_{kept}.jpg"
        book.add_item(epub.EpubItem(uid=f"art_{number}_{kept}", file_name=name, media_type="image/jpeg", content=buf.getvalue()))
        return name

    lead = add(art["image"]) if art.get("image") else None
    # Pictures after the last real paragraph belong to other articles or to the site.
    text_left = False
    belongs = set()
    for el in reversed(list(tree.iter())):
        if el.tag == "p" and len(el.text_content().split()) >= 25:
            text_left = True
        elif el.tag == "img" and text_left:
            belongs.add(el)
    for el in list(tree.iter("img")):
        name = add(el.get("src")) if el in belongs and el.get("src") else None
        alt = el.get("alt", "")
        if name:
            el.attrib.clear()
            el.attrib.update({"src": name, "alt": alt, "style": "max-width:100%"})
        else:
            el.drop_tree()
    text = lxml.html.tostring(tree, encoding="unicode")
    if lead:
        text = f"<p><img src='{lead}' alt='{html_lib.escape(art['title'], quote=True)}' style='max-width:100%'/></p>" + text
    return text, used
