from fastapi import APIRouter, Depends, Path
from fastapi.responses import Response
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Project, ProjectFile, User
from ..schemas import ProjectOut
from ..security import require_csrf, user_without_connection
from ..services import assets, guest_workspace, inspire
from ..services.project_info import with_kind
from ..services.project_files import validate_content
from ..services.projects import unique_slug

router = APIRouter(prefix="/inspire", tags=["inspire"])
CONTENT = ("datos.js", "ficha.md")

HEADERS = {"X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'; sandbox",
           "Cache-Control": "private, max-age=86400", "Content-Disposition": "inline"}


@router.get("")
def resources(_user: User = Depends(user_without_connection)) -> dict:
    return {"bank_url": inspire.base_url(), "items": inspire.catalogue()}


@router.get("/{identifier}/thumbnail")
def thumbnail(identifier: str = Path(max_length=32), _user: User = Depends(user_without_connection)) -> Response:
    data, media_type = inspire.thumbnail(identifier)
    return Response(data, media_type=media_type, headers=HEADERS)


@router.post("/{identifier}/version", response_model=ProjectOut, status_code=201)
def create_version(identifier: str = Path(max_length=32), user: User = Depends(require_csrf),
                   db: Session = Depends(get_db)) -> ProjectOut:
    """Editable project made from a published resource, with its attribution."""
    guest_workspace.check_project_limit(db, user)
    owner_id = user.id
    db.rollback()  # the connection goes back while the Bank answers
    title, origin, files, pictures = inspire.version(identifier)
    for content in files.values():
        validate_content(content)
    project = Project(owner_id=owner_id, slug=unique_slug(db, owner_id, title), title=title,
                      description=origin)
    db.add(project)
    db.flush()
    # Version 1 of these files means «still the template's sample» in the viewer: this content is already real.
    db.add_all(ProjectFile(project_id=project.id, path=path, content=content, version=2 if path in CONTENT else 1)
               for path, content in files.items())
    db.commit()
    try:
        for picture in pictures:
            assets.add(db, project.id, picture["path"], picture["data"], picture["alt"], picture["credit"])
    except Exception:  # never leave a project with missing pictures
        db.rollback()
        db.delete(project)
        db.commit()
        raise
    db.refresh(project)
    return with_kind(db, [project])[0]
