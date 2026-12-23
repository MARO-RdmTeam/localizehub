from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user, get_project_access
from ..models import LocalizationString, QAReport, QAFinding, Translation, User
from ..schemas import QARequestIn
from ..services import qa_engine
from ..services.activity import log_activity

router = APIRouter(tags=["qa"])

SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}


def _report_public(r: QAReport) -> dict:
    return {
        "id": r.id,
        "project_id": r.project_id,
        "language_code": r.language_code,
        "error_count": r.error_count,
        "warning_count": r.warning_count,
        "info_count": r.info_count,
        "total_strings": r.total_strings,
        "translated_count": r.translated_count,
        "created_at": r.created_at.isoformat(),
    }


@router.post("/api/projects/{project_id}/qa")
def run_qa(
    project_id: str,
    payload: QARequestIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, workspace, membership = get_project_access(db, user, project_id, "qa:run")
    targets = [l.code for l in project.languages if not l.is_source]
    if payload.language_code:
        if payload.language_code not in targets:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Target language is not part of this project")
        run_codes = [payload.language_code]
    else:
        run_codes = sorted(targets)
    if not run_codes:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Add a target language before running QA")
    reports = [qa_engine.run_qa(db, project, code, user.id) for code in run_codes]
    log_activity(
        db,
        workspace.id,
        user.id,
        "qa.run",
        f"Ran QA for {', '.join(run_codes)}",
        project.id,
    )
    db.commit()
    return {"reports": [_report_public(r) for r in reports]}


@router.get("/api/projects/{project_id}/qa")
def get_qa_reports(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, _workspace, _membership = get_project_access(db, user, project_id)
    targets = sorted(l.code for l in project.languages if not l.is_source)
    result = []
    for code in targets:
        report = qa_engine.latest_report(db, project.id, code)
        result.append({"language_code": code, "report": _report_public(report) if report else None})
    return result


@router.get("/api/projects/{project_id}/qa/findings")
def get_qa_findings(
    project_id: str,
    language_code: str = Query(),
    severity: str | None = Query(default=None, pattern="^(error|warning|info)$"),
    rule: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, _workspace, _membership = get_project_access(db, user, project_id)
    if not any(l.code == language_code and not l.is_source for l in project.languages):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Target language is not part of this project")
    report = qa_engine.latest_report(db, project.id, language_code)
    if not report:
        return {
            "report": None,
            "items": [],
            "total": 0,
            "page": page,
            "page_size": page_size,
            "severity_counts": {"error": 0, "warning": 0, "info": 0},
            "rule_counts": {},
        }

    base = (
        db.query(QAFinding, LocalizationString, Translation)
        .join(LocalizationString, QAFinding.string_id == LocalizationString.id)
        .outerjoin(
            Translation,
            (Translation.string_id == LocalizationString.id)
            & (Translation.language_code == language_code),
        )
        .filter(QAFinding.report_id == report.id)
    )
    rule_rows = (
        db.query(QAFinding.rule, func.count(QAFinding.id))
        .filter(QAFinding.report_id == report.id)
        .group_by(QAFinding.rule)
        .all()
    )
    sev_rows = (
        db.query(QAFinding.severity, func.count(QAFinding.id))
        .filter(QAFinding.report_id == report.id)
        .group_by(QAFinding.severity)
        .all()
    )
    rule_counts = {rule_name: count for rule_name, count in rule_rows}
    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for sev, count in sev_rows:
        if sev in severity_counts:
            severity_counts[sev] = count

    if severity:
        base = base.filter(QAFinding.severity == severity)
    if rule:
        base = base.filter(QAFinding.rule == rule)
    total = base.count()
    rows = (
        base.order_by(QAFinding.severity.asc(), LocalizationString.order_index.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    rows.sort(key=lambda r: SEVERITY_ORDER.get(r[0].severity, 9))
    return {
        "report": _report_public(report),
        "items": [
            {
                "id": f.id,
                "string_id": s.id,
                "key": s.key,
                "file_id": s.file_id,
                "source_text": s.source_text,
                "translation_text": tr.text if tr else "",
                "rule": f.rule,
                "severity": f.severity,
                "message": f.message,
                "suggestion": f.suggestion,
            }
            for f, s, tr in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
        "severity_counts": severity_counts,
        "rule_counts": rule_counts,
    }
