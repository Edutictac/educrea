"""The rules of the teacher's brief (activity.json) for projects made from a template.

project_info reads the file; here is what its options do."""
import re
import secrets
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import ProjectFile
from . import calc
from .project_files import validate_content
from .templates import (DATA_PATH, TEMPLATES, Template, calc_problems, controls, exercise_settings, multilevel, reading,
                        with_controls)

CALC_FIELDS = ("calc_ops", "calc_digits", "calc_count", "calc_seed", "calc_problems", "calc_format", "calc_carry",
               "calc_remainder", "calc_multiplier")

BRIEF_FIELDS = ("title", "instructions", "language", "level", "accessibility", "area", "course", "illustrations",
                "gap_mode", "mix", "answer_key", "exercise_types", "exercise_count", "levels", "reading",
                *CALC_FIELDS)


def new_brief(template: Template, sent: dict, project_title: str) -> dict:
    """The brief a new project starts with: only known fields, and only the options that its template uses."""
    brief = {key: sent[key] for key in BRIEF_FIELDS if key in sent}
    if template.id == "huecos":
        brief["gap_mode"] = "text" if brief.get("gap_mode") == "text" else "bank"
    if template.id == "bateria":
        mix = brief.get("mix") if isinstance(brief.get("mix"), list) else []
        chosen = [kind for kind in ("choice", "true_false", "gap") if kind in mix]
        brief["mix"] = chosen or ["choice", "true_false", "gap"]
        brief["gap_mode"] = "text" if brief.get("gap_mode") == "text" else "bank"
    if template.kind == "ficha":
        brief["answer_key"] = brief.get("answer_key") is not False  # new worksheets include it unless unticked
        types, count = exercise_settings(brief)
        brief["exercise_types"] = types
        if count:
            brief["exercise_count"] = count
        else:
            brief.pop("exercise_count", None)
        if multilevel(brief):
            brief["levels"] = 3
        else:
            brief.pop("levels", None)
        if reading(brief):
            brief["reading"] = True
        else:
            brief.pop("reading", None)
    else:
        for key in ("answer_key", "exercise_types", "exercise_count", "levels", "reading"):
            brief.pop(key, None)
    if template.id == "calculo":
        if not isinstance(brief.get("calc_seed"), int):  # each new sheet gets its own operations
            brief["calc_seed"] = secrets.randbelow(10**9)
        brief.update(calc.settings(brief), calc_problems=calc_problems(brief), answer_key=True)
        brief.pop("exercise_types", None)
        brief.pop("exercise_count", None)
        brief.pop("levels", None)
        brief.pop("reading", None)
    else:
        for key in CALC_FIELDS:
            brief.pop(key, None)
    if "illustrations" in brief:
        brief["illustrations"] = brief["illustrations"] is True  # only a flag: never text for the prompt
    brief["title"] = str(brief.get("title") or project_title)[:160]
    brief["language"] = brief.get("language") if brief.get("language") in ("es", "ca", "va", "en") else "es"
    brief.update(kind="ficha" if template.kind == "ficha" else "actividad", template=template.id)
    return brief


def brief_template(brief: dict | None) -> str | None:
    value = (brief or {}).get("template")
    return value if isinstance(value, str) and value in TEMPLATES else None


def interactive_options(template: str | None, brief: dict) -> dict | None:
    """The options that datos.js takes from the brief; None when the template has no such file."""
    return controls(template, brief) if template and TEMPLATES[template].kind == "interactiva" else None


def option_changes(db: Session, project_id: UUID, new: dict | None) -> list[tuple[ProjectFile, str]]:
    """The files that the options of a brief change, with their new content. It writes nothing."""
    if new is None:
        return []
    changes = []
    new_lang = "ca-ES-valencia" if new["language"] == "va" else new["language"]
    rows = db.scalars(select(ProjectFile).where(ProjectFile.project_id == project_id,
                                               ProjectFile.path.in_((DATA_PATH, "index.html")))
                      .order_by(ProjectFile.path))
    for row in rows:
        if row.path == DATA_PATH:
            content = with_controls(row.content, new)
        else:
            # Only replace the template's language tag, never rebuild a customised page.
            content = re.sub(r'<html lang="(?:es|ca|ca-ES-valencia|en)">', f'<html lang="{new_lang}">', row.content, count=1)
        if content != row.content:
            validate_content(content)
            changes.append((row, content))
    return changes


def apply_options(db: Session, project_id: UUID, brief: dict) -> None:
    """Saving the brief applies its options, also those that an earlier version saved without any effect."""
    for row, content in option_changes(db, project_id, interactive_options(brief_template(brief), brief)):
        row.content = content
        row.version += 1
