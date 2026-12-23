from __future__ import annotations

import xml.etree.ElementTree as ET

from .base import ExtractedString, ParseError, ensure_unique_keys, has_letters
from .xmlutil import child_by_local, localname, parse_root, tostring


def _data_elements(root: ET.Element) -> list[ET.Element]:
    return [el for el in root.iter() if localname(el.tag) == "data" and el.get("name") is not None]


def _is_translatable_data(el: ET.Element, text: str) -> bool:
    if el.get("mimetype") or el.get("type"):
        type_attr = el.get("type") or ""
        if "System.String" not in type_attr:
            return False
    return has_letters(text)


def parse(content: str) -> list:
    root = parse_root(content)
    if localname(root.tag) not in ("resx", "root"):
        raise ParseError("File is not a .resx resource file (root element must be <root>)")
    out: list[ExtractedString] = []
    for idx, el in enumerate(_data_elements(root)):
        name = el.get("name") or f"data_{idx}"
        value_el = child_by_local(el, "value")
        if value_el is None:
            # Non-string resources (images, icons, resheaders) are kept untouched.
            continue
        comment_el = child_by_local(el, "comment")
        text = value_el.text or ""
        out.append(
            ExtractedString(
                key=name,
                locator={"data_index": idx},
                source_text=text,
                context=(comment_el.text or "").strip() if comment_el is not None else None,
                is_translatable=_is_translatable_data(el, text),
            )
        )
    if not out:
        raise ParseError("No string resources were found in this .resx file")
    return ensure_unique_keys(out)


def serialize(content: str, translations: dict[str, str]) -> str:
    root = parse_root(content)
    datas = _data_elements(root)
    for s in parse(content):
        tr = translations.get(s.locator_key)
        if tr is None:
            continue
        idx = s.locator["data_index"]
        if 0 <= idx < len(datas):
            value_el = child_by_local(datas[idx], "value")
            if value_el is not None:
                value_el.text = tr
    return tostring(root)
