# Getting the paper onto your e-reader

None of these ways changes the sync address of a Kobo. Store purchases, library loans and your own Calibre setup keep working.

| Way | For | What you do each day |
|---|---|---|
| Download page | Any e-reader with a browser | Open the page, tap the paper |
| Folder | People with a book server that watches a folder | Sync |
| Telegram | Reading on a phone | Tap the file in the chat |

## Download page

On a Kobo the browser is under **More**, then **Beta Features**, then **Web Browser**. Open your link there once and bookmark it.

**Not tried on a real Kobo yet.** Please tell us in an issue what your model does.

- Every paper has the date in its file name, so the papers pile up on the device. Delete the ones you have read.
- The code in the link keeps others on your network out. Delete `page_code.txt` in the papers folder and restart to get a new one.
- The page is not encrypted. **Do not open its port to the internet.** If you want to reach it from outside, use a VPN such as Tailscale or WireGuard, or a web server with HTTPS in front of it. Then set `page_url` to the address you use.

## Folder

Set `handoff_dir` to a folder. Each new paper replaces `morning-paper.epub` there in one step. What happens next depends on your book server. Many add a changed file as a new book, so test it with two papers first. With Docker, the folder must be inside `my-paper`, or you add it under `volumes` in `compose.yaml`.

## Telegram

Set `send_file` to `true` and set up the bot: see [telegram.md](telegram.md). Open the file in a reading app such as KOReader.
