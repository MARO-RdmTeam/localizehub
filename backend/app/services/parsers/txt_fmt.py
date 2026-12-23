from __future__ import annotations

from .base import ExtractedString, ParseError, ensure_unique_keys, value_looks_translatable


def parse(content: str) -> list:
    if not content.strip():
        raise ParseError("Text file is empty")
    lines = content.splitlines()
    out: list[ExtractedString] = []
    for i, line in enumerate(lines):
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("#") or stripped.startswith("//"):
            # Comments are kept in the file but are not translatable strings.
            continue
        out.append(
            ExtractedString(
                key=f"line_{i + 1}",
                locator={"line": i},
                source_text=line,
                context=f"Line {i + 1}",
                is_translatable=value_looks_translatable(line),
            )
        )
    if not out:
        raise ParseError("No translatable text lines were found")
    return ensure_unique_keys(out)


def serialize(content: str, translations: dict[str, str]) -> str:
    lines = content.splitlines()
    trailing_newline = content.endswith(("\n", "\r\n"))
    for s in parse(content):
        tr = translations.get(s.locator_key)
        if tr is None:
            continue
        idx = s.locator["line"]
        if 0 <= idx < len(lines):
            lines[idx] = tr
    result = "\n".join(lines)
    if trailing_newline or not result.endswith("\n"):
        result += "\n"
    return result
