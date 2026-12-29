from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Project, ProjectFile, User
from ..models.entities import utcnow
from ..schemas import FileCreate, FileOut, FileSummary, FileUpdate
from ..security import current_user, require_csrf
from ..services.brief import apply_options
from ..services.project_files import MAX_FILES, file_for_owner, validate_content, validate_path
from ..services.project_info import BRIEF_PATH, brief_data, brief_of
from ..services.projects import project_for_owner
from ..services.templates import is_sample

router = APIRouter(prefix="/projects/{project_id}/files", tags=["files"])


@router.get("", response_model=list[FileSummary])
def list_files(project_id: UUID, user: User = Depends(current_user),
               db: Session = Depends(get_db)) -> list[FileSummary]:
    project_for_owner(db, project_id, user.id)
    files = list(db.scalars(select(ProjectFile).where(ProjectFile.project_id == project_id).order_by(ProjectFile.path)))
    brief = brief_of(files)
    summaries = []
    for file in files:
        summary = FileSummary.model_validate(file)
        summary.is_sample = is_sample(brief, file.path, file.version, file.content)
        summaries.append(summary)
    return summaries


@router.post("", response_model=FileOut, status_code=201)
def create_file(project_id: UUID, data: FileCreate, user: User = Depends(require_csrf),
                db: Session = Depends(get_db)) -> ProjectFile:
    validate_path(data.path)
    validate_content(data.content)
    project = db.scalar(select(Project).where(Project.id == project_id, Project.owner_id == user.id).with_for_update())
    if project is None:
        raise HTTPException(404, "Proyecto no encontrado")
    if db.scalar(select(func.count(ProjectFile.id)).where(ProjectFile.project_id == project_id)) >= MAX_FILES:
        raise HTTPException(409, "Límite de archivos alcanzado")
    if db.scalar(select(ProjectFile.id).where(ProjectFile.project_id == project_id, ProjectFile.path == data.path)):
        raise HTTPException(409, "El archivo ya existe")
    file = ProjectFile(project_id=project_id, path=data.path, content=data.content)
    db.add(file)
    project.updated_at = utcnow()
    db.commit()
    db.refresh(file)
    return file


@router.get("/{file_id}", response_model=FileOut)
def get_file(project_id: UUID, file_id: UUID, user: User = Depends(current_user),
             db: Session = Depends(get_db)) -> ProjectFile:
    return file_for_owner(db, project_id, file_id, user.id)


@router.put("/{file_id}", response_model=FileOut)
def update_file(project_id: UUID, file_id: UUID, data: FileUpdate,
                user: User = Depends(require_csrf), db: Session = Depends(get_db)) -> ProjectFile:
    validate_content(data.content)
    project = db.scalar(select(Project).where(Project.id == project_id, Project.owner_id == user.id).with_for_update())
    if project is None:
        raise HTTPException(404, "Proyecto no encontrado")
    file = file_for_owner(db, project_id, file_id, user.id)
    if file.version != data.expected_version:
        raise HTTPException(409, "El archivo ha cambiado. Recarga antes de guardar")
    if file.path == BRIEF_PATH:
        apply_options(db, project_id, brief_data(data.content))
    file.content = data.content
    file.version += 1
    project.updated_at = utcnow()
    db.commit()
    db.refresh(file)
    return file


@router.delete("/{file_id}", status_code=204)
def delete_file(project_id: UUID, file_id: UUID, expected_version: int = Query(ge=1),
                user: User = Depends(require_csrf),
                db: Session = Depends(get_db)) -> None:
    project = db.scalar(select(Project).where(Project.id == project_id, Project.owner_id == user.id).with_for_update())
    if project is None:
        raise HTTPException(404, "Proyecto no encontrado")
    file = file_for_owner(db, project_id, file_id, user.id)
    if file.version != expected_version:
        raise HTTPException(409, "El archivo ha cambiado. Recarga antes de eliminar")
    db.delete(file)
    project.updated_at = utcnow()
    db.commit()

