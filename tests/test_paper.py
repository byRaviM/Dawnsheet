"""No network, no real Claude."""
import json
import re
from datetime import date, datetime, timezone
import stat
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import local  # noqa: E402
import backpage  # noqa: E402
import books  # noqa: E402
import build  # noqa: E402
import claude  # noqa: E402
import usage  # noqa: E402
import config  # noqa: E402
import curate  # noqa: E402
import engine  # noqa: E402
import first_profile  # noqa: E402
import gemini  # noqa: E402
import inbox  # noqa: E402
import interests  # noqa: E402
import learn  # noqa: E402
import pause  # noqa: E402
import pictures  # noqa: E402
import repo  # noqa: E402
import report  # noqa: E402
import run  # noqa: E402
import tidy  # noqa: E402
import answer  # noqa: E402
import claude_api  # noqa: E402
import openai_api  # noqa: E402
import serve  # noqa: E402
import web  # noqa: E402

NOTHING = {"books": [], "github": {}}


@pytest.fixture(autouse=True)
def data(tmp_path, monkeypatch):
    monkeypatch.setenv("DAWNSHEET_DATE", "2026-12-28")   # a Monday
    monkeypatch.setitem(config.CFG, "mix_file", str(ROOT / "examples/mix.weekdays.json"))
    monkeypatch.setitem(config.CFG, "engines", ["claude", "gemini"])
    for module in (config, gemini, inbox, learn, report, serve):  # read_json and write_json use config.DATA_DIR
        monkeypatch.setattr(module, "DATA_DIR", tmp_path)
    for name, file in (("BASE", ""), ("EPUB_OUT", "paper.epub"), ("LOG", "build.log"),
                       ("COVER_OUT", "cover.jpg"), ("EDITION_FILE", "edition.txt")):
        monkeypatch.setattr(build, name, tmp_path / file)
    return tmp_path


def page(title, words):
    return (f"<html><head><title>{title}</title></head><body><article><h1>{title}</h1>"
            + f"<p>{'A sentence with six plain words. ' * (words // 6)}</p>" * 1 + "</article></body></html>").encode()


def pick(i, section, title="T"):
    return {"id": i, "section": section, "url": f"https://example.com/{i}", "title": title, "why": "Because <b>."}


@pytest.mark.parametrize("url", ["file:///etc/passwd", "http://localhost/x", "http://127.0.0.1/", "http://10.0.0.5/",
                                 "http://169.254.169.254/latest/meta-data", "http://[::1]/", "ftp://example.com/"])
def test_private_addresses_are_refused(url):
    with pytest.raises(web.FetchError):
        web.fetch(url)


def test_paywalled_page_is_replaced_and_counts_hold(monkeypatch, data):
    pages = {f"https://example.com/{i}": page(f"Story {i} & <more>", 60 if i == 1 else 900) for i in range(1, 8)}
    monkeypatch.setattr(build, "fetch", lambda url, timeout=30: pages[url])
    monkeypatch.setattr(build, "read_feed", lambda url: [
        {"title": "Rates <up>", "summary": "Short.", "url": "https://ft.example/1"}] if "ft.com" in url else 1 / 0)
    mix = config.load_mix()
    for feed in mix["headlines"]["feeds"]:
        feed["on"] = True
    monkeypatch.setattr(build, "load_mix", lambda: mix)
    config.write_json("picks.json", [pick(i, "news") for i in range(1, 6)] + [pick(7, "science")])
    (data / "handoff").mkdir()
    monkeypatch.setitem(build.CFG, "handoff_dir", str(data / "handoff"))
    assert build.main() == 0
    printed = config.read_json("printed.json")
    assert set(printed) == {"https://example.com/2", "https://example.com/3", "https://example.com/7"}
    with zipfile.ZipFile(data / "paper.epub") as z:
        heads = z.read("EPUB/headlines.xhtml").decode()
        body = z.read("EPUB/art_0.xhtml").decode()
        assert "EPUB/art_2.xhtml" in z.namelist() and "EPUB/art_3.xhtml" not in z.namelist()
    assert [p.name for p in (data / "handoff").iterdir()] == ["morning-paper.epub"]
    assert "Rates &lt;up&gt;" in heads and "Economist" not in heads and len(heads) > 5200
    assert "Because &lt;b&gt;." in body and "WORLD" in body


def test_nothing_fetched_keeps_yesterday(monkeypatch, data):
    def down(url, timeout=30):
        raise web.FetchError("HTTP 403")
    monkeypatch.setattr(build, "fetch", down)
    (data / "paper.epub").write_bytes(b"yesterday")
    config.write_json("picks.json", [pick(1, "technology")])
    assert build.main() == 1
    assert (data / "paper.epub").read_bytes() == b"yesterday"


def candidate(i, section):
    return {"id": i, "section": section, "url": f"https://a.example/{i}", "title": "x", "summary": "", "time": None}


def test_choose_accepts_only_listed_ids(monkeypatch):
    monkeypatch.setattr(curate, "ask", lambda *a: {
        "news": [{"id": 2, "why": "b"}, {"id": 1, "why": "other section"}],
        "technology": [{"id": 99, "why": "made up"}, {"id": 1, "why": "a"}, {"id": 1, "why": "again"}]})
    picks = curate.choose(config.sections(), [candidate(1, "technology"), candidate(2, "news")], NOTHING, {})
    assert [p["id"] for p in picks] == [2, 1]


def test_choose_asks_again_for_sections_left_out(monkeypatch):
    answers, asked = [{"technology": [{"id": 1, "why": ""}], "news": []}, {"news": [{"id": 2, "why": ""}]}], []

    def ask(system, prompt, schema):
        asked.append(schema["required"])
        return answers.pop(0)
    monkeypatch.setattr(curate, "ask", ask)
    picks = curate.choose(config.sections(), [candidate(1, "technology"), candidate(2, "news")], NOTHING, {})
    assert [p["id"] for p in picks] == [2, 1] and asked == [["news", "technology"], ["news"]]


def test_gather_drops_old_and_printed(monkeypatch):
    now = time.time()
    items = [("https://a.example/new", now), ("https://a.example/old", now - 90 * 86400), ("https://a.example/done", now),
             ("https://a.example/news/videos/1", now)]
    monkeypatch.setattr(curate, "read_feed", lambda url: [
        {"url": u, "title": "t", "summary": "", "time": t} for u, t in items])
    config.write_json("printed.json", {"https://a.example/done": int(now)})
    mix = [{"id": "technology", "feeds": ["https://f.example/"], "max_age_days": 7}]
    assert [c["url"] for c in curate.gather(mix, {})] == ["https://a.example/new"]


def test_private_repository_names_never_become_searches(monkeypatch):
    monkeypatch.setattr(curate, "ask", lambda *a: {"projects": ["Secret Client app", "MCP servers"], "book": []})
    got = curate.search_phrases(config.sections(), {"books": [], "github": {"repos": [
        {"name": "secret-client", "private": True}, {"name": "open-thing", "private": False}]}}, {})
    assert got["projects"] == ["MCP servers"]


def fake_claude(tmp_path, body):
    exe = tmp_path / "claude"
    exe.write_text(f"#!{sys.executable}\nimport json, os, sys\n{body}")
    exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
    return str(exe)


def test_claude_runs_without_api_key_or_tools(monkeypatch, tmp_path):
    exe = fake_claude(tmp_path, "print(json.dumps({'type': 'result', 'is_error': False, 'structured_output': "
                                "{'env': dict(os.environ), 'argv': sys.argv}}))")
    monkeypatch.setitem(claude.CFG, "claude_bin", exe)
    for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "GITHUB_TOKEN", "CLAUDE_CODE_USE_BEDROCK"):
        monkeypatch.setenv(k, "x")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "sub")
    out = claude.ask("s", "p", {})
    assert out["env"]["CLAUDE_CODE_OAUTH_TOKEN"] == "sub"
    assert not {"ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "GITHUB_TOKEN", "CLAUDE_CODE_USE_BEDROCK"} & set(out["env"])
    assert out["argv"][out["argv"].index("--tools") + 1] == "" and "--bare" not in out["argv"]


def test_claude_limit_is_an_error(monkeypatch, tmp_path):
    exe = fake_claude(tmp_path, "print(json.dumps({'type': 'result', 'is_error': True, 'result': 'limit reached'})); sys.exit(1)")
    monkeypatch.setitem(claude.CFG, "claude_bin", exe)
    with pytest.raises(RuntimeError, match="limit reached"):
        claude.ask("s", "p", {})


def test_usage_is_saved_and_shown(monkeypatch, tmp_path):
    lines = """used = {'input_tokens': 2, 'cache_creation_input_tokens': 900, 'cache_read_input_tokens': 98, 'output_tokens': 500}
n = 0.3 if 'first' in sys.argv else 0.32
print('not json')
print(json.dumps({'type': 'rate_limit_event', 'rate_limit_info': {'unifiedWindows': {'five_hour': {'utilization': n}, 'seven_day': {}}}}))
print(json.dumps({'type': 'result', 'is_error': False, 'structured_output': {'a': 1}, 'usage': used}))"""
    monkeypatch.setitem(claude.CFG, "claude_bin", fake_claude(tmp_path, lines))
    assert "not measured yet" in usage.describe()
    for step, system in (("learn", "first"), ("repo", "s"), ("repo", "s")):
        monkeypatch.setattr(sys, "argv", [f"scripts/{step}.py"])
        assert claude.ask(system, "p", {}) == {"a": 1}
    text = inbox.command("/status")
    assert "4,500 tokens in 3 requests" in text and "- GitHub page: 3,000\n- your messages: 1,500" in text
    assert "five-hour limit 30% to 32%" in text and "week" not in text
    monkeypatch.setattr(usage, "write_json", lambda *a: 1 / 0)   # a full disk must not cost the paper
    assert claude.ask("s", "p", {}) == {"a": 1}


def test_github_activity(monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    def get(path):
        if path.startswith("/users/me/repos"):
            return [{"name": "r", "full_name": "me/r", "private": False, "description": None, "language": "Go",
                     "pushed_at": "2026-12-01T00:00:00Z"}]
        if "/commits" in path:
            return [{"commit": {"message": "Add thing\n\nbody"}}]
        return [{"full_name": "a/b", "description": None}]
    monkeypatch.setitem(interests.CFG, "github_user", "me")
    out = interests.github_activity(get)
    assert out["repos"][0]["recent_commits"] == ["Add thing"] and out["recent_stars"][0]["name"] == "a/b"


def test_current_books_leaves_out_the_paper(monkeypatch, tmp_path):
    (tmp_path / "books.json").write_text(json.dumps([
        {"title": "The Morning Paper"}, {"title": "Dune", "authors": ["Frank Herbert"], "progress_pct": 42}]))
    monkeypatch.setitem(interests.CFG, "books_file", str(tmp_path / "books.json"))
    assert [b["title"] for b in interests.current_books()] == ["Dune"]


def test_news_sitemap(monkeypatch):
    now = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())
    xml = f"""<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"
      xmlns:news="http://www.google.com/schemas/sitemap-news/0.9"><url><loc>https://b.example/1</loc><news:news>
      <news:publication_date>{now}</news:publication_date><news:title>Trains &amp; trams</news:title>
      </news:news></url></urlset>"""
    monkeypatch.setattr(curate, "fetch", lambda url: xml.encode())
    assert curate.read_feed("https://b.example/")[0]["title"] == "Trains & trams"


def message(update, user, text, **extra):
    return {"update_id": update, "message": {"date": 1798000000, "from": {"id": user},
                                             "chat": {"id": user, "type": "private"}, "text": text, **extra}}


def test_inbox_takes_only_the_owner(monkeypatch, data):
    sent, asked = [], []
    updates = [message(5, 666, "https://evil.example/ add this"), message(6, 42, "https://a.example/x nice"),
               message(7, 42, "this one", entities=[{"type": "text_link", "url": "https://b.example/y"}]),
               message(8, 42, "/profile")]
    group = message(9, 42, "from a group")
    group["message"]["chat"]["type"] = "group"

    def call(method, **p):
        if method == "getUpdates":
            asked.append(p["offset"])
            return updates + [group]
        sent.append((p["chat_id"], p["text"]))
    monkeypatch.setattr(inbox, "call", call)
    monkeypatch.setenv("TELEGRAM_USER_ID", "42")
    inbox.collect()
    saved = [json.loads(line) for line in (data / "inbox.jsonl").read_text().splitlines()]
    assert [m["id"] for m in saved] == [6, 7] and "https://b.example/y" in saved[1]["text"]
    assert {to for to, _ in sent} == {42} and sent[-1][1].startswith("Saved 2")
    updates.clear()
    inbox.collect()
    assert asked == [0, 10]


def test_telegram_errors_never_show_the_token(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:SECRET")

    def down(url, **k):
        raise inbox.requests.ConnectionError(url)
    monkeypatch.setattr(inbox.requests, "post", down)
    with pytest.raises(inbox.TelegramError) as e:
        inbox.call("getUpdates")
    assert "SECRET" not in str(e.value) and e.value.__cause__ is None and e.value.__suppress_context__


def test_learning_updates_the_profile_once(monkeypatch, data):
    prompts = []

    def ask(system, prompt, schema):
        prompts.append(prompt)
        return {"summary": "You like maps.", "more": [{"topic": "maps " * 100, "why": "links"}] * 40, "less": [],
                "sources": [], "requests": ["no sport"]}
    monkeypatch.setattr(learn, "ask", ask)
    monkeypatch.setattr(learn, "fetch", lambda url, timeout: page("How maps lie", 300))
    (data / "inbox.jsonl").write_text(json.dumps({"id": 3, "time": 0, "text": "no sport https://a.example/maps"}) + "\n")
    learn.main()
    learn.main()
    assert len(prompts) == 1 and "How maps lie" in prompts[0]
    profile = config.read_json("profile.json")
    assert len(profile["more"]) == 15 and len(profile["more"][0]["topic"]) <= 120
    assert "https://a.example/maps" in config.read_json("printed.json")
    assert curate.taste()["standing wishes"] == ["no sport"]


def test_pause_and_resume(data):
    evening = pause.datetime(2026, 12, 27, 22, 0, tzinfo=pause.ZONE)
    day = lambda d: pause.date(2026, 12, d)
    assert "is on" in pause.describe(evening) and not pause.paused(day(28))
    pause.pause(evening, 3)
    assert [pause.paused(day(d)) for d in (28, 29, 30, 31)] == [True, True, True, False]
    assert "Thursday 31 December" in pause.describe(evening)
    pause.pause(evening.replace(hour=4), 1)     # before today's paper
    assert pause.paused(day(27)) and not pause.paused(day(28))
    pause.pause(evening, None)
    assert pause.paused(day(31)) and "/resume" in pause.describe(evening)
    pause.resume()
    assert not pause.paused(day(28))


def test_pause_commands(data):
    assert "paused until you send" in inbox.command("/pause")
    assert "The next one is made" in inbox.command("/pause@some_bot 2")
    for wrong in ("/pause 0", "/pause soon", "/pause 9999", "/start", "/help", "/commands"):
        assert inbox.command(wrong) == inbox.help_text()
    assert "is paused" in inbox.command("/status")
    assert "is on" in inbox.command("/resume")


def test_undo_only_touches_waiting_messages(data):
    lines = [json.dumps({"id": i, "time": 0, "text": t}) + "\n" for i, t in ((1, "old"), (2, "a"), (3, "b"), (4, "c"))]
    (data / "inbox.jsonl").write_text("".join(lines))
    config.write_json("learned.json", {"last_id": 1})
    assert "1. c\n2. b\n3. a\n" in inbox.command("/list")
    assert inbox.command("/undo 2").endswith(": b") and inbox.command("/undo").endswith(": c")
    assert "no message with that number" in inbox.command("/undo 2")
    assert inbox.command("/undo x") == inbox.help_text()
    assert inbox.command("/undo").endswith(": a")
    assert "Nothing to undo" in inbox.command("/undo") and "No messages" in inbox.command("/list")
    assert (data / "inbox.jsonl").read_text() == lines[0]


def fake_gemini(monkeypatch, tmp_path, tool):
    """A stand-in for Google's program that uses one tool and reports what it was given."""
    lines = f"""
sent = json.loads(sys.stdin.read())["message"]["content"]
agent = open(os.environ["HOME"] + "/.gemini/config/agents/editor.md").read()
print("a line of noise")
print(json.dumps({{"event": "step_update", "step_update": {{"step_type": "tool", "tool_name": "{tool}"}}}}))
print(json.dumps({{"event": "result", "result": {{"status": "SUCCESS", "structured_output":
    {{"sent": sent, "agent": agent, "env": dict(os.environ), "argv": sys.argv}}}}}}))"""
    monkeypatch.setitem(gemini.CFG, "gemini_bin", fake_claude(tmp_path, lines))
    (gemini.home() / ".gemini/antigravity-cli").mkdir(parents=True)


def test_gemini_gets_no_tools_and_no_other_logins(monkeypatch, tmp_path):
    fake_gemini(monkeypatch, tmp_path, "finish")
    for k in ("CLAUDE_CODE_OAUTH_TOKEN", "GITHUB_TOKEN", "GEMINI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.setenv(k, "x")
    out = gemini.ask("Be brief.", "question", {})
    assert out["sent"] == "question" and "tools: [finish]" in out["agent"] and out["agent"].endswith("Be brief.\n")
    assert not {"CLAUDE_CODE_OAUTH_TOKEN", "GITHUB_TOKEN", "GEMINI_API_KEY", "GOOGLE_API_KEY"} & set(out["env"])
    assert out["env"]["AGY_CLI_DISABLE_AUTO_UPDATE"] == "true"
    assert not [a for a in out["argv"] if "skip-permissions" in a]
    assert "command(*)" in (gemini.home() / ".gemini/antigravity-cli/settings.json").read_text()


def test_a_too_long_question_is_named_with_its_length(monkeypatch, tmp_path):
    fake_gemini(monkeypatch, tmp_path, "finish")
    with pytest.raises(RuntimeError, match="too long for Gemini: 181,234 characters"):
        gemini.ask("s", "x" * 181_234, {})


def test_gemini_answer_is_dropped_if_it_used_a_tool(monkeypatch, tmp_path):
    fake_gemini(monkeypatch, tmp_path, "run_command")
    with pytest.raises(RuntimeError, match="run_command"):
        gemini.ask("s", "p", {})


def test_model_switch_and_fallback(monkeypatch, data, capsys):
    monkeypatch.setattr(claude, "ask", lambda *a: {"by": "claude"})
    monkeypatch.setattr(gemini, "ask", lambda *a: {"by": "gemini"})
    assert engine.ask("s", "p", {}) == {"by": "claude"}
    assert "Gemini (gemini-4-neon" in inbox.command("/model Gemini")
    assert engine.ask("s", "p" * 1500, {}) == {"by": "gemini"}
    assert "to a question of 1,500 characters" in capsys.readouterr().out
    assert "Gemini (" in inbox.command("/model nonsense")      # shows the current one, changes nothing

    def broken(*a):
        raise RuntimeError("sign-in expired")
    monkeypatch.setattr(gemini, "ask", broken)
    assert engine.ask("s", "p", {}) == {"by": "claude"}
    assert "sign-in expired" in inbox.command("/status")
    assert "Claude (sonnet)" in inbox.command("/model claude")


def test_split_article_is_joined_only_at_ars():
    block = "<div class='w'><div class='post-content x'><p>part %d</p></div></div>"
    html = "<html><body><main>" + "".join(block % i for i in (1, 2, 3)) + "</main></body></html>"
    joined = build.join_blocks(html, "arstechnica.com")
    assert joined.count("post-content") == 1
    assert joined.index("part 1") < joined.index("part 2") < joined.index("part 3") < joined.index("</div>")
    assert build.join_blocks(html, "other.example") == html
    assert "<p>x</p>" in build.join_blocks("<p>x</p>", "arstechnica.com")


def test_small_text_and_code_survive_and_leftovers_go(monkeypatch):
    long = "This sentence only makes the article long enough to be read as one. " * 5
    source = f"""<html><body><article><h1>T</h1><p>Published 3 hours ago</p><p>Listen to this essay</p><p>22 minute listen</p>
        <p>About 3<sup>100</sup> ways, H<sub class="x">2</sub>O and <code>n_gpu</code> in one line. {long}</p>
        <pre><code>a = 1\nb = <sup>2</sup></code></pre><p>{long} They told us to get in touch.</p><p>Get in touch</p><h2>Related topics</h2>
        <p>{long}</p><h2>See also</h2><ul><li>Bread</li><li>Ovens</li></ul></article></body></html>"""
    monkeypatch.setattr(build, "fetch", lambda url, timeout=30: source.encode())
    html = build.extract_article("https://a.example/1")["html"]
    assert "3<sup>100</sup> ways, H<sub>2</sub>O and <code>n_gpu</code> in one line" in html
    assert html.count("<pre>") == 1 and "a = 1\n" in html and "told us to get in touch." in html
    for gone in ("Published", "isten", "Get in touch", "Related", "See also", "Ovens"):
        assert gone not in html, gone
    assert not re.search("[\ue000-\ue005]", html)
    ending = "<html><body><p>x</p><h2>See also</h2><p>A real ending.</p></body></html>"
    assert "See also" in tidy.tidy(ending)
    bbc = "<html><body><p>The end.</p><h2>Related topics</h2><ul><li>2 days ago</li><li>28 December</li></ul></body></html>"
    middle = ("<html><body><p>One.</p><ul><li><p>Another story</p><ul><li>Published3 days ago</li></ul></li><li><p>Old story</p><ul>"
              "<li>Published17 October 2025</li></ul></li></ul><p>Enjoying Nautilus? Subscribe to our free newsletter.</p>"
              "<p>Read more: “Birds”</p><ul><li>A real point</li><li>Published 3 days ago</li></ul><p>Two.</p></body></html>")
    left = tidy.tidy(middle)
    assert "A real point" in left and "One." in left and "Two." in left
    assert not any(w in left for w in ("story", "October", "Nautilus", "Birds"))
    assert "Related" not in tidy.tidy(bbc) and "ago" not in tidy.tidy(bbc)   # the list goes with its heading


def test_leftovers_go_even_inside_divs():
    html = ("<html><body><ul><li>Published</li></ul>"
            "<p>This is our second article from Issue 27, which arrives with print subscribers next week.</p>"
            "<h5>Purchase a gift subscription by 14th December for your recipient to receive a beautifully gift-wrapped "
            "copy of Issue 27 in time for Christmas.</h5>"
            '<div class="date-and-credit"><p class="date">December 29, 2026. Updated: December 30, 2026</p></div>'
            '<div class="update"><p>Five Books aims to keep its book recommendations and interviews up to date. If you are '
            "the interviewee and would like to update your choice of books (or even just what you say about them) please "
            "email us at [email protected]</p></div>"
            '<div class="row"><div class="columns"><p class="also">Five Books interviews are expensive to produce. If '
            "you've enjoyed this interview, please support us by donating a small amount.</p></div></div>"
            "<p>Exhausted by science and tech debates that go nowhere?</p>"
            "<div><p>Published in 1950, the book sold well.</p></div><p>He wanted to purchase a gift subscription.</p>"
            "<blockquote><div><p>Published</p></div><p>A quote.</p></blockquote><ul><li><div><p>Published</p></div></li><li>Bread</li></ul>"
            "</body></html>")
    left = tidy.tidy(html)
    for gone in ("Issue 27", "Updated:", "Five Books", "Exhausted"):
        assert gone not in left, gone
    assert "Published in 1950, the book sold well." in left and "He wanted to purchase a gift subscription." in left
    assert left.count("Published") == 3 and "Bread" in left   # quotes and lists are not looked into


def test_editor_knows_the_last_headlines(monkeypatch, data):
    monkeypatch.setenv("DAWNSHEET_DATE", "2026-12-29")
    config.write_json("editions.json", [{"date": d, "title": t} for d, t in (
        ("2026-12-29", "Today"), ("2026-12-28", "Chips bill"), ("2026-12-20", "Long ago"))])
    prompts = []
    monkeypatch.setattr(curate, "ask", lambda system, prompt, schema: prompts.append(prompt) or {})
    s = {"id": "news", "title": "News", "brief": "b", "count": 1}
    curate.rank([s], {"news": []}, {"books": [], "github": {}}, {})
    assert "- Chips bill\n" in prompts[0] and "- Today" not in prompts[0] and "Long ago" not in prompts[0]


def test_site_name_is_no_title_and_sign_ups_are_left_out(monkeypatch):
    body = "".join(f"<p>{'word ' * 60}{i}.</p>" for i in range(12))
    form = '<div class="c"><p data-alias="newsletter__disclaimer">By providing your information, you agree to our Terms.</p></div>'
    html = f"<html><head><title>SITE</title></head><body class='has-newsletter'><h1>SITE</h1><article>{form}{body}</article></body></html>"
    monkeypatch.setattr(build, "fetch", lambda url, timeout=30: ('<?xml version="1.0" encoding="utf-8"?>\n' + html).encode())
    art = build.extract_article("https://www.site.org/pt/a", "The real title")
    assert art["title"] == "The real title"
    assert "providing your information" not in art["html"] and build._text_words(art["html"]) > 700
    html = html.replace("SITE", "An article with its own title")
    assert build.extract_article("https://www.site.org/pt/a", "Listed")["title"] == "An article with its own title"


@pytest.mark.parametrize("said, printed", [
    ('"isAccessibleForFree": false', False), ('"isAccessibleForFree":"False"', False), ('"isAccessibleForFree":"http://schema.org/False"', False),
    ('"isAccessibleForFree":"http:\\/\\/schema.org\\/False"', False),
    ('"isAccessibleForFree": true', True), ('"name": "x"', True)])
def test_articles_for_subscribers_are_skipped(monkeypatch, said, printed):
    html = page("Story", 900).decode().replace("</body>", '<script type="application/ld+json">{%s}</script></body>' % said)
    monkeypatch.setattr(build, "fetch", lambda url, timeout=30: html.encode())
    if printed:
        assert build.extract_article("https://a.example/1")["html"]
    else:
        with pytest.raises(build.ArticleFailure, match="subscribers"):
            build.extract_article("https://a.example/1")


@pytest.mark.parametrize("pictures", [False, True])
def test_text_of_the_site_is_left_out(monkeypatch, pictures):
    monkeypatch.setitem(config.CFG, "pictures", pictures)
    story = "".join(f"<p>{'palavra ' * 60}{i}.</p>" for i in range(8))
    sapo = ("<html><body><article><section class='detail-content-header'>3 minutos de leitura</section><div data-widget='modal'><ul><li>"
            + "Resumo da IA " * 60 + f"</li></ul><p>Feedback</p></div><h2>A entrada.</h2><div id='DetailContent'>{story}</div></article></body></html>")
    art = f"<html><body><div itemprop='articleBody'>{story}<div><a href='/x'><h4>Another article</h4></a></div>{story}</div></body></html>"
    pages = {"https://lifestyle.sapo.pt/a": sapo, "https://www.theartnewspaper.com/a": art}
    monkeypatch.setattr(build, "fetch", lambda url, timeout=30: pages[url].encode())
    html = [build.extract_article(url)["html"] for url in pages]
    assert "palavra 7." in html[0] and "A entrada" in html[0]
    assert not any(w in html[0] for w in ("Resumo", "Feedback", "minutos"))
    assert "palavra 7." in html[1] and "Another article" not in build.drop_site_text(art, "theartnewspaper.com")
    assert build.drop_site_text(sapo, "notsapo.pt") == sapo


@pytest.mark.parametrize("pictures", [False, True])
def test_readers_comments_are_not_printed(monkeypatch, pictures):
    monkeypatch.setitem(config.CFG, "pictures", pictures)
    html = page("Story", 900).decode().replace("</body>", '<div id="comments" class="comments-section"><div class="comment"><p>'
                                               "Thanks for writing this, I really enjoyed it a lot.</p></div></div></body>")
    monkeypatch.setattr(build, "fetch", lambda url, timeout=30: html.encode())
    assert "enjoyed" not in build.extract_article("https://a.example/1")["html"]


def test_a_headline_is_printed_under_one_section(monkeypatch):
    feeds = {"w": ["1", "2", "3"], "t": ["2?x=1", "1", "4", "5"]}
    monkeypatch.setattr(build, "load_mix", lambda: {"headlines": {"per_paper": 2, "feeds": [
        {"paper": f"FT: {u}", "url": u, "on": True, **more} for u, more in (("w", {}), ("t", {"count": 1}))]}})
    monkeypatch.setattr(build, "read_feed", lambda url: [{"url": f"https://a.example/{n}"} for n in feeds[url]])
    assert {p: [i["url"][-1] for i in items] for p, items in build.headline_papers().items()} == {"FT: w": ["1", "2"], "FT: t": ["4"]}


def test_same_event_is_printed_once(monkeypatch, data):
    monkeypatch.setattr(build, "extract_article", lambda url, listed=None: {"url": url, "html": "word " * 900})
    config.write_json("picks.json", [{**pick(1, "news"), "event": "chip law"}, {**pick(2, "technology"), "event": "chip law"},
                                     {**pick(3, "technology"), "event": "new model"}, pick(4, "technology"), pick(5, "technology")])
    assert [a["url"][-1] for a in build.collect()[0]] == ["1", "3"]


def test_books_must_exist_and_have_ratings(monkeypatch, data):
    def suggestion(title, author="Ann Author"):
        return {"title": title, "original": "Better" if title == "Melhor" else title, "author": author, "genre": "fantasy", "about": "About <b>it</b>.", "why": "Why."}
    asked = []

    def ask(system, prompt, schema):
        asked.append(prompt)
        return {"books": [suggestion(t) for t in ("Made Up", "Hardly Rated", "Seen", "Good One", "Good One", "Melhor")]}

    def fetch(url, timeout=0):
        docs = {"Hardly": ("Hardly Rated", 3), "Good": ("Good One", 50), "Better": ("Better: a novel", 1200),
                "Seen": ("Seen", 99)}
        return json.dumps({"docs": [
            {"key": "/works/1", "title": t, "author_name": ["Ann Author"], "ratings_average": 4.123, "ratings_count": n}
            for k, (t, n) in docs.items() if f"title={k}" in url]}).encode()
    monkeypatch.setattr(books, "ask", ask)
    monkeypatch.setattr(books, "fetch", fetch)
    config.write_json("suggested.json", {"Seen": int(time.time())})
    books.main()
    found = config.read_json("books.json")
    assert [(b["title"], b["rating"], b["ratings"]) for b in found] == [("Good One", 4.1, 50), ("Melhor", 4.1, 1200)]   # a translation is rated by its original
    assert "'Seen'" in asked[0]
    chapter = build.books_chapter(found).content
    assert "4.1 from 1,200 readers" in chapter and "None" not in chapter and len(chapter) > 5200

    def fails(*a):
        raise RuntimeError("limit")
    monkeypatch.setattr(books, "ask", fails)
    with pytest.raises(RuntimeError):
        books.main()
    assert config.read_json("books.json") == []


@pytest.mark.parametrize("url,dropped", [
    ("https://github.com/a/b/blob/main/docs/report.md", True), ("https://github.com/a/b", True),
    ("https://codeberg.org/a/b", True), ("https://a.example/notes.md?raw=1", True), ("https://a.example/x.PDF", True),
    ("https://blog.github.com/ai/post/", False), ("https://github.blog/ai/post/", False),
    ("https://a.example/why-github.com/", False), ("https://a.example/readme.md-files-explained/", False)])
def test_repositories_and_bare_files_are_no_articles(url, dropped):
    assert bool(curate.NOT_TEXT.search(url)) == dropped


TRENDING = """<html><article class="Box-row"><h2><a href="/ann/tool">ann / tool</a></h2><p>A <b>tool</b></p>
<span itemprop="programmingLanguage">Rust</span><span>1,234 stars today</span></article>
<article class="Box-row"><h2><a href="/bob/seen">bob / seen</a></h2></article>
<article class="Box-row"><h2><a href="/sponsors/x/y">ad</a></h2></article></html>"""


def test_trending_repository_is_explained(monkeypatch, data):
    pages = {"https://github.com/trending?since=daily": TRENDING,
             "https://raw.githubusercontent.com/ann/tool/main/README.md": "# Tool <img src=x> does things",
             "https://raw.githubusercontent.com/ann/tool/main/docs/architecture.md": "It has parts"}
    monkeypatch.setattr(repo, "fetch", lambda url, timeout=0: pages[url].encode())
    monkeypatch.setattr(repo, "github_get", lambda path: {"tree": [
        {"path": p, "type": "blob"} for p in ("README.md", "docs/architecture.md", "src/a.rs")]} if "trees" in path else {
        "full_name": "ann/tool", "default_branch": "main", "stargazers_count": 9000, "created_at": "2026-12-01T00:00:00Z",
        "language": "Rust", "license": {"spdx_id": "NOASSERTION"}})
    prompts = []

    def ask(system, prompt, schema):
        prompts.append(prompt)
        if "paths" in schema["required"]:
            return {"paths": ["docs/architecture.md", "/etc/passwd", "../x", "docs/architecture.md"]}
        return {"number": 0} if "number" in schema["required"] else {
            "tagline": "A tool", "parts": [{"heading": "What <it> is", "paragraphs": ["It does & makes."]}]}
    monkeypatch.setattr(repo, "ask", ask)
    config.write_json("explained.json", {"bob/seen": int(time.time())})
    repo.main()
    assert "[0] ann/tool | Rust | 1,234 stars today | A tool" in prompts[0]
    assert "bob/seen" not in prompts[0] and "sponsors" not in prompts[0]
    assert "It has parts" in prompts[2] and "src/a.rs" in prompts[1] and "<img" not in prompts[2]
    chapter = build.repo_chapter(config.read_json("repo.json")).content
    assert "ann/tool" in chapter and "does &amp; makes" in chapter and "9,000 stars" in chapter and "own licence" in chapter and len(chapter) > 5200
    assert "ann/tool" in config.read_json("explained.json")

    monkeypatch.setattr(repo, "ask", lambda *a: {"number": 99})
    with pytest.raises(ValueError):
        repo.main()
    assert config.read_json("repo.json") is None


def test_sections_command_follows_the_mix(monkeypatch):
    text = inbox.command("/sections")
    assert "1. World: 2 articles. The stories from around the world that matter most." in text and "Surprise: 1 article." in text
    assert "Trending on GitHub: one page" in text and "3 suggestions" in text and "The Economist" not in text
    assert "Only when there is real news:\n- Space" in text
    monkeypatch.setattr(inbox, "load_mix", lambda: {"sections": [{"title": "A", "count": 1, "brief": "B"}]})
    assert "1. A: 1 article. B." in inbox.command("/sections") and "- none" in inbox.command("/sections")


def test_every_weekday_has_nine_items(monkeypatch):
    rotating = []
    for day in range(28, 35):
        monkeypatch.setenv("DAWNSHEET_DATE", f"2026-12-{day}" if day < 32 else f"2027-01-0{day - 31}")
        pages = [n for n in ("repo", "local", "backpage") if config.page_due(n)]
        assert sum(s["count"] for s in config.sections() if not s.get("optional")) + len(pages) == 9
        rotating.append({s["id"] for s in config.sections() if "days" in s} | set(pages) - {"repo"})
    assert rotating == [{"history", "design"}, {"ideas", "food"}, {"history", "backpage"}, {"ideas", "design"},
                        {"local", "food"}, {"travel", "history"}, {"ideas", "backpage"}]
    assert "Kyoto" in curate.theme({"themes": {"2027-01-01": "Tokyo", "2027-02-01": "Kyoto"}})


def test_weekday_sections_may_stay_empty(monkeypatch):
    asked = []

    def ask(system, prompt, schema):
        asked.append(schema["properties"])
        return {"news": [{"id": 1, "why": "a"}], "design": []}
    monkeypatch.setattr(curate, "ask", ask)
    mix = [s for s in config.sections() if s["id"] in ("news", "design")]
    curate.choose(mix, [candidate(1, "news"), candidate(2, "design")], NOTHING, {})
    assert len(asked) == 1 and asked[0]["design"]["minItems"] == 0 and asked[0]["news"]["minItems"] == 1


def test_gather_draws_from_archives_and_skips(monkeypatch):
    urls = [f"https://a.example/{i}/how-muscles-grow-{i}/" for i in range(60)] + ["https://a.example/podcast-episode-number-9/"]
    monkeypatch.setattr(curate, "fetch", lambda url, timeout=30: "".join(f"<loc>{u}</loc>" for u in urls).encode())
    s = {"id": "x", "feeds": [], "archives": ["https://a.example/map.xml"], "max_age_days": 9, "skip": "podcast"}
    found = curate.gather([s], {})
    assert 24 <= len(found) <= 25 and found[0]["title"].startswith("how muscles grow")
    assert [f["url"] for f in curate.gather([s], {})] == [f["url"] for f in found]   # the same all day


def test_tags_have_a_pattern_of_their_own(monkeypatch):
    items = "".join(f"<item><title>{t}</title><link>https://a.example/{t}</link>{''.join(f'<category>{c}</category>' for c in tags)}</item>"
                    for t, tags in (("plain", []), ("tagged", ["Science", "Video"]), ("advert", ["Science", "Press release"]), ("video-1", [])))
    sitemap = ('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:n="http://www.google.com/schemas/sitemap-news/0.9"><url>'
               "<loc>https://b.example/1</loc><n:news><n:title>untagged</n:title><n:publication_date>2026-12-28</n:publication_date></n:news></url></urlset>")
    pages = {"feed": f"<rss><channel>{items}</channel></rss>", "map": sitemap}
    monkeypatch.setattr(curate, "fetch", lambda url: pages[url].encode())
    s = {"id": "x", "feeds": ["feed", "map"], "max_age_days": 9999, "skip": "video", "skip_tags": r"\[.*press release"}
    assert [a["title"] for a in curate.gather([s], {})] == ["plain", "tagged", "untagged"]


def test_the_newest_of_a_feed_are_offered_first(monkeypatch):
    now = time.time()
    monkeypatch.setattr(curate, "read_feed", lambda url: [
        {"url": f"https://a.example/{n}", "title": "T", "summary": "", "time": t} for n, t in enumerate((None, now - 60, now))])
    assert [a["url"][-1] for a in curate.gather([{"id": "x", "feeds": ["f"], "max_age_days": 2}], {})] == ["2", "1", "0"]


def test_no_feed_crowds_out_the_others(monkeypatch):
    now = time.time()
    feeds = {"busy": [now - 9 * 86400] * 5 + [now - n for n in range(5, 40)], "quiet": [now - 99]}   # too old ones don't count
    monkeypatch.setattr(curate, "read_feed", lambda url: [
        {"url": f"https://{url}.example/{n}", "title": "T", "summary": "", "time": t} for n, t in enumerate(feeds[url])])
    s = {"id": "x", "feeds": list(feeds), "max_age_days": 2, "count": 1}
    assert len(curate.gather([s], {})) == 26
    monkeypatch.setitem(config.CFG, "per_source", 3)
    config.write_json("printed.json", {"https://busy.example/6": int(now)})
    found = curate.gather([s], {})
    assert [a["url"][8:] for a in found] == ["busy.example/5", "busy.example/7", "busy.example/8", "quiet.example/0"]
    assert [a["url"][8:] for a in curate.newest([s], found)][:3] == ["busy.example/5", "quiet.example/0", "busy.example/7"]


def test_shared_feed_serves_the_weekday_section_first(monkeypatch):
    monkeypatch.setattr(curate, "read_feed", lambda url: [{"url": "https://a.example/1", "title": "T", "summary": "", "time": None}])
    s = {"feeds": ["f"], "max_age_days": 9}
    assert [f["section"] for f in curate.gather([{"id": "surprise", **s}, {"id": "ideas", "days": ["tue"], **s}], {})] == ["ideas"]


def small_paper(monkeypatch, sizes, limit=15000):
    """Pages by number with a size, and a mix of one daily and two weekday sections."""
    monkeypatch.setattr(build, "fetch", lambda url, timeout=30: page(f"Story {url[-1]}", sizes[url[-1]]))
    mix = {"max_words": limit, "sections": [
        {"id": "news", "title": "News", "count": 1}, {"id": "a", "title": "A", "count": 1, "days": ["mon"]},
        {"id": "b", "title": "B", "count": 1, "days": ["mon"]}, {"id": "surprise", "title": "Surprise", "count": 1, "stand_in": True}]}
    monkeypatch.setattr(config, "load_mix", lambda: mix)
    monkeypatch.setattr(build, "load_mix", lambda: mix)
    return mix


def test_empty_weekday_section_gets_a_stand_in(monkeypatch, data):
    small_paper(monkeypatch, {"1": 600, "2": 600, "3": 600, "4": 600})
    config.write_json("picks.json", [pick(1, "news"), pick(2, "b"), pick(3, "b"), pick(4, "surprise")])
    articles, notes = build.collect()
    assert [a["url"][-1] for a in articles] == ["1", "2", "3", "4"]
    assert notes == ["A has nothing good enough today. There is more B instead."]


def test_a_missing_page_falls_back_to_the_long_reads(monkeypatch, data):
    mix = small_paper(monkeypatch, {"1": 600, "2": 600, "3": 600})
    mix["sections"] = [mix["sections"][0], mix["sections"][3]]
    mix["backpage"] = {"title": "The Back Page", "on": True, "days": ["mon"]}
    config.write_json("picks.json", [pick(1, "news"), pick(2, "surprise"), pick(3, "surprise")])
    articles, notes = build.collect()
    assert len(articles) == 3 and notes == ["The Back Page could not be made today. There is more Surprise instead."]


def test_long_paper_swaps_its_longest_article(monkeypatch, data):
    small_paper(monkeypatch, {"1": 600, "2": 600, "3": 600, "4": 6000, "5": 5400, "6": 1200}, limit=3500)
    config.write_json("picks.json", [pick(1, "news"), pick(2, "a"), pick(3, "b"),
                                     pick(4, "surprise"), pick(5, "surprise"), pick(6, "surprise")])
    assert [a["url"][-1] for a in build.collect()[0]] == ["1", "2", "3", "6"]
    small_paper(monkeypatch, {"1": 600, "2": 600, "3": 600, "4": 6000, "5": 5400, "6": 7200}, limit=3500)
    assert [a["url"][-1] for a in build.collect()[0]] == ["1", "2", "3", "5"]   # the shortest there is


def test_as_few_articles_as_possible_are_swapped(monkeypatch, data):
    """Swapping the longest saves too little here, and one shorter article is enough."""
    small_paper(monkeypatch, {"1": 600, "2": 3000, "3": 1000, "4": 5700, "5": 5200, "6": 600}, limit=8500)
    config.write_json("picks.json", [pick(1, "news"), pick(2, "a"), pick(3, "a"), pick(6, "b"), pick(4, "surprise"), pick(5, "surprise")])
    assert [a["url"][-1] for a in build.collect()[0]] == ["1", "3", "6", "4"]


def test_a_swapped_article_keeps_its_place_the_next_day(monkeypatch, data):
    small_paper(monkeypatch, {"1": 600, "2": 3000, "3": 1000, "4": 5700, "5": 4000, "6": 600}, limit=8500)
    config.write_json("picks.json", [pick(1, "news"), pick(2, "a"), pick(3, "a"), pick(6, "b"), pick(4, "surprise"), pick(5, "surprise")])
    config.write_json("swapped.json", {"https://example.com/9": time.time() - 15 * 86400})
    assert [a["url"][-1] for a in build.collect()[0]] == ["1", "2", "6", "5"]
    assert list(config.read_json("swapped.json")) == ["https://example.com/4"]   # old entries are dropped
    assert [a["url"][-1] for a in build.collect()[0]] == ["1", "3", "6", "4"]


def test_a_swapped_article_makes_way_again_if_no_other_can(monkeypatch, data):
    small_paper(monkeypatch, {"1": 600, "2": 3000, "4": 5700, "5": 4000, "6": 600}, limit=8500)
    config.write_json("picks.json", [pick(1, "news"), pick(2, "a"), pick(6, "b"), pick(4, "surprise"), pick(5, "surprise")])
    for _ in range(2):
        assert [a["url"][-1] for a in build.collect()[0]] == ["1", "2", "6", "5"]


def test_local_page_keeps_only_what_a_source_says(monkeypatch, data):
    monkeypatch.setenv("DAWNSHEET_DATE", "2027-01-01")
    monkeypatch.setattr(local, "material", lambda conf: [
        {"url": "https://m.example/1", "title": "Now", "text": "On show: Rubens & Friends, Old Masters, Spring Show. Caf\u00e9 Zuid opens.", "when": ""}])
    item = {"kind": "exhibition", "place": "Museum", "from": "2026-11-01", "until": "2027-02-01", "text": "Good <b>.", "source": 0}
    items = [{**item, "kind": "food", "name": "Caf\u00e9 Zuid", "until": ""}, {**item, "name": "Rubens & Friends"},
             {**item, "name": "Old Masters", "until": "2026-12-31"}, {**item, "name": "Invented"},
             {**item, "name": "Spring Show", "from": "2027-01-20", "until": "soon"},
             {**item, "name": "Now", "source": 7}]
    monkeypatch.setattr(local, "ask", lambda *a: {"headline": "Rubens", "items": items})
    local.main()
    assert [i["name"] for i in config.read_json("local.json")["items"]] == ["Rubens & Friends", "Spring Show", "Caf\u00e9 Zuid"]
    text = build.local_chapter(config.read_json("local.json")).content
    assert "Opening later</h2><h3>Spring Show" in text and "from 20 January 2027 " in text and "from 1 November" not in text
    past = config.read_json("local_past.json")   # what opens later may come back on its first day
    assert datetime.fromtimestamp(past["Spring Show"] + local.REPEAT_DAYS * 86400).date() == date(2027, 1, 20)
    with pytest.raises(SystemExit):
        local.main()   # chosen before, so nothing is left
    assert config.read_json("local.json") is None
    monkeypatch.setenv("DAWNSHEET_DATE", "2027-01-02")
    local.main()
    assert not local.is_english("Een nieuw restaurant in de stad") and local.is_english("The best place in the city")


def test_back_page_takes_turns_and_prints(monkeypatch, data):
    folder = data / "collections"      # with the sudoku collection, which is a separate download
    (folder / "img").mkdir(parents=True)
    (folder / "img/a.png").write_bytes(b"x")
    (folder / "sudoku.json").write_text(json.dumps([
        {"title": f"Technique {i}", "url": "https://s.example", "images": ["a.png"], "html": "<p>How.</p>"} for i in (1, 2)]))
    (folder / "puzzles.json").write_bytes((ROOT / "backpage/puzzles.json").read_bytes())
    assert backpage.kinds() == ["puzzle", "debate"]
    monkeypatch.setattr(backpage, "FOLDER", folder)
    monkeypatch.setattr(build, "BACKPAGE", folder)
    point = [{"point": "P <1>", "reply": "R"}] * 3
    answers = iter([{"motion": "This house naps", "context": "C", "government": point, "opposition": point}])
    monkeypatch.setattr(backpage, "ask", lambda *a: next(answers))
    monkeypatch.setattr(build, "headline_papers", dict)
    monkeypatch.setattr(build, "fetch", lambda url, timeout=30: page("Story", 900))
    seen = []
    for day in ("2026-12-30", "2026-12-30", "2027-01-03", "2027-01-06", "2027-01-10", "2027-01-13", "2027-01-17", "2027-01-18"):
        monkeypatch.setenv("DAWNSHEET_DATE", day)
        backpage.main()
        made = config.read_json("backpage.json")
        seen.append(made and (made["kind"], made["title"]))
        if made:
            config.write_json("picks.json", [pick(1, "news")])
            build.main()
            with zipfile.ZipFile(data / "paper.epub") as z:
                text = z.read("EPUB/backpage.xhtml").decode()
                assert all(f"EPUB/images/{i}" in z.namelist() for i in made.get("images", []))
            assert {"sudoku": "Hobiger", "puzzle": "Answer", "debate": "Against the motion"}[made["kind"]] in text
    assert seen[0] == seen[1] == ("sudoku", "Technique 1") and seen[-1] is None
    # The second debate fails (no answers left), so a puzzle takes its place.
    assert [s[0] for s in seen[2:7]] == ["puzzle", "debate", "sudoku", "puzzle", "puzzle"] and len(set(seen[2:7])) == 5


def test_every_index_names_the_pages_after_the_articles(monkeypatch, data):
    """Each article ends with "More in this edition". It once left out the GitHub, books and other pages."""
    config.write_json("repo.json", {"name": "a/tool", "tagline": "It helps.", "stars": 5, "language": "Go", "created": "2026",
                                    "license": "MIT", "url": "https://github.com/a/tool", "parts": []})
    config.write_json("books.json", [{"title": "Good Book", "author": "A.", "year": 2020, "genre": "novel", "url": "https://b.example",
                                      "rating": 4.2, "ratings": 100, "about": "x", "why": "y"}])
    monkeypatch.setattr(build, "headline_papers", lambda: {})
    monkeypatch.setattr(build, "_download_image", lambda url: None)
    art = {"html": "<p>" + "word " * 30 + "</p>", "section": "News", "why": "W.", "domain": "a.example", "published": "2026-12-28", "lang": "en"}
    build.build_epub([{**art, "url": f"https://a.example/{n}", "title": f"Story {n}"} for n in "12"], [])
    import zipfile
    epub = zipfile.ZipFile(build.EPUB_OUT)
    for page in ("frontpage", "art_0", "art_1", "nav"):
        text = epub.read(f"EPUB/{page}.xhtml").decode()
        assert "repo.xhtml" in text and "books.xhtml" in text, page
    toc = epub.read("EPUB/toc.ncx").decode()
    assert toc.index("art_1.xhtml") < toc.index("repo.xhtml") < toc.index("books.xhtml")


def test_collections_are_complete():
    assert all(p["question"] and p["answer"] for p in backpage.collection("puzzle"))


def test_essay_gets_both_sides(monkeypatch, data):
    monkeypatch.setenv("DAWNSHEET_DATE", "2026-12-29")
    monkeypatch.setattr(build, "fetch", lambda url, timeout=30: page("Essay", 900))
    monkeypatch.setattr(build, "headline_papers", dict)
    monkeypatch.setattr(build, "ask", lambda system, prompt, schema: {"thesis": "Free <will>", "objection": "But no"})
    config.write_json("picks.json", [pick(1, "news"), pick(2, "ideas")])
    build.main()
    with zipfile.ZipFile(data / "paper.epub") as z:
        news, essay = (z.read(f"EPUB/art_{i}.xhtml").decode() for i in (0, 1))
    assert "Both sides" in essay and "strongest objection.</b> But no" in essay and "Both sides" not in news
    monkeypatch.setattr(build, "ask", lambda *a: 1 / 0)
    assert build.main() == 0   # the essay comes without it


@pytest.fixture
def morning(monkeypatch, data):
    """at(hour, minute) runs the morning job on 28 Dec and returns the messages it sends."""
    monkeypatch.setenv("TELEGRAM_USER_ID", "7")
    monkeypatch.setitem(config.CFG, "handoff_dir", str(data))
    monkeypatch.setitem(config.CFG, "send_file", True)
    sent = []
    monkeypatch.setattr(report, "call", lambda method, **p: sent.append(p))

    def at(hour, minute):
        sent.clear()
        report.main(datetime(2026, 12, 28, hour, minute, tzinfo=pause.ZONE))
        assert all(p["chat_id"] == 7 and p["disable_notification"] for p in sent)
        at.files = [p["files"]["document"] for p in sent if "files" in p]
        return [p["text"] for p in sent if "text" in p]
    return at


def ran(data, failed=None, last="build", ended="05:36", articles=10, notes=()):
    """The files of a run on 28 Dec, with the paper handed over but not yet in the library."""
    time_of = "2026-12-28T{}:00+00:00".format
    config.write_json("run.json", {"date": "2026-12-28", "started": time_of("05:30"), "ended": ended and time_of(ended),
                                   "last": last, "failed": failed or {}})
    config.write_json("paper.json", {"articles": articles, "minutes": 66, "notes": list(notes)})
    for name in ("morning-paper.epub", "paper.epub"):
        (data / name).write_bytes(b"today")


def test_morning_message_waits_for_the_library(monkeypatch, data, morning):
    library = {"sha256": "yesterday"}
    (data / "cred").mkdir()
    monkeypatch.setenv("STATE_FOLDER", str(data / "cred"))
    monkeypatch.setitem(config.CFG, "pickup_file", "$STATE_FOLDER/paper.json")
    state = data / "cred/paper.json"
    state.write_text(json.dumps(library))
    ran(data, ended=None, last="curate")
    assert morning(5, 33) == []           # still being made
    ran(data, notes=["Gaming has nothing good enough today."], failed={"repo": "HTTP 500"})
    assert morning(5, 39) == []           # made, not in the library yet
    state.write_text(json.dumps({"sha256": report.hashlib.sha256(b"today").hexdigest(), "refused": True}))
    assert morning(5, 42) == []           # the library refused it
    state.write_text(json.dumps({"sha256": report.hashlib.sha256(b"today").hexdigest()}))
    text, = morning(5, 45)
    assert text.startswith("Your paper is ready.") and "66 minutes" in text
    assert "Gaming has nothing" in text and "The GitHub page failed: HTTP 500" in text
    assert morning.files == [("The Morning Paper 2026-12-28.epub", b"today", "application/epub+zip")]
    assert morning(5, 48) == [] and morning.files == []   # once a day


def test_morning_message_when_something_is_wrong(monkeypatch, data, morning):
    monkeypatch.setattr(report, "in_library", lambda: True)
    ran(data, articles=1)
    assert "thin: 1 of 8 articles" in morning(5, 39)[0]
    for case, when, text in ((dict(failed={"curate": "usage limit reached"}, last="curate"), (5, 45), "The reason: usage limit reached"),
                             (dict(ended=None, last="curate"), (6, 30), "stopped halfway, after this step: Choosing the articles")):
        config.write_json("report.json", {})
        ran(data, **case)
        assert text in morning(*when)[0] and morning.files == []
    config.write_json("report.json", {})
    ran(data)
    monkeypatch.setattr(report, "in_library", lambda: False)
    assert morning(6, 27) == [] and "did not reach your library" in morning(6, 30)[0] and morning.files == []
    config.write_json("report.json", {})
    config.write_json("run.json", {"date": "2026-12-27"})
    pause.pause(datetime(2026, 12, 27, 12, tzinfo=pause.ZONE), 1)
    assert morning(6, 30) == []           # paused: nothing to say
    pause.resume()
    assert morning(6, 27) == [] and "did not start" in morning(6, 30)[0]


def test_morning_message_is_sent_again_if_telegram_fails(monkeypatch, data, morning):
    monkeypatch.setattr(report, "in_library", lambda: True)
    ran(data)
    works = report.call
    monkeypatch.setattr(report, "call", lambda *a, **k: (_ for _ in ()).throw(inbox.TelegramError("down")))
    with pytest.raises(inbox.TelegramError):
        morning(5, 39)
    monkeypatch.setattr(report, "call", works)
    assert len(morning(5, 42)) == 1


def test_only_the_file_is_sent_again_if_the_upload_fails(monkeypatch, data, morning):
    monkeypatch.setattr(report, "in_library", lambda: True)
    ran(data)
    works, texts = report.call, []

    def no_upload(method, **p):
        if method == "sendDocument":
            raise inbox.TelegramError("down")
        texts.append(p["text"])
    monkeypatch.setattr(report, "call", no_upload)
    with pytest.raises(inbox.TelegramError):
        morning(5, 39)
    assert len(texts) == 1
    monkeypatch.setattr(report, "call", works)
    assert morning(5, 42) == [] and len(morning.files) == 1


def test_a_file_travels_as_a_form(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "x")
    seen = []

    class Answer:
        def json(self):
            return {"ok": True, "result": 1}
    monkeypatch.setattr(inbox.requests, "post", lambda url, **k: seen.append(k) or Answer())
    inbox.call("sendMessage", text="hi")
    inbox.call("sendDocument", files={"document": ("a.epub", b"1")}, chat_id=7)
    assert seen[0]["json"] == {"text": "hi"} and "files" not in seen[0]
    assert seen[1]["data"] == {"chat_id": 7} and seen[1]["files"] and "json" not in seen[1]


@pytest.mark.parametrize("curate, ends, wanted", [
    ("raise SystemExit('nothing was picked')", 1, {"curate": "nothing was picked", "repo": None}),
    ("pass", 0, {"repo": "HTTP 500"})])
def test_daily_script_remembers_each_step(tmp_path, curate, ends, wanted):
    """The real daily.sh and report.py, with steps that do nothing."""
    (tmp_path / "scripts").mkdir()
    (tmp_path / ".venv/bin").mkdir(parents=True)
    (tmp_path / ".venv/bin/python").symlink_to(sys.executable)
    for name in ("learn", "interests", "curate", "repo", "local", "backpage", "books", "build", "pause"):
        (tmp_path / f"scripts/{name}.py").write_text("print('hello')")
    (tmp_path / "scripts/pause.py").write_text((ROOT / "scripts/pause.py").read_text())
    (tmp_path / "scripts/curate.py").write_text(curate)
    (tmp_path / "scripts/repo.py").write_text("raise RuntimeError('HTTP 500')")
    for name in ("daily.sh", "report.py", "config.py", "inbox.py", "engine.py", "usage.py", "claude.py", "gemini.py", "claude_api.py",
                 "openai_api.py", "answer.py"):
        (tmp_path / "scripts" / name).write_bytes((ROOT / "scripts" / name).read_bytes())
    (tmp_path / "mix.json").write_text((ROOT / "mix.json").read_text())
    (tmp_path / "config.json").write_text(json.dumps({"data_dir": str(tmp_path / "data")}))
    r = subprocess.run(["sh", str(tmp_path / "scripts/daily.sh")], capture_output=True, text=True, env={
        "PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "RETRY_WAIT": "0", "PYTHONPATH": ":".join(p for p in sys.path if "site-packages" in p)})
    assert r.returncode == ends, r.stderr
    run = json.loads((tmp_path / "data/run.json").read_text())
    assert run["ended"] and run["last"] == ("build" if ends == 0 else "curate")
    assert run["failed"] == {k: v for k, v in wanted.items() if v}, r.stdout
    assert "hello" in r.stdout and "not saved" not in r.stdout


def test_gemini_is_given_up_after_two_failures_in_a_day(monkeypatch, data):
    asked = []

    def broken(*a):
        asked.append(1)
        raise RuntimeError("no answer")
    monkeypatch.setattr(engine.gemini, "ask", broken)
    monkeypatch.setattr(engine.claude, "ask", lambda *a: {"by": "claude"})
    engine.choose("gemini")
    for _ in range(5):
        assert engine.ask("s", "p", {}) == {"by": "claude"}
    assert len(asked) == 2 and config.read_json("used.json")["failed"] == "no answer"
    monkeypatch.setitem(config.CFG, "engines", ["gemini"])   # Claude is not allowed: keep asking Gemini
    with pytest.raises(RuntimeError, match="no answer"):
        engine.ask("s", "p", {})
    assert len(asked) == 3
    monkeypatch.setitem(config.CFG, "engines", ["claude", "gemini"])
    monkeypatch.setenv("DAWNSHEET_DATE", "2026-12-29")      # a new day, a new chance
    monkeypatch.setattr(engine.gemini, "ask", lambda *a: {"by": "gemini"})
    assert engine.ask("s", "p", {}) == {"by": "gemini"} and config.read_json("used.json")["failed"] is None
    monkeypatch.setattr(engine.gemini, "ask", broken)
    engine.ask("s", "p", {})
    monkeypatch.setattr(engine.gemini, "ask", lambda *a: {"by": "gemini"})
    engine.ask("s", "p", {})   # one failure is still told, also when a later question went well
    assert config.read_json("used.json")["failed"] == "no answer"


def test_reader_without_claude_never_uses_it(monkeypatch, data):
    def never(*a):
        raise AssertionError("Claude was used")

    def broken(*a):
        raise RuntimeError("weekly limit")
    monkeypatch.setitem(engine.CFG, "engines", ["gemini"])
    monkeypatch.setattr(claude, "ask", never)
    monkeypatch.setattr(gemini, "ask", broken)
    config.write_json("engine.json", {"engine": "claude"})     # even a stray choice does not count
    engine.choose("claude")
    with pytest.raises(RuntimeError, match="weekly limit"):
        engine.ask("s", "p", {})
    text = inbox.command("/status")
    assert "weekly limit" in text and "Claude" not in text


def test_first_profile_comes_from_books_once(monkeypatch, data, tmp_path):
    seen = []

    def ask(system, prompt, schema):
        seen.append(prompt)
        return {"summary": "A first guess.", "more": [{"topic": "village life", "why": "two books"}],
                "less": [{"topic": "x", "why": "y"}], "sources": ["z"], "requests": ["w"]}
    monkeypatch.setattr(first_profile, "ask", ask)
    (tmp_path / "library.json").write_text(json.dumps([{"title": "Middlemarch", "authors": ["George Eliot"], "read": True, "path": "C:/x"}]))
    first_profile.main(str(tmp_path / "library.json"))
    assert "Middlemarch" in seen[0] and "C:/x" not in seen[0]
    assert config.read_json("suggested.json")["Middlemarch"] > time.time()     # never suggested on the books page
    assert curate.taste() == {"wants more": ["village life"], "wants less": [], "likes these sites": [], "standing wishes": []}
    with pytest.raises(SystemExit):
        first_profile.main(str(tmp_path / "library.json"))


@pytest.mark.parametrize("html, lang", [('<html class="a" lang="pt-PT">', "pt"), ("<html>", "en"), ("<html lang='en'>", "en"),
                                        ("<html>" + "não é uma casa " * 5, "pt")])
def test_article_language(html, lang):
    assert build.page_language(html) == lang


def picture(colour, size=(1600, 900), split=0.5):
    from io import BytesIO
    from PIL import Image
    im = Image.new("RGB", size, colour)
    im.paste("white", (0, 0, int(size[0] * split), size[1]))
    buf = BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def test_pictures_of_the_article_only(monkeypatch):
    web_pictures = {"https://a.example/lead.png": picture("red"), "https://a.example/lead-small.png": picture("red", (800, 450)),
                    "https://a.example/inside.png": picture("blue", split=0.2), "https://a.example/icon.png": picture("blue", (90, 90)),
                    "https://a.example/other-story.png": picture("green", split=0.8), "https://a.example/bad.png": b"no picture"}
    monkeypatch.setattr(pictures, "fetch", lambda url, timeout=0: web_pictures[url])
    book = pictures.epub.EpubBook()
    words = "<p>" + "word " * 30 + "</p>"
    html = ("<html><body>" + words + "".join(f'<img src="/{n}.png" alt="A &quot;{n}&quot;"/>' for n in ("lead-small", "inside", "icon", "bad"))
            + words + '<p>Read more</p><img src="/other-story.png"/></body></html>')
    art = {"url": "https://a.example/story", "title": "It's \"here\"", "image": "https://a.example/lead.png", "html": html}
    text, used = pictures.place(book, 3, art, 0)
    names = [i.file_name for i in book.get_items()]
    assert names == ["images/art_3_1.jpg", "images/art_3_2.jpg"]      # the lead and the one inside, each once
    assert text.count("<img") == 2 and "a.example" not in text and text.count("word") == 60
    assert used == sum(len(i.content) for i in book.get_items())
    from io import BytesIO
    im = pictures.Image.open(BytesIO(next(iter(book.get_items())).content))
    assert im.width <= 1100 and im.getpixel((im.width - 5, 5))[0] > 200 > 60 > im.getpixel((im.width - 5, 5))[1]     # still red
    none, same = pictures.place(pictures.epub.EpubBook(), 4, art, pictures.PER_PAPER)
    assert "<img" not in none and same == pictures.PER_PAPER and none.count("word") == 60


def test_pictures_never_cost_the_paper(monkeypatch, data):
    crops = {"https://a.example/1200x675/p0kx81bc.jpg": picture("red"), "https://a.example/uploads/a-long-name-1024x683.jpg": picture("blue"),
             "https://a.example/480x270/p0kx81bc.jpg": picture("green", split=0.9), "https://a.example/uploads/a-long-name.jpg": picture("navy", split=0.1)}
    monkeypatch.setattr(pictures, "fetch", lambda url, timeout=0: crops[url])
    html = ('<html><body><img src="http://[bad/x.jpg"/>' + "".join(f'<img src="{u}"/>' for u in crops) + "<p>" + "word " * 30 + "</p></body></html>")
    art = {"url": "https://a.example/s", "title": "T", "image": "http://[bad/x.jpg", "html": html}
    book = pictures.epub.EpubBook()
    pictures.place(book, 0, art, 0)
    assert pictures.file_name("https://a.example/12/site-53-600x315.jpeg") == pictures.file_name("https://a.example/12/site-53-1024x720.jpeg")
    assert pictures.file_name("https://a.example/one/image.jpg") != pictures.file_name("https://a.example/two/image.jpg")
    assert len(list(book.get_items())) == 2          # another crop of the same file is not printed again

    def broken(*a):
        raise RuntimeError("anything")
    monkeypatch.setitem(build.CFG, "pictures", True)
    monkeypatch.setattr(pictures, "place", broken)
    monkeypatch.setattr(build, "_download_image", lambda url: None)
    monkeypatch.setattr(build, "headline_papers", lambda: {})
    build.build_epub([{**art, "section": "Art", "why": "W.", "domain": "a.example", "published": "2026-12-28", "lang": "en", "words": 30}], [])
    import zipfile
    text = zipfile.ZipFile(build.EPUB_OUT).read("EPUB/art_0.xhtml").decode()
    assert "word word" in text and "<img" not in text


def test_optional_section_is_left_out_quietly(monkeypatch, data):
    mix = small_paper(monkeypatch, {"1": 600, "2": 600, "3": 600, "4": 600, "5": 600})
    mix["sections"].insert(1, {"id": "chess", "title": "Chess", "count": 1, "optional": True, "brief": "Chess news. Rarely."})
    for m in (inbox, report):
        monkeypatch.setattr(m, "load_mix", lambda: mix, raising=False)
    monkeypatch.setenv("DAWNSHEET_DATE", "2027-01-04")      # a Monday
    daily = [pick(1, "news"), pick(2, "a"), pick(3, "b"), pick(4, "surprise")]
    config.write_json("picks.json", daily)
    articles, notes = build.collect()
    assert len(articles) == 4 and notes == []
    config.write_json("picks.json", daily[:1] + daily[2:] + [pick(5, "chess")])
    articles, notes = build.collect()        # and it is never a stand-in either
    assert [a["section"] for a in articles] == ["News", "Chess", "B", "Surprise"]
    assert notes == ["A has nothing good enough today."]
    config.write_json("paper.json", {"articles": 4, "minutes": 9, "notes": []})
    config.write_json("run.json", {"failed": {}})
    assert report.ready().splitlines()[1].startswith("4 articles")


def test_optional_section_does_not_repeat_its_news(monkeypatch, data):
    asked = []
    chess = {"id": "chess", "title": "Chess", "count": 1, "optional": True, "brief": "Chess news."}
    news = {"id": "news", "title": "News", "count": 1, "brief": "News."}
    config.write_json("editions.json", [{"date": "2026-12-20", "section": "Chess", "title": "Sindarov is champion"}, {"date": "2026-12-27", "section": "News", "title": "Old news"}])

    def ask(system, prompt, schema):
        asked.append((prompt, schema))
        return {"chess": [], "news": [{"id": 2, "why": "w", "event": "e"}]}
    monkeypatch.setattr(curate, "ask", ask)
    offered = [{"id": 1, "section": "chess", "title": "Round 3", "url": "https://c.example/1", "summary": "", "time": None},
               {"id": 2, "section": "news", "title": "N", "url": "https://n.example/2", "summary": "", "time": None}]
    assert [p["section"] for p in curate.choose([news, chess], offered, {"books": [], "github": {}}, {})] == ["news"]
    assert len(asked) == 1                   # an empty answer is accepted at once
    prompt, schema = asked[0]
    assert "(rank 1, at most, and usually none: may stay empty)\nChess news. Already printed, so leave out what is about the same news: Sindarov is champion." in prompt
    assert "- Old news\n" in prompt and "- Sindarov" not in prompt and schema["properties"]["chess"]["minItems"] == 0


@pytest.mark.parametrize("zone, day", [("Pacific/Auckland", "TUESDAY, DECEMBER 29, 2026"), ("America/Los_Angeles", "MONDAY, DECEMBER 28, 2026")])
def test_the_date_follows_the_readers_time_zone(monkeypatch, zone, day):
    """The server may run in UTC while it is already tomorrow for the reader."""
    monkeypatch.delenv("DAWNSHEET_DATE")

    class Noon(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 28, 12, tzinfo=timezone.utc).astimezone(tz)
    monkeypatch.setattr(config, "datetime", Noon)
    monkeypatch.setattr(config, "ZONE", ZoneInfo(zone))
    assert build.dateline() == day


def test_the_file_is_only_sent_when_asked(monkeypatch, data, morning):
    monkeypatch.setitem(config.CFG, "send_file", False)
    ran(data)
    assert len(morning(5, 39)) == 1 and morning.files == []


def test_the_local_page_is_about_the_place_in_the_mix(monkeypatch):
    prompts = []
    monkeypatch.setattr(local, "ask", lambda system, prompt, schema: prompts.append(system + prompt))
    local.write({"area": "Porto", "wishes": "No football."}, [], [])
    assert "culture page about Porto" in prompts[0] and "No football." in prompts[0]


@pytest.mark.parametrize("name", ["mix.json", "examples/mix.weekdays.json"])
def test_shipped_mixes_are_sound(monkeypatch, name):
    monkeypatch.setitem(config.CFG, "mix_file", str(ROOT / name))
    mix = config.load_mix()
    assert len({s["id"] for s in mix["sections"]}) == len(mix["sections"])
    assert all(s["feeds"] and s["brief"] and s["max_age_days"] for s in mix["sections"])
    assert any(s.get("stand_in") for s in mix["sections"])
    assert not any(f["on"] for f in mix.get("headlines", {}).get("feeds", []))     # other papers' headlines are off by default


# --- Without AI -------------------------------------------------------------------------------------------------

def test_without_ai_the_feeds_take_turns(monkeypatch, data):
    monkeypatch.setitem(config.CFG, "engines", [])
    monkeypatch.setitem(config.CFG, "mix_file", str(ROOT / "mix.json"))
    now = time.time()

    def read_feed(url):
        if "globalvoices" in url:   # the busy one
            return [{"url": f"https://gv.example/{i}", "title": f"GV {i}", "summary": "word " * 80, "time": now - i} for i in range(20)]
        return [{"url": url + "#1", "title": "One", "summary": "Short.", "time": now - 5000}] if "politics" in url else []
    monkeypatch.setattr(curate, "read_feed", read_feed)
    monkeypatch.setattr(curate, "ask", lambda *a: 1 / 0)
    curate.main()
    news = [p for p in config.read_json("picks.json") if p["section"] == "news"]
    assert [p["title"] for p in news[:3]] == ["GV 0", "One", "GV 1"]
    assert news[1]["why"] == "Short." and news[0]["why"].endswith("word…") and len(news[0]["why"]) <= 201


def test_without_ai_nothing_asks_for_it(monkeypatch, data):
    monkeypatch.setitem(config.CFG, "engines", [])
    for module in (backpage, books, build, curate, learn, local, repo):
        monkeypatch.setattr(module, "ask", lambda *a: 1 / 0)
    (data / "inbox.jsonl").write_text(json.dumps({"id": 5, "time": 1, "text": "less crypto"}) + "\n")
    monkeypatch.setenv("DAWNSHEET_DATE", "2027-01-01")   # a Friday, with a local page in the example
    assert not any(s.get("optional") for s in config.sections())
    for module in (learn, repo, local, books):
        module.main()
    assert inbox.waiting(), "messages wait until there is an AI"
    kinds = set()
    for day in range(6, 20):
        monkeypatch.setenv("DAWNSHEET_DATE", f"2027-01-{day:02}")
        backpage.main()
        kinds.add((config.read_json("backpage.json") or {}).get("kind"))
    assert kinds == {None, "puzzle"}
    monkeypatch.setattr(build, "fetch", lambda url, timeout=30: page("Story", 900))
    config.write_json("picks.json", [{**pick(1, "news"), "why": ""}])
    assert build.main() == 0
    with zipfile.ZipFile(data / "paper.epub") as z:
        assert "<em></em>" not in z.read("EPUB/art_0.xhtml").decode()
    assert "without AI" in inbox.command("/status") and "/model" not in inbox.command("/help")


# --- With an API key ---------------------------------------------------------------------------------------------

@pytest.fixture
def ai(monkeypatch):
    """A pretend AI on this computer. It keeps the questions, and gives the answers in turn."""
    from http.server import BaseHTTPRequestHandler, HTTPServer
    import threading
    asked, answers = [], []

    class Pretend(BaseHTTPRequestHandler):
        def do_POST(self):
            asked.append((self.path, dict(self.headers), json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            status, kind, body = answers.pop(0)
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass
    server = HTTPServer(("127.0.0.1", 0), Pretend)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    yield f"http://127.0.0.1:{server.server_port}", asked, answers
    server.shutdown()
    server.server_close()


SHAPE = {"type": "object", "required": ["picks"], "properties": {"picks": {"type": "array", "minItems": 1, "items": {
    "type": "object", "required": ["id"], "properties": {"id": {"type": "integer"}}}}}}


def chat(text, finish="stop"):
    return 200, "application/json", json.dumps({"choices": [{"message": {"content": text}, "finish_reason": finish}],
                                                "usage": {"prompt_tokens": 70, "completion_tokens": 5}}).encode()


def test_any_provider_with_a_key(monkeypatch, data, ai):
    url, asked, answers = ai
    monkeypatch.setitem(config.CFG, "engines", ["api"])
    with pytest.raises(RuntimeError, match="api_url"):
        engine.ask("s", "p", SHAPE)
    monkeypatch.setitem(config.CFG, "api_url", url + "/v1/")
    monkeypatch.setitem(config.CFG, "api_model", "small-model")
    monkeypatch.setenv("AI_API_KEY", "geheim")
    monkeypatch.setattr(sys, "argv", ["scripts/curate.py"])
    answers.append(chat('{"picks": [{"id": 3}]}'))
    assert engine.ask("Be brief.", "question", SHAPE) == {"picks": [{"id": 3}]}
    path, headers, body = asked[0]
    assert path == "/v1/chat/completions" and headers["Authorization"] == "Bearer geheim" and body["model"] == "small-model"
    assert "tools" not in body and body["response_format"]["json_schema"]["schema"] == SHAPE
    assert "75 tokens in 1 request" in inbox.command("/status")
    # A program that does not know the setting is asked again without it, and may wrap its answer.
    answers += [(400, "text/plain", b"unknown field"), chat('```json\n{"picks": [{"id": 4}]}\n```')]
    assert engine.ask("s", "p", SHAPE) == {"picks": [{"id": 4}]} and "response_format" not in asked[2][2]
    for wrong, why in ((chat("Sure! Here you go"), "form"), (chat('{"picks": []}'), "0 items"), (chat('{"picks": [{"id": "3"}]}'), "integer"),
                       (chat('{"picks": [', "length"), "cut off"), ((302, "text/plain", b""), "302")):
        answers.append(wrong)
        with pytest.raises(RuntimeError, match=why):
            engine.ask("s", "p", SHAPE)
    answers.append((401, "text/plain", b"wrong key: geheim"))
    with pytest.raises(RuntimeError) as e:
        engine.ask("s", "p", SHAPE)
    assert "401" in str(e.value) and "geheim" not in str(e.value) + (data / "used.json").read_text()


def claude_stream(text, stop="end_turn"):
    usage_ = {"input_tokens": 100, "output_tokens": 1, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}
    events = [{"type": "message_start", "message": {"id": "m", "type": "message", "role": "assistant", "model": "x", "content": [],
                                                    "stop_reason": None, "stop_sequence": None, "usage": usage_}},
              {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
              {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": text}},
              {"type": "content_block_stop", "index": 0},
              {"type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None}, "usage": {"output_tokens": 20}},
              {"type": "message_stop"}]
    return 200, "text/event-stream", "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events).encode()


def test_claude_with_a_key(monkeypatch, data, ai):
    url, asked, answers = ai
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ANTHROPIC_BASE_URL", url)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "geheim")
    monkeypatch.setitem(config.CFG, "engines", ["claude-api"])
    monkeypatch.setattr(sys, "argv", ["scripts/curate.py"])
    answers.append(claude_stream('{"picks": [{"id": 3}]}'))
    assert engine.ask("s", "p", SHAPE) == {"picks": [{"id": 3}]}
    path, headers, body = asked[0]
    schema = body["output_config"]["format"]["schema"]
    assert "tools" not in body and schema["additionalProperties"] is False and "minItems" not in json.dumps(schema)
    assert schema["properties"]["picks"]["items"]["additionalProperties"] is False and "minItems" in json.dumps(SHAPE)
    assert "120 tokens in 1 request" in inbox.command("/status")
    answers += [claude_stream('{"picks": [', "max_tokens"), claude_stream('{"picks": []}'),
                (401, "application/json", b'{"type": "error", "error": {"type": "authentication_error", "message": "invalid key"}}')]
    for why in ("max_tokens", "0 items", "401"):
        with pytest.raises(RuntimeError, match=why):
            engine.ask("s", "p", SHAPE)


def test_every_question_can_be_put_to_claudes_api():
    """The API refuses a schema with words it does not know. These are all that the paper uses."""
    def words(schema):
        found = set(schema)
        for part in list(schema.get("properties", {}).values()) + ([schema["items"]] if "items" in schema else []):
            found |= words(part)
        return found
    assert words(claude_api.strict(learn.SCHEMA)) <= {"type", "required", "properties", "items", "enum", "additionalProperties"}


def test_the_next_ai_takes_over(monkeypatch, data, morning):
    monkeypatch.setitem(config.CFG, "engines", ["api", "claude"])
    monkeypatch.setattr(openai_api, "ask", lambda *a: 1 / 0)
    monkeypatch.setattr(claude, "ask", lambda *a: {"by": "claude"})
    assert engine.ask("s", "p", {}) == {"by": "claude"}
    assert "Claude took over" in engine.describe()
    monkeypatch.setattr(openai_api, "ask", lambda *a: {"by": "api"})
    assert engine.ask("s", "p", {}) == {"by": "api"}
    assert "Claude took over" in engine.describe()     # also when a later question went well


# --- The download page -------------------------------------------------------------------------------------------

@pytest.fixture
def site(monkeypatch, data):
    import threading
    monkeypatch.setattr(serve, "WRONG_WAIT", 0)
    server = serve.ThreadingHTTPServer(("127.0.0.1", 0), serve.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    session = __import__("requests").Session()
    session.trust_env = False
    yield lambda path, method="GET": session.request(method, f"http://127.0.0.1:{server.server_port}{path}", timeout=5)
    server.shutdown()
    server.server_close()


def test_download_page(site, data, monkeypatch, capsys):
    monkeypatch.setitem(config.CFG, "paper_title", "Tom & Ana's \"Paper\" é")
    secret = serve.code()
    assert len(secret) == 8 and serve.code() == secret and (data / "page_code.txt").stat().st_mode & 0o077 == 0
    assert "no paper yet" in site(f"/{secret}").text and site(f"/{secret}/x.epub").status_code == 404
    (data / "paper.epub").write_bytes(b"PK the paper")
    config.write_json("editions.json", [{"date": "2026-12-28", "section": "World", "title": "A <b>story</b>", "url": "u"},
                                        {"date": "2026-12-27", "section": "World", "title": "Older", "url": "v"}])
    config.write_json("paper.json", {"articles": 1, "minutes": 9, "notes": []})
    text = site(f"/{secret}/").text
    assert "Monday 28 December 2026" in text and "A &lt;b&gt;story" in text and "Older" not in text and "not ready" not in text
    assert "Tom &amp; Ana" in text and "<script" not in text
    link = re.search(r"class='get' href='([^']+)'", text).group(1)
    got = site(link)
    assert got.content == b"PK the paper" and got.headers["Content-Type"] == "application/epub+zip"
    assert got.headers["Content-Disposition"] == 'attachment; filename="Tom Anas Paper 2026-12-28.epub"'
    head = site(link, "HEAD")
    assert head.status_code == 200 and head.headers["Content-Length"] == "12" and not head.content
    monkeypatch.setenv("DAWNSHEET_DATE", "2026-12-29")
    assert "not ready yet" in site(f"/{secret}").text
    assert secret not in capsys.readouterr().out


@pytest.mark.parametrize("path", ["/", "/paper.epub", "/wrongone", "/wrongone/paper.epub", "/%ff", "/../page_code.txt", "/{}/page_code.txt",
                                  "/{}/../../inbox.jsonl", "/{}/a/b.epub", "/{}x"])
def test_download_page_gives_nothing_else(site, data, path):
    (data / "paper.epub").write_bytes(b"PK")
    config.write_json("editions.json", [{"date": "2026-12-28", "section": "World", "title": "Secret taste", "url": "u"}])
    r = site(path.format(serve.code()))
    assert r.status_code == 404 and r.text == "Not found\n"


def test_link_can_be_set(monkeypatch, data):
    monkeypatch.setitem(config.CFG, "page_url", "https://paper.example/")
    assert serve.link() == f"https://paper.example/{serve.code()}"


# --- run.py and the settings ------------------------------------------------------------------------------------

@pytest.mark.parametrize("run_day, clock, wanted", [
    (None, "03:00", True), ("2026-12-28", "05:29", False), ("2026-12-28", "05:30", True), ("2026-12-28", "11:29", True),
    ("2026-12-28", "11:30", False), ("2026-12-29", "06:00", False)])
def test_when_a_paper_is_made(data, run_day, clock, wanted):
    """At once at the very first start, then once a day, also a few hours late."""
    if run_day:
        config.write_json("run.json", {"date": run_day})
    assert run.paper_due(datetime.fromisoformat(f"2026-12-29T{clock}")) is wanted


def test_relative_paths_count_from_the_settings_file(tmp_path):
    (tmp_path / "config.json").write_text('{"mix_file": "mix.json", "data_dir": "papers", "fonts_dir": "/usr/fonts"}')
    cfg = config.load(tmp_path / "config.json")
    assert cfg["mix_file"] == str(tmp_path / "mix.json") and cfg["data_dir"] == str(tmp_path / "papers")
    assert cfg["fonts_dir"] == "/usr/fonts" and cfg["handoff_dir"] == ""


def test_the_docker_settings_exist():
    assert set(json.loads((ROOT / "docker/config.json").read_text())) <= set(config.DEFAULTS)


def test_links_in_the_documentation_exist():
    for page_ in [*ROOT.glob("*.md"), *(ROOT / "docs").glob("*.md"), *(ROOT / "examples").rglob("*.md")]:
        for target in re.findall(r"""(?:\]\(|src="|srcset="|href=")([^)"#\s]+)""", page_.read_text()):
            assert "://" in target or (page_.parent / target).exists(), f"{page_.name}: {target}"


def test_the_sample_paper(tmp_path):
    r = subprocess.run([sys.executable, "-W", "ignore", str(ROOT / "tools/sample_paper.py"), str(tmp_path)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    with zipfile.ZipFile(tmp_path / "paper.epub") as z:
        assert {"EPUB/art_3.xhtml", "EPUB/backpage.xhtml", "EPUB/images/art_0_1.jpg"} <= set(z.namelist())
