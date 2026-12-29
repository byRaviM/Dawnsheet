"""Check an AI's answer against the schema it was given.

The programs of Claude and Gemini do this themselves. An AI reached with an API key may not, so its
answer is checked here before the paper uses it. Only the few schema words the paper needs are known.
"""
import json
import re

TYPES = {"object": dict, "array": list, "string": str, "integer": int}


def problem(schema: dict, value, where: str = "the answer") -> "str | None":
    """What is wrong with the value, or None."""
    kind = schema.get("type")
    if kind and (not isinstance(value, TYPES[kind]) or isinstance(value, bool)):
        return f"{where} is not of type {kind}"
    if "enum" in schema and value not in schema["enum"]:
        return f"{where} is not one of {schema['enum']}"
    if kind == "object":
        for key in schema.get("required", []):
            if key not in value:
                return f"{where} has no {key!r}"
        parts = [(schema["properties"][k], v, f"{where}.{k}") for k, v in value.items() if k in schema.get("properties", {})]
    elif kind == "array":
        if not schema.get("minItems", 0) <= len(value) <= schema.get("maxItems", len(value)):
            return f"{where} has {len(value)} items"
        parts = [(schema.get("items", {}), v, f"{where}[{i}]") for i, v in enumerate(value)]
    else:
        parts = []
    return next((p for p in (problem(*part) for part in parts) if p), None)


def parse(text: str, schema: dict) -> dict:
    """The JSON in an answer, also when the AI wrapped it in a code block."""
    text = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", text or "")
    try:
        value = json.loads(text)
    except ValueError:
        raise RuntimeError("the AI did not answer in the form that was asked") from None
    wrong = problem(schema, value)
    if wrong:
        raise RuntimeError(f"the AI's answer does not fit: {wrong}"[:300])
    return value
