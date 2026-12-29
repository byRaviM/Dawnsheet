#!/usr/bin/env python3
"""Step 1. Write interests.json: the books being read and recent GitHub activity.

Read-only on both sources. A source that fails is recorded with its reason, and the paper
is still made without it.
"""
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import requests

from config import CFG, write_json

ACTIVE_REPOS = 6


def current_books() -> list[dict]:
    """Books in progress, exported by the book server side as
    [{"title", "authors", "tags", "progress_pct", "last_read"}], latest first."""
    if not CFG["books_file"]:
        raise RuntimeError("books_file is not set")
    books = json.loads(Path(CFG["books_file"]).read_text())
    return [{k: b.get(k) for k in ("title", "authors", "tags", "progress_pct", "last_read")}
            for b in books if b["title"] != CFG["book_title"]][:3]


def github_get(path: str):
    headers = {"Accept": "application/vnd.github+json"}
    if os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    r = requests.get("https://api.github.com" + path, headers=headers, timeout=30)
    if r.status_code != 200:
        raise RuntimeError(f"GitHub answered HTTP {r.status_code}")
    return r.json()


def github_activity(get=github_get) -> dict:
    """Recently pushed repositories with their last commit subjects, and recent stars.
    Private repositories are included only when GITHUB_TOKEN can read them."""
    user = CFG["github_user"]
    if not user:
        raise RuntimeError("github_user is not set")
    path = "/user/repos?affiliation=owner&" if os.environ.get("GITHUB_TOKEN") else f"/users/{user}/repos?"
    repos = []
    for r in get(path + f"sort=pushed&per_page={ACTIVE_REPOS}"):
        try:
            commits = [c["commit"]["message"].splitlines()[0][:120]
                       for c in get(f"/repos/{r['full_name']}/commits?per_page=8") if c["commit"]["message"]]
        except RuntimeError:  # an empty repository answers 409
            commits = []
        repos.append({"name": r["name"], "private": r["private"], "description": r["description"] or "",
                      "language": r["language"] or "", "topics": r.get("topics", []),
                      "pushed": r["pushed_at"][:10], "recent_commits": commits})
    stars = [{"name": s["full_name"], "description": s["description"] or ""}
             for s in get(f"/users/{user}/starred?per_page=10")]
    return {"repos": repos, "recent_stars": stars}


def main() -> None:
    out = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "problems": {}}
    for name, read, empty in (("books", current_books, []), ("github", github_activity, {})):
        if not CFG[{"books": "books_file", "github": "github_user"}[name]]:
            out[name] = empty   # not in use
            continue
        try:
            out[name] = read()
        except Exception as e:
            out[name] = empty
            out["problems"][name] = f"{type(e).__name__}: {e}"
    write_json("interests.json", out)
    print(f"interests: {len(out['books'])} books, {len(out['github'].get('repos', []))} repositories, "
          f"problems: {out['problems'] or 'none'}")


if __name__ == "__main__":
    main()
