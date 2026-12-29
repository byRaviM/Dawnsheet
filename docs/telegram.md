# The Telegram bot

Optional. You send it links and comments, and with an AI the next paper learns from them. It also tells you when the paper is ready, or why not.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/learning-dark.png">
  <img src="images/learning.png" width="1024" alt="How the paper learns your taste. You send a comment or a link, and the bot saves it. The next morning the AI reads your messages and what the links are about, and updates your taste profile. That breaks ties between good articles, while the news stays chosen by importance. The command /profile shows it to you, and you correct it by telling the bot.">
</picture>

## Set it up

1. In Telegram, ask **@BotFather** for a new bot. It gives you a token.
2. Find your own user number, for example with **@userinfobot**. The bot ignores everyone else.
3. Put both in `.env` as `TELEGRAM_BOT_TOKEN` and `TELEGRAM_USER_ID`, then run `docker compose up -d`.
4. Send your bot `/help`.

The bot asks Telegram for messages, so no port is opened. Telegram can read what you send it. The bot's messages have no sound in the morning.

`"send_file": true` in `config.json` also sends the paper itself, to read on a phone.

Without Docker, `scripts/run.py` starts the bot when both values are in the environment. Or run `scripts/inbox.py` all the time and `scripts/report.py` every few minutes in the morning.

`scripts/first_profile.py library.json` drafts a first taste profile from a list of your books. It needs an AI.
