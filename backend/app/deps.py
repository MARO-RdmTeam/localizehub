from __future__ import annotations

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .database import get_db
from .models import Project, User, Workspace, WorkspaceMember
from .security import decode_access_token
from sqlalchemy.orm import Session

bearer = HTTPBearer(auto_error=False)

ROLE_PERMISSIONS: dict[str, set[str]] = {
    "owner": {"*"},
    "admin": {
        "project:manage",
        "strings:edit",
        "strings:approve",
        "files:upload",
        "files:delete",
        "glossary:manage",
        "qa:run",
        "workspace:manage",
        "ai:configure",
        "export",
    },
    "translator": {"strings:edit", "files:upload", "glossary:manage", "qa:run", "export"},
    "reviewer": {"strings:edit", "strings:approve", "qa:run", "export"},
}

VALID_ROLES = ("owner", "admin", "translator", "reviewer")


def has_perm(role: str, perm: str) -> bool:
    perms = ROLE_PERMISSIONS.get(role, set())
    return "*" in perms or perm in perms


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if creds is None or not creds.credentials:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    user_id = decode_access_token(creds.credentials)
    if not user_id:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token")
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not found")
    return user


def get_current_workspace(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> tuple[Workspace, WorkspaceMember]:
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
    if not membership:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "No workspace found for this account")
    workspace = db.get(Workspace, membership.workspace_id)
    if not workspace:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Workspace not found")
    return workspace, membership


def require_perm(membership: WorkspaceMember, perm: str) -> None:
    if not has_perm(membership.role, perm):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, f"Your role ({membership.role}) is not allowed to do this"
        )


def get_project_access(
    db: Session, user: User, project_id: str, perm: str | None = None
) -> tuple[Project, Workspace, WorkspaceMember]:
    """Resolve a project only if the user is a member of its workspace."""
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")
    membership = (
        db.query(WorkspaceMember)
        .filter(
            WorkspaceMember.workspace_id == project.workspace_id,
            WorkspaceMember.user_id == user.id,
        )
        .first()
    )
    if not membership:
        # Do not leak the existence of other workspaces' projects.
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")
    workspace = db.get(Workspace, project.workspace_id)
    if perm:
        require_perm(membership, perm)
    return project, workspace, membership
