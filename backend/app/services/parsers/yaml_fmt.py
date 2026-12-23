from __future__ import annotations

import yaml

from .base import ParseError, ensure_unique_keys
from .tree import apply_tree, flatten_tree


def parse(content: str) -> list:
    try:
        data = yaml.safe_load(content)
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        where = f" at line {mark.line + 1}, column {mark.column + 1}" if mark else ""
        raise ParseError(f"Invalid YAML{where}: {getattr(exc, 'problem', str(exc))}") from exc
    if data is None:
        raise ParseError("YAML file is empty")
    if not isinstance(data, (dict, list)):
        raise ParseError("YAML root must be a mapping or a sequence")
    return ensure_unique_keys(flatten_tree(data))


def serialize(content: str, translations: dict[str, str]) -> str:
    try:
        data = yaml.safe_load(content)
    except yaml.YAMLError as exc:
        raise ParseError(f"Invalid YAML: {exc}") from exc
    apply_tree(data, translations)
    # PyYAML does not keep comments. Structured data, keys and anchors are kept.
    return yaml.safe_dump(data, allow_unicode=True, sort_keys=False, default_flow_style=False)
