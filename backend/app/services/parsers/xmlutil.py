from __future__ import annotations

import xml.etree.ElementTree as ET

from .base import ParseError


def parse_root(content: str) -> ET.Element:
    """Parse XML while keeping comments and processing instructions."""
    text = (content or "").lstrip("\ufeff").strip()
    if not text:
        raise ParseError("XML file is empty")
    try:
        parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True, insert_pis=True))
        return ET.fromstring(text, parser=parser)
    except ET.ParseError as exc:
        raise ParseError(f"Invalid XML: {exc}") from exc


def namespace_of(root: ET.Element) -> str:
    if isinstance(root.tag, str) and root.tag.startswith("{"):
        return root.tag[1:].split("}", 1)[0]
    return ""


def qname(ns: str, tag: str) -> str:
    return f"{{{ns}}}{tag}" if ns else tag


def localname(tag) -> str:
    if not isinstance(tag, str):
        return ""
    return tag.rsplit("}", 1)[-1]


def is_element(node) -> bool:
    return isinstance(node.tag, str)


def element_children(el: ET.Element) -> list[ET.Element]:
    return [c for c in list(el) if is_element(c)]


def child_by_local(el: ET.Element, name: str) -> ET.Element | None:
    for c in list(el):
        if is_element(c) and localname(c.tag) == name:
            return c
    return None


def tostring(root: ET.Element) -> str:
    return ET.tostring(root, encoding="utf-8", xml_declaration=True).decode("utf-8")
