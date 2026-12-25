"""Projects as the rest of the services and routers see them: always through their owner."""
import re
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Project


def project_for_owner(db: Session, project_id: UUID, owner_id: UUID) -> Project:
    project = db.scalar(select(Project).where(Project.id == project_id, Project.owner_id == owner_id))
    if project is None:
        raise HTTPException(404, "Proyecto no encontrado")
    return project


def unique_slug(db: Session, owner_id: UUID, title: str) -> str:
    slug_base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:60] or "proyecto"
    slug = slug_base
    suffix = 2
    while db.scalar(select(Project.id).where(Project.owner_id == owner_id, Project.slug == slug)):
        slug = f"{slug_base[:55]}-{suffix}"
        suffix += 1
    return slug
