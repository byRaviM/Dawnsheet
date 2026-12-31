# Sections and feeds

`mix.json` holds the sections, in print order. [examples/mix.weekdays.json](../examples/mix.weekdays.json) uses every setting. With Docker, yours is `my-paper/mix.json`. Without, save yours as `mix.local.json`, which git ignores, and set `"mix_file"` in `config.json` to that name.

| Setting of a section | What it does |
|---|---|
| `id`, `title`, `count` | A unique name, the printed title, and the number of articles |
| `brief` | What to look for, in plain words. The AI follows it |
| `feeds` | RSS or Atom feeds, or Google News sitemaps |
| `max_age_days` | How old an article may be |
| `days` | Only on these weekdays, such as `["mon", "thu"]`. The section may then stay empty |
| `optional` | May stay empty on any day, for subjects that rarely have real news. Needs an AI |
| `stand_in` | Fills in when a weekday section or page has nothing. Mark at least one |
| `search` | Adds Hacker News results for subjects from your activity and taste |
| `phrases` | Fixed Hacker News searches, three of them each day |
| `archives` | Site maps from which older articles are drawn |
| `skip` | A pattern for addresses and titles to leave out |
| `skip_tags` | The same, with the feed's own tags behind the title, as in `[Science, Press release]` |
| `themes` | What the section is about until each date |
| `counterpoint` | Adds the thesis and the strongest objection, written by the AI |

`max_words` caps the paper: as few articles as possible make way for a shorter runner-up of their section. Those that made way in the last two weeks are spared if possible.

Pages outside the sections, each with a `title`. Without an AI, only `backpage` and `headlines` are made:

- `repo`: a project from GitHub's trending list, explained by the AI from its own files. Uses a lot of AI quota.
- `local`: a page about the place in `area`, written by the AI from `pages` and `feeds`. `wishes` says what you like to find there.
- `backpage`: a puzzle or a debate motion, in turn. A sudoku collection can be added as `backpage/sudoku.json` with `backpage/img/`.
- `books`: `count` suggestions, checked and rated at Open Library.
- `headlines`: headlines that other papers publish in their own feeds. Their articles are never opened, and no AI sees them. `per_paper` says how many each feed gives, and `count` gives one feed its own number.

`python tools/check_feeds.py` shows which feeds work. A site's terms decide whether you may use its feed. Nothing here gets around a paywall, and changes that would are refused.
