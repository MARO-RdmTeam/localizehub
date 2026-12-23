"""Deterministic quality assurance engine. No AI calls are used here."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from sqlalchemy.orm import Session

from ..models import GlossaryEntry, LocalizationString, Project, QAReport, QAFinding, Translation
from . import arabic
from .placeholders import compare_placeholders, unbalanced_tags

MAX_TRANSLATION_RATIO = 3.0
MIN_LENGTH_FOR_RATIO_CHECK = 50
NORMALIZE_CHARS = " \t\n\r.!?؟،؛:;,.\"'«»“”"


@dataclass
class FindingSpec:
    string_id: str
    rule: str
    severity: str
    message: str
    suggestion: str | None = None


def _norm(text: str) -> str:
    return " ".join(text.lower().split())


def _strip_edges(text: str) -> str:
    return text.strip(NORMALIZE_CHARS + " ")


def locked_glossary(db: Session, project: Project, language_code: str) -> list[GlossaryEntry]:
    return (
        db.query(GlossaryEntry)
        .filter(
            GlossaryEntry.project_id == project.id,
            GlossaryEntry.target_language == language_code,
            GlossaryEntry.locked.is_(True),
        )
        .all()
    )


def _contains_term(text_lower: str, term_lower: str) -> bool:
    if not term_lower or not text_lower:
        return False
    return term_lower in text_lower


def check_findings(
    db: Session, project: Project, language_code: str
) -> tuple[list[FindingSpec], int, int]:
    """Compute QA findings for one target language without saving them."""
    strings = (
        db.query(LocalizationString)
        .filter(
            LocalizationString.project_id == project.id,
            LocalizationString.is_translatable.is_(True),
        )
        .order_by(LocalizationString.order_index.asc())
        .all()
    )
    translations = {
        t.string_id: t
        for t in db.query(Translation)
        .filter(Translation.project_id == project.id, Translation.language_code == language_code)
        .all()
    }
    glossary = locked_glossary(db, project, language_code)
    glossary_src = [(g, g.source_term.lower(), g.target_term) for g in glossary]
    rtl = arabic.is_rtl_language(language_code)

    findings: list[FindingSpec] = []
    target_groups: dict[str, list[tuple[LocalizationString, Translation]]] = defaultdict(list)
    translated_count = 0

    for s in strings:
        tr = translations.get(s.id)
        target = (tr.text if tr else "") or ""
        source = s.source_text or ""

        if not target.strip():
            if tr is not None and tr.status != "untranslated":
                findings.append(
                    FindingSpec(s.id, "empty_translation", "error", "The translation is empty.", "Write the translated text or set the status to Untranslated.")
                )
            else:
                findings.append(
                    FindingSpec(s.id, "missing_translation", "error", "This string has no translation yet.", "Translate the string.")
                )
            continue

        translated_count += 1

        # Placeholders and formatting tags
        diff = compare_placeholders(source, target)
        if diff["missing_variables"]:
            missing = ", ".join(diff["missing_variables"])
            findings.append(
                FindingSpec(s.id, "missing_placeholder", "error", f"Missing placeholder(s): {missing}", f"Add the missing placeholder(s) exactly as in the source: {missing}")
            )
        if diff["extra_variables"]:
            extra = ", ".join(diff["extra_variables"])
            findings.append(
                FindingSpec(s.id, "extra_placeholder", "error", f"Extra placeholder(s) not in the source: {extra}", f"Remove the extra placeholder(s): {extra}")
            )
        if diff["missing_tags"] or diff["extra_tags"]:
            parts = []
            if diff["missing_tags"]:
                parts.append("missing " + ", ".join(diff["missing_tags"]))
            if diff["extra_tags"]:
                parts.append("extra " + ", ".join(diff["extra_tags"]))
            findings.append(
                FindingSpec(s.id, "broken_tags", "error", "Formatting tags do not match the source (" + "; ".join(parts) + ").", "Copy the tags from the source text exactly.")
            )
        tag_problems = unbalanced_tags(target)
        if tag_problems:
            findings.append(
                FindingSpec(s.id, "broken_tags", "error", "Formatting tags are not balanced: " + "; ".join(tag_problems), "Open and close each tag in the correct order.")
            )

        # Untranslated (identical to source)
        if source.strip() and _norm(target) == _norm(source) and any(ch.isalpha() for ch in source):
            findings.append(
                FindingSpec(s.id, "untranslated", "warning", "The translation is identical to the source text.", "Translate the string or confirm that it must stay the same.")
            )

        # Too long
        if len(source) > 0 and len(target) > max(MIN_LENGTH_FOR_RATIO_CHECK, len(source) * MAX_TRANSLATION_RATIO):
            ratio = len(target) / max(1, len(source))
            findings.append(
                FindingSpec(
                    s.id,
                    "too_long",
                    "warning",
                    f"The translation is {len(target)} characters; the source is {len(source)} ({ratio:.1f}x).",
                    "Shorten the text if it may not fit the UI, or confirm the length is acceptable.",
                )
            )

        # Leading / trailing whitespace
        if source and target and (source[0].isspace() != target[0].isspace() or source[-1].isspace() != target[-1].isspace()):
            findings.append(
                FindingSpec(s.id, "whitespace", "info", "Leading or trailing whitespace does not match the source.", "Match the whitespace of the source to keep UI spacing.")
            )

        # Terminology
        if glossary_src:
            src_low = source.lower()
            target_cmp = target if rtl else target.lower()
            for g, term_low, target_term in glossary_src:
                if _contains_term(src_low, term_low):
                    needle = target_term if rtl else target_term.lower()
                    if needle not in target_cmp:
                        findings.append(
                            FindingSpec(
                                s.id,
                                "terminology",
                                "warning",
                                f"Locked glossary term '{g.source_term}' must be translated as '{g.target_term}'.",
                                f"Use the glossary translation: {g.target_term}",
                            )
                        )

        # RTL / Arabic checks
        if rtl:
            if language_code.lower().startswith("ar"):
                for af in arabic.check_arabic(target):
                    findings.append(FindingSpec(s.id, af["rule"], af["severity"], af["message"], af.get("suggestion")))
            source_has_rtl_script = arabic.has_arabic(source) or arabic.has_hebrew(source)
            target_has_rtl_script = arabic.has_arabic(target) or arabic.has_hebrew(target)
            if not target_has_rtl_script and arabic.has_latin(target) and not source_has_rtl_script and _norm(target) != _norm(source):
                findings.append(
                    FindingSpec(
                        s.id,
                        "rtl_script_missing",
                        "warning",
                        "The target text has no Arabic/Hebrew script. Check that it is translated.",
                        "Write the translation in the target language script.",
                    )
                )

        target_groups[_norm(target)].append((s, tr))

    # Duplicate translations: same target text used for different source texts.
    for norm_target, group in target_groups.items():
        if len(group) < 2:
            continue
        distinct_sources = {_norm(s.source_text) for s, _ in group}
        if len(distinct_sources) > 1:
            for s, _tr in group:
                findings.append(
                    FindingSpec(
                        s.id,
                        "duplicate_translation",
                        "warning",
                        f"The translation '{norm_target[:80]}' is also used for a different source string.",
                        "Check that this translation is correct for every source string where it is used.",
                    )
                )

    return findings, len(strings), translated_count


def run_qa(db: Session, project: Project, language_code: str, created_by: str | None = None) -> QAReport:
    findings, total_strings, translated_count = check_findings(db, project, language_code)

    # Keep one report per project + language (the latest run replaces the old one).
    old_reports = (
        db.query(QAReport)
        .filter(QAReport.project_id == project.id, QAReport.language_code == language_code)
        .all()
    )
    for report in old_reports:
        db.query(QAFinding).filter(QAFinding.report_id == report.id).delete(synchronize_session=False)
        db.delete(report)
    db.flush()

    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for f in findings:
        severity_counts[f.severity] = severity_counts.get(f.severity, 0) + 1

    report = QAReport(
        project_id=project.id,
        language_code=language_code,
        error_count=severity_counts["error"],
        warning_count=severity_counts["warning"],
        info_count=severity_counts["info"],
        total_strings=total_strings,
        translated_count=translated_count,
        created_by=created_by,
    )
    db.add(report)
    db.flush()
    db.add_all(
        [
            QAFinding(
                report_id=report.id,
                string_id=f.string_id,
                rule=f.rule,
                severity=f.severity,
                message=f.message,
                suggestion=f.suggestion,
            )
            for f in findings
        ]
    )
    db.commit()
    db.refresh(report)
    return report


def findings_for_string(db: Session, project_id: str, language_code: str, string_id: str) -> list[dict]:
    report = latest_report(db, project_id, language_code)
    if not report:
        return []
    rows = (
        db.query(QAFinding)
        .filter(QAFinding.report_id == report.id, QAFinding.string_id == string_id)
        .all()
    )
    return [
        {"rule": r.rule, "severity": r.severity, "message": r.message, "suggestion": r.suggestion}
        for r in rows
    ]


def latest_report(db: Session, project_id: str, language_code: str) -> QAReport | None:
    return (
        db.query(QAReport)
        .filter(QAReport.project_id == project_id, QAReport.language_code == language_code)
        .order_by(QAReport.created_at.desc())
        .first()
    )
