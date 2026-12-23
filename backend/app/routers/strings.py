from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, case, func, or_
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user, get_project_access, has_perm
from ..models import (
    GlossaryEntry,
    LocalizationString,
    Project,
    ProjectLanguage,
    Translation,
    TranslationHistory,
    UploadedFile,
    User,
    Workspace,
    WorkspaceMember,
    utcnow,
)
from ..schemas import BulkActionIn, TranslationUpdateIn
from ..services import arabic
from ..services.activity import log_activity
from ..services.placeholders import compare_placeholders
from ..services.qa_engine import findings_for_string

router = APIRouter(tags=["strings"])

VALID_STATUSES = ("untranslated", "ai_draft", "in_review", "approved", "needs_changes")


def _string_access(
    db: Session, user: User, string_id: str, perm: str | None = None
) -> tuple[LocalizationString, Project, Workspace, WorkspaceMember]:
    s = db.get(LocalizationString, string_id)
    if not s:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "String not found")
    project, workspace, membership = get_project_access(db, user, s.project_id, perm)
    return s, project, workspace, membership


def _target_language(db: Session, project: Project, language_code: str | None) -> str:
    langs = [l for l in project.languages if not l.is_source]
    if language_code:
        if not any(l.code == language_code for l in project.languages):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Language is not part of this project")
        if not any(l.code == language_code for l in langs):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Select a target language (not the source language)")
        return language_code
    if not langs:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This project has no target languages yet")
    return sorted(l.code for l in langs)[0]


def _translation_public(tr: Translation | None) -> dict:
    if tr is None or not (tr.text or "").strip():
        return {
            "text": tr.text if tr else "",
            "status": "untranslated",
            "origin": tr.origin if tr else "manual",
            "ai_provider": tr.ai_provider if tr else None,
            "updated_at": tr.updated_at.isoformat() if tr else None,
        }
    return {
        "text": tr.text,
        "status": tr.status,
        "origin": tr.origin,
        "ai_provider": tr.ai_provider,
        "updated_at": tr.updated_at.isoformat(),
    }


def _live_warnings(source: str, target: str, language_code: str) -> list[dict]:
    warnings: list[dict] = []
    if not (target or "").strip():
        return warnings
    diff = compare_placeholders(source, target)
    if diff["missing_variables"]:
        warnings.append({"rule": "missing_placeholder", "severity": "error", "message": "Missing placeholder(s): " + ", ".join(diff["missing_variables"])})
    if diff["extra_variables"]:
        warnings.append({"rule": "extra_placeholder", "severity": "error", "message": "Extra placeholder(s): " + ", ".join(diff["extra_variables"])})
    if diff["missing_tags"] or diff["extra_tags"]:
        warnings.append({"rule": "broken_tags", "severity": "error", "message": "Formatting tags differ from the source."})
    if arabic.is_rtl_language(language_code) and language_code.lower().startswith("ar"):
        for f in arabic.check_arabic(target):
            warnings.append({"rule": f["rule"], "severity": f["severity"], "message": f["message"], "suggestion": f.get("suggestion")})
    return warnings


def _escape_like(q: str) -> str:
    return q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _effective_status_expr():
    return case(
        (or_(Translation.id.is_(None), Translation.text == ""), "untranslated"),
        else_=Translation.status,
    )


@router.get("/api/projects/{project_id}/strings")
def list_strings(
    project_id: str,
    language_code: str | None = None,
    file_id: str | None = None,
    string_status: str | None = Query(default=None, alias="status"),
    search: str | None = None,
    duplicates_only: bool = False,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, _workspace, _membership = get_project_access(db, user, project_id)
    lang = _target_language(db, project, language_code)
    if string_status and string_status not in (*VALID_STATUSES, "all"):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Invalid status filter")

    eff = _effective_status_expr()
    join_cond = and_(Translation.string_id == LocalizationString.id, Translation.language_code == lang)
    base = (
        db.query(LocalizationString, Translation, UploadedFile.filename)
        .join(UploadedFile, LocalizationString.file_id == UploadedFile.id)
        .outerjoin(Translation, join_cond)
        .filter(
            LocalizationString.project_id == project.id,
            LocalizationString.is_translatable.is_(True),
        )
    )
    if file_id:
        base = base.filter(LocalizationString.file_id == file_id)
    if duplicates_only:
        base = base.filter(LocalizationString.is_duplicate.is_(True))
    if search and search.strip():
        pattern = f"%{_escape_like(search.strip())}%"
        base = base.filter(
            or_(
                LocalizationString.key.ilike(pattern, escape="\\"),
                LocalizationString.source_text.ilike(pattern, escape="\\"),
                Translation.text.ilike(pattern, escape="\\"),
            )
        )
    total = base.count()
    if string_status and string_status != "all":
        base = base.filter(eff == string_status)
        total = base.count()

    rows = (
        base.order_by(LocalizationString.order_index.asc(), LocalizationString.created_at.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    # Status counts for the current file filter (used by filter tabs).
    counts_q = (
        db.query(eff.label("st"), func.count(LocalizationString.id))
        .select_from(LocalizationString)
        .outerjoin(Translation, join_cond)
        .filter(
            LocalizationString.project_id == project.id,
            LocalizationString.is_translatable.is_(True),
        )
    )
    if file_id:
        counts_q = counts_q.filter(LocalizationString.file_id == file_id)
    counts = {s: 0 for s in VALID_STATUSES}
    for st, count in counts_q.group_by(eff).all():
        if st in counts:
            counts[st] = count
    counts["all"] = sum(counts[s] for s in VALID_STATUSES)

    return {
        "items": [
            {
                "id": s.id,
                "key": s.key,
                "file_id": s.file_id,
                "file_name": filename,
                "source_text": s.source_text,
                "context": s.context,
                "comment": s.comment,
                "is_duplicate": s.is_duplicate,
                "order_index": s.order_index,
                "translation": _translation_public(tr),
            }
            for s, tr, filename in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
        "language_code": lang,
        "status_counts": counts,
    }


@router.get("/api/strings/{string_id}")
def get_string(
    string_id: str,
    language_code: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    s, project, _workspace, membership = _string_access(db, user, string_id)
    lang = _target_language(db, project, language_code)
    tr = (
        db.query(Translation)
        .filter(Translation.string_id == s.id, Translation.language_code == lang)
        .first()
    )
    file = db.get(UploadedFile, s.file_id)
    history_rows = (
        db.query(TranslationHistory, User)
        .join(Translation, TranslationHistory.translation_id == Translation.id)
        .outerjoin(User, TranslationHistory.changed_by == User.id)
        .filter(Translation.string_id == s.id, Translation.language_code == lang)
        .order_by(TranslationHistory.created_at.desc())
        .limit(30)
        .all()
    )
    # Glossary suggestions that occur in this source text.
    src_low = (s.source_text or "").lower()
    glossary = (
        db.query(GlossaryEntry)
        .filter(GlossaryEntry.project_id == project.id, GlossaryEntry.target_language == lang)
        .order_by(GlossaryEntry.locked.desc())
        .all()
    )
    suggestions = [
        {
            "id": g.id,
            "source_term": g.source_term,
            "target_term": g.target_term,
            "locked": g.locked,
            "category": g.category,
            "notes": g.notes,
        }
        for g in glossary
        if g.source_term.lower() in src_low
    ]
    rtl = arabic.is_rtl_language(lang)
    return {
        "id": s.id,
        "project_id": s.project_id,
        "file_id": s.file_id,
        "file_name": file.filename if file else None,
        "key": s.key,
        "source_text": s.source_text,
        "context": s.context,
        "comment": s.comment,
        "is_duplicate": s.is_duplicate,
        "is_translatable": s.is_translatable,
        "language_code": lang,
        "translation": _translation_public(tr),
        "history": [
            {
                "id": h.id,
                "text": h.text,
                "status": h.status,
                "origin": h.origin,
                "changed_by": u.name if u else "System",
                "created_at": h.created_at.isoformat(),
            }
            for h, u in history_rows
        ],
        "glossary_suggestions": suggestions,
        "qa_findings": findings_for_string(db, project.id, lang, s.id),
        "live_warnings": _live_warnings(s.source_text, tr.text if tr else "", lang),
        "direction": {
            "source": arabic.text_direction(s.source_text),
            "target": arabic.text_direction(tr.text if tr else ""),
            "target_is_rtl": rtl,
            "fonts": arabic.ARABIC_FONT_RECOMMENDATIONS if rtl else [],
        },
        "can_approve": has_perm(membership.role, "strings:approve"),
    }


def _upsert_and_log(
    db: Session,
    s: LocalizationString,
    lang: str,
    text: str,
    new_status: str,
    user_id: str,
    origin: str,
    ai_provider: str | None,
    old_tr: Translation | None,
) -> Translation:
    tr = old_tr
    if tr is None:
        tr = Translation(string_id=s.id, project_id=s.project_id, language_code=lang, text="", status="untranslated")
        db.add(tr)
        db.flush()
    changed = tr.text != text or tr.status != new_status or (origin == "manual" and tr.origin != "manual")
    tr.text = text
    tr.status = new_status
    tr.origin = origin
    tr.ai_provider = ai_provider
    tr.updated_by = user_id
    tr.updated_at = utcnow()
    if changed:
        db.add(
            TranslationHistory(
                translation_id=tr.id,
                text=text,
                status=new_status,
                origin=origin,
                changed_by=user_id,
            )
        )
    return tr


@router.patch("/api/strings/{string_id}/translation")
def update_translation(
    string_id: str,
    payload: TranslationUpdateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    s, project, workspace, membership = _string_access(db, user, string_id, "strings:edit")
    lang = payload.language_code
    if not any(l.code == lang and not l.is_source for l in project.languages):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Target language is not part of this project")
    if payload.status == "approved" and not has_perm(membership.role, "strings:approve"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your role cannot approve translations")
    if payload.text is None and payload.status is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Send a text or a status to update")

    tr = (
        db.query(Translation)
        .filter(Translation.string_id == s.id, Translation.language_code == lang)
        .first()
    )
    old_text = tr.text if tr else ""
    old_status = (tr.status if tr and (tr.text or "").strip() else "untranslated")
    new_text = payload.text if payload.text is not None else old_text

    text_changed = new_text != old_text
    if payload.status is not None:
        new_status = payload.status
        if not new_text.strip():
            new_status = "untranslated"
    elif text_changed:
        if not new_text.strip():
            new_status = "untranslated"
        elif old_status in ("untranslated", "needs_changes", "ai_draft"):
            new_status = "in_review"
        else:
            new_status = old_status
    else:
        new_status = old_status

    if new_status == "approved" and not has_perm(membership.role, "strings:approve"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your role cannot approve translations")

    origin = tr.origin if tr else "manual"
    ai_provider = tr.ai_provider if tr else None
    if text_changed:
        origin = "manual"
        ai_provider = None
    if payload.status == "approved" and old_status != "approved":
        log_activity(db, workspace.id, user.id, "translation.approved", f"Approved a string in {lang}", project.id)
    elif payload.status == "needs_changes" and old_status != "needs_changes":
        log_activity(db, workspace.id, user.id, "translation.needs_changes", f"Marked a string as needs changes in {lang}", project.id)

    tr = _upsert_and_log(db, s, lang, new_text, new_status, user.id, origin, ai_provider, tr)
    db.commit()
    db.refresh(tr)
    return {
        "string_id": s.id,
        "language_code": lang,
        "translation": _translation_public(tr),
        "live_warnings": _live_warnings(s.source_text, tr.text, lang),
    }


def _delete_translation_rows(db: Session, string_ids: list[str], lang: str) -> int:
    rows = (
        db.query(Translation)
        .filter(Translation.string_id.in_(string_ids), Translation.language_code == lang)
        .all()
    )
    for tr in rows:
        db.query(TranslationHistory).filter(TranslationHistory.translation_id == tr.id).delete(synchronize_session=False)
        db.delete(tr)
    return len(rows)


@router.post("/api/strings/bulk")
def bulk_action(
    payload: BulkActionIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ids = list(dict.fromkeys(payload.string_ids))
    first = db.get(LocalizationString, ids[0])
    if not first:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "String not found")
    project, workspace, membership = get_project_access(db, user, first.project_id, "strings:edit")
    lang = payload.language_code
    if not any(l.code == lang and not l.is_source for l in project.languages):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Target language is not part of this project")
    if payload.action in ("approve", "needs_changes") and not has_perm(membership.role, "strings:edit"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not allowed")
    if payload.action == "approve" and not has_perm(membership.role, "strings:approve"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your role cannot approve translations")

    strings = (
        db.query(LocalizationString)
        .filter(LocalizationString.id.in_(ids), LocalizationString.project_id == project.id)
        .all()
    )
    if payload.action == "untranslated":
        count = _delete_translation_rows(db, [s.id for s in strings], lang)
        db.commit()
        return {"updated": count, "skipped": len(ids) - count}

    existing = {
        t.string_id: t
        for t in db.query(Translation)
        .filter(Translation.string_id.in_([s.id for s in strings]), Translation.language_code == lang)
        .all()
    }
    updated = 0
    skipped = 0
    for s in strings:
        tr = existing.get(s.id)
        if tr is None or not (tr.text or "").strip():
            skipped += 1
            continue
        target_status = {"approve": "approved", "needs_changes": "needs_changes", "in_review": "in_review"}[payload.action]
        if tr.status == target_status:
            skipped += 1
            continue
        tr.status = target_status
        tr.updated_by = user.id
        tr.updated_at = utcnow()
        db.add(
            TranslationHistory(
                translation_id=tr.id,
                text=tr.text,
                status=target_status,
                origin=tr.origin,
                changed_by=user.id,
            )
        )
        updated += 1
    label = {"approve": "Approved", "needs_changes": "Marked as needs changes", "in_review": "Moved to review"}[payload.action]
    log_activity(db, workspace.id, user.id, f"translation.bulk_{payload.action}", f"{label} {updated} string(s) in {lang}", project.id)
    db.commit()
    return {"updated": updated, "skipped": skipped + max(0, len(ids) - len(strings))}
