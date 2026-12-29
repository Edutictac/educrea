"""What the project list shows: name, tags and kind. The brief (activity.json) and the project share one name."""

import json
from collections.abc import Iterable

from sqlalchemy import event, select
from sqlalchemy.orm import Session, attributes

from ..models import Project, ProjectFile
from ..schemas import ProjectOut

BRIEF_PATH = "activity.json"
MAX_TITLE = 160


def brief_data(content: str | None) -> dict:
    try:
        data = json.loads(content or "")
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def brief_of(files: Iterable[ProjectFile]) -> dict:
    """The brief among the files of a project; empty when there is none or it cannot be read."""
    return next((brief_data(file.content) for file in files if file.path == BRIEF_PATH), {})


def brief_title(content: str | None) -> str:
    title = brief_data(content).get("title")
    return title.strip()[:MAX_TITLE] if isinstance(title, str) else ""


@event.listens_for(Session, "before_flush")
def rename_project_with_its_brief(session: Session, _context, _instances) -> None:
    """A name changed in the brief (by hand, by the AI or by restoring a version) is also the project's name. Saving
    the brief without touching its title leaves the project's name alone."""
    for file in [*session.new, *session.dirty]:
        if not isinstance(file, ProjectFile) or file.path != BRIEF_PATH:
            continue
        if file in session.new:
            if session.info.get("version_source") == "duplicate":  # a copy keeps its «(copia)» name
                continue
            before = ""
        else:
            history = attributes.get_history(file, "content")
            if not history.has_changes():
                continue
            before = brief_title(history.deleted[0]) if history.deleted else ""
        title = brief_title(file.content)
        if not title or title == before:
            continue
        with session.no_autoflush:
            project = session.get(Project, file.project_id) if file.project_id else file.project
        if project is not None and project.title != title:
            project.title = title


def rename_brief(db: Session, project: Project) -> None:
    """The other direction: renaming the project also renames its brief, which names the exported files."""
    file = db.scalar(select(ProjectFile).where(ProjectFile.project_id == project.id, ProjectFile.path == BRIEF_PATH))
    data = brief_data(file.content) if file else {}
    if file is not None and data and data.get("title") != project.title:
        file.content = json.dumps({**data, "title": project.title}, ensure_ascii=False, indent=2) + "\n"
        file.version += 1


def kind_of(content: str | None) -> str:
    """Template id, «situacion», or empty for a free project."""
    data = brief_data(content)
    kind = data.get("template") or ("situacion" if data.get("kind") == "situacion" else "")
    return kind if isinstance(kind, str) else ""


def with_kind(db: Session, projects: Iterable[Project]) -> list[ProjectOut]:
    projects = list(projects)
    briefs = dict(db.execute(select(ProjectFile.project_id, ProjectFile.content).where(
        ProjectFile.path == BRIEF_PATH, ProjectFile.project_id.in_([project.id for project in projects]))).all())
    return [ProjectOut.model_validate(project).model_copy(update={"kind": kind_of(briefs.get(project.id))})
            for project in projects]
