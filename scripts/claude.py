"""One question to Claude, answered as JSON, on the reader's Claude subscription.

Uses `claude -p` signed in with CLAUDE_CODE_OAUTH_TOKEN (from `claude setup-token`).
Settings that would bill an API account or another provider outrank that token, so they are
removed from the environment. If the sign-in ever stops working, the run fails; it cannot
fall back to paid API tokens.

The prompt contains headlines written by strangers, so Claude gets no tools at all here.
"""
import json
import os
import subprocess
import tempfile

import usage
from config import CFG

PAID_OR_OTHER = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_USE_BEDROCK",
                 "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY",
                 "CLAUDE_CODE_SIMPLE")   # SIMPLE is --bare, which ignores the subscription


def ask(system: str, prompt: str, schema: dict) -> dict:
    env = {k: v for k, v in os.environ.items() if k not in PAID_OR_OTHER and k != "GITHUB_TOKEN"}
    cmd = [CFG["claude_bin"], "-p", "--model", CFG["claude_model"], "--system-prompt", system,
           "--tools", "", "--strict-mcp-config", "--safe-mode", "--setting-sources", "",
           "--no-session-persistence", "--output-format", "stream-json", "--verbose",
           "--json-schema", json.dumps(schema)]
    with tempfile.TemporaryDirectory() as empty:
        r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, env=env, cwd=empty, timeout=600)
    answer, windows = {}, {}
    for line in r.stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("type") == "result":
            answer = event
        elif event.get("type") == "rate_limit_event":
            windows = (event.get("rate_limit_info") or {}).get("unifiedWindows") or windows
    usage.save(answer, windows)
    if r.returncode or answer.get("is_error") or "structured_output" not in answer:
        raise RuntimeError("Claude gave no answer: "
                           + str(answer.get("result") or r.stderr or r.stdout[-300:]).strip()[:300])
    return answer["structured_output"]
