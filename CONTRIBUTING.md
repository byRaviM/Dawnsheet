# Contributing

Good first contributions: try your e-reader and tell us what happened, share a mix of openly licensed feeds, or fix a site that comes out badly.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/code-map-dark.png">
  <img src="docs/images/code-map.png" width="1024" alt="Map of the code. run.py stays on and starts daily.sh once a day, the download page and the bot. daily.sh runs learn, interests, curate, then repo, local, backpage and books, then build. engine.py asks the AIs, web.py is the way to web pages, serve.py is the page, inbox.py and report.py are the bot. To add a source, edit mix.json. To add an AI, write a module with ask() and list it in engine.py. To add a way of delivery, start after hand_over() in build.py.">
</picture>

    python3 -m venv .venv
    .venv/bin/pip install -r requirements.txt
    .venv/bin/python -m pytest                       # no network, no AI, under a minute
    .venv/bin/python tools/sample_paper.py           # a paper without network or AI
    .venv/bin/python tools/check_feeds.py mix.json   # do these feeds work?

- One change per pull request, with a test for behaviour you change.
- Never put articles, papers, keys or a server's address in a pull request or issue.
- Everything must also work without an AI, and nothing may get around a paywall.
- New default feeds must be openly licensed or in the public domain. Link their terms.
- `tools/diagrams.py` and `tools/screenshots.py` make the pictures.

By contributing you agree that your work is published under the AGPL-3.0. [AGENTS.md](AGENTS.md) has the same rules for AI agents.
