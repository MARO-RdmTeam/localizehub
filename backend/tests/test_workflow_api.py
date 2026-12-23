from __future__ import annotations

import io
import json as jsonlib
import uuid
import zipfile

from conftest import auth_headers, make_project, register, set_translation, upload

from app.database import SessionLocal
from app.models import AIProviderConfig, Workspace


def _set_plan(plan: str) -> None:
    db = SessionLocal()
    try:
        for ws in db.query(Workspace).all():
            ws.plan = plan
        db.commit()
    finally:
        db.close()


def _db_session():
    return SessionLocal()


# ------------------------------------------------------------ projects


def test_project_lifecycle_and_cross_user_isolation(client):
    alice = auth_headers(client, "alice2@example.com", "Alice")
    bob = auth_headers(client, "bob2@example.com", "Bob")

    project = make_project(client, alice, name="My Game", targets=("ar", "fr"))
    pid = project["id"]
    assert project["source_language"] == "en"
    assert {l["code"] for l in project["languages"]} == {"en", "ar", "fr"}

    renamed = client.patch(f"/api/projects/{pid}", headers=alice, json={"name": "My Game v2", "description": "new desc"})
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "My Game v2"

    # Bob cannot see or touch Alice's project
    assert client.get(f"/api/projects/{pid}", headers=bob).status_code == 404
    assert client.patch(f"/api/projects/{pid}", headers=bob, json={"name": "Hacked"}).status_code == 404
    assert client.delete(f"/api/projects/{pid}", headers=bob).status_code == 404
    assert client.get(f"/api/projects/{pid}/strings", headers=bob).status_code == 404
    assert client.get(f"/api/projects/{pid}/files", headers=bob).status_code == 404
    assert client.get(f"/api/projects/{pid}/qa", headers=bob).status_code == 404
    assert client.post(f"/api/projects/{pid}/qa", headers=bob, json={}).status_code == 404
    assert upload(client, bob, pid, "x.json", '{"a":"b"}').status_code == 404
    assert client.get("/api/projects", headers=bob).json() == []
    assert client.get("/api/projects", headers=alice).json()[0]["id"] == pid

    # Duplicate copies files/strings/glossary, not translations
    assert upload(client, alice, pid, "en.json", '{"title":"Hello","id":"x1"}').status_code == 201
    dup = client.post(f"/api/projects/{pid}/duplicate", headers=alice)
    assert dup.status_code == 201, dup.text
    dup_body = dup.json()
    assert dup_body["name"] == "My Game v2 (copy)"
    assert dup_body["id"] != pid
    assert dup_body["total_strings"] == 1
    dup_files = client.get(f"/api/projects/{dup_body['id']}/files", headers=alice).json()
    assert dup_files[0]["filename"] == "en.json"

    # Add / update / remove language
    add = client.post(f"/api/projects/{pid}/languages", headers=alice, json={"code": "de", "tone": "formal", "formality": "formal", "style": "short", "context_notes": "fantasy RPG"})
    assert add.status_code == 201
    assert add.json()["tone"] == "formal"
    upd = client.patch(f"/api/projects/{pid}/languages/de", headers=alice, json={"tone": "casual"})
    assert upd.status_code == 200 and upd.json()["tone"] == "casual"
    assert client.delete(f"/api/projects/{pid}/languages/en", headers=alice).status_code == 400
    assert client.delete(f"/api/projects/{pid}/languages/de", headers=alice).status_code == 204
    assert client.delete(f"/api/projects/{pid}", headers=alice).status_code == 204
    assert client.get(f"/api/projects/{pid}", headers=alice).status_code == 404


# ------------------------------------------------------------ import + strings


def test_upload_validation_errors_are_clear(client):
    headers = auth_headers(client, "imp@example.com", "Importer")
    pid = make_project(client, headers)["id"]

    exe = upload(client, headers, pid, "malware.exe", "MZ binary")
    assert exe.status_code == 422
    assert "unsupported file format" in exe.json()["detail"].lower()

    bad_json = upload(client, headers, pid, "broken.json", '{"a": "Missing brace"')
    assert bad_json.status_code == 422
    assert bad_json.json()["detail"]["code"] == "parse_error"
    assert "broken.json" in bad_json.json()["detail"]["message"]

    empty = upload(client, headers, pid, "empty.json", "")
    assert empty.status_code == 422

    # Disallowed format for the plan
    _set_plan("free")
    xliff = '<xliff version="1.2" xmlns="urn:oasis:names:tc:xliff:document:1.2"><file><body><trans-unit id="1"><source>Hi</source></trans-unit></body></file></xliff>'
    blocked = upload(client, headers, pid, "game.xlf", xliff)
    assert blocked.status_code == 403
    assert "XLIFF" in blocked.json()["detail"]
    ok = upload(client, headers, pid, "ok.json", '{"hello": "Hello"}')
    assert ok.status_code == 201


def test_import_duplicates_metadata_and_strings_workspace(client):
    headers = auth_headers(client, "str@example.com", "Strings")
    pid = make_project(client, headers, targets=("ar",))["id"]
    content = jsonlib.dumps(
        {
            "id": "game-1",
            "menu": {"start": "Start Game", "quit": "Quit Game", "icon": "ui/icon.png"},
            "tutorial": {"start": "Start Game", "tip": "Use {key} to move"},
        }
    )
    up = upload(client, headers, pid, "en.json", content)
    assert up.status_code == 201, up.text
    body = up.json()
    assert body["translatable_count"] == 4
    assert body["duplicate_count"] == 1
    assert body["non_translatable_count"] == 2
    assert body["format"] == "json" and body["encoding"] == "utf-8"
    assert any("duplicate" in w.lower() for w in body["warnings"])

    listing = client.get(f"/api/projects/{pid}/strings?language_code=ar", headers=headers).json()
    assert listing["total"] == 4
    assert listing["status_counts"]["untranslated"] == 4
    keys = [i["key"] for i in listing["items"]]
    assert keys == ["menu.start", "menu.quit", "tutorial.start", "tutorial.tip"]
    dup_item = next(i for i in listing["items"] if i["key"] == "tutorial.start")
    assert dup_item["is_duplicate"] is True

    # Pagination
    page1 = client.get(f"/api/projects/{pid}/strings?language_code=ar&page=1&page_size=2", headers=headers).json()
    page2 = client.get(f"/api/projects/{pid}/strings?language_code=ar&page=2&page_size=2", headers=headers).json()
    assert len(page1["items"]) == 2 and len(page2["items"]) == 2
    assert page1["total"] == 4
    assert {i["id"] for i in page1["items"]}.isdisjoint({i["id"] for i in page2["items"]})

    # Search
    found = client.get(f"/api/projects/{pid}/strings?language_code=ar&search=tutorial", headers=headers).json()
    assert found["total"] == 2
    found_src = client.get(f"/api/projects/{pid}/strings?language_code=ar&search=Start", headers=headers).json()
    assert found_src["total"] == 2

    # Translation autosave, status filters, history
    sid = listing["items"][0]["id"]
    r = set_translation(client, headers, sid, "ar", "ابدأ اللعبة")
    assert r.status_code == 200, r.text
    assert r.json()["translation"]["status"] == "in_review"
    assert r.json()["translation"]["origin"] == "manual"

    r2 = set_translation(client, headers, sid, "ar", "ابدأ اللعبة الآن")
    assert r2.json()["translation"]["text"] == "ابدأ اللعبة الآن"
    history = client.get(f"/api/strings/{sid}?language_code=ar", headers=headers).json()["history"]
    assert len(history) == 2
    assert history[0]["text"] == "ابدأ اللعبة الآن"

    detail = client.get(f"/api/strings/{sid}?language_code=ar", headers=headers).json()
    assert detail["direction"]["target_is_rtl"] is True
    assert detail["direction"]["target"] == "rtl"
    assert detail["source_text"] == "Start Game"
    assert detail["file_name"] == "en.json"
    assert detail["can_approve"] is True

    # Approve then filter
    approved = set_translation(client, headers, sid, "ar", status="approved")
    assert approved.json()["translation"]["status"] == "approved"
    only_approved = client.get(f"/api/projects/{pid}/strings?language_code=ar&status=approved", headers=headers).json()
    assert only_approved["total"] == 1 and only_approved["items"][0]["id"] == sid
    only_untranslated = client.get(f"/api/projects/{pid}/strings?language_code=ar&status=untranslated", headers=headers).json()
    assert only_untranslated["total"] == 3
    # Search inside translation text
    in_translation = client.get(f"/api/projects/{pid}/strings?language_code=ar&search=الآن", headers=headers).json()
    assert in_translation["total"] == 1

    # Live placeholder warnings on save
    tip_id = next(i["id"] for i in listing["items"] if i["key"] == "tutorial.tip")
    warn = set_translation(client, headers, tip_id, "ar", "استخدم للتحرك")
    rules = {w["rule"] for w in warn.json()["live_warnings"]}
    assert "missing_placeholder" in rules

    # Bulk actions
    other_ids = [i["id"] for i in client.get(f"/api/projects/{pid}/strings?language_code=ar", headers=headers).json()["items"] if i["id"] != sid]
    set_translation(client, headers, other_ids[0], "ar", "غادر اللعبة")
    bulk = client.post("/api/strings/bulk", headers=headers, json={"string_ids": other_ids, "language_code": "ar", "action": "approve"})
    assert bulk.status_code == 200
    assert bulk.json()["updated"] == 2  # other_ids[0] and tutorial.tip have translations
    assert bulk.json()["skipped"] == 1  # one string has no translation
    bulk_reset = client.post("/api/strings/bulk", headers=headers, json={"string_ids": [other_ids[0]], "language_code": "ar", "action": "untranslated"})
    assert bulk_reset.json()["updated"] == 1
    assert client.get(f"/api/strings/{other_ids[0]}?language_code=ar", headers=headers).json()["translation"]["status"] == "untranslated"

    # Invalid language
    assert client.get(f"/api/projects/{pid}/strings?language_code=de", headers=headers).status_code == 404
    assert client.patch(f"/api/strings/{sid}/translation", headers=headers, json={"language_code": "en", "text": "x"}).status_code == 404


# ------------------------------------------------------------ glossary


def test_glossary_crud_import_export_and_suggest(client):
    headers = auth_headers(client, "gloss@example.com", "Glossary")
    pid = make_project(client, headers, targets=("ar", "fr"))["id"]

    created = client.post(
        f"/api/projects/{pid}/glossary",
        headers=headers,
        json={
            "source_term": "Sword",
            "target_term": "سيف",
            "target_language": "ar",
            "description": "Weapon",
            "context": "Inventory",
            "category": "items",
            "notes": "Use the short form",
            "locked": True,
        },
    )
    assert created.status_code == 201, created.text
    entry = created.json()
    assert entry["locked"] is True and entry["source_language"] == "en"

    dup = client.post(f"/api/projects/{pid}/glossary", headers=headers, json={"source_term": "sword", "target_term": "x", "target_language": "ar"})
    assert dup.status_code == 409

    upd = client.patch(f"/api/glossary/{entry['id']}", headers=headers, json={"notes": "Updated", "locked": False})
    assert upd.status_code == 200 and upd.json()["notes"] == "Updated" and upd.json()["locked"] is False

    # Import CSV
    csv_data = "source_term,target_term,target_language,description,locked\nPotion,جرعة,ar,Healing item,true\nSword,Épée,fr,Weapon,false\nBad,,ar,Missing target,false\nUnknown,Ü,de,Not in project,false\n"
    imp = client.post(
        f"/api/projects/{pid}/glossary/import",
        headers=headers,
        files={"file": ("glossary.csv", csv_data.encode("utf-8"), "text/csv")},
    )
    assert imp.status_code == 200, imp.text
    assert imp.json()["imported"] == 2
    assert imp.json()["skipped"] == 2
    assert len(imp.json()["errors"]) == 2

    exp_csv = client.get(f"/api/projects/{pid}/glossary/export?format=csv&target_language=ar", headers=headers)
    assert exp_csv.status_code == 200
    assert "Potion" in exp_csv.text and "Sword" in exp_csv.text and "Épée" not in exp_csv.text
    exp_json = client.get(f"/api/projects/{pid}/glossary/export?format=json", headers=headers)
    assert len(exp_json.json()) == 3

    listing = client.get(f"/api/projects/{pid}/glossary?target_language=ar&search=potion", headers=headers).json()
    assert len(listing) == 1 and listing[0]["source_term"] == "Potion"

    suggest = client.get(f"/api/projects/{pid}/glossary/suggest?text=The Sword%20and%20the%20Potion&language_code=ar", headers=headers).json()
    assert {s["source_term"] for s in suggest} == {"Sword", "Potion"}

    # Used in the editor detail panel
    assert upload(client, headers, pid, "en.json", '{"a": "Take the Sword"}').status_code == 201
    sid = client.get(f"/api/projects/{pid}/strings?language_code=ar", headers=headers).json()["items"][0]["id"]
    detail = client.get(f"/api/strings/{sid}?language_code=ar", headers=headers).json()
    assert detail["glossary_suggestions"][0]["source_term"] == "Sword"

    assert client.delete(f"/api/glossary/{entry['id']}", headers=headers).status_code == 204
    assert client.get(f"/api/projects/{pid}/glossary", headers=headers).json().__len__() == 2


# ------------------------------------------------------------ exports


def test_export_validation_and_zip_integrity(client):
    headers = auth_headers(client, "exp@example.com", "Exporter")
    pid = make_project(client, headers, name="Export Game", targets=("ar", "fr"))["id"]
    json_src = jsonlib.dumps({"menu": {"title": "Start Game", "quit": "Quit"}, "id": "keep-me", "version": 2})
    csv_src = "key,text,note\nhero,Hello {name},greeting\nbye,Goodbye,farewell\n"
    assert upload(client, headers, pid, "game.json", json_src).status_code == 201
    assert upload(client, headers, pid, "ui.csv", csv_src).status_code == 201
    ar_items = client.get(f"/api/projects/{pid}/strings?language_code=ar&page_size=100", headers=headers).json()["items"]
    by_key = {(i["file_name"], i["key"]): i["id"] for i in ar_items}

    # Nothing translated yet -> validation fails
    val = client.post(f"/api/projects/{pid}/exports/validate", headers=headers, json={"languages": ["ar"]}).json()
    assert val["ok"] is False
    assert len(val["errors"]) == 4
    assert val["errors"][0]["code"] == "missing_translation"
    blocked = client.post(f"/api/projects/{pid}/exports/download", headers=headers, json={"languages": ["ar"]})
    assert blocked.status_code == 422
    assert blocked.json()["detail"]["code"] == "export_validation_failed"

    # Translate all Arabic strings
    set_translation(client, headers, by_key[("game.json", "menu.title")], "ar", "ابدأ اللعبة")
    set_translation(client, headers, by_key[("game.json", "menu.quit")], "ar", "خروج")
    set_translation(client, headers, by_key[("ui.csv", "hero")], "ar", "مرحبا {name}")
    set_translation(client, headers, by_key[("ui.csv", "bye")], "ar", "وداعا")

    val_ok = client.post(f"/api/projects/{pid}/exports/validate", headers=headers, json={"languages": ["ar"]}).json()
    assert val_ok["ok"] is True
    assert val_ok["zip_available"] is True
    assert len(val_ok["files"]) == 2

    # Multi-file, single language -> ZIP
    resp = client.post(f"/api/projects/{pid}/exports/download", headers=headers, json={"languages": ["ar"]})
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"] == "application/zip"
    zf = zipfile.ZipFile(io.BytesIO(resp.content))
    names = set(zf.namelist())
    assert names == {"ar/game.json", "ar/ui.csv"}
    exported_json = jsonlib.loads(zf.read("ar/game.json").decode("utf-8"))
    assert exported_json["menu"]["title"] == "ابدأ اللعبة"
    assert exported_json["menu"]["quit"] == "خروج"
    assert exported_json["id"] == "keep-me"
    assert exported_json["version"] == 2
    exported_csv = zf.read("ar/ui.csv").decode("utf-8")
    assert "مرحبا {name}" in exported_csv and "note" in exported_csv and "farewell" in exported_csv

    # Multiple languages with untranslated French allowed -> source text kept, not dropped
    multi = client.post(
        f"/api/projects/{pid}/exports/download",
        headers=headers,
        json={"languages": ["ar", "fr"], "allow_untranslated": True},
    )
    assert multi.status_code == 200
    zf2 = zipfile.ZipFile(io.BytesIO(multi.content))
    assert {"ar/game.json", "ar/ui.csv", "fr/game.json", "fr/ui.csv"} <= set(zf2.namelist())
    fr_json = jsonlib.loads(zf2.read("fr/game.json").decode("utf-8"))
    assert fr_json["menu"]["title"] == "Start Game"  # source kept when untranslated
    assert fr_json["id"] == "keep-me"

    # Single file + single language -> direct file, original format
    single = client.post(
        f"/api/projects/{pid}/exports/download",
        headers=headers,
        json={"languages": ["ar"], "file_ids": [val_ok["files"][0]["file_id"]]},
    )
    assert single.status_code == 200
    assert single.headers["content-type"].startswith("application/json") or single.headers["content-type"].startswith("text/csv")

    # Placeholder mismatch produces a warning (not silent)
    set_translation(client, headers, by_key[("ui.csv", "hero")], "ar", "مرحبا")
    val_warn = client.post(f"/api/projects/{pid}/exports/validate", headers=headers, json={"languages": ["ar"]}).json()
    assert any(w["code"] == "placeholder_mismatch" for w in val_warn["warnings"])

    # Free plan cannot download ZIP (multi output)
    _set_plan("free")
    zip_blocked = client.post(f"/api/projects/{pid}/exports/download", headers=headers, json={"languages": ["ar"]})
    assert zip_blocked.status_code == 403
    assert "ZIP" in zip_blocked.json()["detail"]

    # Non-target language rejected by validation
    _set_plan("studio")
    bad_lang = client.post(f"/api/projects/{pid}/exports/validate", headers=headers, json={"languages": ["de"]}).json()
    assert bad_lang["ok"] is False
    assert any(e["code"] == "invalid_language" for e in bad_lang["errors"])


# ------------------------------------------------------------ AI translation


class FakeResponse:
    def __init__(self, status_code: int, data: dict):
        self.status_code = status_code
        self._data = data

    def json(self):
        return self._data


def _fake_post(calls: list, status_code: int = 200, transform=None):
    def fake_post(url, headers=None, json=None, params=None, timeout=None):
        calls.append({"url": url, "headers": headers or {}, "body": json, "params": params})
        if status_code != 200:
            return FakeResponse(status_code, {"error": {"message": "Incorrect API key provided"}})
        items = jsonlib.loads(json["messages"][1]["content"])["strings"]
        if transform:
            texts = [transform(it["text"]) for it in items]
        else:
            texts = [f"AR {it['text']}" for it in items]
        content = jsonlib.dumps({"translations": texts})
        return FakeResponse(200, {"choices": [{"message": {"content": content}}]})

    return fake_post


def test_ai_provider_security_and_translation_job(client, monkeypatch):
    import app.services.ai_providers as providers

    headers = auth_headers(client, "ai@example.com", "AI User")
    pid = make_project(client, headers, targets=("ar",))["id"]
    src = {"greet": "Hello {name}, press <b>F</b>", "menu": "Start Game", "count": "You have %d coins"}
    assert upload(client, headers, pid, "en.json", jsonlib.dumps(src)).status_code == 201

    # Provider config: key is encrypted and never returned
    created = client.post(
        "/api/workspaces/ai-providers",
        headers=headers,
        json={
            "name": "My OpenAI",
            "provider_type": "openai_compatible",
            "base_url": "https://api.openai.com/v1",
            "model": "gpt-4o-mini",
            "api_key": "sk-secret-test-key-123",
            "is_default": True,
        },
    )
    assert created.status_code == 201, created.text
    provider = created.json()
    assert provider["has_api_key"] is True
    assert "api_key" not in provider and "sk-secret" not in jsonlib.dumps(provider)
    listing = client.get("/api/workspaces/ai-providers", headers=headers)
    assert "sk-secret" not in listing.text
    db = _db_session()
    try:
        row = db.get(AIProviderConfig, provider["id"])
        assert row.api_key_encrypted and "sk-secret" not in row.api_key_encrypted
    finally:
        db.close()

    # Inventory of strings
    items = client.get(f"/api/projects/{pid}/strings?language_code=ar", headers=headers).json()["items"]
    by_key = {s["key"]: s["id"] for s in items}

    calls: list = []
    monkeypatch.setattr(providers.httpx, "post", _fake_post(calls))

    # Batch translation job (background task runs inside TestClient request)
    job = client.post(
        f"/api/projects/{pid}/ai/translate",
        headers=headers,
        json={"language_code": "ar", "scope": "selected", "string_ids": [by_key["greet"], by_key["count"]]},
    )
    assert job.status_code == 202, job.text
    job_body = job.json()
    assert job_body["total"] == 2
    assert len(calls) == 1
    sent = calls[0]
    assert sent["url"] == "https://api.openai.com/v1/chat/completions"
    assert sent["headers"]["Authorization"] == "Bearer sk-secret-test-key-123"
    user_prompt = jsonlib.loads(sent["body"]["messages"][1]["content"])["strings"]
    # Placeholders/tags are protected before they reach the provider
    assert "{" not in user_prompt[0]["text"] and "<b>" not in user_prompt[0]["text"]
    assert "⟦0⟧" in user_prompt[0]["text"]
    system_prompt = sent["body"]["messages"][0]["content"]
    assert "protected markers" in system_prompt and "Never invent" in system_prompt

    final_job = client.get(f"/api/jobs/{job_body['id']}", headers=headers).json()
    assert final_job["status"] == "done"
    assert final_job["done"] == 2 and final_job["failed"] == 0

    detail = client.get(f"/api/strings/{by_key['greet']}?language_code=ar", headers=headers).json()
    tr = detail["translation"]
    assert tr["status"] == "ai_draft"
    assert tr["origin"] == "ai"
    assert tr["ai_provider"] == "My OpenAI"
    # Markers restored to the original placeholders and tags
    assert tr["text"] == "AR Hello {name}, press <b>F</b>"
    assert detail["history"][0]["origin"] == "ai"
    # Usage recorded
    ws = client.get("/api/workspaces/current", headers=headers).json()
    assert ws["usage"]["ai_chars_used"] == len(src["greet"]) + len(src["count"])

    # Running again without overwrite skips translated strings
    again = client.post(
        f"/api/projects/{pid}/ai/translate",
        headers=headers,
        json={"language_code": "ar", "scope": "selected", "string_ids": [by_key["greet"], by_key["menu"]]},
    )
    assert again.status_code == 202
    assert again.json()["total"] == 1
    assert len(calls) == 2

    # Single-string suggestion does not save a translation
    suggest = client.post(
        f"/api/projects/{pid}/ai/suggest",
        headers=headers,
        json={"string_id": by_key["count"], "language_code": "ar"},
    )
    assert suggest.status_code == 200, suggest.text
    assert suggest.json()["text"] == "AR You have %d coins"
    assert client.get(f"/api/strings/{by_key['count']}?language_code=ar", headers=headers).json()["translation"]["text"] == "AR You have %d coins"

    # Provider error -> failed job with a safe message (no key leak)
    monkeypatch.setattr(providers.httpx, "post", _fake_post(calls, status_code=401))
    failed_job = client.post(
        f"/api/projects/{pid}/ai/translate",
        headers=headers,
        json={"language_code": "ar", "scope": "selected", "string_ids": [by_key["menu"]], "overwrite": True},
    )
    assert failed_job.status_code == 202
    failed = client.get(f"/api/jobs/{failed_job.json()['id']}", headers=headers).json()
    assert failed["status"] == "failed"
    assert "rejected the API key" in failed["error"]
    assert "sk-secret" not in failed["error"]

    # Provider that breaks markers -> draft is rejected, not saved
    monkeypatch.setattr(providers.httpx, "post", _fake_post(calls, transform=lambda t: "no markers here"))
    breaking = client.post(
        f"/api/projects/{pid}/ai/translate",
        headers=headers,
        json={"language_code": "ar", "scope": "selected", "string_ids": [by_key["greet"]], "overwrite": True},
    )
    assert breaking.status_code == 202
    job3 = client.get(f"/api/jobs/{breaking.json()['id']}", headers=headers).json()
    assert job3["failed"] == 1 and job3["done"] == 0
    assert client.get(f"/api/strings/{by_key['greet']}?language_code=ar", headers=headers).json()["translation"]["text"] == "AR Hello {name}, press <b>F</b>"

    # Other users cannot read the job
    other = auth_headers(client, "other-ai@example.com", "Other")
    assert client.get(f"/api/jobs/{job_body['id']}", headers=other).status_code == 404


def test_ai_quota_and_no_provider(client, monkeypatch):
    headers = auth_headers(client, "quota@example.com", "Quota")
    pid = make_project(client, headers, targets=("ar",))["id"]
    long_text = "Long text " * 700  # 6300 characters > free plan 5000 limit
    assert upload(client, headers, pid, "en.json", jsonlib.dumps({"long": long_text})).status_code == 201
    sid = client.get(f"/api/projects/{pid}/strings?language_code=ar", headers=headers).json()["items"][0]["id"]

    # No provider configured -> clear 400 (manual translation still works)
    no_provider = client.post(f"/api/projects/{pid}/ai/translate", headers=headers, json={"language_code": "ar", "scope": "project"})
    assert no_provider.status_code == 400
    assert "No AI provider" in no_provider.json()["detail"]
    manual = set_translation(client, headers, sid, "ar", "نص طويل")
    assert manual.status_code == 200

    client.post(
        "/api/workspaces/ai-providers",
        headers=headers,
        json={"name": "Local", "provider_type": "openai_compatible", "base_url": "http://localhost:11434/v1", "model": "llama3", "is_default": True},
    )
    _set_plan("free")
    import app.services.ai_providers as providers

    monkeypatch.setattr(providers.httpx, "post", _fake_post([]))
    # overwrite=true -> needs 6300 chars but free plan allows 5000
    over = client.post(
        f"/api/projects/{pid}/ai/translate",
        headers=headers,
        json={"language_code": "ar", "scope": "project", "overwrite": True},
    )
    assert over.status_code == 402
    detail = over.json()["detail"]
    assert detail["code"] == "ai_quota_exceeded"
    assert detail["limit"] == 5000

    # Billing is not configured -> honest 503, no fake payments
    billing = client.post("/api/billing/checkout", headers=headers, json={"plan": "indie"})
    assert billing.status_code == 503
    assert billing.json()["detail"]["code"] == "billing_not_configured"


# ------------------------------------------------------------ collaboration + permissions


def test_workspace_invites_roles_and_permissions(client):
    owner = auth_headers(client, "owner@example.com", "Owner")
    translator = auth_headers(client, "translator@example.com", "Trans")
    reviewer = auth_headers(client, "reviewer@example.com", "Rev")
    outsider = auth_headers(client, "outsider@example.com", "Out")

    pid = make_project(client, owner, name="Team Game", targets=("ar",))["id"]
    assert upload(client, owner, pid, "en.json", '{"a": "Hello world"}').status_code == 201
    sid = client.get(f"/api/projects/{pid}/strings?language_code=ar", headers=owner).json()["items"][0]["id"]

    # Invite translator
    inv = client.post("/api/workspaces/invites", headers=owner, json={"email": "translator@example.com", "role": "translator"})
    assert inv.status_code == 201, inv.text
    token = inv.json()["dev_invite_token"]
    # Wrong account cannot accept
    wrong = client.post("/api/workspaces/invites/accept", headers=reviewer, json={"token": token})
    assert wrong.status_code == 403
    # Right account accepts
    accepted = client.post("/api/workspaces/invites/accept", headers=translator, json={"token": token})
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["role"] == "translator"
    # Token single use
    assert client.post("/api/workspaces/invites/accept", headers=translator, json={"token": token}).status_code == 400

    inv2 = client.post("/api/workspaces/invites", headers=owner, json={"email": "reviewer@example.com", "role": "reviewer"})
    assert client.post("/api/workspaces/invites/accept", headers=reviewer, json={"token": inv2.json()["dev_invite_token"]}).status_code == 200

    # Outsider still has no access
    assert client.get(f"/api/projects/{pid}", headers=outsider).status_code == 404

    # Translator: can edit text, cannot approve, cannot manage project, cannot invite or configure AI
    edit = set_translation(client, translator, sid, "ar", "مرحبا بالعالم")
    assert edit.status_code == 200
    assert client.patch(f"/api/strings/{sid}/translation", headers=translator, json={"language_code": "ar", "status": "approved"}).status_code == 403
    assert client.post("/api/strings/bulk", headers=translator, json={"string_ids": [sid], "language_code": "ar", "action": "approve"}).status_code == 403
    assert client.patch(f"/api/projects/{pid}", headers=translator, json={"name": "X"}).status_code == 403
    assert client.delete(f"/api/projects/{pid}", headers=translator).status_code == 403
    assert client.post("/api/workspaces/invites", headers=translator, json={"email": "x@example.com", "role": "translator"}).status_code == 403
    assert client.post("/api/workspaces/ai-providers", headers=translator, json={"name": "x", "provider_type": "libretranslate"}).status_code == 403
    assert upload(client, translator, pid, "more.json", '{"b": "More text"}').status_code == 201

    # Reviewer: can approve, cannot upload, cannot manage project
    assert set_translation(client, reviewer, sid, "ar", status="approved").status_code == 200
    assert upload(client, reviewer, pid, "nope.json", '{"c": "Nope"}').status_code == 403
    assert client.patch(f"/api/projects/{pid}", headers=reviewer, json={"name": "X"}).status_code == 403

    # Translator cannot mark needs_changes on approval-only? needs_changes requires edit perm -> allowed for translator
    assert client.patch(f"/api/strings/{sid}/translation", headers=translator, json={"language_code": "ar", "status": "needs_changes"}).status_code == 200
    assert client.patch(f"/api/strings/{sid}/translation", headers=translator, json={"language_code": "ar", "status": "approved"}).status_code == 403

    # Admin role management: only owner can promote to admin
    members = client.get("/api/workspaces/members", headers=owner).json()
    trans_id = next(m["user_id"] for m in members if m["email"] == "translator@example.com")
    owner_id = next(m["user_id"] for m in members if m["email"] == "owner@example.com")
    rev_id = next(m["user_id"] for m in members if m["email"] == "reviewer@example.com")
    assert client.patch(f"/api/workspaces/members/{trans_id}", headers=owner, json={"role": "admin"}).status_code == 200
    assert client.patch(f"/api/workspaces/members/{rev_id}", headers=translator, json={"role": "admin"}).status_code == 403
    # Admin can manage members (translator->admin) and projects
    assert client.patch(f"/api/projects/{pid}", headers=translator, json={"name": "Team Game v2"}).status_code == 200
    assert client.patch(f"/api/workspaces/members/{rev_id}", headers=translator, json={"role": "reviewer"}).status_code == 200
    # Owner cannot be removed or demoted
    assert client.delete(f"/api/workspaces/members/{owner_id}", headers=translator).status_code == 403
    assert client.patch(f"/api/workspaces/members/{owner_id}", headers=owner, json={"role": "translator"}).status_code == 403
    # Remove reviewer
    assert client.delete(f"/api/workspaces/members/{rev_id}", headers=owner).status_code == 204
    assert client.get(f"/api/projects/{pid}", headers=reviewer).status_code == 404

    # Activity log records collaboration events
    activity = client.get("/api/workspaces/activity?limit=100", headers=owner).json()
    actions = {a["action"] for a in activity}
    assert {"member.invited", "member.joined", "member.role_changed", "member.removed", "project.created", "file.uploaded"} <= actions

    # Reviewer in the workspace but not the user's own? Workspace sharing: translator sees same dashboard totals
    dash = client.get("/api/dashboard", headers=translator).json()
    assert dash["stats"]["total_projects"] == 1
    assert dash["stats"]["total_strings"] >= 1


def test_plan_limits_are_enforced(client):
    headers = auth_headers(client, "limits@example.com", "Limits")
    # Default test plan is studio -> create 3 projects
    pids = [make_project(client, headers, name=f"P{i}", targets=("ar", "fr", "de"))["id"] for i in range(3)]
    _set_plan("free")

    # Free: 2 projects max
    blocked_project = client.post("/api/projects", headers=headers, json={"name": "P4", "source_language": "en", "target_languages": ["ar"]})
    assert blocked_project.status_code == 403
    assert "2 project" in blocked_project.json()["detail"]

    # Free: 2 target languages max
    p = client.post(
        "/api/projects",
        headers=headers,
        json={"name": "X", "source_language": "en", "target_languages": ["ar", "fr", "de"]},
    )
    # project limit triggers first, so check language limit on a fresh account
    other = auth_headers(client, "limits2@example.com", "Limits2")
    _set_plan("free")
    too_many_langs = client.post(
        "/api/projects",
        headers=other,
        json={"name": "Lang", "source_language": "en", "target_languages": ["ar", "fr", "de"]},
    )
    assert too_many_langs.status_code == 403
    assert "language" in too_many_langs.json()["detail"].lower()
    p_ok = make_project(client, other, name="Free Game", targets=("ar",))
    assert p_ok["languages"][1]["code"] == "ar"

    # Free: glossary feature blocked
    g = client.post(f"/api/projects/{p_ok['id']}/glossary", headers=other, json={"source_term": "Sword", "target_term": "سيف", "target_language": "ar"})
    assert g.status_code == 403
    assert "Indie" in g.json()["detail"]

    # Free: team collaboration blocked
    inv = client.post("/api/workspaces/invites", headers=other, json={"email": "someone@example.com", "role": "translator"})
    assert inv.status_code == 403
    assert "Studio" in inv.json()["detail"]

    # Free: string limit per project
    big = jsonlib.dumps({f"k{i}": f"Text number {i}" for i in range(2001)})
    too_big = upload(client, other, p_ok["id"], "big.json", big)
    assert too_big.status_code == 403
    assert "string limit" in too_big.json()["detail"].lower()

    # Free: dashboard uses real data
    dash = client.get("/api/dashboard", headers=other).json()
    assert dash["stats"]["total_projects"] == 1
    assert dash["stats"]["total_strings"] == 0
    assert dash["stats"]["ai_chars_limit"] == 5000
    assert dash["recent_projects"][0]["name"] == "Free Game"


def test_dashboard_and_public_endpoints(client):
    headers = auth_headers(client, "dash@example.com", "Dash")
    empty = client.get("/api/dashboard", headers=headers).json()
    assert empty["stats"]["total_projects"] == 0
    assert empty["recent_activity"][0]["action"] == "account.created"

    pid = make_project(client, headers, name="Dash Game", targets=("ar", "fr"))["id"]
    assert upload(client, headers, pid, "en.json", '{"a": "Hello", "b": "Goodbye"}').status_code == 201
    items = client.get(f"/api/projects/{pid}/strings?language_code=ar", headers=headers).json()["items"]
    set_translation(client, headers, items[0]["id"], "ar", "مرحبا", status="approved")
    dash = client.get("/api/dashboard", headers=headers).json()
    assert dash["stats"]["total_projects"] == 1
    assert dash["stats"]["total_strings"] == 2
    assert dash["stats"]["total_target_languages"] == 2
    assert dash["stats"]["completed_translations"] == 1
    assert dash["stats"]["translated_strings"] == 1
    assert dash["stats"]["pending_translations"] == 3  # 2 strings * 2 languages - 1 translated
    assert dash["recent_projects"][0]["progress"] == 25.0

    health = client.get("/api/health").json()
    assert health["status"] == "ok"
    plans = client.get("/api/public/plans").json()
    assert [p["key"] for p in plans] == ["free", "indie", "studio"]
    assert plans[0]["price"] == 0 and plans[2]["team"] is True
    formats = client.get("/api/public/formats").json()
    assert {f["format"] for f in formats} == {"json", "csv", "txt", "po", "yaml", "xliff", "resx", "xml"}
    assert client.get("/api/public/arabic").json()["font_recommendations"]


def test_rate_limit_returns_429(client):
    from app.rate_limit import limiter

    for _ in range(20):
        client.post("/api/auth/login", json={"email": f"nobody{uuid.uuid4().hex[:6]}@example.com", "password": "password123"})
    resp = client.post("/api/auth/login", json={"email": "x@example.com", "password": "password123"})
    assert resp.status_code == 429
    assert "Retry-After" in resp.headers
    limiter.reset()
