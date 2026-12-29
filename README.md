<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/logo-dark.png">
  <img src="docs/images/logo.png" width="450" alt="Dawnsheet">
</picture>

**Your own newspaper, on your e-reader, every morning.**

[![tests](https://github.com/byRaviM/Dawnsheet/actions/workflows/tests.yml/badge.svg)](https://github.com/byRaviM/Dawnsheet/actions/workflows/tests.yml)
[![licence: AGPL-3.0](https://img.shields.io/badge/licence-AGPL--3.0-2e5aa8)](LICENSE)

[Install](docs/install.md) · [Sections and feeds](docs/sections.md) · [Settings](docs/settings.md) · [Choosing an AI](docs/ai.md) · [Delivery](docs/delivery.md) · [Contributing](CONTRIBUTING.md)

<img src="docs/images/front-page.png" width="420" alt="The front page of a sample paper: a blackletter title, a large photo of galaxies under the headline The telescope that stared at an empty patch of sky, and a smaller story about coffee.">

</div>

Dawnsheet is a self-hosted program that makes a daily newspaper for a Kobo or another e-reader. It collects articles from the RSS feeds you pick, chooses a handful for each section, and turns them into one EPUB with a front page. It runs on your own computer. An AI can do the choosing and learn what you like, but it also works without one.

> **Early version.** It works in our tests, but the download page has not been tried on a real Kobo yet. See the [roadmap](docs/roadmap.md).

## Get started

You need Docker, on a computer that is on every morning.

**1. Start it.** It makes a first paper straight away. No account or key needed.

```sh
git clone https://github.com/byRaviM/Dawnsheet.git && cd Dawnsheet
docker compose up -d
```

**2. Open the paper on your e-reader.** This shows the link to open in its browser:

```sh
docker compose logs
```

**3. Make it yours.** Pick your time in `my-paper/config.json` and your sections in `my-paper/mix.json`:

```json
{ "id": "science", "title": "Science", "count": 2, "max_age_days": 7,
  "brief": "New findings, explained well.", "feeds": ["https://www.nasa.gov/feed/"] }
```

The [installation guide](docs/install.md) has the details, also for a NAS and without Docker.

**Using a coding agent?** Open it in an empty folder on that computer and ask: *"Install https://github.com/byRaviM/Dawnsheet by following docs/install.md, then help me choose my sections."* Never paste a key or token into the chat: put it in `.env` yourself.

## What you get

<table>
<tr>
<td width="50%" valign="top">
<h3>Whole articles</h3>
<p>Clean text, with pictures if you like, and links to the other stories. Pages behind a paywall are skipped, never bypassed.</p>
<img src="docs/images/article.png" alt="An article about coffee with its photo, as it looks on the e-reader.">
</td>
<td width="50%" valign="top">
<h3>No cable, no Calibre</h3>
<p>Open the page on your e-reader and tap. Your store books, loans and own library stay as they are.</p>
<img src="docs/images/download-page.png" alt="The download page: one large button, Download the paper, and today's headlines.">
</td>
</tr>
<tr>
<td valign="top">
<h3>A back page</h3>
<p>A puzzle by Henry Ernest Dudeney, or a debate motion with both sides. Book tips with real ratings are optional.</p>
<img src="docs/images/back-page.png" alt="The Back Page with Dudeney's puzzle The Wrong Hats.">
</td>
<td valign="top">
<h3>Sections that follow the week</h3>
<p>Long reads on Sunday, food on Thursday, cycling only when there is news. Set a word limit so that you can finish it.</p>

```json
{ "id": "food",
  "title": "Food",
  "days": ["thu"],
  "count": 1 }
```

<h3>It learns what you like</h3>
<p>Send links and comments to a private Telegram bot. The next paper takes them into account, and still stays broad. You can see and correct <a href="docs/telegram.md">what it learned</a>.</p>
</td>
</tr>
</table>

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/how-it-works-dark.png">
  <img src="docs/images/how-it-works.png" width="1024" alt="How a paper is made. Every morning your computer collects new titles from the news sites you picked and chooses articles for each section, helped by an AI if you want one and by your taste, which comes from links and comments you send to a Telegram bot. It then fetches the full text of the chosen articles, adds extra pages such as puzzles and book tips, and makes one EPUB that you download on your e-reader.">
</picture>

To choose, the AI gets a numbered list of titles and summaries, and answers with numbers and one line on why each is worth reading. So it can't add an article or a link of its own. The full text comes straight from the original site.

## What leaves your computer

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/what-leaves-dark.png">
  <img src="docs/images/what-leaves.png" width="1024" alt="What leaves your computer. News sites always see your address, the pages you fetch and the name Dawnsheet. Only if you turn them on: the AI sees titles, summaries, your taste, books and GitHub activity, and full texts for three optional parts; Telegram sees your messages and the bot's; Open Library, Hacker News and GitHub see titles of suggested books, search words and your GitHub name. The makers of Dawnsheet see nothing.">
</picture>

## Ways to get the paper

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/delivery-dark.png">
  <img src="docs/images/delivery.png" width="1024" alt="Which way fits you. On a Kobo or another e-reader with a browser: the download page. On an e-reader that syncs with your own book server: a folder. On a phone or tablet: a file from the Telegram bot. For a Kobo with Google Drive or Dropbox, a cloud folder is planned but not built yet.">
</picture>

## Choose your AI, or none

| | You need | Cost |
|---|---|---|
| **None** | Nothing | Free |
| **Claude** | An API key | Per use |
| **Gemini, and most other providers** | An API key | Per use |
| **A model on your own computer** | Ollama or similar | Free |
| **Your own Claude plan or Google account** | Their program, installed without Docker | Part of your plan |

[How to set each one up](docs/ai.md), and what works only with an AI.

## Is this the right one for you?

There are more programs like this, and one of them may suit you better:

- **You read in KOReader and want an OPDS catalogue, or you email books to a Kindle:** look at [RSSPub](https://github.com/harshit181/RSSPub) or [Dayfold](https://github.com/JonathanLemes/dayfold). Dawnsheet has neither yet.
- **You want a paper that learns from your links and comments, and reaches a standard Kobo without a cable or changed settings:** that is what Dawnsheet is made for.

## What it doesn't do

- **Get around a paywall.** Changes that add this are refused.
- **Share articles.** This repository holds code and feed addresses. Your computer fetches the articles, for you. Each site's terms apply.
- **Phone home.** There are no accounts and no statistics.
- **Come with support.** People do this in their free time. [Report a problem](https://github.com/byRaviM/Dawnsheet/issues/new/choose) with the log, and someone may look.

## Thanks and licence

Dawnsheet is under the [AGPL-3.0](LICENSE): use it and change it, and if you offer a changed version to others as a service, share your changes.

It started from [kobo-morning-paper](https://github.com/jstriblet/kobo-morning-paper) by jstriblet, which gave it the front page and the EPUB. That part is under the [MIT licence](LICENSE.kobo-morning-paper). It also builds on [trafilatura](https://github.com/adbar/trafilatura) and [EbookLib](https://github.com/aerkalov/ebooklib).

Fonts: UnifrakturMaguntia and PT Serif, under the SIL Open Font License (in `fonts/`). Puzzles: Henry Ernest Dudeney, *Amusements in Mathematics* (1917), public domain. The pictures show the [sample paper](examples/sample/README.md), made of texts and photos that are free to use.

Kobo is a trademark of Rakuten Kobo. This project has no connection with them.
