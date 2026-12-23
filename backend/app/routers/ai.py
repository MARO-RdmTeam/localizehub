from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..deps import get_current_user, get_project_access
from ..models import Job, LocalizationString, Project, Translation, UploadedFile, User
from ..schemas import SuggestIn, TranslateIn
from ..services.activity import log_activity
from ..services.ai_providers import AIProviderError
from ..services.translator import (
    QuotaExceeded,
    TranslationError,
    ai_chars_used_this_month,
    resolve_provider,
    run_translation_job,
    suggest_translation,
)

router = APIRouter(tags=["ai"])

MAX_STRINGS_PER_JOB = 2000


def _job_public(job: Job) -> dict:
    params = dict(job.params or {})
    params.pop("string_ids", None)
    return {
        "id": job.id,
        "project_id": job.project_id,
        "type": job.type,
        "status": job.status,
        "total": job.total,
        "done": job.done,
        "failed": job.failed,
        "error": job.error,
        "params": params,
        "created_at": job.created_at.isoformat(),
        "updated_at": job.updated_at.isoformat(),
    }


def _translated_ids(db: Session, project_id: str, language_code: str) -> set[str]:
    rows = (
        db.query(Translation.string_id)
        .filter(
            Translation.project_id == project_id,
            Translation.language_code == language_code,
            Translation.text != "",
        )
        .all()
    )
    return {sid for (sid,) in rows}


@router.post("/api/projects/{project_id}/ai/translate", status_code=status.HTTP_202_ACCEPTED)
def start_ai_translation(
    project_id: str,
    payload: TranslateIn,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, workspace, membership = get_project_access(db, user, project_id, "strings:edit")
    lang = payload.language_code
    if not any(l.code == lang and not l.is_source for l in project.languages):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Target language is not part of this project")
    try:
        provider = resolve_provider(db, workspace.id, payload.provider_id)
    except TranslationError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc

    base = db.query(LocalizationString).filter(
        LocalizationString.project_id == project.id,
        LocalizationString.is_translatable.is_(True),
        LocalizationString.source_text != "",
    )
    if payload.scope == "selected":
        if not payload.string_ids:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Select at least one string")
        base = base.filter(LocalizationString.id.in_(payload.string_ids))
    elif payload.scope == "file":
        if not payload.file_id:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "file_id is required for the file scope")
        file = db.get(UploadedFile, payload.file_id)
        if not file or file.project_id != project.id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found in this project")
        base = base.filter(LocalizationString.file_id == file.id)
    candidates = base.order_by(LocalizationString.order_index.asc()).all()

    translated = _translated_ids(db, project.id, lang)
    if payload.scope == "untranslated" or not payload.overwrite:
        candidates = [s for s in candidates if s.id not in translated]
    if not candidates:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "All selected strings already have translations. Enable 'overwrite' to translate them again.")
    remaining = max(0, len(candidates) - MAX_STRINGS_PER_JOB)
    selected = candidates[:MAX_STRINGS_PER_JOB]

    limits = settings.plan_limits(workspace.plan)
    quota = int(limits.get("ai_chars_per_month", 0) or 0)
    used = ai_chars_used_this_month(db, workspace.id)
    cost = sum(len(s.source_text) for s in selected)
    if quota and used + cost > quota:
        raise HTTPException(
            status.HTTP_402_PAYMENT_REQUIRED,
            {
                "code": "ai_quota_exceeded",
                "message": f"Monthly AI character limit reached: {used:,} of {quota:,} used, this job needs {cost:,} more. Upgrade your plan or translate manually.",
                "used": used,
                "limit": quota,
                "needed": cost,
            },
        )

    job = Job(
        workspace_id=workspace.id,
        project_id=project.id,
        type="ai_translate",
        status="queued",
        total=len(selected),
        params={
            "language_code": lang,
            "string_ids": [s.id for s in selected],
            "provider_id": provider.id,
            "provider_name": provider.name,
            "overwrite": payload.overwrite,
            "scope": payload.scope,
            "remaining": remaining,
        },
        created_by=user.id,
    )
    db.add(job)
    log_activity(
        db,
        workspace.id,
        user.id,
        "ai.translate_started",
        f"Started AI translation of {len(selected)} string(s) to {lang} with {provider.name}",
        project.id,
    )
    db.commit()
    db.refresh(job)
    background_tasks.add_task(run_translation_job, job.id)
    result = _job_public(job)
    if remaining:
        result["note"] = f"{remaining} more string(s) were not included. Run the job again to continue."
    return result


@router.post("/api/projects/{project_id}/ai/suggest")
def ai_suggest(
    project_id: str,
    payload: SuggestIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, workspace, _membership = get_project_access(db, user, project_id, "strings:edit")
    if not any(l.code == payload.language_code and not l.is_source for l in project.languages):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Target language is not part of this project")
    string = db.get(LocalizationString, payload.string_id)
    if not string or string.project_id != project.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "String not found in this project")
    if not string.is_translatable:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This string is marked as non-translatable metadata")
    try:
        suggestion = suggest_translation(
            db, workspace, project, string, payload.language_code, payload.provider_id, user.id
        )
    except QuotaExceeded as exc:
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, {"code": "ai_quota_exceeded", "message": str(exc)}) from exc
    except TranslationError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    except AIProviderError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, {"code": "ai_provider_error", "message": str(exc)}) from exc
    return suggestion


@router.get("/api/jobs/{job_id}")
def get_job(
    job_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found")
    from ..models import WorkspaceMember

    member = (
        db.query(WorkspaceMember)
        .filter(WorkspaceMember.workspace_id == job.workspace_id, WorkspaceMember.user_id == user.id)
        .first()
    )
    if not member:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found")
    return _job_public(job)


@router.get("/api/projects/{project_id}/jobs")
def list_jobs(
    project_id: str,
    limit: int = 10,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, _workspace, _membership = get_project_access(db, user, project_id)
    jobs = (
        db.query(Job)
        .filter(Job.project_id == project.id)
        .order_by(Job.created_at.desc())
        .limit(max(1, min(limit, 50)))
        .all()
    )
    return [_job_public(j) for j in jobs]


@router.post("/api/jobs/{job_id}/cancel")
def cancel_job(
    job_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found")
    project, _workspace, _membership = get_project_access(db, user, job.project_id, "strings:edit")
    if job.status in ("queued", "running"):
        job.status = "cancelled"
        db.commit()
    db.refresh(job)
    return _job_public(job)
