from __future__ import annotations

from sqlalchemy.orm import Session

from ..models import ActivityLog, UsageRecord


def log_activity(
    db: Session,
    workspace_id: str,
    user_id: str | None,
    action: str,
    detail: str = "",
    project_id: str | None = None,
) -> ActivityLog:
    entry = ActivityLog(
        workspace_id=workspace_id,
        project_id=project_id,
        user_id=user_id,
        action=action,
        detail=detail[:2000],
    )
    db.add(entry)
    return entry


def record_usage(
    db: Session,
    workspace_id: str,
    user_id: str | None,
    kind: str,
    amount: int,
    meta: dict | None = None,
) -> UsageRecord:
    rec = UsageRecord(
        workspace_id=workspace_id,
        user_id=user_id,
        kind=kind,
        amount=amount,
        meta=meta or {},
    )
    db.add(rec)
    return rec
