"""What a project file may be: its path, its size and who it belongs to."""
import re
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Project, ProjectFile

ALLOWED_EXTENSIONS = (".html", ".css", ".js", ".json", ".md")
MAX_FILE_BYTES = 256 * 1024
MAX_FILES = 30
SEGMENT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def validate_path(path: str) -> None:
    parts = path.split("/")
    if (len(path.encode("utf-8")) > 200 or not parts or len(parts) > 8
            or any(part in {".", ".."} or not SEGMENT.fullmatch(part) for part in parts)
            or not path.lower().endswith(ALLOWED_EXTENSIONS)):
        raise HTTPException(422, "Ruta de archivo no permitida")


def validate_content(content: str) -> None:
    if len(content.encode("utf-8")) > MAX_FILE_BYTES:
        raise HTTPException(413, "Archivo demasiado grande")


def file_for_owner(db: Session, project_id: UUID, file_id: UUID, owner_id: UUID) -> ProjectFile:
    file = db.scalar(select(ProjectFile).join(Project).where(
        ProjectFile.id == file_id, ProjectFile.project_id == project_id, Project.owner_id == owner_id))
    if file is None:
        raise HTTPException(404, "Archivo no encontrado")
    return file
