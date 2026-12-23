from __future__ import annotations

import json
import re
from dataclasses import dataclass, field


class ParseError(Exception):
    """A user-facing file parsing error."""


@dataclass
class ExtractedString:
    key: str
    locator: dict
    source_text: str
    context: str | None = None
    comment: str | None = None
    is_translatable: bool = True
    flags: list[str] = field(default_factory=list)

    @property
    def locator_key(self) -> str:
        return locator_key(self.locator)


def locator_key(locator: dict) -> str:
    return json.dumps(locator, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def ensure_unique_keys(strings: list[ExtractedString]) -> list[ExtractedString]:
    seen: dict[str, int] = {}
    for s in strings:
        k = s.key
        if k in seen:
            seen[k] += 1
            s.key = f"{k}#{seen[k]}"
        else:
            seen[k] = 0
    return strings


# Keys that almost always hold machine data, not player-facing text.
NON_TRANSLATABLE_KEY_WORDS = {
    "id", "uuid", "guid", "key", "keyname", "code", "version", "file", "filename", "filepath",
    "path", "url", "uri", "href", "src", "image", "icon", "sprite", "atlas", "texture", "font",
    "color", "colour", "type", "class", "script", "scriptname", "event", "sound", "audio",
    "music", "clip", "animation", "animator", "prefab", "scene", "shader", "material", "tag",
    "tags", "layer", "assembly", "namespace", "mimetype", "reader", "writer", "checksum", "hash",
    "created", "createdat", "updated", "updatedat", "timestamp", "date", "author", "license",
    "copyright", "plugin", "resource", "bundle", "addressable", "locale", "language", "lang",
    "format", "encoding", "schema", "handler", "target", "targettype", "method", "enabled",
}

_HEX_COLOR_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
_URL_RE = re.compile(r"^(?:https?://|www\.|mailto:|ftp://)\S+$", re.IGNORECASE)
_ASSET_PATH_RE = re.compile(
    r"^[\w\-./\\:]+\.(?:png|jpe?g|webp|gif|bmp|svg|tga|psd|ogg|wav|mp3|mp4|webm|ttf|otf|woff2?|"
    r"asset|prefab|unity|mat|fbx|anim|controller|shader|json|txt|csv|xml|yaml|yml|bytes)$",
    re.IGNORECASE,
)
_NUMBER_RE = re.compile(r"^[+-]?(?:\d+\.?\d*|\.\d+)$")
_LETTER_RE = re.compile(r"[^\W\d_]", re.UNICODE)


def key_is_metadata(key: str) -> bool:
    if not key:
        return False
    base = re.split(r"[./\[\]#:]", key.strip())[-1] if re.split(r"[./\[\]#:]", key.strip())[-1] else key
    low = base.lower()
    if low.startswith(("_", "@", "$")):
        return True
    compact = low.replace("_", "").replace("-", "")
    return low in NON_TRANSLATABLE_KEY_WORDS or compact in NON_TRANSLATABLE_KEY_WORDS


def value_looks_translatable(value: str) -> bool:
    if not isinstance(value, str):
        return False
    stripped = value.strip()
    if not stripped:
        return False
    if not _LETTER_RE.search(stripped):
        return False
    if _URL_RE.match(stripped) or _HEX_COLOR_RE.match(stripped) or _NUMBER_RE.match(stripped):
        return False
    if _ASSET_PATH_RE.match(stripped):
        return False
    return True


def is_translatable_leaf(key: str, value: str) -> bool:
    return value_looks_translatable(value) and not key_is_metadata(key)


def has_letters(text: str) -> bool:
    return bool(_LETTER_RE.search(text or ""))
