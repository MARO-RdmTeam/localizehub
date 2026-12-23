from __future__ import annotations

import xml.etree.ElementTree as ET

from .base import ExtractedString, ParseError, ensure_unique_keys, has_letters
from .xmlutil import (
    child_by_local,
    element_children,
    is_element,
    localname,
    namespace_of,
    parse_root,
    qname,
    tostring,
)


def _xliff_units(root: ET.Element) -> list[tuple[str, int, ET.Element, list[tuple[ET.Element, ET.Element | None]]]]:
    """Return [(kind, unit_index, unit_element, [(source, target), ...])] in document order."""
    ns = namespace_of(root)
    result = []
    if localname(root.tag) != "xliff":
        raise ParseError("File is not an XLIFF document (root element must be <xliff>)")
    units_12 = list(root.iter(qname(ns, "trans-unit")))
    units_20 = [u for u in root.iter(qname(ns, "unit")) if any(
        is_element(c) and localname(c.tag) == "segment" for c in u.iter(qname(ns, "segment")) if is_element(c)
    )]
    if units_12:
        for idx, unit in enumerate(units_12):
            source = child_by_local(unit, "source")
            if source is None:
                continue
            target = child_by_local(unit, "target")
            result.append(("x12", idx, unit, [(source, target)]))
        return result
    if units_20:
        for u_idx, unit in enumerate(units_20):
            segs = [s for s in unit.iter(qname(ns, "segment")) if is_element(s)]
            pairs = []
            for seg in segs:
                source = child_by_local(seg, "source")
                if source is None:
                    continue
                target = child_by_local(seg, "target")
                pairs.append((source, target))
            if pairs:
                result.append(("x20", u_idx, unit, pairs))
        return result
    raise ParseError("No translation units were found in this XLIFF file")


def _text(el: ET.Element | None) -> str:
    if el is None:
        return ""
    return "".join(el.itertext())


def parse(content: str) -> list:
    root = parse_root(content)
    out: list[ExtractedString] = []
    for kind, unit_idx, unit, pairs in _xliff_units(root):
        unit_no_translate = (unit.get("translate") or "").lower() == "no"
        note_el = child_by_local(unit, "note")
        notes_el = child_by_local(unit, "notes")
        if note_el is None and notes_el is not None:
            note_el = child_by_local(notes_el, "note")
        context = _text(note_el).strip() or None
        for seg_idx, (source, _target) in enumerate(pairs):
            source_text = _text(source)
            base_key = unit.get("resname") or unit.get("id") or f"unit_{unit_idx}"
            key = base_key if len(pairs) == 1 else f"{base_key}#{seg_idx + 1}"
            out.append(
                ExtractedString(
                    key=key,
                    locator={"kind": kind, "unit": unit_idx, "segment": seg_idx},
                    source_text=source_text,
                    context=context,
                    comment=unit.get("id"),
                    is_translatable=(not unit_no_translate) and has_letters(source_text),
                )
            )
    if not out:
        raise ParseError("This XLIFF file has no translatable segments")
    return ensure_unique_keys(out)


def _apply_target(seg_parent: ET.Element, source: ET.Element, target: ET.Element | None, text: str) -> None:
    if target is None:
        target = ET.Element(source.tag.replace("source", "target") if "source" in source.tag else qname(namespace_of(source), "target"))
        idx = list(seg_parent).index(source)
        seg_parent.insert(idx + 1, target)
    for child in list(target):
        target.remove(child)
    target.text = text
    if target.get("state") is not None or target.get("state") is None:
        target.set("state", "translated")


def serialize(content: str, translations: dict[str, str]) -> str:
    root = parse_root(content)
    ns = namespace_of(root)
    if ns:
        ET.register_namespace("", ns)
    for kind, unit_idx, unit, pairs in _xliff_units(root):
        for seg_idx, (source, target) in enumerate(pairs):
            key = ExtractedString(key="", locator={"kind": kind, "unit": unit_idx, "segment": seg_idx}, source_text="").locator_key
            tr = translations.get(key)
            if tr is None:
                continue
            parent = target if target is not None else source
            if kind == "x20":
                # target lives inside <segment>, a sibling of <source>
                seg = None
                for s in unit.iter(qname(ns, "segment")):
                    if is_element(s) and source in list(s) or (is_element(s) and any(c is source for c in element_children(s))):
                        seg = s
                        break
                if seg is not None:
                    _apply_target(seg, source, target, tr)
                continue
            _apply_target(unit, source, target, tr)
    return tostring(root)
