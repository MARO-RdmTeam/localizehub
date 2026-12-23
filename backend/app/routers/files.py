from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import case, func
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..deps import get_current_user, get_project_access
from ..models import LocalizationString, Project, UploadedFile, User, uid
from ..schemas import LANG_CODE_RE
from ..services.activity import log_activity, record_usage
from ..services.parsers import (
    EXTENSION_MAP,
    FORMAT_LABELS,
    SUPPORTED_FORMATS,
    ParseError,
    decode_bytes,
    detect_format,
    parse_file,
)

router = APIRouter(tags=["files"])


def _clean_filename(name: str | None) -> str:
    base = Path(name or "upload").name.strip().replace("\\", "_").strip()
    if not base:
        base = "upload"
    return base[:255]


def _norm(text: str) -> str:
    return " ".join(text.split())


def _file_public(f: UploadedFile, translatable: int | None = None) -> dict:
    data = {
        "id": f.id,
        "project_id": f.project_id,
        "filename": f.filename,
        "format": f.format,
        "format_label": FORMAT_LABELS.get(f.format, f.format.upper()),
        "size_bytes": f.size_bytes,
        "encoding": f.encoding,
        "status": f.status,
        "error_message": f.error_message,
        "string_count": f.string_count,
        "created_at": f.created_at.isoformat(),
    }
    if translatable is not None:
        data["translatable_count"] = translatable
    return data


@router.post("/api/projects/{project_id}/files", status_code=status.HTTP_201_CREATED)
async def upload_file(
    project_id: str,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, workspace, membership = get_project_access(db, user, project_id, "files:upload")
    filename = _clean_filename(file.filename)

    max_bytes = settings.max_upload_bytes
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            f"{filename} is larger than the {settings.max_upload_mb} MB limit.",
        )
    if not data:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"{filename} is empty.")
    try:
        content, encoding = decode_bytes(data)
    except ParseError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"{filename}: {exc}") from exc

    suffix = Path(filename).suffix.lower()
    if suffix and suffix not in EXTENSION_MAP:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"{filename}: unsupported file format '.{suffix.lstrip('.')}'. Supported formats: {', '.join(FORMAT_LABELS[f] for f in SUPPORTED_FORMATS)}.",
        )
    fmt = detect_format(filename, content)
    if fmt is None or fmt not in SUPPORTED_FORMATS:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"{filename}: unsupported file format. Supported formats: {', '.join(FORMAT_LABELS[f] for f in SUPPORTED_FORMATS)}.",
        )
    limits = settings.plan_limits(workspace.plan)
    allowed_formats = limits.get("formats", [])
    if fmt not in allowed_formats:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            f"The {FORMAT_LABELS.get(fmt, fmt)} format is not included in your {limits.get('name', workspace.plan)} plan. Upgrade to import it, or convert the file.",
        )

    try:
        extracted = parse_file(fmt, content)
    except ParseError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            {"code": "parse_error", "message": f"Could not import {filename}: {exc}"},
        ) from exc
    except Exception as exc:  # noqa: BLE001 - never execute or crash on uploaded data
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            {"code": "parse_error", "message": f"Could not import {filename}: unexpected file structure ({type(exc).__name__})."},
        ) from exc

    translatable_strings = [s for s in extracted if s.is_translatable and s.source_text.strip()]
    existing_total = (
        db.query(func.count(LocalizationString.id))
        .filter(LocalizationString.project_id == project.id, LocalizationString.is_translatable.is_(True))
        .scalar()
        or 0
    )
    max_strings = min(
        int(limits.get("max_strings_per_project", 2000)),
        settings.max_strings_per_project,
    )
    if existing_total + len(translatable_strings) > max_strings:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            f"This import would exceed the {max_strings:,} string limit of your plan (or the server limit). "
            f"The project has {existing_total:,} strings and the file adds {len(translatable_strings):,}.",
        )

    max_order = (
        db.query(func.max(LocalizationString.order_index))
        .filter(LocalizationString.project_id == project.id)
        .scalar()
    )
    next_order = (max_order or 0) + 1

    uploaded = UploadedFile(
        project_id=project.id,
        filename=filename,
        format=fmt,
        size_bytes=len(data),
        encoding=encoding,
        content=content,
        status="ready",
        string_count=len(extracted),
        created_by=user.id,
    )
    db.add(uploaded)
    db.flush()

    # Duplicate detection: same normalized source text as an existing string.
    existing_map: dict[str, str] = {}
    for sid, text in (
        db.query(LocalizationString.id, LocalizationString.source_text)
        .filter(LocalizationString.project_id == project.id, LocalizationString.is_translatable.is_(True))
        .all()
    ):
        norm = _norm(text)
        if norm and norm not in existing_map:
            existing_map[norm] = sid

    seen = dict(existing_map)
    duplicates = 0
    for idx, s in enumerate(extracted):
        sid = uid()
        is_dup = False
        dup_of = None
        if s.is_translatable and s.source_text.strip():
            norm = _norm(s.source_text)
            if norm in seen:
                is_dup = True
                dup_of = seen[norm]
                duplicates += 1
            else:
                seen[norm] = sid
        db.add(
            LocalizationString(
                id=sid,
                file_id=uploaded.id,
                project_id=project.id,
                key=s.key[:500],
                locator=s.locator,
                source_text=s.source_text,
                context=s.context,
                comment=s.comment,
                is_translatable=s.is_translatable,
                order_index=next_order + idx,
                is_duplicate=is_dup,
                duplicate_of=dup_of,
            )
        )
    non_translatable = len(extracted) - len(translatable_strings)
    record_usage(db, workspace.id, user.id, "file_import", 1, {"file_id": uploaded.id, "strings": len(extracted)})
    log_activity(
        db,
        workspace.id,
        user.id,
        "file.uploaded",
        f"Imported {filename} ({len(translatable_strings)} translatable strings)",
        project.id,
    )
    db.commit()

    warnings: list[str] = []
    if non_translatable:
        warnings.append(
            f"{non_translatable} string(s) were marked as non-translatable metadata and will be kept unchanged on export."
        )
    if duplicates:
        warnings.append(f"{duplicates} string(s) have the same source text as another string and are marked as duplicates.")
    result = _file_public(uploaded, len(translatable_strings))
    result["translatable_count"] = len(translatable_strings)
    result["non_translatable_count"] = non_translatable
    result["duplicate_count"] = duplicates
    result["warnings"] = warnings
    return result


@router.get("/api/projects/{project_id}/files")
def list_files(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, _workspace, _membership = get_project_access(db, user, project_id)
    files = (
        db.query(UploadedFile)
        .filter(UploadedFile.project_id == project.id)
        .order_by(UploadedFile.created_at.asc())
        .all()
    )
    counts = dict(
        db.query(
            LocalizationString.file_id,
            func.sum(case((LocalizationString.is_translatable.is_(True), 1), else_=0)),
        )
        .filter(LocalizationString.project_id == project.id)
        .group_by(LocalizationString.file_id)
        .all()
    )
    return [_file_public(f, int(counts.get(f.id, 0) or 0)) for f in files]


@router.delete("/api/files/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_file(
    file_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    uploaded = db.get(UploadedFile, file_id)
    if not uploaded:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found")
    project, workspace, membership = get_project_access(db, user, uploaded.project_id, "files:delete")
    filename = uploaded.filename
    db.delete(uploaded)
    log_activity(db, workspace.id, user.id, "file.deleted", f"Deleted file {filename}", project.id)
    db.commit()
    return None
