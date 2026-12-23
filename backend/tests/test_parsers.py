from __future__ import annotations

import csv
import io
import json

import pytest
import yaml

from app.services.parsers import (
    ParseError,
    decode_bytes,
    detect_format,
    parse_file,
    serialize_file,
)


def translations_for(strings, mapping):
    """Build a locator-key -> translation map from key -> translation."""
    out = {}
    for s in strings:
        if s.key in mapping:
            out[s.locator_key] = mapping[s.key]
    return out


# ------------------------------------------------------------------ JSON


def test_json_nested_metadata_and_roundtrip():
    source = json.dumps(
        {
            "menu": {"title": "Start Game", "values": ["One", "Two"]},
            "id": "abc-123",
            "version": 3,
            "price": 9.99,
            "enabled": True,
            "meta": {"_comment": "ignore me", "icon": "icon.png", "url": "https://example.com"},
        }
    )
    strings = parse_file("json", source)
    by_key = {s.key: s for s in strings}
    assert by_key["menu.title"].is_translatable
    assert by_key["menu.values.0"].is_translatable
    assert by_key["menu.values.1"].is_translatable
    assert not by_key["id"].is_translatable
    assert not by_key["meta._comment"].is_translatable
    assert not by_key["meta.icon"].is_translatable
    assert not by_key["meta.url"].is_translatable
    assert "version" not in by_key and "price" not in by_key and "enabled" not in by_key

    out = serialize_file("json", source, translations_for(strings, {"menu.title": "ابدأ اللعبة"}))
    data = json.loads(out)
    assert data["menu"]["title"] == "ابدأ اللعبة"
    assert data["menu"]["values"] == ["One", "Two"]
    assert data["id"] == "abc-123"
    assert data["version"] == 3
    assert data["price"] == 9.99
    assert data["enabled"] is True
    assert data["meta"] == {"_comment": "ignore me", "icon": "icon.png", "url": "https://example.com"}


def test_json_invalid_raises_parse_error():
    with pytest.raises(ParseError):
        parse_file("json", "{bad json")


def test_json_array_root():
    source = json.dumps([{"text": "Hello"}, {"text": "Bye"}])
    strings = parse_file("json", source)
    assert [s.key for s in strings] == ["0.text", "1.text"]
    out = serialize_file("json", source, translations_for(strings, {"1.text": "وداعا"}))
    assert json.loads(out) == [{"text": "Hello"}, {"text": "وداعا"}]


# ------------------------------------------------------------------ YAML


def test_yaml_roundtrip_preserves_unrelated_data():
    source = "menu:\n  title: Start Game\n  version: 2\n  file: menu.png\ndialogue:\n  - Hello there\n  - Goodbye\n"
    strings = parse_file("yaml", source)
    by_key = {s.key: s for s in strings}
    assert by_key["menu.title"].is_translatable
    assert not by_key["menu.file"].is_translatable
    assert by_key["dialogue.0"].is_translatable
    assert "menu.version" not in by_key
    out = serialize_file("yaml", source, translations_for(strings, {"dialogue.0": "مرحبا"}))
    data = yaml.safe_load(out)
    assert data["menu"] == {"title": "Start Game", "version": 2, "file": "menu.png"}
    assert data["dialogue"] == ["مرحبا", "Goodbye"]


# ------------------------------------------------------------------ CSV


def test_csv_preserves_columns_and_quoting():
    source = 'key,text,note,context_id\r\ngreet,"Hello, hero!","UI greeting",42\r\nbuy,"Buy now","shop",43\r\n'
    strings = parse_file("csv", source)
    assert [s.key for s in strings] == ["greet", "buy"]
    assert strings[0].source_text == "Hello, hero!"
    out = serialize_file("csv", source, translations_for(strings, {"greet": "مرحبا، أيها البطل!"}))
    rows = list(csv.reader(io.StringIO(out)))
    assert rows[0] == ["key", "text", "note", "context_id"]
    assert rows[1] == ["greet", "مرحبا، أيها البطل!", "UI greeting", "42"]
    assert rows[2] == ["buy", "Buy now", "shop", "43"]


def test_csv_non_english_headers_detect_text_column():
    source = "id;source;comment\n1;Start;main\n2;Quit;main\n"
    strings = parse_file("csv", source)
    assert [s.key for s in strings] == ["1", "2"]
    assert strings[0].source_text == "Start"
    out = serialize_file("csv", source, translations_for(strings, {"2": "خروج"}))
    rows = list(csv.reader(io.StringIO(out), delimiter=";"))
    assert rows[0] == ["id", "source", "comment"]
    assert rows[1] == ["1", "Start", "main"]
    assert rows[2] == ["2", "خروج", "main"]


# ------------------------------------------------------------------ TXT


def test_txt_preserves_comments_and_lines():
    source = "# Comment line\nHello world\n\nSecond line\n"
    strings = parse_file("txt", source)
    assert [s.key for s in strings] == ["line_2", "line_4"]
    out = serialize_file("txt", source, translations_for(strings, {"line_2": "مرحبا بالعالم"}))
    assert out == "# Comment line\nمرحبا بالعالم\n\nSecond line\n"


# ------------------------------------------------------------------ PO


PO_SAMPLE = '''# Translator comment
#. Menu button
msgctxt "menu"
msgid "Play"
msgstr ""

#: src/main.c:10
msgid "You have %d apples"
msgid_plural "You have %d apples"
msgstr[0] ""
msgstr[1] ""

msgid "Multi "
"line"
msgstr ""
"old "
"value"

msgid ""
msgstr "Content-Type: text/plain; charset=UTF-8\\n"
'''


def test_po_parse_and_serialize():
    strings = parse_file("po", PO_SAMPLE)
    by_key = {s.key: s for s in strings}
    assert "menu: Play" in by_key
    assert "Play" not in by_key  # header is not included
    assert "You have %d apples[0]" in by_key and "You have %d apples[1]" in by_key
    assert by_key["Multi line"].source_text == "Multi line"
    assert by_key["menu: Play"].context and "Menu button" in by_key["menu: Play"].context
    assert by_key["menu: Play"].comment == "Translator comment"

    out = serialize_file(
        "po",
        PO_SAMPLE,
        translations_for(strings, {"menu: Play": "العب", "You have %d apples[1]": "لديك %d تفاحة", "Multi line": "سطر\nجديد"}),
    )
    reparsed = parse_file("po", out)
    # Reparse output: msgstr values are replaced, msgid/plural/comments/header kept
    assert '#. Menu button' in out
    assert '# Translator comment' in out
    assert 'msgctxt "menu"' in out
    assert 'msgid "Play"' in out
    assert 'msgstr "العب"' in out
    assert 'msgstr[0] ""' in out
    assert 'msgstr[1] "لديك %d تفاحة"' in out
    assert 'msgid "Multi "' in out and '"line"' in out
    assert 'msgstr "سطر\\nجديد"' in out
    assert "old " not in out
    assert 'msgid ""\nmsgstr "Content-Type: text/plain; charset=UTF-8\\n"' in out
    # Reparse the serialized output: structure is valid and comments survive
    assert len(reparsed) == len(strings)


# ------------------------------------------------------------------ XLIFF


XLIFF_12 = '''<?xml version="1.0" encoding="UTF-8"?>
<xliff version="1.2" xmlns="urn:oasis:names:tc:xliff:document:1.2">
  <file source-language="en" target-language="ar" original="game">
    <body>
      <trans-unit id="1" resname="menu.start">
        <source>Start Game</source>
        <note>Main menu</note>
      </trans-unit>
      <trans-unit id="2" resname="skip" translate="no">
        <source>DO_NOT_TRANSLATE</source>
      </trans-unit>
      <trans-unit id="3" resname="menu.title">
        <source>Heroes</source>
        <target state="needs-translation">Heroes</target>
      </trans-unit>
    </body>
  </file>
</xliff>
'''


def test_xliff_12_parse_and_serialize():
    strings = parse_file("xliff", XLIFF_12)
    by_key = {s.key: s for s in strings}
    assert set(by_key) == {"menu.start", "skip", "menu.title"}
    assert by_key["menu.start"].is_translatable
    assert by_key["menu.start"].context == "Main menu"
    assert not by_key["skip"].is_translatable

    out = serialize_file(
        "xliff", XLIFF_12, translations_for(strings, {"menu.start": "ابدأ اللعبة", "skip": "X", "menu.title": "الأبطال"})
    )
    reparsed = {s.key: s for s in parse_file("xliff", out)}
    # Translations applied via target elements, source text untouched
    import xml.etree.ElementTree as ET

    root = ET.fromstring(out)
    ns = {"x": "urn:oasis:names:tc:xliff:document:1.2"}
    units = root.findall(".//x:trans-unit", ns)
    assert units[0].find("x:source", ns).text == "Start Game"
    assert units[0].find("x:target", ns).text == "ابدأ اللعبة"
    assert units[1].get("translate") == "no"
    assert units[1].find("x:target", ns) is None  # non-translatable unit untouched
    assert units[2].find("x:target", ns).text == "الأبطال"
    assert units[2].find("x:target", ns).get("state") == "translated"
    assert "needs-translation" not in out or units[2].find("x:target", ns).get("state") == "translated"
    assert len(reparsed) == len(strings)


XLIFF_20 = '''<?xml version="1.0" encoding="UTF-8"?>
<xliff version="2.0" xmlns="urn:oasis:names:tc:xliff:document:2.0" srcLang="en" trgLang="ar">
  <file id="f1" original="game">
    <unit id="u1">
      <notes><note>Button</note></notes>
      <segment>
        <source>Continue</source>
      </segment>
    </unit>
    <unit id="u2">
      <segment>
        <source>Settings</source>
        <target>Settings</target>
      </segment>
    </unit>
    <unit id="u3" translate="no">
      <segment><source>KEY_123</source></segment>
    </unit>
  </file>
</xliff>
'''


def test_xliff_20_parse_and_serialize():
    strings = parse_file("xliff", XLIFF_20)
    by_key = {s.key: s for s in strings}
    assert set(by_key) == {"u1", "u2", "u3"}
    assert not by_key["u3"].is_translatable
    assert by_key["u1"].context == "Button"
    out = serialize_file("xliff", XLIFF_20, translations_for(strings, {"u1": "متابعة", "u2": "الإعدادات", "u3": "X"}))
    import xml.etree.ElementTree as ET

    root = ET.fromstring(out)
    ns = {"x": "urn:oasis:names:tc:xliff:document:2.0"}
    units = root.findall(".//x:unit", ns)
    assert units[0].find(".//x:target", ns).text == "متابعة"
    assert units[1].find(".//x:target", ns).text == "الإعدادات"
    assert units[2].find(".//x:target", ns) is None


# ------------------------------------------------------------------ RESX


RESX_SAMPLE = '''<?xml version="1.0" encoding="utf-8"?>
<root>
  <resheader name="resmimetype">
    <value>text/microsoft-resx</value>
  </resheader>
  <data name="Greeting" xml:space="preserve">
    <value>Hello!</value>
    <comment>Main greeting</comment>
  </data>
  <data name="Logo" type="System.Drawing.Bitmap, System.Drawing">
    <value>logo.png</value>
  </data>
  <data name="Empty">
    <value></value>
  </data>
</root>
'''


def test_resx_roundtrip():
    strings = parse_file("resx", RESX_SAMPLE)
    by_key = {s.key: s for s in strings}
    assert by_key["Greeting"].is_translatable
    assert by_key["Greeting"].context == "Main greeting"
    assert "Logo" in by_key and not by_key["Logo"].is_translatable
    out = serialize_file("resx", RESX_SAMPLE, translations_for(strings, {"Greeting": "مرحبا!", "Logo": "should-not-apply"}))
    assert "<value>مرحبا!</value>" in out
    assert "<value>logo.png</value>" in out
    assert "System.Drawing.Bitmap" in out
    assert "text/microsoft-resx" in out
    assert "<value></value>" in out or "<value />" in out


# ------------------------------------------------------------------ XML


XML_SAMPLE = '''<?xml version="1.0" encoding="utf-8"?>
<game version="1.0">
  <!-- keep me -->
  <id>abc</id>
  <strings>
    <string id="menu_start">Start Game</string>
    <string id="menu_quit">Quit</string>
  </strings>
  <item name="sword" texture="sword.png">
    <title>Sword</title>
  </item>
</game>
'''


def test_xml_roundtrip_preserves_comments_attributes_and_metadata():
    strings = parse_file("xml", XML_SAMPLE)
    by_key = {s.key: s for s in strings}
    assert by_key["strings/string[0]"].is_translatable
    assert by_key["strings/string[1]"].is_translatable
    assert by_key["item/title"].is_translatable
    assert not by_key["id"].is_translatable
    out = serialize_file(
        "xml",
        XML_SAMPLE,
        translations_for(strings, {"strings/string[0]": "ابدأ اللعبة", "item/title": "سيف", "id": "NOPE"}),
    )
    import xml.etree.ElementTree as ET

    root = ET.fromstring(out)
    assert root.get("version") == "1.0"
    assert root.find("id").text == "abc"
    string_nodes = root.findall("strings/string")
    assert string_nodes[0].get("id") == "menu_start"
    assert string_nodes[0].text == "ابدأ اللعبة"
    assert string_nodes[1].text == "Quit"
    assert root.find("item").get("texture") == "sword.png"
    assert root.find("item/title").text == "سيف"
    assert "<!-- keep me -->" in out or "<!--keep me-->" in out


# ------------------------------------------------------------------ registry/encoding


def test_detect_format_by_extension_and_content():
    assert detect_format("strings.json", "{}") == "json"
    assert detect_format("data.yml", "") == "yaml"
    assert detect_format("messages.po", "") == "po"
    assert detect_format("game.xlf", "") == "xliff"
    assert detect_format("resources.resx", "") == "resx"
    assert detect_format("unknown.bin", XLIFF_12) == "xliff"
    assert detect_format("unknown.bin", RESX_SAMPLE) == "resx"
    assert detect_format("unknown.bin", XML_SAMPLE) == "xml"
    assert detect_format("unknown.bin", '{"a": "b"}') == "json"
    assert detect_format("unknown.bin", "msgid \"a\"\nmsgstr \"\"\n") == "po"
    assert detect_format("unknown.bin", "key,text\nk,Hello\n") == "csv"


def test_decode_bytes_handles_utf8_bom_utf16_and_cp1256():
    text = "مرحبا {name}"
    assert decode_bytes(text.encode("utf-8")) == (text, "utf-8")
    assert decode_bytes(b"\xef\xbb\xbf" + text.encode("utf-8")) == (text, "utf-8-sig")
    assert decode_bytes(text.encode("utf-16")) == (text, "utf-16")
    assert decode_bytes(text.encode("cp1256")) == (text, "cp1256")
