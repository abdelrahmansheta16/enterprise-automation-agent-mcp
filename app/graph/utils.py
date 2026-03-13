"""Shared utilities for graph nodes."""

from __future__ import annotations

import json
import logging
import re

logger = logging.getLogger(__name__)


def extract_json(text: str, fallback: dict) -> dict:
    """Extract a JSON object from LLM response text.

    Handles common LLM response patterns:
    - Clean JSON (just the object)
    - JSON wrapped in markdown code fences
    - JSON embedded in surrounding text

    Returns the fallback dict if extraction fails.
    """
    if not text or not text.strip():
        logger.warning("Empty LLM response, using fallback")
        return fallback

    text = text.strip()

    # 1. Try direct parse (clean JSON response)
    try:
        result = json.loads(text)
        if isinstance(result, dict):
            return result
    except json.JSONDecodeError:
        pass

    # 2. Strip markdown code fences: ```json ... ``` or ``` ... ```
    fenced = re.search(r"```(?:json)?\s*\n?(.*?)\n?\s*```", text, re.DOTALL)
    if fenced:
        try:
            result = json.loads(fenced.group(1).strip())
            if isinstance(result, dict):
                return result
        except json.JSONDecodeError:
            pass

    # 3. Extract first complete JSON object with brace matching
    start = text.find("{")
    if start >= 0:
        depth = 0
        in_string = False
        escape = False
        for i in range(start, len(text)):
            c = text[i]
            if escape:
                escape = False
                continue
            if c == "\\":
                escape = True
                continue
            if c == '"' and not escape:
                in_string = not in_string
                continue
            if in_string:
                continue
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(text[start : i + 1])
                    except json.JSONDecodeError:
                        break

    logger.warning("Failed to extract JSON from LLM response, using fallback")
    return fallback
