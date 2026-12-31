# Settings

`config.json`, in `my-paper` with Docker. Every setting is optional. [scripts/config.py](../scripts/config.py) lists them all, with their defaults. Relative paths count from the folder of `config.json`.

| Setting | What it does |
|---|---|
| `paper_title`, `paper_tagline` | The name on the front page, and the line under it |
| `timezone` | Decides the date of the paper and what `paper_time` means, such as `Europe/Paris` |
| `paper_time` | When the paper is made, such as `05:30`. If the computer was off then, it is still made up to six hours later |
| `languages` | What you read, as told to the AI, such as `French and English` |
| `engines` | The AIs that may be used. Empty means none. See [ai.md](ai.md) |
| `per_source` | How many articles each feed may offer, the newest first. Lower it if a mix has many feeds and the question gets too long for Gemini |
| `pictures` | Prints the articles' pictures, in colour. For e-readers with a colour screen |
| `mix_file` | The file with your sections. See [sections.md](sections.md) |
| `page_port`, `page_url` | Where the download page is, and the address you use for it if that differs |
| `handoff_dir` | A folder where the finished paper is also put. See [delivery.md](delivery.md) |
| `send_file` | The Telegram bot also sends the paper itself. See [telegram.md](telegram.md) |
| `github_user` | Whose public GitHub activity the paper may follow |
| `books_file` | A JSON list of the books you are reading: `[{"title": …, "authors": …}]` |
| `pickup_file` | For an add-on to a book server: a JSON file with the `sha256` of the paper it took. The bot then waits for that |

Secrets come only from the environment, with Docker through `.env`: `ANTHROPIC_API_KEY`, `AI_API_KEY`, `CLAUDE_CODE_OAUTH_TOKEN`, `GITHUB_TOKEN`, `TELEGRAM_BOT_TOKEN` and `TELEGRAM_USER_ID`.

`DAWNSHEET_CONFIG` names another settings file, and `DAWNSHEET_DATE=2027-01-02` makes the paper of another day.
