import json
import re
import unicodedata
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Project, ProjectFile, User
from ..security import current_user
from ..services import assets, audios, cards_print, converter, fonts, materials, paper_games, render, scorm, versions, worksheet
from ..services.project_files import file_for_owner
from ..services.projects import project_for_owner

router = APIRouter(prefix="/projects/{project_id}", tags=["materials"])


def markdown_for_owner(db: Session, project_id: UUID, file_id: UUID, user: User) -> ProjectFile:
    file = file_for_owner(db, project_id, file_id, user.id)
    if not file.path.lower().endswith(".md"):
        raise HTTPException(422, "Solo se pueden mostrar archivos Markdown")
    return file


def project_brief(db: Session, project_id: UUID) -> dict:
    file = db.scalar(select(ProjectFile).where(ProjectFile.project_id == project_id, ProjectFile.path == "activity.json"))
    try:
        value = json.loads(file.content) if file else {}
    except ValueError:
        value = {}
    return value if isinstance(value, dict) else {}


def project_language(db: Session, project_id: UUID) -> str:
    value = project_brief(db, project_id).get("language")
    return {"ca": "ca", "va": "ca-ES-valencia", "en": "en", "es": "es"}.get(value if isinstance(value, str) else "", "es")


def project_font(db: Session, project_id: UUID) -> str:
    """Printable font chosen in the brief's accessibility options (normal, cursive or dyslexia)."""
    return fonts.from_brief(project_brief(db, project_id))


def document_title(db: Session, project_id: UUID, file: ProjectFile) -> str:
    """Title for the main document when its Markdown has no level-1 heading: the brief's or the project's."""
    if file.path.lower() not in ("ficha.md", "situacion.md"):
        return ""
    project = db.get(Project, project_id)
    return str(project_brief(db, project_id).get("title") or (project.title if project else ""))


def is_worksheet(file: ProjectFile) -> bool:
    return file.path.lower() == "ficha.md"


def download_name(value: str, extension: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "-", value).strip("-.")[:80] + extension


def attachment(content: bytes | str, media_type: str, filename: str) -> Response:
    return Response(content, media_type=media_type, headers={
        "Content-Disposition": f'attachment; filename="{filename}"',
        "X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})


@router.get("/files/{file_id}/render")
def render_file(project_id: UUID, file_id: UUID, user: User = Depends(current_user),
                db: Session = Depends(get_db)) -> dict:
    file = markdown_for_owner(db, project_id, file_id, user)
    title = document_title(db, project_id, file)
    if is_worksheet(file):
        html = worksheet.worksheet_body(file.path, file.content, project_language(db, project_id), assets.assets_for(db, project_id), title)
        return {"html": html, "title": materials.title_of(file.path, file.content, title), "version": file.version, "style": worksheet.style(project_font(db, project_id))}
    return {"html": materials.render_markdown(file.content, assets.assets_for(db, project_id)), "title": materials.title_of(file.path, file.content, title),
            "version": file.version}


def worksheet_name(answers: bool) -> str:
    return "ficha" if answers else "ficha-alumnado"


@router.get("/files/{file_id}/export.html")
def export_file_html(project_id: UUID, file_id: UUID, answers: bool = Query(True), user: User = Depends(current_user),
                     db: Session = Depends(get_db)) -> Response:
    """Worksheets: answers=false leaves out the answer key page (student copies)."""
    file = markdown_for_owner(db, project_id, file_id, user)
    title = document_title(db, project_id, file)
    if is_worksheet(file):
        return attachment(worksheet.worksheet_document(file.path, file.content, project_language(db, project_id), assets.assets_for(db, project_id), title, answers,
                                                                   project_font(db, project_id)),
                          "text/html; charset=utf-8", download_name(worksheet_name(answers), ".html"))
    return attachment(materials.export_html(file.path, file.content, lang=project_language(db, project_id), assets=assets.assets_for(db, project_id), title=title), "text/html; charset=utf-8",
                      download_name(file.path.rsplit(".", 1)[0], ".html"))


@router.get("/files/{file_id}/export.png")
def export_infographic_png(project_id: UUID, file_id: UUID, width: int = Query(1200, ge=100, le=2000),
                           height: int = Query(900, ge=100, le=4000), user: User = Depends(current_user),
                           db: Session = Depends(get_db)) -> Response:
    file = file_for_owner(db, project_id, file_id, user.id)
    if not file.path.lower().endswith(".html"):
        raise HTTPException(422, "Solo se pueden exportar a PNG archivos HTML")
    files = {row.path: row.content for row in db.scalars(select(ProjectFile).where(ProjectFile.project_id == project_id))}
    data = render.render_png(file.content, files, width, height, assets.assets_for(db, project_id))
    return attachment(data, "image/png", download_name(file.path.rsplit(".", 1)[0], ".png"))


@router.get("/files/{file_id}/export.versions.{fmt}")
def export_versions(project_id: UUID, file_id: UUID, fmt: str, count: int = Query(3, ge=2, le=3), answers: bool = Query(True),
                    user: User = Depends(current_user), db: Session = Depends(get_db)) -> Response:
    """Versions A/B(/C) of a worksheet in one document, with their answer keys at the end."""
    if fmt not in ("pdf", "html"):
        raise HTTPException(404, "Formato no encontrado")
    file = markdown_for_owner(db, project_id, file_id, user)
    if not is_worksheet(file):
        raise HTTPException(422, "Solo se pueden hacer versiones de una ficha imprimible")
    try:
        document = versions.document(file.path, file.content, count, project_language(db, project_id),
                                     assets.assets_for(db, project_id), document_title(db, project_id, file), answers,
                                     project_font(db, project_id))
    except versions.NotPossible as error:
        raise HTTPException(422, f"No se pueden hacer versiones de esta ficha: {error}") from error
    name = download_name(f"{worksheet_name(answers)}-versiones", f".{fmt}")
    if fmt == "html":
        return attachment(document, "text/html; charset=utf-8", name)
    return attachment(render.render_fitting_pdf(document, worksheet.COMPACT), "application/pdf", name)


@router.get("/files/{file_id}/export.{fmt}")
def export_file_converted(project_id: UUID, file_id: UUID, fmt: str, answers: bool = Query(True),
                          user: User = Depends(current_user), db: Session = Depends(get_db)) -> Response:
    if fmt not in converter.FORMATS:
        raise HTTPException(404, "Formato no encontrado")
    file = markdown_for_owner(db, project_id, file_id, user)
    title = document_title(db, project_id, file)
    if fmt == "pdf" and is_worksheet(file):
        document = worksheet.worksheet_document(file.path, file.content, project_language(db, project_id), assets.assets_for(db, project_id), title, answers,
                                                project_font(db, project_id))
        return attachment(render.render_fitting_pdf(document, worksheet.COMPACT), "application/pdf", download_name(worksheet_name(answers), ".pdf"))
    content, name = file.content, file.path.rsplit(".", 1)[0]
    if is_worksheet(file) and not answers:
        content, name = worksheet.strip_answer_key(content), worksheet_name(False)
    if is_worksheet(file):
        content = worksheet.tidy_answers(content, for_docx=True)
    data = converter.convert(content, materials.title_of(file.path, content, title), fmt,
                             assets.assets_for(db, project_id), project_language(db, project_id), is_worksheet(file))
    return attachment(data, converter.FORMATS[fmt][1], download_name(name, f".{fmt}"))


@router.get("/export.zip")
def export_project_zip(project_id: UUID, user: User = Depends(current_user),
                       db: Session = Depends(get_db)) -> Response:
    project = project_for_owner(db, project_id, user.id)
    rows = db.scalars(select(ProjectFile).where(ProjectFile.project_id == project_id).order_by(ProjectFile.path))
    return attachment(materials.export_zip([(row.path, row.content) for row in rows], assets.assets_for(db, project_id), audios.audios_for(db, project_id)), "application/zip",
                      download_name(project.slug, ".zip"))


SCORED_TEMPLATES = ("cuestionario", "emparejar", "ordenar", "clasificar", "huecos", "verdadero_falso", "escucha",
                    "sopa_letras", "crucigrama", "bateria")
COMPLETED_TEMPLATES = ("tarjetas", "lectura")  # no score: their engine says when the pupil has finished


@router.get("/export.scorm.zip")
def export_scorm(project_id: UUID, user: User = Depends(current_user), db: Session = Depends(get_db)) -> Response:
    """SCORM 1.2 package for Aules/Moodle: score (scored templates) or completion goes to the gradebook."""
    import json

    project = project_for_owner(db, project_id, user.id)
    rows = list(db.scalars(select(ProjectFile).where(ProjectFile.project_id == project_id).order_by(ProjectFile.path)))
    brief_row = next((row for row in rows if row.path == "activity.json"), None)
    try:
        brief = json.loads(brief_row.content) if brief_row else {}
    except ValueError:
        brief = {}
    template = brief.get("template") if isinstance(brief, dict) else None
    engine = next((row.content for row in rows if row.path == "script.js"), "")
    reports = template in SCORED_TEMPLATES or (template in COMPLETED_TEMPLATES and "E.complete()" in engine)
    title = str(brief.get("title") or project.title) if isinstance(brief, dict) else project.title
    data = scorm.package(project.slug, title, [(row.path, row.content) for row in rows],
                         assets.assets_for(db, project_id), reports, audios.audios_for(db, project_id))
    # Older slugs split words at accents (Qüestionari → q-estionari). Keep the manifest identifier stable.
    ascii_title = unicodedata.normalize("NFKD", project.title).encode("ascii", "ignore").decode()
    name = re.sub(r"[^a-z0-9]+", "-", ascii_title.lower()).strip("-")[:60] or project.slug
    return attachment(data, "application/zip", download_name(name, "-scorm.zip"))


def pairs_activity(db: Session, project_id: UUID, user: User, supported: tuple[str, ...], message: str) -> tuple[Project, dict, str]:
    """Project, brief and data of an activity that can be cut out; other templates get the message."""
    project = project_for_owner(db, project_id, user.id)
    brief = project_brief(db, project_id)
    data = db.scalar(select(ProjectFile.content).where(ProjectFile.project_id == project_id, ProjectFile.path == "datos.js"))
    if brief.get("template") not in supported or data is None:
        raise HTTPException(422, message)
    return project, brief, data


@router.get("/export.game.{fmt}")
def export_game(project_id: UUID, fmt: str, game: Literal["memory", "domino", "bingo"], seed: int = Query(1, ge=1, le=9999),
                cards: int = Query(paper_games.DEFAULT_CARDS, ge=paper_games.MIN_CARDS, le=paper_games.MAX_CARDS),
                user: User = Depends(current_user), db: Session = Depends(get_db)) -> Response:
    """Memory, dominoes or bingo cards made from the pairs; the same seed gives the same game."""
    if fmt not in ("pdf", "html"):
        raise HTTPException(404, "Formato no encontrado")
    project, brief, data = pairs_activity(db, project_id, user, paper_games.SUPPORTED,
                                          "Los juegos de papel requieren una actividad de tarjetas o de emparejar")
    try:
        document = paper_games.document(brief["template"], data, game, seed, cards, assets.assets_for(db, project_id), fonts.from_brief(brief))
    except paper_games.NotPossible as error:
        raise HTTPException(422, str(error)) from error
    except ValueError as error:
        raise HTTPException(422, f"Los datos de la actividad no son válidos: {error}") from error
    name = download_name(f"{project.slug}-{game}-{seed}", f".{fmt}")
    if fmt == "html":
        return attachment(document, "text/html; charset=utf-8", name)
    return attachment(render.render_pdf(document), "application/pdf", name)


@router.get("/export.cards.{fmt}")
def export_cards(project_id: UUID, fmt: str, user: User = Depends(current_user), db: Session = Depends(get_db)) -> Response:
    """Cards to cut out and laminate (review cards with their backs), as PDF or HTML."""
    if fmt not in ("pdf", "html"):
        raise HTTPException(404, "Formato no encontrado")
    project, brief, data = pairs_activity(db, project_id, user, cards_print.SUPPORTED,
                                          "Las tarjetas para recortar requieren una actividad de tarjetas de repaso")
    try:
        document = cards_print.document(brief["template"], data, assets.assets_for(db, project_id), fonts.from_brief(brief))
    except ValueError as error:
        raise HTTPException(422, f"Los datos de la actividad no son válidos: {error}") from error
    name = download_name(f"{project.slug}-tarjetas", f".{fmt}")
    if fmt == "html":
        return attachment(document, "text/html; charset=utf-8", name)
    return attachment(render.render_pdf(document), "application/pdf", name)
