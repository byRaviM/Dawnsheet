"""One question to Gemini, answered as JSON, on the reader's Google AI plan.

Uses Google's Antigravity command-line tool, unmodified, with the reader's own sign-in.
Gemini API keys are billed separately, so none is ever passed on.

The prompt contains text written by strangers, so Gemini gets no tools, in three layers:
the agent below has only "finish", which hands in the answer; every kind of access is denied in
the settings; and an answer that involved any other tool is thrown away. (The program always
adds "manage_task", which can only stop or list commands, and there is nothing to start one.)
"""
import json
import os
import shutil
import subprocess
import tempfile

from config import CFG, DATA_DIR

AGENT = """---
name: editor
description: Answers one question and has no access to anything.
tools: [finish]
excludeDefaultComponents: true
mainAgent: true
subagent: false
commandExecutionPolicy: "off"
---
# System Prompt
"""
SETTINGS = {"useG1Credits": False, "disableSlashCommands": True, "toolPermission": "strict", "permissions": {
    "deny": [f"{kind}(*)" for kind in ("command", "read_file", "write_file", "read_url", "execute_url",
                                       "download_url", "mcp")]}}
PASS_ON = ("PATH", "LANG", "HTTPS_PROXY", "NO_PROXY", "SSL_CERT_FILE")


def home():
    """Holds the sign-in. The program's own notes about past questions are not kept."""
    return DATA_DIR / "gemini"


def ask(system: str, prompt: str, schema: dict) -> dict:
    state = home() / ".gemini/antigravity-cli"
    if not state.exists():
        raise RuntimeError("Gemini is not signed in")
    if len(prompt) > 180_000:   # the program silently cuts a question at about 190,000
        raise RuntimeError(f"the question is too long for Gemini: {len(prompt):,} characters")
    (state / "settings.json").write_text(json.dumps(SETTINGS))
    agents = home() / ".gemini/config/agents"
    shutil.rmtree(home() / ".gemini/config", ignore_errors=True)
    agents.mkdir(parents=True)
    (agents / "editor.md").write_text(AGENT + system + "\n")

    env = {k: os.environ[k] for k in PASS_ON if k in os.environ}
    env |= {"HOME": str(home()), "AGY_CLI_DISABLE_AUTO_UPDATE": "true"}
    cmd = [CFG["gemini_bin"], "--no-server", "--agent", "editor", "--model", CFG["gemini_model"],
           "--input-format", "stream-json", "--output-format", "stream-json", "--json-schema", json.dumps(schema)]
    message = json.dumps({"event": "user", "message": {"content": prompt}}) + "\n"
    try:
        with tempfile.TemporaryDirectory() as empty:
            r = subprocess.run(cmd, input=message, capture_output=True, text=True, env=env, cwd=empty, timeout=300)
    finally:
        for name in ("conversations", "log", "brain", "conversation_summaries.db"):
            path = state / name
            shutil.rmtree(path, ignore_errors=True) if path.is_dir() else path.unlink(missing_ok=True)

    events = []
    for line in r.stdout.splitlines():
        try:
            events.append(json.loads(line))
        except ValueError:
            pass
    used = {e["step_update"].get("tool_name") for e in events
            if e.get("event") == "step_update" and e["step_update"].get("step_type") == "tool"} - {"finish"}
    if used:
        raise RuntimeError(f"Gemini tried to use {', '.join(sorted(map(str, used)))}, so its answer was not used")
    result = next((e["result"] for e in events if e.get("event") == "result"), {})
    if r.returncode or result.get("status") != "SUCCESS" or not isinstance(result.get("structured_output"), dict):
        raise RuntimeError("Gemini gave no answer: " + str(result.get("error") or r.stderr or "no result").strip()[:300])
    return result["structured_output"]
