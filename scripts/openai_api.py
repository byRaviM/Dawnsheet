"""One question to any AI that speaks OpenAI's chat format: most providers, and programs on your own computer.

"api_url" and "api_model" in config.json say which one. The key comes from AI_API_KEY and may be missing
for a local program. This is only used if "api" is in the "engines" setting.
The prompt contains text written by strangers, so the AI gets no tools.
"""
import json
import os

import requests

import answer
import usage
from config import CFG


def ask(system: str, prompt: str, schema: dict) -> dict:
    if not (CFG["api_url"] and CFG["api_model"]):
        raise RuntimeError('set "api_url" and "api_model" in config.json')
    key = os.environ.get("AI_API_KEY")
    # Not every AI is held to the schema, so it is also written out in the question.
    question = {"model": CFG["api_model"], "messages": [
        {"role": "system", "content": f"{system}\n\nAnswer only with JSON that fits this schema:\n{json.dumps(schema)}"},
        {"role": "user", "content": prompt}]}
    form = {"response_format": {"type": "json_schema", "json_schema": {"name": "answer", "schema": schema}}}
    r = post(question | form, key)
    if r.status_code in (400, 422):   # some do not know this setting, or not every word of the schema
        r = post(question, key)
    if r.status_code != 200:
        raise RuntimeError(f"the AI at {CFG['api_url']} answered HTTP {r.status_code}: {hide(r.text, key)}"[:300])
    try:
        told = r.json()
        choice = told["choices"][0]
    except (ValueError, KeyError, IndexError, TypeError):
        raise RuntimeError(f"the AI at {CFG['api_url']} gave an answer in another format") from None
    used = told.get("usage") or {}
    usage.save({"usage": {"input_tokens": used.get("prompt_tokens"), "output_tokens": used.get("completion_tokens")}})
    if choice.get("finish_reason") == "length":
        raise RuntimeError("the AI's answer was cut off; a local model may need a larger context")
    return answer.parse(choice["message"].get("content"), schema)


def post(question: dict, key: "str | None") -> requests.Response:
    try:
        # No redirects: they could carry the question elsewhere.
        return requests.post(CFG["api_url"].rstrip("/") + "/chat/completions", json=question, timeout=600, allow_redirects=False,
                             headers={"Authorization": f"Bearer {key}"} if key else {})
    except requests.RequestException as e:
        raise RuntimeError(f"no answer from the AI at {CFG['api_url']}: {type(e).__name__}") from None


def hide(text: str, key: "str | None") -> str:
    """Some providers repeat a wrong key in their answer."""
    return " ".join((text.replace(key, "[key]") if key else text).split())
