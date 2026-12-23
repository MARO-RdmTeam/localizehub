from __future__ import annotations

import re
from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..deps import get_current_user, get_project_access
from ..models import User
from ..schemas import ExportRequestIn
from ..services.activity import log_activity, record_usage
from ..services.exporter import build_export_outputs, build_zip, validate_export

router = APIRouter(tags=["exports"])

MEDIA_TYPES = {
    "json": "application/json; charset=utf-8",
    "csv": "text/csv; charset=utf-8",
    "txt": "text/plain; charset=utf-8",
    "po": "text/plain; charset=utf-8",
    "yaml": "application/yaml; charset=utf-8",
    "xliff": "application/xliff+xml; charset=utf-8",
    "resx": "application/xml; charset=utf-8",
    "xml": "application/xml; charset=utf-8",
}


def _safe_name(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip("-")
    return cleaned[:60] or "project"


@router.post("/api/projects/{project_id}/exports/validate")
def validate(
    project_id: str,
    payload: ExportRequestIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, workspace, _membership = get_project_access(db, user, project_id, "export")
    plan = validate_export(db, project, payload.languages, payload.file_ids, payload.allow_untranslated)
    result = asdict(plan)
    limits = settings.plan_limits(workspace.plan)
    result["zip_available"] = bool(limits.get("zip_export"))
    result["target_languages"] = sorted(l.code for l in project.languages if not l.is_source)
    return result


@router.post("/api/projects/{project_id}/exports/download")
def download_export(
    project_id: str,
    payload: ExportRequestIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, workspace, _membership = get_project_access(db, user, project_id, "export")
    plan = validate_export(db, project, payload.languages, payload.file_ids, payload.allow_untranslated)
    if not plan.ok:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            {
                "code": "export_validation_failed",
                "message": f"Export blocked: {len(plan.errors)} error(s) must be fixed, or enable 'allow untranslated' to keep source text.",
                "errors": plan.errors[:100],
                "warnings": plan.warnings[:100],
                "truncated": plan.truncated,
            },
        )
    outputs, build_errors = build_export_outputs(db, project, payload.languages, payload.file_ids)
    if build_errors:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            {"code": "export_failed", "message": "Some files could not be exported.", "errors": build_errors},
        )
    if not outputs:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Nothing to export")
    limits = settings.plan_limits(workspace.plan)
    safe = _safe_name(project.name)
    record_usage(db, workspace.id, user.id, "export", len(outputs), {"languages": sorted({o["language"] for o in outputs})})

    if len(outputs) == 1:
        out = outputs[0]
        log_activity(db, workspace.id, user.id, "export.completed", f"Exported {out['filename']} ({out['language']})", project.id)
        db.commit()
        filename = out["filename"]
        return Response(
            content=out["content"],
            media_type=MEDIA_TYPES.get(out["format"], "application/octet-stream"),
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    if not limits.get("zip_export"):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            f"ZIP export is available on the Indie and Studio plans. Current plan: {limits.get('name', workspace.plan)}. Select one file and one language to export a single file.",
        )
    archive = build_zip(outputs)
    langs = sorted({o["language"] for o in outputs})
    log_activity(db, workspace.id, user.id, "export.completed", f"Exported ZIP with {len(outputs)} file(s) for {', '.join(langs)}", project.id)
    db.commit()
    filename = f"{safe}-{'-'.join(langs)}.zip"
    return Response(
        content=archive,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
