from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..deps import get_current_user, get_current_workspace, require_perm
from ..models import (
    ActivityLog,
    LocalizationString,
    Project,
    ProjectLanguage,
    Translation,
    User,
    Workspace,
    WorkspaceMember,
)
from ..schemas import BillingCheckoutIn
from ..services import arabic
from ..services.billing import BillingError, BillingNotConfigured, get_payment_provider
from ..services.parsers import EXTENSION_MAP, FORMAT_LABELS, SUPPORTED_FORMATS
from ..services.stats import project_stats
from ..services.translator import ai_chars_used_this_month

public_router = APIRouter(prefix="/api", tags=["public"])
dashboard_router = APIRouter(prefix="/api", tags=["dashboard"])


@public_router.get("/health")
def health():
    return {"status": "ok", "service": settings.app_name, "email": settings.email_provider or "not_configured"}


@public_router.get("/public/plans")
def public_plans():
    plans = []
    for key, plan in settings.plans.items():
        plans.append(
            {
                "key": key,
                "name": plan.get("name", key.title()),
                "price": plan.get("price", 0),
                "max_projects": plan.get("max_projects"),
                "max_strings_per_project": plan.get("max_strings_per_project"),
                "ai_chars_per_month": plan.get("ai_chars_per_month"),
                "max_languages": plan.get("max_languages"),
                "formats": plan.get("formats", []),
                "glossary": bool(plan.get("glossary")),
                "zip_export": bool(plan.get("zip_export")),
                "team": bool(plan.get("team")),
                "advanced_qa": bool(plan.get("advanced_qa")),
                "max_members": plan.get("max_members", 1),
            }
        )
    order = {"free": 0, "indie": 1, "studio": 2}
    plans.sort(key=lambda p: (order.get(p["key"], 9), p["price"]))
    return plans


@public_router.get("/public/formats")
def public_formats():
    return [
        {
            "format": fmt,
            "label": FORMAT_LABELS[fmt],
            "extensions": sorted({ext for ext, f in EXTENSION_MAP.items() if f == fmt}),
            "basic": fmt in settings.plan_limits("free").get("formats", []),
        }
        for fmt in SUPPORTED_FORMATS
    ]


@public_router.get("/public/arabic")
def public_arabic():
    return {
        "rtl_languages": sorted(arabic.RTL_LANGUAGES),
        "font_recommendations": arabic.ARABIC_FONT_RECOMMENDATIONS,
        "checks": [
            "Arabic punctuation validation (، ؛ ؟)",
            "Arabic-Indic vs Western digit consistency",
            "Kashida (tatweel) detection",
            "Mixed Arabic/English bidi text warnings",
            "Placeholder and formatting tag protection",
            "RTL preview with automatic text direction",
        ],
    }


@dashboard_router.get("/dashboard")
def dashboard(
    ctx: tuple[Workspace, WorkspaceMember] = Depends(get_current_workspace),
    db: Session = Depends(get_db),
):
    workspace, membership = ctx
    project_ids = [pid for (pid,) in db.query(Project.id).filter(Project.workspace_id == workspace.id).all()]
    total_projects = len(project_ids)

    total_strings = 0
    target_pairs = 0
    completed = 0
    translated = 0
    if project_ids:
        total_strings = int(
            db.query(func.count(LocalizationString.id))
            .filter(
                LocalizationString.project_id.in_(project_ids),
                LocalizationString.is_translatable.is_(True),
            )
            .scalar()
            or 0
        )
        target_pairs = int(
            db.query(func.count(ProjectLanguage.id))
            .filter(ProjectLanguage.project_id.in_(project_ids), ProjectLanguage.is_source.is_(False))
            .scalar()
            or 0
        )
        rows = (
            db.query(Translation.status, func.count(Translation.id))
            .join(LocalizationString, Translation.string_id == LocalizationString.id)
            .filter(
                LocalizationString.project_id.in_(project_ids),
                LocalizationString.is_translatable.is_(True),
                Translation.text != "",
            )
            .group_by(Translation.status)
            .all()
        )
        by_status = {st: c for st, c in rows}
        translated = sum(by_status.values())
        completed = by_status.get("approved", 0)
    total_slots = total_strings * target_pairs
    pending = max(0, total_slots - translated)

    projects = (
        db.query(Project)
        .filter(Project.workspace_id == workspace.id)
        .order_by(Project.updated_at.desc())
        .all()
    )
    recent_projects = []
    for p in projects[:6]:
        stats = project_stats(db, p)
        targets = [l for l in stats["languages"] if not l["is_source"]]
        p_translated = sum(l["stats"]["translated"] for l in targets)
        p_slots = sum(l["stats"]["total"] for l in targets)
        recent_projects.append(
            {
                "id": p.id,
                "name": p.name,
                "description": p.description,
                "source_language": p.source_language,
                "total_strings": stats["total_strings"],
                "languages": [
                    {"code": l["code"], "progress": l["stats"]["progress"], "translated": l["stats"]["translated"], "total": l["stats"]["total"], "approved": l["stats"].get("approved", 0)}
                    for l in targets
                ],
                "progress": round((p_translated / p_slots) * 100, 1) if p_slots else 0.0,
                "updated_at": p.updated_at.isoformat(),
            }
        )

    activity_rows = (
        db.query(ActivityLog, User, Project)
        .outerjoin(User, ActivityLog.user_id == User.id)
        .outerjoin(Project, ActivityLog.project_id == Project.id)
        .filter(ActivityLog.workspace_id == workspace.id)
        .order_by(ActivityLog.created_at.desc())
        .limit(10)
        .all()
    )
    limits = settings.plan_limits(workspace.plan)
    return {
        "stats": {
            "total_projects": total_projects,
            "total_strings": total_strings,
            "total_target_languages": target_pairs,
            "completed_translations": completed,
            "translated_strings": translated,
            "pending_translations": pending,
            "ai_chars_used": ai_chars_used_this_month(db, workspace.id),
            "ai_chars_limit": limits.get("ai_chars_per_month", 0),
        },
        "workspace": {
            "id": workspace.id,
            "name": workspace.name,
            "plan": workspace.plan,
            "plan_name": limits.get("name", workspace.plan),
            "role": membership.role,
        },
        "recent_projects": recent_projects,
        "recent_activity": [
            {
                "id": a.id,
                "action": a.action,
                "detail": a.detail,
                "project_id": a.project_id,
                "project_name": p.name if p else None,
                "user_name": u.name if u else "System",
                "created_at": a.created_at.isoformat(),
            }
            for a, u, p in activity_rows
        ],
    }


@dashboard_router.post("/billing/checkout")
def create_checkout(
    payload: BillingCheckoutIn,
    user: User = Depends(get_current_user),
    ctx: tuple[Workspace, WorkspaceMember] = Depends(get_current_workspace),
    db: Session = Depends(get_db),
):
    workspace, membership = ctx
    require_perm(membership, "workspace:manage")
    provider = get_payment_provider()
    if provider is None:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            {
                "code": "billing_not_configured",
                "message": "Billing is not configured on this server. Set STRIPE_SECRET_KEY and the price IDs to enable paid plans.",
            },
        )
    if payload.plan not in settings.plans:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unknown plan")
    try:
        session = provider.create_checkout(
            workspace_id=workspace.id,
            plan=payload.plan,
            email=user.email,
            success_url=f"{settings.frontend_url}/settings?billing=success",
            cancel_url=f"{settings.frontend_url}/settings?billing=cancelled",
        )
    except BillingError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from exc
    return {"url": session.url, "id": session.id}
