from __future__ import annotations

from app.services import arabic
from app.services.placeholders import (
    compare_placeholders,
    extract_tags,
    extract_variables,
    placeholders_preserved,
    protect,
    restore,
    unbalanced_tags,
)


def test_extract_variables_formats():
    text = "Hi {name}, you have %d coins (%1$s) in ${wallet}, {{count}} left. %(user)s\\n"
    found = extract_variables(text)
    assert found["{name}"] == 1
    assert found["%d"] == 1
    assert found["%1$s"] == 1
    assert found["${wallet}"] == 1
    assert found["{{count}}"] == 1
    assert found["%(user)s"] == 1
    assert found["\\n"] == 1


def test_placeholders_missing_extra_and_tags():
    diff = compare_placeholders("<b>Hello {name}</b>", "<b>مرحبا</b>")
    assert diff["missing_variables"] == ["{name}"]
    assert diff["extra_variables"] == []
    assert diff["missing_tags"] == [] and diff["extra_tags"] == []

    diff2 = compare_placeholders("Hello {name}", "مرحبا {name} {extra}")
    assert diff2["extra_variables"] == ["{extra}"]
    assert not placeholders_preserved("Hello {name}", "مرحبا {name} {extra}")
    assert placeholders_preserved("<color=#fff>Hi</color> {0}", "<color=#fff>أهلا</color> {0}")

    diff3 = compare_placeholders("<b>Bold</b>", "Bold")
    assert diff3["missing_tags"] == sorted(["<b>", "</b>"])


def test_unbalanced_tags():
    assert unbalanced_tags("Welcome <b>{name}</b>") == []
    assert unbalanced_tags("Welcome <b>{name}") == ["Tag <b> is not closed"]
    assert unbalanced_tags("Welcome </b>") == ["Closing tag </b> has no opening tag"]
    assert unbalanced_tags('<color=#fff>Hi</color>') == []
    assert unbalanced_tags('<sprite name="x"/> Hi') == []


def test_protect_and_restore_roundtrip():
    source = "<b>Hello</b> {name}, press <color=#ff0000>F</color> (%1$s)"
    protected, tokens = protect(source)
    assert "{" not in protected and "<" not in protected
    assert "⟦0⟧" in protected
    # Simulate a model that keeps markers but reorders words
    fake = f"⟦1⟧ {protected.replace('{0}', '')}"
    restored, ok = restore(protected, tokens)
    assert ok and restored == source
    # A model that drops a marker must fail validation
    broken = protected.replace("⟦0⟧", "X")
    restored2, ok2 = restore(broken, tokens)
    assert not ok2
    # A model that invents a marker must fail validation
    invented = protected + " ⟦99⟧"
    _, ok3 = restore(invented, tokens)
    assert not ok3
    # Reordered Word order example with all markers intact
    reordered = " ".join(reversed([f"⟦{i}⟧" for i in range(len(tokens))]))
    restored4, ok4 = restore(reordered, tokens)
    assert ok4 and restored4 == " ".join(reversed(tokens))


def test_extract_tags_unity_and_html():
    tags = extract_tags('<b>Hi</b> <sprite name="coin"/> <size=20>x</size>')
    assert tags["<b>"] == 1 and tags["</b>"] == 1
    assert tags['<sprite name="coin"/>'] == 1
    assert tags["<size=20>"] == 1 and tags["</size>"] == 1


def test_rtl_language_detection():
    for code in ("ar", "ar-SA", "he", "fa", "ur", "AR"):
        assert arabic.is_rtl_language(code), code
    for code in ("en", "fr", "zh-CN", "ja", None, ""):
        assert not arabic.is_rtl_language(code)


def test_direction_detection():
    assert arabic.text_direction("مرحبا بكم") == "rtl"
    assert arabic.text_direction("Hello") == "ltr"
    assert arabic.text_direction("Hi مرحبا") == "ltr"
    assert arabic.text_direction("٣ apples") == "rtl"
    assert arabic.has_arabic("مرحبا") and not arabic.has_arabic("Hello")
    assert arabic.arabic_ratio("مرحبا") == 1.0


def test_arabic_punctuation_and_digit_checks():
    rules = lambda text: {f["rule"]: f for f in arabic.check_arabic(text)}  # noqa: E731

    clean = rules("مرحبا، كيف حالك؟")
    assert "arabic_punctuation" not in clean
    assert "arabic_digits_mixed" not in clean

    latin = rules("مرحبا, كيف حالك?")
    assert "arabic_punctuation" in latin
    assert latin["arabic_punctuation"]["severity"] == "warning"
    assert "،" in latin["arabic_punctuation"]["suggestion"]

    digits = rules("لديك 3 عناصر و ٤ عملات")
    assert "arabic_digits_mixed" in digits

    kashida = rules("مرحـــبا")
    assert "arabic_kashida" in kashida
    assert "مرحبا" in kashida["arabic_kashida"]["suggestion"]

    spaced = rules("مرحبا ، عالم")
    assert "arabic_punctuation_spacing" in spaced

    bidi = rules("مرحبا Player")
    assert "bidi_mixed_scripts" in bidi

    controls = rules("مرحبا\u200f عالم")
    assert "bidi_control_chars" in controls

    mostly_latin = rules("Hello world this is still English مرحبا")
    assert "arabic_mostly_latin" in mostly_latin

    # Clean English text should not trigger Arabic checks
    assert arabic.check_arabic("Hello, world! 123") == []


def test_rtl_preview_info():
    info = arabic.rtl_preview_info("مرحبا {name}")
    assert info["direction"] == "rtl"
    assert info["has_arabic"] and info["has_latin"]
    assert 0 < info["arabic_ratio"] < 1
