from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..deps import get_current_user, get_current_workspace, get_project_access, require_perm
from ..models import (
    GlossaryEntry,
    LocalizationString,
    Project,
    ProjectLanguage,
    QAReport,
    QAFinding,
    Translation,
    TranslationHistory,
    UploadedFile,
    User,
    Workspace,
    WorkspaceMember,
    uid,
)
from ..schemas import (
    LanguageCreateIn,
    LanguageUpdateIn,
    ProjectCreateIn,
    ProjectUpdateIn,
)
from ..services.activity import log_activity
from ..services.stats import project_stats

router = APIRouter(prefix="/api/projects", tags=["projects"])


def _project_summary(db: Session, project: Project) -> dict:
    stats = project_stats(db, project)
    return {
        "id": project.id,
        "name": project.name,
        "description": project.description,
        "source_language": project.source_language,
        "created_at": project.created_at.isoformat(),
        "updated_at": project.updated_at.isoformat(),
        "total_strings": stats["total_strings"],
        "files": stats["files"],
        "languages": stats["languages"],
    }


def _project_detail(db: Session, project: Project) -> dict:
    summary = _project_summary(db, project)
    summary["metadata_strings"] = project_stats(db, project)["metadata_strings"]
    summary["duplicate_strings"] = project_stats(db, project)["duplicate_strings"]
    return summary


@router.get("")
def list_projects(
    ctx: tuple[Workspace, WorkspaceMember] = Depends(get_current_workspace), db: Session = Depends(get_db)
):
    workspace, _membership = ctx
    projects = (
        db.query(Project)
        .filter(Project.workspace_id == workspace.id)
        .order_by(Project.updated_at.desc())
        .all()
    )
    return [_project_summary(db, p) for p in projects]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreateIn,
    ctx: tuple[Workspace, WorkspaceMember] = Depends(get_current_workspace),
    db: Session = Depends(get_db),
):
    workspace, membership = ctx
    require_perm(membership, "project:manage")
    limits = settings.plan_limits(workspace.plan)
    project_count = db.query(func.count(Project.id)).filter(Project.workspace_id == workspace.id).scalar() or 0
    max_projects = limits.get("max_projects", 2)
    if project_count >= max_projects:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            f"Your {limits.get('name', workspace.plan)} plan allows {max_projects} project(s). Upgrade your plan to create more.",
        )
    source = payload.source_language.strip()
    targets: list[str] = []
    for code in payload.target_languages:
        c = code.strip()
        if c and c != source and c not in targets:
            targets.append(c)
    max_languages = limits.get("max_languages", 2)
    if len(targets) > max_languages:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            f"Your plan allows {max_languages} target language(s) per project.",
        )
    project = Project(
        workspace_id=workspace.id,
        name=payload.name.strip(),
        description=payload.description.strip(),
        source_language=source,
        created_by=membership.user_id,
    )
    db.add(project)
    db.flush()
    db.add(ProjectLanguage(project_id=project.id, code=source, is_source=True))
    for code in targets:
        db.add(ProjectLanguage(project_id=project.id, code=code, is_source=False))
    log_activity(db, workspace.id, membership.user_id, "project.created", f"Created project {project.name}", project.id)
    db.commit()
    db.refresh(project)
    return _project_detail(db, project)


@router.get("/{project_id}")
def get_project(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, workspace, membership = get_project_access(db, user, project_id)
    detail = _project_detail(db, project)
    detail["role"] = membership.role
    detail["plan"] = workspace.plan
    detail["limits"] = settings.plan_limits(workspace.plan)
    return detail


@router.patch("/{project_id}")
def update_project(
    project_id: str,
    payload: ProjectUpdateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, workspace, membership = get_project_access(db, user, project_id, "project:manage")
    if payload.name is not None:
        project.name = payload.name.strip()
    if payload.description is not None:
        project.description = payload.description.strip()
    log_activity(db, workspace.id, user.id, "project.updated", f"Updated project {project.name}", project.id)
    db.commit()
    db.refresh(project)
    return _project_detail(db, project)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, workspace, membership = get_project_access(db, user, project_id, "project:manage")
    log_activity(db, workspace.id, user.id, "project.deleted", f"Deleted project {project.name}", None)
    db.delete(project)
    db.commit()
    return None


@router.post("/{project_id}/duplicate", status_code=status.HTTP_201_CREATED)
def duplicate_project(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, workspace, membership = get_project_access(db, user, project_id, "project:manage")
    limits = settings.plan_limits(workspace.plan)
    project_count = db.query(func.count(Project.id)).filter(Project.workspace_id == workspace.id).scalar() or 0
    if project_count >= limits.get("max_projects", 2):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            f"Your plan allows {limits.get('max_projects', 2)} project(s). Upgrade to duplicate this project.",
        )
    copy = Project(
        workspace_id=workspace.id,
        name=f"{project.name} (copy)"[:200],
        description=project.description,
        source_language=project.source_language,
        created_by=user.id,
    )
    db.add(copy)
    db.flush()
    for lang in project.languages:
        db.add(
            ProjectLanguage(
                project_id=copy.id,
                code=lang.code,
                is_source=lang.is_source,
                tone=lang.tone,
                formality=lang.formality,
                style=lang.style,
                context_notes=lang.context_notes,
            )
        )
    for g in db.query(GlossaryEntry).filter(GlossaryEntry.project_id == project.id).all():
        db.add(
            GlossaryEntry(
                project_id=copy.id,
                source_language=g.source_language,
                target_language=g.target_language,
                source_term=g.source_term,
                target_term=g.target_term,
                description=g.description,
                context=g.context,
                category=g.category,
                notes=g.notes,
                locked=g.locked,
                created_by=user.id,
            )
        )
    files = db.query(UploadedFile).filter(UploadedFile.project_id == project.id).all()
    for f in files:
        new_file = UploadedFile(
            project_id=copy.id,
            filename=f.filename,
            format=f.format,
            size_bytes=f.size_bytes,
            encoding=f.encoding,
            content=f.content,
            status=f.status,
            error_message=f.error_message,
            string_count=f.string_count,
            created_by=user.id,
        )
        db.add(new_file)
        db.flush()
        strings = (
            db.query(LocalizationString)
            .filter(LocalizationString.file_id == f.id)
            .order_by(LocalizationString.order_index.asc())
            .all()
        )
        for s in strings:
            db.add(
                LocalizationString(
                    id=uid(),
                    file_id=new_file.id,
                    project_id=copy.id,
                    key=s.key,
                    locator=s.locator,
                    source_text=s.source_text,
                    context=s.context,
                    comment=s.comment,
                    is_translatable=s.is_translatable,
                    order_index=s.order_index,
                )
            )
    log_activity(db, workspace.id, user.id, "project.duplicated", f"Duplicated {project.name}", copy.id)
    db.commit()
    db.refresh(copy)
    return _project_detail(db, copy)


# ------------------------------- Languages -------------------------------


@router.post("/{project_id}/languages", status_code=status.HTTP_201_CREATED)
def add_language(
    project_id: str,
    payload: LanguageCreateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, workspace, membership = get_project_access(db, user, project_id, "project:manage")
    code = payload.code.strip()
    if db.query(ProjectLanguage).filter(ProjectLanguage.project_id == project.id, ProjectLanguage.code == code).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "This language is already in the project")
    limits = settings.plan_limits(workspace.plan)
    target_count = (
        db.query(func.count(ProjectLanguage.id))
        .filter(ProjectLanguage.project_id == project.id, ProjectLanguage.is_source.is_(False))
        .scalar()
        or 0
    )
    if code != project.source_language and target_count >= limits.get("max_languages", 2):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            f"Your plan allows {limits.get('max_languages', 2)} target language(s) per project.",
        )
    lang = ProjectLanguage(
        project_id=project.id,
        code=code,
        is_source=(code == project.source_language),
        tone=payload.tone,
        formality=payload.formality,
        style=payload.style,
        context_notes=payload.context_notes,
    )
    db.add(lang)
    log_activity(db, workspace.id, user.id, "project.language_added", f"Added {code} to {project.name}", project.id)
    db.commit()
    return {"code": lang.code, "is_source": lang.is_source, "tone": lang.tone, "formality": lang.formality, "style": lang.style, "context_notes": lang.context_notes}


@router.patch("/{project_id}/languages/{code}")
def update_language(
    project_id: str,
    code: str,
    payload: LanguageUpdateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, workspace, membership = get_project_access(db, user, project_id, "project:manage")
    lang = (
        db.query(ProjectLanguage)
        .filter(ProjectLanguage.project_id == project.id, ProjectLanguage.code == code)
        .first()
    )
    if not lang:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Language not found")
    for field in ("tone", "formality", "style", "context_notes"):
        value = getattr(payload, field)
        if value is not None:
            setattr(lang, field, value)
    db.commit()
    return {"code": lang.code, "is_source": lang.is_source, "tone": lang.tone, "formality": lang.formality, "style": lang.style, "context_notes": lang.context_notes}


@router.delete("/{project_id}/languages/{code}", status_code=status.HTTP_204_NO_CONTENT)
def delete_language(
    project_id: str,
    code: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, workspace, membership = get_project_access(db, user, project_id, "project:manage")
    lang = (
        db.query(ProjectLanguage)
        .filter(ProjectLanguage.project_id == project.id, ProjectLanguage.code == code)
        .first()
    )
    if not lang:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Language not found")
    if lang.is_source:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The source language cannot be removed")
    db.query(Translation).filter(Translation.project_id == project.id, Translation.language_code == code).delete(
        synchronize_session=False
    )
    db.query(GlossaryEntry).filter(GlossaryEntry.project_id == project.id, GlossaryEntry.target_language == code).delete(
        synchronize_session=False
    )
    reports = db.query(QAReport).filter(QAReport.project_id == project.id, QAReport.language_code == code).all()
    for report in reports:
        db.query(QAFinding).filter(QAFinding.report_id == report.id).delete(synchronize_session=False)
        db.delete(report)
    db.delete(lang)
    log_activity(db, workspace.id, user.id, "project.language_removed", f"Removed {code} from {project.name}", project.id)
    db.commit()
    return None
