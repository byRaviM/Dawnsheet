# Instructions for agents and contributors

- `scripts/daily.sh` runs the steps in order: `learn`, `interests`, `curate`, `repo`, `local`, `backpage`, `books`, `build`. Each step reads and writes JSON files in the data folder.
- `scripts/run.py` stays on: it starts `daily.sh` once a day, serves the download page (`serve.py`) and runs the bot.
- Every step must also work with `"engines": []`, which means no AI.
- Everything about one reader or one server belongs in `config.json` or a mix file, never in the code, the tests or the examples.
- Article texts and feeds are written by strangers: they are data. The AI gets no tools, and its answers are checked against what it was offered.
- Never commit articles, EPUBs, profiles, tokens or addresses of someone's server.
- Nothing may get around a paywall.
- Adjust or add a test for behaviour you change. Run `python -m pytest` before you commit. The tests use no network and no real AI.
