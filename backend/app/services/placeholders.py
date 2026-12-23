"""Placeholder and rich-text tag protection.

Used by the AI translation layer (so markers are never translated) and by the
QA engine (so broken placeholders are detected deterministically).
"""
from __future__ import annotations

import re
from collections import Counter

# Order matters: longer / more specific patterns come first.
_VARIABLE_RE = re.compile(
    r"\{\{[^{}\s]+\}\}"  # {{name}}
    r"|\$\{[^{}\s]+\}"  # ${name}
    r"|\{[^{}\s]*\}"  # {name}, {0}, {}
    r"|%\([A-Za-z_][A-Za-z0-9_]*\)[sdif]"  # %(name)s
    r"|%(?:\d+\$)?[sdif]"  # %s, %1$s, %d
    r"|\\[ntr]"  # escaped \n \t \r tokens inside string tables
)

_TAG_RE = re.compile(
    r"</?[A-Za-z][A-Za-z0-9-]*(?:[^<>]*?)?/?>"  # <b>, </b>, <color=#fff>, <size=20>, <sprite name="x"/>
)

_MARKER_RE = re.compile(r"⟦(\d+)⟧")


def extract_variables(text: str) -> Counter[str]:
    return Counter(m.group(0) for m in _VARIABLE_RE.finditer(text or ""))


def extract_tags(text: str) -> Counter[str]:
    return Counter(m.group(0) for m in _TAG_RE.finditer(text or ""))


def compare_placeholders(source: str, target: str) -> dict:
    """Compare variables and tags between source and target text.

    Returns missing/extra counters as sorted lists (token, count).
    """
    sv, tv = extract_variables(source), extract_variables(target)
    st, tt = extract_tags(source), extract_tags(target)
    return {
        "missing_variables": sorted((sv - tv).elements()),
        "extra_variables": sorted((tv - sv).elements()),
        "missing_tags": sorted((st - tt).elements()),
        "extra_tags": sorted((tt - st).elements()),
    }


def placeholders_preserved(source: str, target: str) -> bool:
    diff = compare_placeholders(source, target)
    return not any(diff.values())


def unbalanced_tags(text: str) -> list[str]:
    """Detect unclosed or mismatched HTML-like tags (simple stack check)."""
    problems: list[str] = []
    stack: list[str] = []
    for m in _TAG_RE.finditer(text or ""):
        raw = m.group(0)
        if raw.endswith("/>"):
            continue
        name_match = re.match(r"<(/?)([A-Za-z][A-Za-z0-9-]*)", raw)
        if not name_match:
            continue
        closing, name = name_match.group(1), name_match.group(2).lower()
        if closing:
            if stack and stack[-1] == name:
                stack.pop()
            elif name in stack:
                problems.append(f"Tag </{name}> is out of order")
                while stack and stack[-1] != name:
                    stack.pop()
                if stack:
                    stack.pop()
            else:
                problems.append(f"Closing tag </{name}> has no opening tag")
        else:
            stack.append(name)
    for name in stack:
        problems.append(f"Tag <{name}> is not closed")
    return problems


def protect(text: str) -> tuple[str, list[str]]:
    """Replace variables and tags with ⟦n⟧ markers.

    Returns the protected text and the ordered list of original tokens.
    """
    tokens: list[str] = []

    def repl(match: re.Match) -> str:
        tokens.append(match.group(0))
        return f"⟦{len(tokens) - 1}⟧"

    combined = re.compile(f"{_VARIABLE_RE.pattern}|{_TAG_RE.pattern}")
    protected = combined.sub(repl, text or "")
    return protected, tokens


def restore(text: str, tokens: list[str]) -> tuple[str, bool]:
    """Restore markers. Returns (text, ok). ok is False if markers were lost,
    duplicated or invented by the model."""
    seen: Counter[int] = Counter()

    def repl(match: re.Match) -> str:
        idx = int(match.group(1))
        seen[idx] += 1
        if 0 <= idx < len(tokens):
            return tokens[idx]
        return match.group(0)

    restored = _MARKER_RE.sub(repl, text or "")
    expected = Counter(range(len(tokens)))
    ok = seen == expected
    return restored, ok
