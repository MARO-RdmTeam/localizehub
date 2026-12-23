from __future__ import annotations

import re
from dataclasses import dataclass, field

from .base import ExtractedString, ParseError, ensure_unique_keys, has_letters

_MSGSTR_PLURAL_RE = re.compile(r"^msgstr\[(\d+)\]\s+(.*)$")
_KEYWORD_RE = re.compile(r"^(msgctxt|msgid_plural|msgid|msgstr)\s+(.*)$")


def _unquote(raw: str) -> str:
    raw = raw.strip()
    if len(raw) < 2 or not raw.startswith('"'):
        return raw
    # Strip the surrounding quotes, then decode escapes without touching UTF-8.
    body = raw[1:-1] if raw.endswith('"') else raw[1:]
    out: list[str] = []
    i = 0
    while i < len(body):
        ch = body[i]
        if ch == "\\" and i + 1 < len(body):
            nxt = body[i + 1]
            mapping = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\"}
            out.append(mapping.get(nxt, nxt))
            i += 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _quote(text: str) -> str:
    escaped = (
        text.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\t", "\\t")
        .replace("\r", "\\r")
    )
    return f'"{escaped}"'


@dataclass
class _Block:
    lines: list[str]
    msgctxt: str | None = None
    msgid: str | None = None
    msgid_plural: str | None = None
    msgstr: str | None = None
    plurals: dict[int, str] = field(default_factory=dict)
    translator_comments: list[str] = field(default_factory=list)
    extracted_comments: list[str] = field(default_factory=list)

    @property
    def is_entry(self) -> bool:
        return self.msgid is not None

    @property
    def is_header(self) -> bool:
        return self.msgid == "" and self.msgctxt is None


def _split_blocks(content: str) -> list[_Block]:
    lines = content.replace("\r\n", "\n").split("\n")
    raw_blocks: list[list[str]] = []
    current: list[str] = []
    for line in lines:
        if line.strip() == "":
            if current:
                raw_blocks.append(current)
                current = []
        else:
            current.append(line)
    if current:
        raw_blocks.append(current)

    blocks: list[_Block] = []
    for raw in raw_blocks:
        block = _Block(lines=raw)
        current_field: tuple[str, int | None] | None = None
        for line in raw:
            s = line.strip()
            if s.startswith("#."):
                block.extracted_comments.append(s[2:].strip())
                current_field = None
                continue
            if s.startswith("#") and not s.startswith("#~"):
                if s.startswith("# "):
                    block.translator_comments.append(s[2:].strip())
                current_field = None
                continue
            if s.startswith('"') and current_field is not None:
                value = _unquote(s)
                kind, idx = current_field
                if kind == "msgctxt":
                    block.msgctxt = (block.msgctxt or "") + value
                elif kind == "msgid":
                    block.msgid = (block.msgid or "") + value
                elif kind == "msgid_plural":
                    block.msgid_plural = (block.msgid_plural or "") + value
                elif kind == "msgstr":
                    block.msgstr = (block.msgstr or "") + value
                elif kind == "plural" and idx is not None:
                    block.plurals[idx] = block.plurals.get(idx, "") + value
                continue
            if s.startswith("#~"):
                current_field = None
                continue
            m = _MSGSTR_PLURAL_RE.match(s)
            if m:
                idx = int(m.group(1))
                block.plurals[idx] = _unquote(m.group(2))
                current_field = ("plural", idx)
                continue
            m = _KEYWORD_RE.match(s)
            if m:
                kw, rest = m.group(1), m.group(2)
                value = _unquote(rest)
                if kw == "msgctxt":
                    block.msgctxt = value
                    current_field = ("msgctxt", None)
                elif kw == "msgid":
                    block.msgid = value
                    current_field = ("msgid", None)
                elif kw == "msgid_plural":
                    block.msgid_plural = value
                    current_field = ("msgid_plural", None)
                elif kw == "msgstr":
                    block.msgstr = value
                    current_field = ("msgstr", None)
                continue
            current_field = None
        blocks.append(block)
    return blocks


def parse(content: str) -> list:
    blocks = _split_blocks(content)
    out: list[ExtractedString] = []
    for b_idx, block in enumerate(blocks):
        if not block.is_entry or block.is_header:
            continue
        base_key = f"{block.msgctxt}: {block.msgid}" if block.msgctxt else (block.msgid or "")
        context_parts = []
        if block.extracted_comments:
            context_parts.append(" ".join(block.extracted_comments))
        if block.msgctxt:
            context_parts.append(f"Context: {block.msgctxt}")
        context = "\n".join(context_parts) or None
        comment = "\n".join(block.translator_comments) or None
        translatable = has_letters(block.msgid or "")
        if block.msgid_plural is not None:
            forms = sorted(block.plurals.keys()) or [0]
            for form in forms:
                out.append(
                    ExtractedString(
                        key=f"{base_key}[{form}]",
                        locator={"block": b_idx, "form": form},
                        source_text=block.msgid or "",
                        context=context,
                        comment=comment,
                        is_translatable=translatable,
                    )
                )
        else:
            out.append(
                ExtractedString(
                    key=base_key,
                    locator={"block": b_idx, "form": None},
                    source_text=block.msgid or "",
                    context=context,
                    comment=comment,
                    is_translatable=translatable,
                )
            )
    if not out:
        raise ParseError("No translatable entries were found in this PO file")
    return ensure_unique_keys(out)


def serialize(content: str, translations: dict[str, str]) -> str:
    blocks = _split_blocks(content)
    for s in parse(content):
        tr = translations.get(s.locator_key)
        if tr is None:
            continue
        b_idx = s.locator["block"]
        form = s.locator.get("form")
        if b_idx >= len(blocks):
            continue
        block = blocks[b_idx]
        new_lines: list[str] = []
        replaced = False
        skip_continuation = False
        for line in block.lines:
            stripped = line.strip()
            if skip_continuation and stripped.startswith('"'):
                # Drop the continuation lines of the old msgstr value.
                continue
            skip_continuation = False
            if form is None:
                if stripped.startswith("msgstr ") or stripped == "msgstr":
                    if not replaced:
                        new_lines.append(f"msgstr {_quote(tr)}")
                        replaced = True
                        skip_continuation = True
                    continue
                new_lines.append(line)
            else:
                m = _MSGSTR_PLURAL_RE.match(stripped)
                if m and int(m.group(1)) == form:
                    if not replaced:
                        new_lines.append(f"msgstr[{form}] {_quote(tr)}")
                        replaced = True
                        skip_continuation = True
                    continue
                new_lines.append(line)
        block.lines = new_lines
    return "\n\n".join("\n".join(b.lines) for b in blocks) + "\n"
