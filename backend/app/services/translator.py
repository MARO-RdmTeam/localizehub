"""Translation workflow: context + glossary + placeholder protection + provider call."""
from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..config import settings
from ..crypto import decrypt_secret
from ..database import SessionLocal
from ..models import (
    AIProviderConfig,
    GlossaryEntry,
    Job,
    LocalizationString,
    Project,
    ProjectLanguage,
    Translation,
    TranslationHistory,
    UsageRecord,
    utcnow,
)
from .ai_providers import AIProviderError, DEFAULT_MODELS, translate_batch
from .placeholders import compare_placeholders, protect, restore

BATCH_SIZE = 20


class TranslationError(Exception):
    pass


class QuotaExceeded(TranslationError):
    pass


def month_start():
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc)
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0, tzinfo=None)


def ai_chars_used_this_month(db: Session, workspace_id: str) -> int:
    return int(
        db.query(func.coalesce(func.sum(UsageRecord.amount), 0))
        .filter(
            UsageRecord.workspace_id == workspace_id,
            UsageRecord.kind == "ai_chars",
            UsageRecord.created_at >= month_start(),
        )
        .scalar()
        or 0
    )


def resolve_provider(db: Session, workspace_id: str, provider_id: str | None = None) -> AIProviderConfig:
    q = db.query(AIProviderConfig).filter(AIProviderConfig.workspace_id == workspace_id)
    if provider_id:
        provider = q.filter(AIProviderConfig.id == provider_id).first()
        if not provider:
            raise TranslationError("AI provider not found")
        return provider
    provider = q.filter(AIProviderConfig.is_default.is_(True)).first() or q.order_by(AIProviderConfig.created_at.asc()).first()
    if not provider:
        raise TranslationError(
            "No AI provider is configured. Add one in Workspace settings, or translate manually."
        )
    return provider


def _glossary_entries(db: Session, project: Project, language_code: str) -> list[GlossaryEntry]:
    return (
        db.query(GlossaryEntry)
        .filter(GlossaryEntry.project_id == project.id, GlossaryEntry.target_language == language_code)
        .order_by(GlossaryEntry.locked.desc(), GlossaryEntry.source_term.asc())
        .all()
    )


def _apply_glossary_to_protected(text: str, tokens: list[str], entries: list[GlossaryEntry]) -> tuple[str, list[str]]:
    """Replace locked glossary source terms with markers that restore to the target term."""
    for entry in entries:
        if not entry.locked:
            continue
        term = entry.source_term.strip()
        if not term:
            continue
        pattern = re.escape(term)
        if re.match(r"^[\w\s'-]+$", term, re.UNICODE):
            pattern = rf"(?<!\w){pattern}(?!\w)"
        flags = re.IGNORECASE if term.isascii() else 0
        regex = re.compile(pattern, flags)
        if not regex.search(text):
            continue
        replacement_index_holder = {"done": False}

        def repl(match: re.Match) -> str:
            tokens.append(entry.target_term)
            replacement_index_holder["done"] = True
            return f"⟦{len(tokens) - 1}⟧"

        text = regex.sub(repl, text)
    return text, tokens


@dataclass
class PreparedItem:
    string_id: str
    protected_text: str
    tokens: list[str]
    source_text: str
    context: str | None


def prepare_item(source_text: str, context: str | None, entries: list[GlossaryEntry]) -> PreparedItem:
    protected, tokens = protect(source_text)
    protected, tokens = _apply_glossary_to_protected(protected, tokens, entries)
    return PreparedItem(string_id="", protected_text=protected, tokens=tokens, source_text=source_text, context=context)


def _options_for_language(db: Session, project: Project, language_code: str) -> dict:
    lang = (
        db.query(ProjectLanguage)
        .filter(ProjectLanguage.project_id == project.id, ProjectLanguage.code == language_code)
        .first()
    )
    if not lang:
        return {}
    return {
        "tone": lang.tone,
        "formality": lang.formality,
        "style": lang.style,
        "context_notes": lang.context_notes,
    }


def _call_provider(
    provider: AIProviderConfig,
    prepared: list[PreparedItem],
    source_lang: str,
    target_lang: str,
    options: dict,
    glossary: list[dict],
) -> list[str]:
    api_key = decrypt_secret(provider.api_key_encrypted)
    items = [{"text": p.protected_text, "context": p.context} for p in prepared]
    return translate_batch(
        provider.provider_type,
        provider.base_url,
        provider.model or DEFAULT_MODELS.get(provider.provider_type, ""),
        api_key,
        items,
        source_lang,
        target_lang,
        options=options,
        glossary=glossary,
    )


def _restore_and_validate(raw: str, item: PreparedItem) -> tuple[str | None, str | None]:
    restored, ok = restore(raw, item.tokens)
    if not ok:
        return None, "The AI provider changed or dropped protected placeholders. The draft was not saved."
    diff = compare_placeholders(item.source_text, restored)
    if diff["missing_variables"] or diff["extra_variables"] or diff["missing_tags"] or diff["extra_tags"]:
        return None, "The AI draft does not preserve all placeholders or tags. The draft was not saved."
    return restored.strip(), None


def suggest_translation(
    db: Session,
    workspace: "Workspace",  # noqa: F821
    project: Project,
    string: LocalizationString,
    language_code: str,
    provider_id: str | None,
    user_id: str | None,
) -> dict:
    """Generate a translation suggestion for one string without saving it."""
    provider = resolve_provider(db, workspace.id, provider_id)
    entries = _glossary_entries(db, project, language_code)
    locked = [e for e in entries if e.locked]
    item = prepare_item(string.source_text, string.context, locked)
    options = _options_for_language(db, project, language_code)
    glossary_hint = [{"source": e.source_term, "target": e.target_term} for e in entries if not e.locked]

    limit = settings.plan_limits(workspace.plan).get("ai_chars_per_month", 0)
    used = ai_chars_used_this_month(db, workspace.id)
    cost = len(string.source_text)
    if limit and used + cost > limit:
        raise QuotaExceeded("Monthly AI character limit reached for your plan. Upgrade or translate manually.")

    raw_list = _call_provider(provider, [item], project.source_language, language_code, options, glossary_hint)
    restored, error = _restore_and_validate(raw_list[0], item)
    if error:
        raise TranslationError(error)

    db.add(
        UsageRecord(
            workspace_id=workspace.id,
            user_id=user_id,
            kind="ai_chars",
            amount=cost,
            meta={"provider": provider.name, "string_id": string.id, "language": language_code},
        )
    )
    db.commit()
    diff = compare_placeholders(string.source_text, restored or "")
    return {
        "text": restored,
        "provider": provider.name,
        "provider_id": provider.id,
        "warnings": [f"Missing placeholder: {p}" for p in diff["missing_variables"]]
        + [f"Extra placeholder: {p}" for p in diff["extra_variables"]],
    }


def _upsert_translation(db: Session, string: LocalizationString, language_code: str, text: str, provider_name: str, user_id: str | None) -> None:
    tr = (
        db.query(Translation)
        .filter(Translation.string_id == string.id, Translation.language_code == language_code)
        .first()
    )
    if tr is None:
        tr = Translation(string_id=string.id, project_id=string.project_id, language_code=language_code, text="", status="untranslated")
        db.add(tr)
        db.flush()
    if tr.text == text and tr.status == "ai_draft":
        return
    tr.text = text
    tr.status = "ai_draft"
    tr.origin = "ai"
    tr.ai_provider = provider_name
    tr.updated_by = user_id
    tr.updated_at = utcnow()
    db.add(
        TranslationHistory(
            translation_id=tr.id,
            text=text,
            status="ai_draft",
            origin="ai",
            changed_by=user_id,
        )
    )


def run_translation_job(job_id: str) -> None:
    """Background worker. Uses its own DB session."""
    db = SessionLocal()
    try:
        job = db.get(Job, job_id)
        if not job:
            return
        params = job.params or {}
        project = db.get(Project, job.project_id)
        lang_code = params.get("language_code", "")
        if not project or not lang_code:
            job.status = "failed"
            job.error = "Project or language not found"
            db.commit()
            return
        from ..models import Workspace

        workspace = db.get(Workspace, job.workspace_id)
        if not workspace:
            job.status = "failed"
            job.error = "Workspace not found"
            return

        job.status = "running"
        db.commit()

        try:
            provider = resolve_provider(db, workspace.id, params.get("provider_id"))
        except TranslationError as exc:
            job.status = "failed"
            job.error = str(exc)
            db.commit()
            return

        string_ids = params.get("string_ids") or []
        if not string_ids:
            job.status = "done"
            db.commit()
            return

        entries = _glossary_entries(db, project, lang_code)
        locked = [e for e in entries if e.locked]
        glossary_hint = [{"source": e.source_term, "target": e.target_term} for e in entries if not e.locked]
        options = _options_for_language(db, project, lang_code)

        limit = settings.plan_limits(workspace.plan).get("ai_chars_per_month", 0)
        job.total = len(string_ids)
        db.commit()

        for start in range(0, len(string_ids), BATCH_SIZE):
            db.refresh(job)
            if job.status == "cancelled":
                return
            chunk_ids = string_ids[start : start + BATCH_SIZE]
            strings = (
                db.query(LocalizationString)
                .filter(LocalizationString.id.in_(chunk_ids), LocalizationString.project_id == project.id)
                .all()
            )
            by_id = {s.id: s for s in strings}
            ordered = [by_id[i] for i in chunk_ids if i in by_id]
            if not ordered:
                continue

            used = ai_chars_used_this_month(db, workspace.id)
            cost = sum(len(s.source_text) for s in ordered)
            if limit and used + cost > limit:
                job.status = "failed"
                job.error = "Monthly AI character limit reached for your plan. Upgrade the plan to continue."
                db.commit()
                return

            prepared: list[PreparedItem] = []
            for s in ordered:
                item = prepare_item(s.source_text, s.context, locked)
                item.string_id = s.id
                prepared.append(item)

            try:
                raw_list = _call_provider(
                    provider, prepared, project.source_language, lang_code, options, glossary_hint
                )
            except AIProviderError as exc:
                job.status = "failed"
                job.error = str(exc)
                db.commit()
                return
            except Exception as exc:  # noqa: BLE001 - keep the job record useful
                job.status = "failed"
                job.error = f"Unexpected provider error: {type(exc).__name__}"
                db.commit()
                return

            saved_chars = 0
            saved_count = 0
            last_error: str | None = None
            for s, item, raw in zip(ordered, prepared, raw_list):
                restored, error = _restore_and_validate(raw, item)
                if error or not restored:
                    job.failed += 1
                    last_error = error
                    continue
                _upsert_translation(db, s, lang_code, restored, provider.name, job.created_by)
                saved_chars += len(s.source_text)
                saved_count += 1

            if saved_chars:
                db.add(
                    UsageRecord(
                        workspace_id=workspace.id,
                        user_id=job.created_by,
                        kind="ai_chars",
                        amount=saved_chars,
                        meta={"provider": provider.name, "job_id": job.id, "language": lang_code},
                    )
                )
            job.done += saved_count
            job.error = last_error
            db.commit()

        db.refresh(job)
        job.status = "done"
        db.commit()
    finally:
        db.close()
