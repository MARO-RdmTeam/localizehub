from __future__ import annotations

import csv
import io

from .base import ExtractedString, ParseError, ensure_unique_keys, is_translatable_leaf

KEY_HEADERS = {"key", "id", "name", "string_id", "identifier", "path", "token", "stringid", "keys"}
TEXT_HEADERS = {
    "text", "source", "string", "value", "translation", "source_text", "sourcetext", "str",
    "label", "en", "english", "message", "content",
}


def _detect_delimiter(content: str) -> str:
    sample = content[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        return dialect.delimiter
    except csv.Error:
        pass
    first = sample.splitlines()[0] if sample.splitlines() else ""
    counts = {d: first.count(d) for d in ",;\t|"}
    best = max(counts, key=counts.get)
    return best if counts[best] > 0 else ","


def _layout(rows: list[list[str]], delimiter: str) -> tuple[int | None, int]:
    """Return (key_column, text_column)."""
    header = [h.strip().lower() for h in rows[0]] if rows else []
    text_col: int | None = None
    key_col: int | None = None
    for i, h in enumerate(header):
        if key_col is None and h in KEY_HEADERS:
            key_col = i
        if text_col is None and h in TEXT_HEADERS:
            text_col = i
    if text_col is None:
        if len(header) >= 2:
            text_col = 1 if key_col != 1 else 2 if len(header) > 2 else 0
        else:
            text_col = 0
    if key_col is None and text_col != 0:
        key_col = 0
    if key_col == text_col:
        key_col = None
    return key_col, text_col


def parse(content: str) -> list:
    if not content.strip():
        raise ParseError("CSV file is empty")
    delimiter = _detect_delimiter(content)
    rows = list(csv.reader(io.StringIO(content), delimiter=delimiter))
    if not rows:
        raise ParseError("CSV file has no rows")
    key_col, text_col = _layout(rows, delimiter)
    header = [h.strip().lower() for h in rows[0]]
    out: list[ExtractedString] = []
    for i, row in enumerate(rows[1:], start=1):
        if not row or all(not c.strip() for c in row):
            continue
        if text_col >= len(row):
            continue
        text = row[text_col]
        raw_key = row[key_col].strip() if (key_col is not None and key_col < len(row)) else ""
        key = raw_key or f"row_{i}"
        expected_text_col = text_col
        if header and text_col < len(header) and header[text_col] in TEXT_HEADERS and header[text_col] not in ("text", "source", "source_text", "sourcetext", "en", "english"):
            # e.g. "translation" column: still treated as the text column
            pass
        out.append(
            ExtractedString(
                key=key,
                locator={"row": i, "col": expected_text_col, "delimiter": delimiter},
                source_text=text,
                context=f"CSV row {i + 1}",
                is_translatable=is_translatable_leaf(raw_key, text),
            )
        )
    return ensure_unique_keys(out)


def serialize(content: str, translations: dict[str, str]) -> str:
    delimiter = _detect_delimiter(content)
    rows = list(csv.reader(io.StringIO(content), delimiter=delimiter))
    if not rows:
        raise ParseError("CSV file has no rows")
    key_col, text_col = _layout(rows, delimiter)
    newline = "\r\n" if "\r\n" in content else "\n"
    for s in parse(content):
        tr = translations.get(s.locator_key)
        if tr is None:
            continue
        row_idx = s.locator["row"]
        col = s.locator["col"]
        row = rows[row_idx]
        while len(row) <= col:
            row.append("")
        row[col] = tr
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=delimiter, lineterminator=newline)
    writer.writerows(rows)
    result = buf.getvalue()
    if content.endswith(("\n", "\r\n")) and not result.endswith(newline):
        result += newline
    return result
