from __future__ import annotations

import xml.etree.ElementTree as ET

from .base import ExtractedString, ParseError, ensure_unique_keys, key_is_metadata, value_looks_translatable
from .xmlutil import element_children, is_element, localname, parse_root, tostring

# Tags that normally hold machine data or identifiers, not player-facing text.
NON_TRANSLATABLE_TAGS = {
    "id", "key", "type", "version", "file", "filename", "path", "url", "uri", "image", "icon",
    "sprite", "font", "color", "colour", "script", "scriptname", "event", "sound", "audio",
    "clip", "prefab", "scene", "shader", "material", "tag", "assembly", "namespace", "mimetype",
    "reader", "writer", "checksum", "hash", "guid", "uuid", "format", "encoding", "schema",
    "addressable", "bundle", "resource",
}


def _collect(root: ET.Element) -> list[tuple[ExtractedString, ET.Element]]:
    items: list[tuple[ExtractedString, ET.Element]] = []

    def walk(el: ET.Element, parent_key: str, path: list[int]):
        children = element_children(el)
        tag_counts: dict[str, int] = {}
        for c in children:
            tag_counts[localname(c.tag)] = tag_counts.get(localname(c.tag), 0) + 1
        seen: dict[str, int] = {}
        for idx, child in enumerate(children):
            tag = localname(child.tag) or "node"
            is_repeated = tag_counts.get(tag, 0) > 1
            occurrence = seen.get(tag, 0)
            seen[tag] = occurrence + 1
            segment = f"{tag}[{occurrence}]" if is_repeated else tag
            key = f"{parent_key}/{segment}" if parent_key else segment
            child_path = path + [idx]
            grand_children = element_children(child)
            text = child.text if child.text is not None else ""
            has_text = bool(text.strip())
            if not grand_children and has_text:
                low_tag = tag.lower()
                translatable = (
                    low_tag not in NON_TRANSLATABLE_TAGS
                    and not key_is_metadata(low_tag)
                    and value_looks_translatable(text)
                )
                items.append(
                    (
                        ExtractedString(
                            key=key,
                            locator={"path": child_path},
                            source_text=text,
                            context=f"<{tag}>" + (f" id={child.get('id')}" if child.get("id") else ""),
                            is_translatable=translatable,
                        ),
                        child,
                    )
                )
            if grand_children:
                walk(child, key, child_path)

    walk(root, "", [])
    return items


def parse(content: str) -> list:
    root = parse_root(content)
    items = _collect(root)
    if not items:
        raise ParseError("No text nodes were found in this XML file")
    strings = [s for s, _ in items]
    return ensure_unique_keys(strings)


def _resolve(root: ET.Element, path: list[int]) -> ET.Element | None:
    el = root
    for idx in path:
        children = element_children(el)
        if idx < 0 or idx >= len(children):
            return None
        el = children[idx]
    return el


def serialize(content: str, translations: dict[str, str]) -> str:
    root = parse_root(content)
    for s, _el in _collect(root):
        tr = translations.get(s.locator_key)
        if tr is None:
            continue
        target = _resolve(root, s.locator["path"])
        if target is not None:
            target.text = tr
    return tostring(root)
