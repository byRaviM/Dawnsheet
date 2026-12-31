"""Small repairs around trafilatura, which reads the article out of a web page.

It drops the tags of raised and lowered text, so 3^100 became 3100, and it puts every short
piece of code on a line of its own. It also keeps some buttons and notices of the site.
"""
import re

import lxml.html

# Private characters that carry these tags through the extraction.
MARKS = {"sup": ("\ue000", "\ue001"), "sub": ("\ue002", "\ue003"), "code": ("\ue004", "\ue005")}

# Only a block that says nothing else is dropped, so a sentence with these words stays.
LEFTOVER = re.compile(
    r"(get in touch|related topics|related (stories|articles)|more on this story|read more|share( this)?|"
    r"(listen to this (essay|article)\s*)?(\d+ minutes? listen)?|"
    r"(enjoying [\w ]{1,30}\? )?(sign up|subscribe) (to|for) (our|the) [\w ]{0,30}newsletters?|"
    # Notices of BBC, Works in Progress, Five Books and The New Atlantis.
    r"published|this is our \w+ article from issue \d+\b.{0,150}|purchase a gift subscription by .{1,250}|"
    r"\w+ \d{1,2}, \d{4}\. updated: \w+ \d{1,2}, \d{4}|"
    r"five books aims to keep .{1,250}|five books interviews are expensive to produce\b.{0,200}|"
    r"exhausted by science and tech debates that go nowhere\?|"
    # A pointer to another article: short, and a line of its own.
    r"read more: .{1,150})[\s.:!→»]*", re.I)
# The BBC puts related stories in the text as a list, each with its age: "Published3 days ago", "Published17 October 2025".
AGE = r"published\s*(\d+ \w+ ago|\d+ \w+( \d{4})?)"
CLOSING = re.compile(r"(see also|related (topics|pages|stories|articles))\s*:?", re.I)


def mark(page: str) -> str:
    """Before the extraction."""
    parts = re.split(r"(<pre\b.*?</pre>)", page, flags=re.S | re.I)
    for i in range(0, len(parts), 2):   # a block of code keeps its own tags
        for tag, (start, end) in MARKS.items():
            parts[i] = re.sub(rf"<{tag}(?:\s[^>]*)?>([^\n]*?)</{tag}>", rf"{start}\1{end}", parts[i], flags=re.I)
    return "".join(parts)


def unmark(text: str, tags: bool = True) -> str:
    for tag, (start, end) in MARKS.items():
        text = text.replace(start, f"<{tag}>" if tags else "").replace(end, f"</{tag}>" if tags else "")
    return text


def tidy(html: str) -> str:
    """After the extraction."""
    tree = lxml.html.fromstring(html)
    body = tree.find("body") if tree.tag == "html" else tree
    if body is None:
        return html
    for pre in body.xpath(".//pre//pre"):   # a block of code comes out as two
        pre.drop_tag()
    text = lambda e: " ".join(unmark(e.text_content(), tags=False).split())
    # A last heading such as "See also" with nothing but a list of page names under it.
    for head in body.xpath("(./h2 | ./h3 | ./h4)[last()]"):
        rest = list(head.itersiblings())
        if CLOSING.fullmatch(text(head)) and all(e.tag in ("ul", "ol") for e in rest):
            for e in [head, *rest]:
                e.drop_tree()
    # Some sites wrap their notices in divs. Lists and quotes are the article's, so nothing inside them is looked at.
    for block in body.xpath("(. | .//div[not(ancestor::li or ancestor::blockquote)])/*[self::p or self::ul or self::ol "
                            "or self::h2 or self::h3 or self::h4 or self::h5 or self::blockquote]"):
        related = block.tag in ("ul", "ol") and len(block) and all(re.search(AGE + "$", text(li), re.I) for li in block)
        if (related or re.fullmatch(AGE, text(block), re.I) or LEFTOVER.fullmatch(text(block))) and not block.xpath(".//img"):
            block.drop_tree()
    return unmark(lxml.html.tostring(tree, encoding="unicode"))
