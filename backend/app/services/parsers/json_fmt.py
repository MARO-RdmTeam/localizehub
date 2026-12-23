from __future__ import annotations

import json

from .base import ParseError, ensure_unique_keys
from .tree import apply_tree, flatten_tree


def parse(content: str) -> list:
    try:
        data = json.loads(content)
    except json.JSONDecodeError as exc:
        raise ParseError(f"Invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}") from exc
    if not isinstance(data, (dict, list)):
        raise ParseError("JSON root must be an object or an array of localization entries")
    return ensure_unique_keys(flatten_tree(data))


def serialize(content: str, translations: dict[str, str]) -> str:
    try:
        data = json.loads(content)
    except json.JSONDecodeError as exc:
        raise ParseError(f"Invalid JSON: {exc.msg}") from exc
    apply_tree(data, translations)
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"
