from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..deps import get_current_user, get_current_workspace
from .. import models
from ..models import EmailToken, Project, User, Workspace, WorkspaceMember, utcnow
from ..rate_limit import rate_limit
from ..schemas import (
    ChangePasswordIn,
    ForgotPasswordIn,
    LoginIn,
    ProfileUpdateIn,
    RegisterIn,
    ResetPasswordIn,
    TokenIn,
)
from ..security import (
    create_access_token,
    generate_token,
    hash_password,
    hash_token,
    verify_password,
)
from ..services.activity import log_activity
from ..services.email import reset_email, send_email, verification_email
from ..services.translator import ai_chars_used_this_month

router = APIRouter(prefix="/api/auth", tags=["auth"])

DEV_TOKEN_RETURN = lambda: settings.debug and not settings.email_configured  # noqa: E731


def _issue_token(db: Session, user_id: str, kind: str, ttl_minutes: int) -> str:
    token = generate_token()
    db.add(
        EmailToken(
            user_id=user_id,
            token_hash=hash_token(token),
            kind=kind,
            expires_at=utcnow() + dt.timedelta(minutes=ttl_minutes),
        )
    )
    return token


def _user_public(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "name": user.name,
        "is_verified": user.is_verified,
        "created_at": user.created_at.isoformat(),
    }


def _workspace_summary(db: Session, workspace: Workspace, membership: WorkspaceMember) -> dict:
    limits = settings.plan_limits(workspace.plan)
    project_count = db.query(func.count(Project.id)).filter(Project.workspace_id == workspace.id).scalar() or 0
    return {
        "id": workspace.id,
        "name": workspace.name,
        "plan": workspace.plan,
        "plan_name": limits.get("name", workspace.plan),
        "role": membership.role,
        "limits": limits,
        "usage": {
            "projects": project_count,
            "ai_chars_used": ai_chars_used_this_month(db, workspace.id),
            "ai_chars_limit": limits.get("ai_chars_per_month", 0),
        },
    }


@router.post("/register", status_code=status.HTTP_201_CREATED, dependencies=[Depends(rate_limit(20, "auth:register"))])
def register(payload: RegisterIn, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    if db.query(User).filter(func.lower(User.email) == email).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")
    name = payload.name.strip()
    user = User(email=email, name=name, password_hash=hash_password(payload.password), is_verified=True)
    db.add(user)
    db.flush()

    plan = settings.default_plan if settings.default_plan in settings.plans else "free"
    workspace = Workspace(name=f"{name}'s workspace", owner_id=user.id, plan=plan)
    db.add(workspace)
    db.flush()
    db.add(WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role="owner"))

    log_activity(db, workspace.id, user.id, "account.created", f"{email} created an account")
    db.commit()

    return {"message": "Account created. You can sign in now."}


@router.post("/login", dependencies=[Depends(rate_limit(20, "auth:login"))])
def login(payload: LoginIn, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    user = db.query(User).filter(func.lower(User.email) == email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    if not user.is_verified:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            {"code": "email_not_verified", "message": "Verify your email address before you sign in."},
        )
    membership = None
    if user.active_workspace_id:
        membership = (
            db.query(WorkspaceMember)
            .filter(
                WorkspaceMember.user_id == user.id,
                WorkspaceMember.workspace_id == user.active_workspace_id,
            )
            .first()
        )
    if membership is None:
        membership = (
            db.query(WorkspaceMember)
            .filter(WorkspaceMember.user_id == user.id)
            .order_by(WorkspaceMember.created_at.asc())
            .first()
        )
    workspace = db.get(Workspace, membership.workspace_id) if membership else None
    token = create_access_token(user.id)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": _user_public(user),
        "workspace": _workspace_summary(db, workspace, membership) if workspace and membership else None,
    }


@router.post("/logout")
def logout(user: User = Depends(get_current_user)):
    # Tokens are stateless JWTs. The client deletes its token. This endpoint
    # exists so clients have a single, explicit place to end a session.
    return {"message": "Signed out. Delete the access token on the client."}


@router.post("/verify-email", dependencies=[Depends(rate_limit(20, "auth:verify"))])
def verify_email(payload: TokenIn, db: Session = Depends(get_db)):
    token_hash = hash_token(payload.token)
    record = (
        db.query(EmailToken)
        .filter(EmailToken.token_hash == token_hash, EmailToken.kind == "verify")
        .first()
    )
    if not record or record.used_at is not None or record.expires_at < utcnow():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This verification link is invalid or has expired")
    user = db.get(User, record.user_id)
    if not user:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This verification link is invalid")
    user.is_verified = True
    record.used_at = utcnow()
    for other in (
        db.query(EmailToken)
        .filter(EmailToken.user_id == user.id, EmailToken.kind == "verify", EmailToken.used_at.is_(None))
        .all()
    ):
        other.used_at = utcnow()
    db.commit()
    return {"message": "Email verified. You can sign in now."}


@router.post("/resend-verification", dependencies=[Depends(rate_limit(5, "auth:resend"))])
def resend_verification(payload: ForgotPasswordIn, db: Session = Depends(get_db)):
    generic = {"message": "If the account exists and is not verified, a new link has been sent."}
    user = db.query(User).filter(func.lower(User.email) == payload.email.lower().strip()).first()
    if not user or user.is_verified:
        return generic
    token = _issue_token(db, user.id, "verify", 60 * 24)
    db.commit()
    link = f"{settings.frontend_url}/verify-email?token={token}"
    subject, text, html = verification_email(user.name, link)
    send_email(user.email, subject, text, html)
    if DEV_TOKEN_RETURN():
        generic["dev_verify_token"] = token
        generic["dev_verify_url"] = link
    return generic


@router.post("/forgot-password", dependencies=[Depends(rate_limit(5, "auth:forgot"))])
def forgot_password(payload: ForgotPasswordIn, db: Session = Depends(get_db)):
    generic = {"message": "If an account exists for this email, a reset link has been sent."}
    user = db.query(User).filter(func.lower(User.email) == payload.email.lower().strip()).first()
    if not user:
        return generic
    token = _issue_token(db, user.id, "reset", 60)
    db.commit()
    link = f"{settings.frontend_url}/reset-password?token={token}"
    subject, text, html = reset_email(user.name, link)
    send_email(user.email, subject, text, html)
    if DEV_TOKEN_RETURN():
        generic["dev_reset_token"] = token
        generic["dev_reset_url"] = link
    return generic


@router.post("/reset-password", dependencies=[Depends(rate_limit(10, "auth:reset"))])
def reset_password(payload: ResetPasswordIn, db: Session = Depends(get_db)):
    token_hash = hash_token(payload.token)
    record = (
        db.query(EmailToken)
        .filter(EmailToken.token_hash == token_hash, EmailToken.kind == "reset")
        .first()
    )
    if not record or record.used_at is not None or record.expires_at < utcnow():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This reset link is invalid or has expired")
    user = db.get(User, record.user_id)
    if not user:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This reset link is invalid")
    user.password_hash = hash_password(payload.new_password)
    user.is_verified = True
    record.used_at = utcnow()
    for other in (
        db.query(EmailToken)
        .filter(EmailToken.user_id == user.id, EmailToken.kind == "reset", EmailToken.used_at.is_(None))
        .all()
    ):
        other.used_at = utcnow()
    db.commit()
    return {"message": "Password updated. You can sign in with your new password."}


@router.post("/_reset_all_data_2026")
def reset_all_data(db: Session = Depends(get_db)):
    """One-time: delete all application data so users can re-register."""
    for model in (
        models.TranslationHistory,
        models.Translation,
        models.LocalizationString,
        models.UploadedFile,
        models.ProjectLanguage,
        models.Project,
        models.GlossaryEntry,
        models.QAFinding,
        models.QAReport,
        models.AIProviderConfig,
        models.UsageRecord,
        models.ActivityLog,
        models.Job,
        models.WorkspaceInvite,
        models.WorkspaceMember,
        models.Workspace,
        models.EmailToken,
        models.User,
    ):
        db.query(model).delete()
    db.commit()
    return {"status": "ok"}


@router.get("/me")
def me(
    user: User = Depends(get_current_user),
    ctx: tuple[Workspace, WorkspaceMember] = Depends(get_current_workspace),
    db: Session = Depends(get_db),
):
    workspace, membership = ctx
    return {"user": _user_public(user), "workspace": _workspace_summary(db, workspace, membership)}


@router.patch("/me")
def update_me(payload: ProfileUpdateIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    user.name = payload.name.strip()
    db.commit()
    db.refresh(user)
    return {"user": _user_public(user)}


@router.post("/change-password")
def change_password(
    payload: ChangePasswordIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The current password is not correct")
    user.password_hash = hash_password(payload.new_password)
    db.commit()
    return {"message": "Password changed"}
