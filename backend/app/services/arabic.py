"""Arabic localization helpers: RTL detection, punctuation and bidi checks."""
from __future__ import annotations

import re
from collections import Counter

ARABIC_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")
HEBREW_RE = re.compile(r"[\u0590-\u05FF]")
LATIN_RE = re.compile(r"[A-Za-z\u00C0-\u024F]")
ARABIC_INDIC_DIGITS = set("٠١٢٣٤٥٦٧٨٩")
WESTERN_DIGITS = set("0123456789")
KASHIDA = "\u0640"
BIDI_CONTROLS = {"\u200e", "\u200f", "\u202a", "\u202b", "\u202c", "\u202d", "\u202e", "\u2066", "\u2067", "\u2068", "\u2069"}
BIDI_NAMES = {
    "\u200e": "LRM",
    "\u200f": "RLM",
    "\u202a": "LRE",
    "\u202b": "RLE",
    "\u202c": "PDF",
    "\u202d": "LRO",
    "\u202e": "RLO",
    "\u2066": "LRI",
    "\u2067": "RLI",
    "\u2068": "FSI",
    "\u2069": "PDI",
}

RTL_LANGUAGES = {"ar", "he", "fa", "ur", "ps", "sd", "ug", "yi", "dv", "ckb", "arc", "syr"}

ARABIC_FONT_RECOMMENDATIONS = [
    {"name": "IBM Plex Sans Arabic", "use": "UI and dialogue", "license": "SIL OFL"},
    {"name": "Noto Naskh Arabic", "use": "Long-form text and narration", "license": "SIL OFL"},
    {"name": "Cairo", "use": "Headings and menus", "license": "SIL OFL"},
    {"name": "Tajawal", "use": "Modern UI labels", "license": "SIL OFL"},
    {"name": "Noto Kufi Arabic", "use": "Titles and buttons", "license": "SIL OFL"},
]

# Characters preceded by a space in Arabic text (e.g. "text ،"). Arabic
# punctuation is attached to the preceding word, so a leading space is suspect.
ARABIC_PUNCT = "،؛؟"


def has_arabic(text: str) -> bool:
    return bool(ARABIC_RE.search(text or ""))


def has_hebrew(text: str) -> bool:
    return bool(HEBREW_RE.search(text or ""))


def has_latin(text: str) -> bool:
    return bool(LATIN_RE.search(text or ""))


def is_rtl_language(code: str | None) -> bool:
    if not code:
        return False
    return code.lower().split("-")[0] in RTL_LANGUAGES


def strip_bidi(text: str) -> str:
    return "".join(ch for ch in (text or "") if ch not in BIDI_CONTROLS and ch not in ("\u200c", "\u200d"))


def first_strong_direction(text: str) -> str:
    """Return 'rtl' or 'ltr' based on the first strong character (Unicode P2/P3)."""
    for ch in text or "":
        if ARABIC_RE.match(ch) or HEBREW_RE.match(ch):
            return "rtl"
        if LATIN_RE.match(ch):
            return "ltr"
    return "ltr"


def text_direction(text: str) -> str:
    return first_strong_direction(text)


def arabic_ratio(text: str) -> float:
    letters = ARABIC_RE.findall(text or "") + LATIN_RE.findall(text or "")
    if not letters:
        return 0.0
    return len(ARABIC_RE.findall(text or "")) / len(letters)


def _finding(rule: str, severity: str, message: str, suggestion: str | None = None) -> dict:
    return {"rule": rule, "severity": severity, "message": message, "suggestion": suggestion}


def check_arabic(text: str) -> list[dict]:
    """Deterministic Arabic checks for a translation.

    Returns a list of findings: {rule, severity, message, suggestion}.
    """
    text = text or ""
    findings: list[dict] = []
    if not text.strip():
        return findings

    arabic_count = len(ARABIC_RE.findall(text))
    latin_count = len(LATIN_RE.findall(text))

    # 1. Latin punctuation in Arabic text.
    latin_punct = {"،": ",", "؛": ";", "؟": "?"}
    found_latin = [p for p in latin_punct.values() if p in text]
    if arabic_count > 0 and found_latin:
        pairs = ", ".join(f"'{p}' → '{ar}'" for ar, p in latin_punct.items() if p in text)
        findings.append(
            _finding(
                "arabic_punctuation",
                "warning",
                f"Latin punctuation found in Arabic text: {pairs}.",
                "Use Arabic punctuation: ، (comma), ؛ (semicolon), ؟ (question mark).",
            )
        )

    # 2. Mixed Arabic-Indic and Western digits in the same string.
    used_arabic_digits = any(ch in ARABIC_INDIC_DIGITS for ch in text)
    used_western_digits = any(ch in WESTERN_DIGITS for ch in text)
    if used_arabic_digits and used_western_digits:
        findings.append(
            _finding(
                "arabic_digits_mixed",
                "warning",
                "The text mixes Arabic-Indic digits (٠-٩) and Western digits (0-9).",
                "Use one digit system in the whole game (Western digits are common in games).",
            )
        )

    # 3. Kashida / tatweel characters.
    if KASHIDA in text:
        findings.append(
            _finding(
                "arabic_kashida",
                "warning",
                "Kashida (tatweel 'ـ') characters found. Many game fonts do not join them correctly.",
                f"Remove the kashida: {text.replace(KASHIDA, '')}",
            )
        )

    # 4. Space before Arabic punctuation ("مرحبا ، عالم").
    spaced = re.findall(r"\s[" + ARABIC_PUNCT + r"]", text)
    if spaced:
        findings.append(
            _finding(
                "arabic_punctuation_spacing",
                "info",
                "There is a space before Arabic punctuation.",
                "Attach Arabic punctuation to the previous word: " + re.sub(r"\s+([" + ARABIC_PUNCT + r"])", r"\1", text),
            )
        )

    # 5. Mixed Latin words at the boundary of RTL text (bidi risk).
    stripped = strip_bidi(text).strip()
    if arabic_count > 0 and latin_count > 0:
        boundary = re.match(r"^[A-Za-z][A-Za-z0-9'\-]*\s+", stripped) or re.search(r"\s+[A-Za-z][A-Za-z0-9'\-]*[.!?]?$", stripped)
        if boundary:
            findings.append(
                _finding(
                    "bidi_mixed_scripts",
                    "info",
                    "A Latin word is at the start or end of right-to-left text. It can render in the wrong position.",
                    "Wrap Latin names with directional isolates U+2066 (LRI) … U+2069 (PDI), or reorder the sentence.",
                )
            )

    # 6. Explicit bidi control characters.
    controls = Counter(BIDI_NAMES[ch] for ch in text if ch in BIDI_CONTROLS)
    if controls:
        names = ", ".join(f"{k} x{v}" for k, v in controls.items())
        findings.append(
            _finding(
                "bidi_control_chars",
                "info",
                f"Explicit bidi control characters are present: {names}.",
                "Keep them if they fix display order. Some fonts and engines ignore them.",
            )
        )

    # 7. Arabic text that is mostly Latin (likely untranslated).
    if arabic_count > 0 and latin_count > arabic_count * 3 and latin_count > 10:
        findings.append(
            _finding(
                "arabic_mostly_latin",
                "warning",
                "The text contains much more Latin than Arabic script.",
                "Check that the text is fully translated to Arabic.",
            )
        )

    # 8. Leading/trailing spaces preserved for UI layout.
    if text != text.strip() and text.strip():
        findings.append(
            _finding(
                "arabic_whitespace_edges",
                "info",
                "The translation has leading or trailing whitespace.",
                "Remove it unless the layout needs it.",
            )
        )

    return findings


def rtl_preview_info(text: str) -> dict:
    """Metadata the UI uses to render a correct RTL preview."""
    return {
        "direction": text_direction(text),
        "has_arabic": has_arabic(text),
        "has_latin": has_latin(text),
        "arabic_ratio": round(arabic_ratio(text), 3),
    }
