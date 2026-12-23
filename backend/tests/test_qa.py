from __future__ import annotations

import json

from conftest import auth_headers, make_project, set_translation, upload

SOURCE = {
    "greeting": "Hello {name}, welcome!",
    "start": "Start Game",
    "potion": "Potion",
    "elixir": "Elixir",
    "sword": "Iron Sword",
    "story": "The ancient kingdom was full of brave heroes and long forgotten secrets.",
    "play": "Play",
    "nodata": "This string has no translation yet.",
}


def _setup(client):
    headers = auth_headers(client, "qa@example.com", "QA Tester")
    project = make_project(client, headers, name="QA Game", targets=("ar",))
    pid = project["id"]
    up = upload(client, headers, pid, "strings.json", json.dumps(SOURCE))
    assert up.status_code == 201, up.text
    strings = client.get(f"/api/projects/{pid}/strings?language_code=ar&page_size=100", headers=headers).json()["items"]
    by_key = {s["key"]: s["id"] for s in strings}

    # Locked glossary terms
    for src, tgt in (("kingdom", "مملكة"), ("Sword", "سيف")):
        r = client.post(
            f"/api/projects/{pid}/glossary",
            headers=headers,
            json={"source_term": src, "target_term": tgt, "target_language": "ar", "locked": True},
        )
        assert r.status_code == 201, r.text

    long_arabic = "كانت الأرض القديمة مليئة بالأبطال العظماء والأسرار المنسية منذ زمن طويل جدا " * 5
    set_translation(client, headers, by_key["greeting"], "ar", "مرحبا")  # missing {name}
    set_translation(client, headers, by_key["start"], "ar", "Start Game")  # untranslated
    set_translation(client, headers, by_key["potion"], "ar", "جرعة")
    set_translation(client, headers, by_key["elixir"], "ar", "جرعة")  # duplicate for different source
    set_translation(client, headers, by_key["sword"], "ar", "سيف,")  # latin comma, glossary ok
    set_translation(client, headers, by_key["story"], "ar", long_arabic)  # terminology + too long
    set_translation(client, headers, by_key["play"], "ar", "العب", status="approved")
    # nodata: no translation at all
    return headers, pid, by_key


def test_qa_detects_expected_rules(client):
    headers, pid, by_key = _setup(client)
    run = client.post(f"/api/projects/{pid}/qa", headers=headers, json={"language_code": "ar"})
    assert run.status_code == 200, run.text
    report = run.json()["reports"][0]
    assert report["total_strings"] == 8
    assert report["translated_count"] == 7
    assert report["error_count"] >= 2

    findings = client.get(f"/api/projects/{pid}/qa/findings?language_code=ar&page_size=200", headers=headers).json()
    rules = {item["rule"] for item in findings["items"]}
    expected = {
        "missing_translation",
        "missing_placeholder",
        "untranslated",
        "duplicate_translation",
        "arabic_punctuation",
        "terminology",
        "too_long",
    }
    assert expected <= rules, f"missing rules: {expected - rules}"

    by_rule = {}
    for item in findings["items"]:
        by_rule.setdefault(item["rule"], []).append(item)

    # Each finding has severity, explanation and (mostly) a suggestion
    assert by_rule["missing_placeholder"][0]["severity"] == "error"
    assert "{name}" in by_rule["missing_placeholder"][0]["message"]
    assert by_rule["missing_placeholder"][0]["string_id"] == by_key["greeting"]
    assert by_rule["terminology"][0]["severity"] == "warning"
    assert "مملكة" in by_rule["terminology"][0]["suggestion"]
    assert by_rule["untranslated"][0]["string_id"] == by_key["start"]
    assert by_rule["too_long"][0]["string_id"] == by_key["story"]
    assert len(by_rule["duplicate_translation"]) == 2
    assert by_rule["missing_translation"][0]["string_id"] == by_key["nodata"]
    assert by_rule["arabic_punctuation"][0]["string_id"] == by_key["sword"]
    # Findings include source/translation/key for the UI
    assert by_rule["missing_placeholder"][0]["source_text"] == SOURCE["greeting"]
    assert by_rule["missing_placeholder"][0]["key"] == "greeting"

    # Deterministic: running again gives the same counts and does not duplicate reports
    run2 = client.post(f"/api/projects/{pid}/qa", headers=headers, json={"language_code": "ar"}).json()["reports"][0]
    assert run2["error_count"] == report["error_count"]
    assert run2["warning_count"] == report["warning_count"]
    reports = client.get(f"/api/projects/{pid}/qa", headers=headers).json()
    assert len(reports) == 1 and reports[0]["report"]["id"] == run2["id"]

    # Filters work
    errors_only = client.get(f"/api/projects/{pid}/qa/findings?language_code=ar&severity=error", headers=headers).json()
    assert errors_only["items"] and all(i["severity"] == "error" for i in errors_only["items"])
    by_rule_filter = client.get(f"/api/projects/{pid}/qa/findings?language_code=ar&rule=missing_placeholder", headers=headers).json()
    assert by_rule_filter["total"] == 1
    assert findings["rule_counts"]["missing_placeholder"] == 1


def test_qa_rerun_after_fix_clears_finding(client):
    headers, pid, by_key = _setup(client)
    client.post(f"/api/projects/{pid}/qa", headers=headers, json={"language_code": "ar"})
    # Fix the missing placeholder and the missing translation
    set_translation(client, headers, by_key["greeting"], "ar", "مرحبا {name}، أهلا بك!")
    set_translation(client, headers, by_key["nodata"], "ar", "هذا النص ليس له ترجمة بعد.")
    run = client.post(f"/api/projects/{pid}/qa", headers=headers, json={"language_code": "ar"}).json()["reports"][0]
    findings = client.get(f"/api/projects/{pid}/qa/findings?language_code=ar&page_size=200", headers=headers).json()
    assert findings["rule_counts"].get("missing_placeholder", 0) == 0
    assert findings["rule_counts"].get("missing_translation", 0) == 0
    assert run["translated_count"] == 8


def test_qa_english_rules_broken_tags_and_empty(client):
    headers = auth_headers(client, "qa2@example.com", "QA Two")
    project = make_project(client, headers, name="QA FR", targets=("fr",))
    pid = project["id"]
    src = {"bold": "<b>Bold</b> {name}", "same": "Options", "empty": "Will be empty", "ok": "Continue"}
    assert upload(client, headers, pid, "en.json", json.dumps(src)).status_code == 201
    items = client.get(f"/api/projects/{pid}/strings?language_code=fr&page_size=50", headers=headers).json()["items"]
    ids = {s["key"]: s["id"] for s in items}
    set_translation(client, headers, ids["bold"], "fr", "Gras {name}")  # missing tags
    set_translation(client, headers, ids["same"], "fr", "Options")  # untranslated
    # Simulate legacy data: an in-review translation with empty text (the API
    # normally resets empty text to 'untranslated').
    from app.database import SessionLocal
    from app.models import Translation

    set_translation(client, headers, ids["empty"], "fr", "Sera vide", status="in_review")
    db = SessionLocal()
    try:
        row = db.query(Translation).filter(Translation.string_id == ids["empty"], Translation.language_code == "fr").first()
        row.text = ""
        row.status = "in_review"
        db.commit()
    finally:
        db.close()
    set_translation(client, headers, ids["ok"], "fr", "Continuer", status="approved")

    run = client.post(f"/api/projects/{pid}/qa", headers=headers, json={"language_code": "fr"})
    assert run.status_code == 200, run.text
    findings = client.get(f"/api/projects/{pid}/qa/findings?language_code=fr&page_size=100", headers=headers).json()
    assert findings["rule_counts"].get("broken_tags", 0) >= 1
    assert findings["rule_counts"].get("untranslated", 0) >= 1
    assert findings["rule_counts"].get("empty_translation", 0) == 1
    # Arabic-specific rules must not fire for French
    assert "arabic_punctuation" not in findings["rule_counts"]


def test_qa_requires_target_language_and_permission(client):
    headers = auth_headers(client, "qa3@example.com", "QA Three")
    project = make_project(client, headers, name="No targets", targets=())
    r = client.post(f"/api/projects/{project['id']}/qa", headers=headers, json={})
    assert r.status_code == 400
    bad = client.post(f"/api/projects/{project['id']}/qa", headers=headers, json={"language_code": "ar"})
    assert bad.status_code == 404
