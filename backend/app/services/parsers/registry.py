from __future__ import annotations

import json
from dataclasses import dataclass

from . import csv_fmt, json_fmt, po_fmt, resx_fmt, txt_fmt, xliff_fmt, xml_fmt, yaml_fmt
from .base import ExtractedString, ParseError

SUPPORTED_FORMATS = ("json", "csv", "txt", "po", "yaml", "xliff", "resx", "xml")

EXTENSION_MAP = {
    ".json": "json",
    ".csv": "csv",
    ".tsv": "csv",
    ".txt": "txt",
    ".po": "po",
    ".pot": "po",
    ".xlf": "xliff",
    ".xliff": "xliff",
    ".resx": "resx",
    ".xml": "xml",
    ".yaml": "yaml",
    ".yml": "yaml",
}

FORMAT_LABELS = {
    "json": "JSON",
    "csv": "CSV",
    "txt": "TXT",
    "po": "Gettext PO",
    "yaml": "YAML",
    "xliff": "XLIFF",
    "resx": ".NET RESX",
    "xml": "XML",
}


@dataclass(frozen=True)
class FormatHandler:
    name: str
    parse: object
    serialize: object


HANDLERS: dict[str, FormatHandler] = {
    "json": FormatHandler("json", json_fmt.parse, json_fmt.serialize),
    "csv": FormatHandler("csv", csv_fmt.parse, csv_fmt.serialize),
    "txt": FormatHandler("txt", txt_fmt.parse, txt_fmt.serialize),
    "po": FormatHandler("po", po_fmt.parse, po_fmt.serialize),
    "yaml": FormatHandler("yaml", yaml_fmt.parse, yaml_fmt.serialize),
    "xliff": FormatHandler("xliff", xliff_fmt.parse, xliff_fmt.serialize),
    "resx": FormatHandler("resx", resx_fmt.parse, resx_fmt.serialize),
    "xml": FormatHandler("xml", xml_fmt.parse, xml_fmt.serialize),
}


def decode_bytes(data: bytes) -> tuple[str, str]:
    """Decode uploaded bytes. Supports UTF-8 (with/without BOM), UTF-16 and Windows-1256."""
    if data.startswith(b"\xef\xbb\xbf"):
        return data.decode("utf-8-sig"), "utf-8-sig"
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return data.decode("utf-16"), "utf-16"
        except UnicodeDecodeError:
            pass
    for encoding in ("utf-8", "cp1256", "cp1252", "latin-1"):
        try:
            return data.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    raise ParseError("Could not decode the file. Use UTF-8 encoding.")


def detect_format(filename: str, content: str = "") -> str | None:
    lower = (filename or "").lower()
    for ext, fmt in EXTENSION_MAP.items():
        if lower.endswith(ext):
            return fmt
    text = (content or "").lstrip("\ufeff \t\r\n")
    if not text:
        return None
    if text.startswith("<?xml") or text.startswith("<"):
        head = text[:4000].lower()
        if "<xliff" in head:
            return "xliff"
        if "<resx" in head or ("<root" in head and ("<resheader" in head or "<data name=" in head)):
            return "resx"
        return "xml"
    if text.startswith("{") or text.startswith("["):
        try:
            parsed = json.loads(text)
            if isinstance(parsed, (dict, list)):
                return "json"
        except json.JSONDecodeError:
            pass
    if "msgid" in text[:4000] and "msgstr" in text[:8000]:
        return "po"
    try:
        loaded = yaml_fmt.yaml.safe_load(text[:20000])
        if isinstance(loaded, (dict, list)):
            return "yaml"
    except Exception:  # noqa: BLE001 - sniffing only
        pass
    lines = text.splitlines()
    if any("," in ln for ln in lines[:5]):
        return "csv"
    if len(lines) >= 1 and any(ch.isalpha() for ch in text):
        return "txt"
    return None


def get_handler(fmt: str) -> FormatHandler:
    handler = HANDLERS.get(fmt)
    if not handler:
        raise ParseError(
            f"Unsupported file format '{fmt}'. Supported formats: {', '.join(SUPPORTED_FORMATS)}"
        )
    return handler


def parse_file(fmt: str, content: str) -> list[ExtractedString]:
    return get_handler(fmt).parse(content)  # type: ignore[operator]


def serialize_file(fmt: str, content: str, translations: dict[str, str]) -> str:
    handler = get_handler(fmt)
    # Only translatable strings can receive a translation. Metadata, keys and
    # non-translatable resources are always written back unchanged.
    allowed = {s.locator_key for s in handler.parse(content) if s.is_translatable}  # type: ignore[operator]
    filtered = {k: v for k, v in translations.items() if k in allowed}
    return handler.serialize(content, filtered)  # type: ignore[operator]
