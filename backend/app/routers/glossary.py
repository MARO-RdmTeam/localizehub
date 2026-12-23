from __future__ import annotations

import csv
import io
import json

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..deps import get_current_user, get_project_access, require_perm
from ..models import GlossaryEntry, Project, User, Workspace, WorkspaceMember
from ..schemas import GlossaryCreateIn, GlossaryUpdateIn
from ..services.activity import log_activity

router = APIRouter(tags=["glossary"])


def _entry_public(g: GlossaryEntry) -> dict:
    return {
        "id": g.id,
        "project_id": g.project_id,
        "source_language": g.source_language,
        "target_language": g.target_language,
        "source_term": g.source_term,
        "target_term": g.target_term,
        "description": g.description,
        "context": g.context,
        "category": g.category,
        "notes": g.notes,
        "locked": g.locked,
        "created_at": g.created_at.isoformat(),
        "updated_at": g.updated_at.isoformat(),
    }


def _require_glossary_plan(workspace: Workspace) -> None:
    limits = settings.plan_limits(workspace.plan)
    if not limits.get("glossary"):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            f"The glossary is available on the Indie and Studio plans. Current plan: {limits.get('name', workspace.plan)}.",
        )


def _access_entry(
    db: Session, user: User, entry_id: str, perm: str | None = "glossary:manage"
) -> tuple[GlossaryEntry, Project, Workspace, WorkspaceMember]:
    entry = db.get(GlossaryEntry, entry_id)
    if not entry:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Glossary entry not found")
    project, workspace, membership = get_project_access(db, user, entry.project_id, perm)
    return entry, project, workspace, membership


def _find_duplicate(
    db: Session, project_id: str, target_language: str, source_term: str, exclude_id: str | None = None
) -> GlossaryEntry | None:
    q = db.query(GlossaryEntry).filter(
        GlossaryEntry.project_id == project_id,
        GlossaryEntry.target_language == target_language,
        func.lower(GlossaryEntry.source_term) == source_term.lower(),
    )
    if exclude_id:
        q = q.filter(GlossaryEntry.id != exclude_id)
    return q.first()


@router.get("/api/projects/{project_id}/glossary")
def list_glossary(
    project_id: str,
    search: str | None = None,
    target_language: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, _workspace, _membership = get_project_access(db, user, project_id)
    q = db.query(GlossaryEntry).filter(GlossaryEntry.project_id == project.id)
    if target_language:
        q = q.filter(GlossaryEntry.target_language == target_language)
    if search and search.strip():
        pattern = f"%{search.strip().replace('%', '')}%"
        q = q.filter(
            or_(
                GlossaryEntry.source_term.ilike(pattern),
                GlossaryEntry.target_term.ilike(pattern),
                GlossaryEntry.description.ilike(pattern),
            )
        )
    return [_entry_public(g) for g in q.order_by(GlossaryEntry.source_term.asc()).all()]


@router.post("/api/projects/{project_id}/glossary", status_code=status.HTTP_201_CREATED)
def create_glossary_entry(
    project_id: str,
    payload: GlossaryCreateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, workspace, membership = get_project_access(db, user, project_id, "glossary:manage")
    _require_glossary_plan(workspace)
    if not any(l.code == payload.target_language and not l.is_source for l in project.languages):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The target language is not part of this project")
    source_term = payload.source_term.strip()
    target_term = payload.target_term.strip()
    if not source_term or not target_term:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Source and target terms are required")
    if _find_duplicate(db, project.id, payload.target_language, source_term):
        raise HTTPException(status.HTTP_409_CONFLICT, "This source term already exists for the target language")
    entry = GlossaryEntry(
        project_id=project.id,
        source_language=payload.source_language or project.source_language,
        target_language=payload.target_language,
        source_term=source_term,
        target_term=target_term,
        description=payload.description.strip(),
        context=payload.context.strip(),
        category=payload.category.strip() or "general",
        notes=payload.notes.strip(),
        locked=payload.locked,
        created_by=user.id,
    )
    db.add(entry)
    log_activity(db, workspace.id, user.id, "glossary.created", f"Added glossary term '{source_term}'", project.id)
    db.commit()
    db.refresh(entry)
    return _entry_public(entry)


@router.patch("/api/glossary/{entry_id}")
def update_glossary_entry(
    entry_id: str,
    payload: GlossaryUpdateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    entry, project, workspace, membership = _access_entry(db, user, entry_id)
    _require_glossary_plan(workspace)
    data = payload.model_dump(exclude_unset=True)
    new_target = data.get("target_language") or entry.target_language
    if new_target != entry.target_language and not any(
        l.code == new_target and not l.is_source for l in project.languages
    ):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The target language is not part of this project")
    new_source = (data.get("source_term") or entry.source_term).strip()
    if not new_source or not (data.get("target_term") or entry.target_term).strip():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Source and target terms cannot be empty")
    duplicate = _find_duplicate(db, project.id, new_target, new_source, exclude_id=entry.id)
    if duplicate:
        raise HTTPException(status.HTTP_409_CONFLICT, "This source term already exists for the target language")
    for field in ("source_term", "target_term", "target_language", "description", "context", "category", "notes", "locked"):
        if field in data and data[field] is not None:
            value = data[field]
            if isinstance(value, str):
                value = value.strip()
            setattr(entry, field, value)
    db.commit()
    db.refresh(entry)
    return _entry_public(entry)


@router.delete("/api/glossary/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_glossary_entry(
    entry_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    entry, project, workspace, _membership = _access_entry(db, user, entry_id)
    source_term = entry.source_term
    db.delete(entry)
    log_activity(db, workspace.id, user.id, "glossary.deleted", f"Deleted glossary term '{source_term}'", project.id)
    db.commit()
    return None


@router.get("/api/projects/{project_id}/glossary/export")
def export_glossary(
    project_id: str,
    format: str = Query(default="csv", pattern="^(csv|json)$"),
    target_language: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, _workspace, _membership = get_project_access(db, user, project_id)
    q = db.query(GlossaryEntry).filter(GlossaryEntry.project_id == project.id)
    if target_language:
        q = q.filter(GlossaryEntry.target_language == target_language)
    entries = q.order_by(GlossaryEntry.source_term.asc()).all()
    safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in project.name)[:40] or "project"
    if format == "json":
        body = json.dumps([_entry_public(g) for g in entries], ensure_ascii=False, indent=2)
        return Response(
            content=body,
            media_type="application/json; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{safe_name}-glossary.json"'},
        )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["source_term", "target_term", "target_language", "source_language", "description", "context", "category", "notes", "locked"])
    for g in entries:
        writer.writerow([g.source_term, g.target_term, g.target_language, g.source_language, g.description, g.context, g.category, g.notes, "true" if g.locked else "false"])
    return Response(
        content="\ufeff" + buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}-glossary.csv"'},
    )


def _parse_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in ("1", "true", "yes", "y", "locked")


@router.post("/api/projects/{project_id}/glossary/import")
async def import_glossary(
    project_id: str,
    file: UploadFile = File(...),
    target_language: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, workspace, membership = get_project_access(db, user, project_id, "glossary:manage")
    _require_glossary_plan(workspace)
    raw = await file.read(2 * 1024 * 1024 + 1)
    if len(raw) > 2 * 1024 * 1024:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Glossary file is larger than 2 MB")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Glossary file must be UTF-8 encoded") from exc

    name = (file.filename or "").lower()
    rows: list[dict] = []
    if name.endswith(".json") or text.lstrip().startswith("["):
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Invalid JSON: {exc.msg}") from exc
        if not isinstance(data, list):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "JSON glossary must be an array of entries")
        rows = [d for d in data if isinstance(d, dict)]
    else:
        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "CSV file has no header row")
        rows = [dict(r) for r in reader]

    if len(rows) > 5000:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Glossary import is limited to 5000 rows")

    target_codes = {l.code for l in project.languages if not l.is_source}
    imported = 0
    skipped = 0
    errors: list[str] = []
    for i, row in enumerate(rows, start=2):
        source_term = str(row.get("source_term") or row.get("source") or "").strip()
        target_term = str(row.get("target_term") or row.get("target") or row.get("translation") or "").strip()
        lang = str(row.get("target_language") or row.get("language") or target_language or "").strip()
        if not source_term or not target_term or not lang:
            skipped += 1
            if len(errors) < 50:
                errors.append(f"Row {i}: source_term, target_term and target_language are required")
            continue
        if lang not in target_codes:
            skipped += 1
            if len(errors) < 50:
                errors.append(f"Row {i}: target language '{lang}' is not in this project")
            continue
        if _find_duplicate(db, project.id, lang, source_term):
            skipped += 1
            if len(errors) < 50:
                errors.append(f"Row {i}: '{source_term}' ({lang}) already exists")
            continue
        db.add(
            GlossaryEntry(
                project_id=project.id,
                source_language=str(row.get("source_language") or project.source_language).strip(),
                target_language=lang,
                source_term=source_term[:300],
                target_term=target_term[:300],
                description=str(row.get("description") or "").strip(),
                context=str(row.get("context") or "").strip(),
                category=str(row.get("category") or "general").strip()[:60] or "general",
                notes=str(row.get("notes") or "").strip(),
                locked=_parse_bool(row.get("locked")),
                created_by=user.id,
            )
        )
        imported += 1
    log_activity(db, workspace.id, user.id, "glossary.imported", f"Imported {imported} glossary term(s)", project.id)
    db.commit()
    return {"imported": imported, "skipped": skipped, "errors": errors}


@router.get("/api/projects/{project_id}/glossary/suggest")
def suggest_glossary(
    project_id: str,
    text: str = Query(min_length=1, max_length=5000),
    language_code: str = Query(),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, _workspace, _membership = get_project_access(db, user, project_id)
    low = text.lower()
    entries = (
        db.query(GlossaryEntry)
        .filter(GlossaryEntry.project_id == project.id, GlossaryEntry.target_language == language_code)
        .order_by(GlossaryEntry.locked.desc())
        .all()
    )
    return [
        _entry_public(g)
        for g in entries
        if g.source_term.lower() in low
    ]
