"""The rules of the teacher's brief (activity.json) for projects made from a template.

project_info reads the file; here is what its options do."""
import re
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import ProjectFile
from .project_files import validate_content
from .templates import DATA_PATH, TEMPLATES, controls, with_controls


def brief_template(brief: dict | None) -> str | None:
    value = (brief or {}).get("template")
    return value if isinstance(value, str) and value in TEMPLATES else None


def interactive_options(template: str | None, brief: dict) -> dict | None:
    """The options that datos.js takes from the brief; None when the template has no such file."""
    return controls(template, brief) if template and TEMPLATES[template].kind == "interactiva" else None


def apply_options(db: Session, project_id: UUID, brief: dict) -> None:
    """Saving the brief applies its options, also those that an earlier version saved without any effect."""
    new = interactive_options(brief_template(brief), brief)
    if new is None:
        return
    new_lang = "ca-ES-valencia" if new["language"] == "va" else new["language"]
    rows = db.scalars(select(ProjectFile).where(ProjectFile.project_id == project_id,
                                               ProjectFile.path.in_((DATA_PATH, "index.html"))))
    for row in rows:
        if row.path == DATA_PATH:
            content = with_controls(row.content, new)
        else:
            # Only replace the template's language tag, never rebuild a customised page.
            content = re.sub(r'<html lang="(?:es|ca|ca-ES-valencia|en)">', f'<html lang="{new_lang}">', row.content, count=1)
        if content != row.content:
            validate_content(content)
            row.content = content
            row.version += 1
