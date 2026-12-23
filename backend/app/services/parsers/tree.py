"""Shared flatten / apply helpers for JSON-like trees (JSON and YAML)."""
from __future__ import annotations

from .base import ExtractedString, is_translatable_leaf


def flatten_tree(data) -> list[ExtractedString]:
    out: list[ExtractedString] = []

    def walk(node, path: list):
        if isinstance(node, dict):
            for k, v in node.items():
                walk(v, path + [str(k)])
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(v, path + [i])
        elif isinstance(node, str):
            key = ".".join(str(p) for p in path) or "$"
            translatable = is_translatable_leaf(str(path[-1]) if path else "", node)
            out.append(
                ExtractedString(
                    key=key,
                    locator={"path": list(path)},
                    source_text=node,
                    is_translatable=translatable,
                )
            )

    walk(data, [])
    return out


def apply_tree(data, translations: dict[str, str]) -> int:
    """Apply translations (keyed by locator key) to a parsed tree in place."""
    applied = 0
    extracted = flatten_tree(data)
    for s in extracted:
        tr = translations.get(s.locator_key)
        if tr is None:
            continue
        path = s.locator["path"]
        if not path:
            continue
        parent = data
        for p in path[:-1]:
            parent = parent[p]
        parent[path[-1]] = tr
        applied += 1
    return applied
