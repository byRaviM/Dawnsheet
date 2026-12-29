"""One question to Claude, answered as JSON, with an Anthropic API key. Billed per use.

The key comes from ANTHROPIC_API_KEY. This is only used if "claude-api" is in the "engines" setting.
The prompt contains text written by strangers, so Claude gets no tools.
"""
import answer
import usage
from config import CFG

MAX_TOKENS = 32_000   # thinking counts too


def strict(schema: dict) -> dict:
    """The schema as this API wants it: no unknown keys, and no counting of items (answer.py does that)."""
    out = {k: v for k, v in schema.items() if k not in ("minItems", "maxItems")}
    if out.get("type") == "object":
        out["additionalProperties"] = False
        out["properties"] = {k: strict(v) for k, v in out.get("properties", {}).items()}
    if "items" in out:
        out["items"] = strict(out["items"])
    return out


def ask(system: str, prompt: str, schema: dict) -> dict:
    import anthropic   # here, so that a paper without it needs no such package
    try:
        with anthropic.Anthropic(timeout=300).messages.stream(
                model=CFG["claude-api_model"], max_tokens=MAX_TOKENS, system=system,
                messages=[{"role": "user", "content": prompt}],
                output_config={"format": {"type": "json_schema", "schema": strict(schema)}}) as stream:
            message = stream.get_final_message()
    except anthropic.APIStatusError as e:
        raise RuntimeError(f"Claude's API refused the question: {e.status_code} {e.message}"[:300]) from None
    except anthropic.AnthropicError as e:   # no connection, or no key
        raise RuntimeError(f"Claude's API gave no answer: {e}"[:300]) from None
    usage.save({"usage": message.usage.model_dump()})
    if message.stop_reason != "end_turn":
        raise RuntimeError(f"Claude's API gave no usable answer: {message.stop_reason}")
    return answer.parse(next((b.text for b in reversed(message.content) if b.type == "text"), ""), schema)
