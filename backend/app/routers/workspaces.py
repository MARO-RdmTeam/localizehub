from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..config import settings
from ..crypto import encrypt_secret
from ..database import get_db
from ..deps import get_current_user, get_current_workspace, require_perm
from ..models import (
    ActivityLog,
    AIProviderConfig,
    User,
    Workspace,
    WorkspaceInvite,
    WorkspaceMember,
    utcnow,
)
from ..rate_limit import rate_limit
from ..schemas import (
    AIProviderCreateIn,
    AIProviderUpdateIn,
    InviteCreateIn,
    MemberRoleIn,
    TokenIn,
    WorkspaceUpdateIn,
)
from ..security import generate_token, hash_token
from ..services.activity import log_activity
from ..services.email import invite_email, send_email
from ..services.translator import ai_chars_used_this_month

router = APIRouter(prefix="/api/workspaces", tags=["workspaces"])


def _limits_payload(workspace: Workspace) -> dict:
    limits = settings.plan_limits(workspace.plan)
    return limits


def _provider_public(p: AIProviderConfig) -> dict:
    return {
        "id": p.id,
        "name": p.name,
        "provider_type": p.provider_type,
        "base_url": p.base_url,
        "model": p.model,
        "has_api_key": bool(p.api_key_encrypted),
        "is_default": p.is_default,
        "created_at": p.created_at.isoformat(),
    }


@router.get("/current")
def get_workspace(
    ctx: tuple[Workspace, WorkspaceMember] = Depends(get_current_workspace), db: Session = Depends(get_db)
):
    workspace, membership = ctx
    limits = _limits_payload(workspace)
    members = (
        db.query(WorkspaceMember, User)
        .join(User, WorkspaceMember.user_id == User.id)
        .filter(WorkspaceMember.workspace_id == workspace.id)
        .order_by(WorkspaceMember.created_at.asc())
        .all()
    )
    return {
        "id": workspace.id,
        "name": workspace.name,
        "plan": workspace.plan,
        "plan_name": limits.get("name", workspace.plan),
        "role": membership.role,
        "limits": limits,
        "usage": {
            "ai_chars_used": ai_chars_used_this_month(db, workspace.id),
            "ai_chars_limit": limits.get("ai_chars_per_month", 0),
            "members": len(members),
            "max_members": limits.get("max_members", 1),
        },
        "members": [
            {
                "user_id": m.user_id,
                "email": u.email,
                "name": u.name,
                "role": m.role,
                "joined_at": m.created_at.isoformat(),
                "is_you": u.id == membership.user_id,
            }
            for m, u in members
        ],
    }


@router.patch("/current")
def update_workspace(
    payload: WorkspaceUpdateIn,
    ctx: tuple[Workspace, WorkspaceMember] = Depends(get_current_workspace),
    db: Session = Depends(get_db),
):
    workspace, membership = ctx
    require_perm(membership, "workspace:manage")
    workspace.name = payload.name.strip()
    db.commit()
    return {"id": workspace.id, "name": workspace.name}


@router.get("/members")
def list_members(
    ctx: tuple[Workspace, WorkspaceMember] = Depends(get_current_workspace), db: Session = Depends(get_db)
):
    workspace, _membership = ctx
    rows = (
        db.query(WorkspaceMember, User)
        .join(User, WorkspaceMember.user_id == User.id)
        .filter(WorkspaceMember.workspace_id == workspace.id)
        .order_by(WorkspaceMember.created_at.asc())
        .all()
    )
    return [
        {
            "user_id": m.user_id,
            "email": u.email,
            "name": u.name,
            "role": m.role,
            "joined_at": m.created_at.isoformat(),
        }
        for m, u in rows
    ]


@router.patch("/members/{user_id}")
def update_member_role(
    user_id: str,
    payload: MemberRoleIn,
    ctx: tuple[Workspace, WorkspaceMember] = Depends(get_current_workspace),
    db: Session = Depends(get_db),
):
    workspace, membership = ctx
    require_perm(membership, "workspace:manage")
    target = (
        db.query(WorkspaceMember)
        .filter(WorkspaceMember.workspace_id == workspace.id, WorkspaceMember.user_id == user_id)
        .first()
    )
    if not target:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Member not found")
    if target.role == "owner":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "The workspace owner's role cannot be changed")
    if payload.role == "admin" and membership.role != "owner":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the owner can grant the Admin role")
    target.role = payload.role
    log_activity(db, workspace.id, membership.user_id, "member.role_changed", f"Changed a member role to {payload.role}")
    db.commit()
    return {"user_id": user_id, "role": target.role}


@router.delete("/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(
    user_id: str,
    ctx: tuple[Workspace, WorkspaceMember] = Depends(get_current_workspace),
    db: Session = Depends(get_db),
):
    workspace, membership = ctx
    require_perm(membership, "workspace:manage")
    target = (
        db.query(WorkspaceMember)
        .filter(WorkspaceMember.workspace_id == workspace.id, WorkspaceMember.user_id == user_id)
        .first()
    )
    if not target:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Member not found")
    if target.role == "owner":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "The workspace owner cannot be removed")
    if target.role == "admin" and membership.role != "owner":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the owner can remove an Admin")
    if target.user_id == membership.user_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot remove yourself")
    db.delete(target)
    log_activity(db, workspace.id, membership.user_id, "member.removed", "Removed a member from the workspace")
    db.commit()
    return None


@router.get("/invites")
def list_invites(
    ctx: tuple[Workspace, WorkspaceMember] = Depends(get_current_workspace), db: Session = Depends(get_db)
):
    workspace, membership = ctx
    require_perm(membership, "workspace:manage")
    invites = (
        db.query(WorkspaceInvite)
        .filter(WorkspaceInvite.workspace_id == workspace.id, WorkspaceInvite.accepted_at.is_(None))
        .order_by(WorkspaceInvite.created_at.desc())
        .all()
    )
    now = utcnow()
    return [
        {
            "id": i.id,
            "email": i.email,
            "role": i.role,
            "created_at": i.created_at.isoformat(),
            "expires_at": i.expires_at.isoformat(),
            "expired": i.expires_at < now,
        }
        for i in invites
    ]


@router.post("/invites", status_code=status.HTTP_201_CREATED, dependencies=[Depends(rate_limit(30, "invites"))])
def create_invite(
    payload: InviteCreateIn,
    ctx: tuple[Workspace, WorkspaceMember] = Depends(get_current_workspace),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    workspace, membership = ctx
    require_perm(membership, "workspace:manage")
    limits = settings.plan_limits(workspace.plan)
    if not limits.get("team"):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Team collaboration is available on the Studio plan. Upgrade to invite members.",
        )
    email = payload.email.lower().strip()
    existing_user = db.query(User).filter(func.lower(User.email) == email).first()
    if existing_user and (
        db.query(WorkspaceMember)
        .filter(WorkspaceMember.workspace_id == workspace.id, WorkspaceMember.user_id == existing_user.id)
        .first()
    ):
        raise HTTPException(status.HTTP_409_CONFLICT, "This person is already a member of the workspace")
    member_count = (
        db.query(func.count(WorkspaceMember.id)).filter(WorkspaceMember.workspace_id == workspace.id).scalar() or 0
    )
    pending_count = (
        db.query(func.count(WorkspaceInvite.id))
        .filter(
            WorkspaceInvite.workspace_id == workspace.id,
            WorkspaceInvite.accepted_at.is_(None),
            WorkspaceInvite.expires_at > utcnow(),
        )
        .scalar()
        or 0
    )
    max_members = limits.get("max_members", 1)
    if member_count + pending_count >= max_members:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            f"Your plan allows {max_members} member(s). Remove a member or upgrade your plan.",
        )
    token = generate_token()
    invite = WorkspaceInvite(
        workspace_id=workspace.id,
        email=email,
        role=payload.role,
        token_hash=hash_token(token),
        invited_by=user.id,
        expires_at=utcnow() + dt.timedelta(days=7),
    )
    db.add(invite)
    log_activity(db, workspace.id, user.id, "member.invited", f"Invited {email} as {payload.role}")
    db.commit()
    link = f"{settings.frontend_url}/invite?token={token}"
    subject, text, html = invite_email(user.name, workspace.name, link)
    send_email(email, subject, text, html)
    result = {"id": invite.id, "email": email, "role": invite.role, "message": "Invite created"}
    if settings.debug and not settings.email_configured:
        result["dev_invite_token"] = token
        result["dev_invite_url"] = link
    return result


@router.delete("/invites/{invite_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_invite(
    invite_id: str,
    ctx: tuple[Workspace, WorkspaceMember] = Depends(get_current_workspace),
    db: Session = Depends(get_db),
):
    workspace, membership = ctx
    require_perm(membership, "workspace:manage")
    invite = (
        db.query(WorkspaceInvite)
        .filter(WorkspaceInvite.id == invite_id, WorkspaceInvite.workspace_id == workspace.id)
        .first()
    )
    if not invite:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Invite not found")
    db.delete(invite)
    db.commit()
    return None


@router.post("/invites/accept", dependencies=[Depends(rate_limit(30, "invites"))])
def accept_invite(
    payload: TokenIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    invite = (
        db.query(WorkspaceInvite)
        .filter(WorkspaceInvite.token_hash == hash_token(payload.token))
        .first()
    )
    if not invite or invite.accepted_at is not None or invite.expires_at < utcnow():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This invite is invalid or has expired")
    if invite.email.lower() != user.email.lower():
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            f"This invite was sent to {invite.email}. Sign in with that email address to accept it.",
        )
    workspace = db.get(Workspace, invite.workspace_id)
    if not workspace:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workspace not found")
    existing = (
        db.query(WorkspaceMember)
        .filter(WorkspaceMember.workspace_id == workspace.id, WorkspaceMember.user_id == user.id)
        .first()
    )
    if not existing:
        limits = settings.plan_limits(workspace.plan)
        count = (
            db.query(func.count(WorkspaceMember.id))
            .filter(WorkspaceMember.workspace_id == workspace.id)
            .scalar()
            or 0
        )
        if count >= limits.get("max_members", 1):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "This workspace has reached its member limit")
        db.add(WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role=invite.role))
    invite.accepted_at = utcnow()
    # Make the shared workspace active so the user sees the shared projects.
    user.active_workspace_id = workspace.id
    log_activity(db, workspace.id, user.id, "member.joined", f"{user.email} joined as {invite.role}")
    db.commit()
    return {"message": f"You joined {workspace.name}", "workspace_id": workspace.id, "role": invite.role}


@router.get("")
def list_my_workspaces(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(WorkspaceMember, Workspace)
        .join(Workspace, WorkspaceMember.workspace_id == Workspace.id)
        .filter(WorkspaceMember.user_id == user.id)
        .order_by(WorkspaceMember.created_at.asc())
        .all()
    )
    return [
        {
            "id": w.id,
            "name": w.name,
            "plan": w.plan,
            "plan_name": settings.plan_limits(w.plan).get("name", w.plan),
            "role": m.role,
            "active": w.id == user.active_workspace_id,
        }
        for m, w in rows
    ]


@router.post("/{workspace_id}/switch")
def switch_workspace(
    workspace_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    membership = (
        db.query(WorkspaceMember)
        .filter(WorkspaceMember.workspace_id == workspace_id, WorkspaceMember.user_id == user.id)
        .first()
    )
    if not membership:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workspace not found")
    workspace = db.get(Workspace, workspace_id)
    user.active_workspace_id = workspace_id
    db.commit()
    return {"id": workspace.id, "name": workspace.name, "role": membership.role, "plan": workspace.plan}


@router.get("/activity")
def workspace_activity(
    limit: int = 30,
    ctx: tuple[Workspace, WorkspaceMember] = Depends(get_current_workspace),
    db: Session = Depends(get_db),
):
    workspace, _membership = ctx
    limit = max(1, min(limit, 100))
    rows = (
        db.query(ActivityLog, User)
        .outerjoin(User, ActivityLog.user_id == User.id)
        .filter(ActivityLog.workspace_id == workspace.id)
        .order_by(ActivityLog.created_at.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": a.id,
            "action": a.action,
            "detail": a.detail,
            "project_id": a.project_id,
            "user_name": u.name if u else "System",
            "created_at": a.created_at.isoformat(),
        }
        for a, u in rows
    ]


# ----------------------------- AI providers -----------------------------


@router.get("/ai-providers")
def list_ai_providers(
    ctx: tuple[Workspace, WorkspaceMember] = Depends(get_current_workspace), db: Session = Depends(get_db)
):
    workspace, _membership = ctx
    providers = (
        db.query(AIProviderConfig)
        .filter(AIProviderConfig.workspace_id == workspace.id)
        .order_by(AIProviderConfig.created_at.asc())
        .all()
    )
    return [_provider_public(p) for p in providers]


def _validate_provider_fields(provider_type: str, base_url: str, model: str, api_key: str | None, require_key: bool) -> None:
    if provider_type == "openai_compatible":
        if base_url and not base_url.startswith(("http://", "https://")):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Base URL must start with http:// or https://")
        if not model:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Model is required for OpenAI-compatible providers")
        if require_key and not api_key and not base_url:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "API key is required for the default OpenAI endpoint")
    elif provider_type == "google_cloud":
        if require_key and not api_key:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "API key is required for Google Cloud Translation")
    elif provider_type == "libretranslate":
        if base_url and not base_url.startswith(("http://", "https://")):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Base URL must start with http:// or https://")


@router.post("/ai-providers", status_code=status.HTTP_201_CREATED)
def create_ai_provider(
    payload: AIProviderCreateIn,
    ctx: tuple[Workspace, WorkspaceMember] = Depends(get_current_workspace),
    db: Session = Depends(get_db),
):
    workspace, membership = ctx
    require_perm(membership, "ai:configure")
    key = (payload.api_key or "").strip() or None
    base_url = payload.base_url.strip()
    model = payload.model.strip()
    _validate_provider_fields(payload.provider_type, base_url, model, key, require_key=True)
    if payload.is_default:
        db.query(AIProviderConfig).filter(AIProviderConfig.workspace_id == workspace.id).update(
            {AIProviderConfig.is_default: False}
        )
    provider = AIProviderConfig(
        workspace_id=workspace.id,
        name=payload.name.strip(),
        provider_type=payload.provider_type,
        base_url=base_url,
        model=model,
        api_key_encrypted=encrypt_secret(key) if key else None,
        is_default=payload.is_default,
        created_by=membership.user_id,
    )
    db.add(provider)
    log_activity(db, workspace.id, membership.user_id, "ai.provider_added", f"Added AI provider {provider.name}")
    db.commit()
    db.refresh(provider)
    return _provider_public(provider)


@router.patch("/ai-providers/{provider_id}")
def update_ai_provider(
    provider_id: str,
    payload: AIProviderUpdateIn,
    ctx: tuple[Workspace, WorkspaceMember] = Depends(get_current_workspace),
    db: Session = Depends(get_db),
):
    workspace, membership = ctx
    require_perm(membership, "ai:configure")
    provider = (
        db.query(AIProviderConfig)
        .filter(AIProviderConfig.id == provider_id, AIProviderConfig.workspace_id == workspace.id)
        .first()
    )
    if not provider:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "AI provider not found")
    data = payload.model_dump(exclude_unset=True)
    if "name" in data and data["name"]:
        provider.name = data["name"].strip()
    if "provider_type" in data and data["provider_type"]:
        provider.provider_type = data["provider_type"]
    if "base_url" in data and data["base_url"] is not None:
        provider.base_url = data["base_url"].strip()
    if "model" in data and data["model"] is not None:
        provider.model = data["model"].strip()
    if data.get("api_key"):
        provider.api_key_encrypted = encrypt_secret(data["api_key"].strip())
    if data.get("is_default") is not None:
        if data["is_default"]:
            db.query(AIProviderConfig).filter(
                AIProviderConfig.workspace_id == workspace.id, AIProviderConfig.id != provider.id
            ).update({AIProviderConfig.is_default: False})
        provider.is_default = data["is_default"]
    _validate_provider_fields(
        provider.provider_type,
        provider.base_url,
        provider.model,
        "existing" if provider.api_key_encrypted else None,
        require_key=False,
    )
    db.commit()
    db.refresh(provider)
    return _provider_public(provider)


@router.delete("/ai-providers/{provider_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_ai_provider(
    provider_id: str,
    ctx: tuple[Workspace, WorkspaceMember] = Depends(get_current_workspace),
    db: Session = Depends(get_db),
):
    workspace, membership = ctx
    require_perm(membership, "ai:configure")
    provider = (
        db.query(AIProviderConfig)
        .filter(AIProviderConfig.id == provider_id, AIProviderConfig.workspace_id == workspace.id)
        .first()
    )
    if not provider:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "AI provider not found")
    if provider.is_default:
        other = (
            db.query(AIProviderConfig)
            .filter(AIProviderConfig.workspace_id == workspace.id, AIProviderConfig.id != provider.id)
            .first()
        )
        if other:
            other.is_default = True
    db.delete(provider)
    db.commit()
    return None
