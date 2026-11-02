from __future__ import annotations

import re


def repair_json_text(text: str) -> str:
    """Best-effort repair of LLM-emitted JSON.

    Handles:
      * Surrounding markdown code fences.
      * Leading/trailing prose.
      * Trailing commas in objects/arrays.
    Does not attempt structural fixes.
    """
    if text is None:
        return ""
    cleaned = text.strip()

    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        cleaned = cleaned[4:].strip() if cleaned.startswith("json") else cleaned

    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        cleaned = cleaned[start : end + 1]

    cleaned = re.sub(r",\s*([}\]])", r"\1", cleaned)
    return cleaned
