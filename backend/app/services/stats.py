from __future__ import annotations

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..models import LocalizationString, Project, ProjectLanguage, Translation, UploadedFile


def file_counts(db: Session, project_id: str) -> dict[str, int]:
    total = (
        db.query(func.count(UploadedFile.id))
        .filter(UploadedFile.project_id == project_id)
        .scalar()
        or 0
    )
    ready = (
        db.query(func.count(UploadedFile.id))
        .filter(UploadedFile.project_id == project_id, UploadedFile.status == "ready")
        .scalar()
        or 0
    )
    return {"files": total, "ready_files": ready}


def language_stats(db: Session, project_id: str, language_code: str) -> dict:
    total = (
        db.query(func.count(LocalizationString.id))
        .filter(LocalizationString.project_id == project_id, LocalizationString.is_translatable.is_(True))
        .scalar()
        or 0
    )
    rows = (
        db.query(Translation.status, func.count(Translation.id))
        .join(LocalizationString, Translation.string_id == LocalizationString.id)
        .filter(
            LocalizationString.project_id == project_id,
            LocalizationString.is_translatable.is_(True),
            Translation.language_code == language_code,
            Translation.text != "",
        )
        .group_by(Translation.status)
        .all()
    )
    by_status = {status: count for status, count in rows}
    translated = sum(by_status.values())
    approved = by_status.get("approved", 0)
    progress = round((translated / total) * 100, 1) if total else 0.0
    return {
        "total": total,
        "translated": translated,
        "untranslated": max(0, total - translated),
        "approved": approved,
        "in_review": by_status.get("in_review", 0),
        "ai_draft": by_status.get("ai_draft", 0),
        "needs_changes": by_status.get("needs_changes", 0),
        "incomplete": max(0, total - approved),
        "progress": progress,
    }


def project_stats(db: Session, project: Project) -> dict:
    total_strings = (
        db.query(func.count(LocalizationString.id))
        .filter(LocalizationString.project_id == project.id, LocalizationString.is_translatable.is_(True))
        .scalar()
        or 0
    )
    metadata_strings = (
        db.query(func.count(LocalizationString.id))
        .filter(LocalizationString.project_id == project.id, LocalizationString.is_translatable.is_(False))
        .scalar()
        or 0
    )
    duplicates = (
        db.query(func.count(LocalizationString.id))
        .filter(LocalizationString.project_id == project.id, LocalizationString.is_duplicate.is_(True))
        .scalar()
        or 0
    )
    languages = []
    for lang in sorted(project.languages, key=lambda x: (not x.is_source, x.code)):
        entry = {
            "code": lang.code,
            "is_source": lang.is_source,
            "tone": lang.tone,
            "formality": lang.formality,
            "style": lang.style,
            "context_notes": lang.context_notes,
        }
        if lang.is_source:
            entry["stats"] = {"total": total_strings, "translated": total_strings}
        else:
            entry["stats"] = language_stats(db, project.id, lang.code)
        languages.append(entry)
    return {
        "total_strings": total_strings,
        "metadata_strings": metadata_strings,
        "duplicate_strings": duplicates,
        "languages": languages,
        **file_counts(db, project.id),
    }
