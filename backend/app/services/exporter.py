"""Export system: re-serialize original formats and preserve structure/metadata."""
from __future__ import annotations

import io
import zipfile
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from ..models import LocalizationString, Project, Translation, UploadedFile
from .placeholders import compare_placeholders
from .parsers import ParseError, locator_key, parse_file, serialize_file

MAX_REPORTED_ERRORS = 300


@dataclass
class ExportPlan:
    ok: bool
    errors: list[dict] = field(default_factory=list)
    warnings: list[dict] = field(default_factory=list)
    files: list[dict] = field(default_factory=list)
    truncated: int = 0


def _project_files(db: Session, project: Project, file_ids: list[str] | None) -> list[UploadedFile]:
    q = db.query(UploadedFile).filter(UploadedFile.project_id == project.id, UploadedFile.status == "ready")
    if file_ids:
        q = q.filter(UploadedFile.id.in_(file_ids))
    return q.order_by(UploadedFile.created_at.asc()).all()


def _translations_for_file(db: Session, file_id: str, language_code: str) -> tuple[list[LocalizationString], dict[str, str]]:
    strings = (
        db.query(LocalizationString)
        .filter(LocalizationString.file_id == file_id, LocalizationString.is_translatable.is_(True))
        .order_by(LocalizationString.order_index.asc())
        .all()
    )
    ids = [s.id for s in strings]
    texts: dict[str, str] = {}
    if ids:
        rows = (
            db.query(Translation.string_id, Translation.text)
            .filter(
                Translation.string_id.in_(ids),
                Translation.language_code == language_code,
                Translation.text != "",
            )
            .all()
        )
        texts = {sid: text for sid, text in rows}
    return strings, texts


def validate_export(
    db: Session,
    project: Project,
    languages: list[str],
    file_ids: list[str] | None = None,
    allow_untranslated: bool = False,
) -> ExportPlan:
    target_codes = {l.code for l in project.languages if not l.is_source}
    plan = ExportPlan(ok=True)
    selected = languages or sorted(target_codes)

    def add_error(item: dict) -> None:
        if len(plan.errors) < MAX_REPORTED_ERRORS:
            plan.errors.append(item)
        else:
            plan.truncated += 1

    def add_warning(item: dict) -> None:
        if len(plan.warnings) < MAX_REPORTED_ERRORS:
            plan.warnings.append(item)
        else:
            plan.truncated += 1

    for code in selected:
        if code not in target_codes:
            add_error({"language": code, "file_id": None, "filename": None, "key": None, "string_id": None, "code": "invalid_language", "message": f"'{code}' is not a target language of this project."})
            continue

    files = _project_files(db, project, file_ids)
    if not files:
        add_error({"language": None, "file_id": None, "filename": None, "key": None, "string_id": None, "code": "no_files", "message": "There are no imported files to export."})
        plan.ok = False
        return plan

    for code in selected:
        if code not in target_codes:
            continue
        for f in files:
            try:
                parse_file(f.format, f.content)  # make sure the source still parses
            except ParseError as exc:
                add_error({"language": code, "file_id": f.id, "filename": f.filename, "key": None, "string_id": None, "code": "parse_error", "message": f"The original file cannot be parsed: {exc}"})
                continue
            strings, texts = _translations_for_file(db, f.id, code)
            for s in strings:
                tr = texts.get(s.id, "")
                if not tr.strip():
                    item = {
                        "language": code,
                        "file_id": f.id,
                        "filename": f.filename,
                        "key": s.key,
                        "string_id": s.id,
                        "code": "missing_translation",
                        "message": "No translation. Export keeps the original source text.",
                    }
                    if allow_untranslated:
                        add_warning(item)
                    else:
                        add_error(item)
                    continue
                diff = compare_placeholders(s.source_text, tr)
                if diff["missing_variables"] or diff["extra_variables"]:
                    add_warning({
                        "language": code,
                        "file_id": f.id,
                        "filename": f.filename,
                        "key": s.key,
                        "string_id": s.id,
                        "code": "placeholder_mismatch",
                        "message": "Placeholders differ from the source: "
                        + ", ".join(diff["missing_variables"] + diff["extra_variables"]),
                    })
                if diff["missing_tags"] or diff["extra_tags"]:
                    add_warning({
                        "language": code,
                        "file_id": f.id,
                        "filename": f.filename,
                        "key": s.key,
                        "string_id": s.id,
                        "code": "tag_mismatch",
                        "message": "Formatting tags differ from the source: "
                        + ", ".join(diff["missing_tags"] + diff["extra_tags"]),
                    })
            plan.files.append({
                "file_id": f.id,
                "filename": f.filename,
                "format": f.format,
                "language": code,
                "strings": len(strings),
                "translated": sum(1 for s in strings if texts.get(s.id, "").strip()),
            })

    plan.ok = len(plan.errors) == 0
    return plan


def build_export_outputs(
    db: Session, project: Project, languages: list[str], file_ids: list[str] | None = None
) -> tuple[list[dict], list[dict]]:
    """Return (outputs, errors). Each output has filename, language, content (bytes)."""
    outputs: list[dict] = []
    errors: list[dict] = []
    files = _project_files(db, project, file_ids)
    target_codes = [l.code for l in project.languages if not l.is_source]
    selected = languages or sorted(target_codes)

    for code in selected:
        for f in files:
            strings, texts = _translations_for_file(db, f.id, code)
            mapping = {}
            for s in strings:
                tr = texts.get(s.id, "")
                if tr.strip():
                    mapping[locator_key(s.locator)] = tr
            try:
                serialized = serialize_file(f.format, f.content, mapping)
            except ParseError as exc:
                errors.append({"language": code, "file_id": f.id, "filename": f.filename, "message": f"Export failed for this file: {exc}"})
                continue
            outputs.append({
                "filename": f.filename,
                "language": code,
                "format": f.format,
                "content": serialized.encode("utf-8"),
            })
    return outputs, errors


def build_zip(outputs: list[dict]) -> bytes:
    buf = io.BytesIO()
    used_names: dict[str, int] = {}
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for out in outputs:
            base = f"{out['language']}/{out['filename']}"
            name = base
            if name in used_names:
                used_names[base] += 1
                name = f"{out['language']}/{used_names[base]}_{out['filename']}"
            else:
                used_names[base] = 0
            zf.writestr(name, out["content"])
    return buf.getvalue()
