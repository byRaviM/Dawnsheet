# Choosing an AI, or none

`engines` in `config.json` lists the AIs that may be used. The first one makes the paper. If it fails, the next one takes over. **An AI that is not listed is never used**, and an empty list means no AI.

| `engines` | What it uses | Who pays |
|---|---|---|
| `[]` | No AI | Free |
| `["claude-api"]` | Claude, with an API key from Anthropic | You, per use |
| `["api"]` | Any AI that speaks OpenAI's chat format, also one on your own computer | You, per use. A local one is free |
| `["claude"]` | Your own Claude plan, through Claude Code | Counts towards your plan's limits |
| `["gemini"]` | Your own Google account, through Antigravity | Counts towards your plan's limits |

## Without AI

Each section gets the newest articles, its feeds taking turns. These need an AI and are left out: learning from your messages, optional sections, book tips, the GitHub page, the local page, debate motions and counter-arguments.

## With an API key

Put the key in `.env`, never in `config.json`.

**Claude:** `ANTHROPIC_API_KEY` in `.env`, and in `config.json`:

    "engines": ["claude-api"]

It uses `claude-sonnet-5-6`. Set `"claude-api_model"` for another one.

**Any other:** `AI_API_KEY` in `.env`, and in `config.json`:

    "engines": ["api"],
    "api_url": "https://generativelanguage.googleapis.com/v1beta/openai",
    "api_model": "gemini-3.8-flash"

| Provider | `api_url` |
|---|---|
| Google Gemini | `https://generativelanguage.googleapis.com/v1beta/openai` |
| Ollama, on the same computer | `http://localhost:11434/v1`. From Docker Desktop: `http://host.docker.internal:11434/v1` |
| Others | Look for "OpenAI compatible" in their documentation. Leave out `/chat/completions` |

A question can hold hundreds of headlines, so a local model needs a large context. With Ollama you set that in a Modelfile (`PARAMETER num_ctx 65536`), not here.

**Cost.** Set a spending limit at your provider first. `/status` in the Telegram bot, and `usage.json` in the papers folder, show the tokens per step. The GitHub page (`repo` in `mix.json`) uses the most, and is off at the start.

These connections are tested against a stand-in, **not yet against the real services**.

## With your own plan

This works only without Docker, because you install and sign in to the other program yourself. It is meant for your own paper, on your own account. Read the provider's terms before you use a plan this way.

- **Claude:** install Claude Code and run `claude setup-token`. Put the result in the environment as `CLAUDE_CODE_OAUTH_TOKEN`. API keys are removed before Claude Code starts, so it can't be billed per use.
- **Google:** put Antigravity's command-line program at `bin/agy`, and sign in with the folder `gemini` in your papers folder as its home.

## What the AI gets to see

- Titles and short summaries of candidate articles, your taste profile, the books you are reading and your GitHub activity.
- An excerpt of each link you send to the bot.
- Full source texts, only for these optional parts: counter-arguments, the GitHub page and the local page.

It gets no tools, and its answers are checked against what it was offered. Headlines from the `headlines` page are never sent to it.
