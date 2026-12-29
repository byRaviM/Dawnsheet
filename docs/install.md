# Install

You need a computer that is on every morning, such as a NAS, a home server, a Raspberry Pi (64-bit) or a small rented server. An ordinary PC works too. A paper takes a few minutes to make.

## With Docker

You need Docker with Compose 2.24 or newer (`docker compose version`).

1. Get the program and start it:

       git clone https://github.com/byRaviM/Dawnsheet.git
       cd Dawnsheet
       docker compose up -d

2. Look at what it says:

       docker compose logs -f

   It makes a first paper straight away, without AI, and prints a link like `http://ADDRESS-OF-THIS-COMPUTER:8090/k7w2x9qf`.

3. Put this computer's address on your home network in that link, such as `http://192.168.1.20:8090/k7w2x9qf`. Try it in a browser on another device first, then on your e-reader: see [delivery.md](delivery.md). **The page has not been tried on a real Kobo yet**, so please [tell us](https://github.com/byRaviM/Dawnsheet/issues/new/choose) how it goes.

Your settings are now in the folder `my-paper`:

| File | What it is |
|---|---|
| `my-paper/config.json` | Settings: time, time zone, AI. Start with `timezone` and `paper_time`. See [settings.md](settings.md) |
| `my-paper/mix.json` | Your sections and feeds. See [sections.md](sections.md) |
| `my-paper/papers/` | The papers, and what the program remembers |
| `.env` | Only for keys and tokens. Copy it from `.env.example` |

Restart after changing `config.json`: `docker compose restart`. After changing `.env`: `docker compose up -d`. Changes to `mix.json` count from the next paper.

| To do this | Run this |
|---|---|
| Make a paper now | `docker compose exec dawnsheet paper` |
| See what happened | `docker compose logs --since 24h` |
| Update | `git pull`, then `docker compose up -d --build` |
| Stop | `docker compose down`. Your folder stays |

**On a NAS** the folder may need to belong to another user. Set `PUID` and `PGID` in `.env` to that user's numbers (`id` shows them).

**On a rented server**, change the port line in `compose.yaml` to `"127.0.0.1:8090:8090"` before you start. Docker opens ports past the server's own firewall, so the page would be reachable from the internet. Then use a VPN or HTTPS: see [delivery.md](delivery.md).

**If port 8090 is taken**, change the first number in `compose.yaml`, such as `"8095:8090"`, and use that number in the link.

## Without Docker

For Linux and macOS, with Python 3.10 or newer. This is also the way to use your own Claude plan or Google account instead of an API key: see [ai.md](ai.md).

    git clone https://github.com/byRaviM/Dawnsheet.git
    cd Dawnsheet
    python3 -m venv .venv
    .venv/bin/pip install -r requirements.txt
    cp docker/config.json config.json
    .venv/bin/python scripts/run.py

`run.py` does everything while it runs. If you prefer cron or systemd, start `scripts/daily.sh` each morning and keep `scripts/serve.py` running instead.

## If there is no paper

| What you see | What it means |
|---|---|
| `source failed: …` | That feed did not answer. The paper is made from the others |
| `no candidate articles` | No feed answered. Check the internet connection of the computer |
| `probably a paywall` | The page had almost no text. The next article was tried |
| `section … is short` | Nothing else in that section could be read today |

If the newest paper fails, the page keeps showing the last one.
