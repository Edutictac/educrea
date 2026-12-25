import json
import secrets
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import ProjectFile, User
from ..models.entities import utcnow
from ..security import current_user, require_csrf
from ..services import calc, templates as service, to_ficha
from ..services.project_files import MAX_FILES, validate_content
from ..services.projects import project_for_owner

router = APIRouter(tags=["templates"])
CALC_FIELDS = ("calc_ops", "calc_digits", "calc_count", "calc_seed", "calc_problems", "calc_format", "calc_carry",
               "calc_remainder", "calc_multiplier")

BRIEF_FIELDS = ("title", "instructions", "language", "level", "accessibility", "area", "course", "illustrations",
                "gap_mode", "mix", "answer_key", "exercise_types", "exercise_count", "levels", "reading",
                *CALC_FIELDS)


class ApplyTemplate(BaseModel):
    template: str = Field(min_length=1, max_length=40)
    brief: dict = Field(default_factory=dict)


@router.get("/templates")
def list_templates(_user: User = Depends(current_user)) -> list[dict]:
    return service.catalog()


@router.post("/projects/{project_id}/template", status_code=201)
def apply_template(project_id: UUID, data: ApplyTemplate, user: User = Depends(require_csrf),
                   db: Session = Depends(get_db)) -> dict:
    """Starts an EMPTY project from a template: writes the brief (activity.json) and the template files."""
    project = project_for_owner(db, project_id, user.id)
    template = service.get(data.template)
    if db.scalar(select(func.count(ProjectFile.id)).where(ProjectFile.project_id == project_id)):
        raise HTTPException(409, "Las plantillas solo se aplican a proyectos vacíos")
    brief = {key: data.brief[key] for key in BRIEF_FIELDS if key in data.brief}
    if template.id == "huecos":
        brief["gap_mode"] = "text" if brief.get("gap_mode") == "text" else "bank"
    if template.id == "bateria":
        mix = brief.get("mix") if isinstance(brief.get("mix"), list) else []
        chosen = [kind for kind in ("choice", "true_false", "gap") if kind in mix]
        brief["mix"] = chosen or ["choice", "true_false", "gap"]
        brief["gap_mode"] = "text" if brief.get("gap_mode") == "text" else "bank"
    if template.kind == "ficha":
        brief["answer_key"] = brief.get("answer_key") is not False  # new worksheets include it unless unticked
        types, count = service.exercise_settings(brief)
        brief["exercise_types"] = types
        if count:
            brief["exercise_count"] = count
        else:
            brief.pop("exercise_count", None)
        if service.multilevel(brief):
            brief["levels"] = 3
        else:
            brief.pop("levels", None)
        if service.reading(brief):
            brief["reading"] = True
        else:
            brief.pop("reading", None)
    else:
        for key in ("answer_key", "exercise_types", "exercise_count", "levels", "reading"):
            brief.pop(key, None)
    if template.id == "calculo":
        if not isinstance(brief.get("calc_seed"), int):  # each new sheet gets its own operations
            brief["calc_seed"] = secrets.randbelow(10**9)
        brief.update(calc.settings(brief), calc_problems=service.calc_problems(brief), answer_key=True)
        brief.pop("exercise_types", None)
        brief.pop("exercise_count", None)
        brief.pop("levels", None)
        brief.pop("reading", None)
    else:
        for key in CALC_FIELDS:
            brief.pop(key, None)
    if "illustrations" in brief:
        brief["illustrations"] = brief["illustrations"] is True  # only a flag: never text for the prompt
    brief["title"] = str(brief.get("title") or project.title)[:160]
    brief["language"] = brief.get("language") if brief.get("language") in ("es", "ca", "va", "en") else "es"
    brief.update(kind="ficha" if template.kind == "ficha" else "actividad", template=template.id)
    files = {"activity.json": json.dumps(brief, ensure_ascii=False, indent=2) + "\n",
             **service.initial_files(template.id, brief)}
    for content in files.values():
        validate_content(content)
    db.add_all(ProjectFile(project_id=project_id, path=path, content=content) for path, content in files.items())
    project.updated_at = utcnow()
    db.commit()
    return {"template": template.id, "files": sorted(files)}


ENGINE_UPDATABLE = ("style.css", "comun.js", "script.js")  # index.html keeps the teacher's title and language


def current_engine(template_id: str) -> dict[str, str]:
    return {path: content for path, content in service.initial_files(template_id, {}).items() if path in ENGINE_UPDATABLE}


def project_template(db: Session, project_id: UUID) -> tuple[str | None, dict[str, ProjectFile]]:
    rows = {row.path: row for row in db.scalars(select(ProjectFile).where(ProjectFile.project_id == project_id))}
    brief_file = rows.get("activity.json")
    try:
        brief = json.loads(brief_file.content) if brief_file else {}
    except ValueError:
        brief = {}
    template = brief.get("template") if isinstance(brief, dict) else None
    if template not in service.TEMPLATES or service.TEMPLATES[template].kind != "interactiva":
        return None, rows
    return template, rows


@router.get("/projects/{project_id}/template")
def template_status(project_id: UUID, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Says whether the engine files of an interactive template project are older than the current engine."""
    project_for_owner(db, project_id, user.id)
    template, rows = project_template(db, project_id)
    if template is None:
        return {"template": None, "outdated": []}
    outdated = [path for path, content in current_engine(template).items() if path in rows and rows[path].content != content]
    return {"template": template, "outdated": outdated}


@router.post("/projects/{project_id}/template/update")
def update_engine(project_id: UUID, user: User = Depends(require_csrf), db: Session = Depends(get_db)) -> dict:
    """Replaces the engine files with the current version. datos.js and index.html are never touched; the previous
    versions stay in the file history, so the update can be undone from there."""
    project = project_for_owner(db, project_id, user.id)
    template, rows = project_template(db, project_id)
    if template is None:
        raise HTTPException(409, "Este proyecto no usa una plantilla interactiva")
    updated = []
    for path, content in current_engine(template).items():
        row = rows.get(path)
        if row is not None and row.content != content:
            row.content = content
            row.version += 1
            updated.append(path)
    if updated:
        project.updated_at = utcnow()
        db.commit()
    return {"template": template, "updated": updated}


@router.post("/projects/{project_id}/convert/ficha")
def convert_to_ficha(project_id: UUID, user: User = Depends(require_csrf), db: Session = Depends(get_db)) -> dict:
    """«Convertir en ficha»: writes ficha.md from the activity data, without AI. A previous ficha.md is replaced and
    stays in the file history; datos.js and the engine are not touched, so the SCORM/HTML activity keeps working."""
    project = project_for_owner(db, project_id, user.id)
    template, rows = project_template(db, project_id)
    if template is None or template not in to_ficha.SUPPORTED or service.DATA_PATH not in rows:
        raise HTTPException(409, "Esta actividad no se puede convertir en ficha imprimible")
    try:
        content = to_ficha.ficha_from_data(template, rows[service.DATA_PATH].content)
    except ValueError as error:
        raise HTTPException(422, f"Los datos de la actividad no son válidos: {error}") from error
    validate_content(content)
    existing = db.scalar(select(ProjectFile).where(ProjectFile.project_id == project_id, ProjectFile.path == "ficha.md"))
    if existing is None:
        if db.scalar(select(func.count(ProjectFile.id)).where(ProjectFile.project_id == project_id)) >= MAX_FILES:
            raise HTTPException(409, "El proyecto ya tiene el máximo de archivos")
        existing = ProjectFile(project_id=project_id, path="ficha.md", content=content)
        db.add(existing)
    elif existing.content != content:
        existing.content = content
        existing.version += 1
    project.updated_at = utcnow()
    db.commit()
    db.refresh(existing)
    return {"id": str(existing.id), "path": existing.path, "version": existing.version}


@router.post("/projects/{project_id}/calc")
def regenerate_calc(project_id: UUID, new: bool = False, user: User = Depends(require_csrf),
                    db: Session = Depends(get_db)) -> dict:
    """Rewrites ficha.md of a calculation worksheet from the saved settings (new=true: different operations).
    Word problems added by the AI are replaced too; the previous version stays in the file history."""
    project = project_for_owner(db, project_id, user.id)
    rows = {row.path: row for row in db.scalars(select(ProjectFile).where(ProjectFile.project_id == project_id))}
    try:
        brief = json.loads(rows["activity.json"].content) if "activity.json" in rows else {}
    except ValueError:
        brief = {}
    if not isinstance(brief, dict) or brief.get("template") != "calculo":
        raise HTTPException(409, "Este proyecto no es una ficha de cálculo")
    brief.update(calc.settings(brief))
    if new:
        brief["calc_seed"] = (brief["calc_seed"] % 10**9) + 1
        rows["activity.json"].content = json.dumps(brief, ensure_ascii=False, indent=2) + "\n"
        rows["activity.json"].version += 1
    content = service.initial_files("calculo", brief)["ficha.md"]
    sheet = rows.get("ficha.md")
    if sheet is None:
        sheet = ProjectFile(project_id=project_id, path="ficha.md", content=content)
        db.add(sheet)
    elif sheet.content != content:
        sheet.content = content
        sheet.version += 1
    project.updated_at = utcnow()
    db.commit()
    db.refresh(sheet)
    return {"id": str(sheet.id), "version": sheet.version, "calc_seed": brief["calc_seed"]}
