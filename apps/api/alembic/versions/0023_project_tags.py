"""Project tags, and names that were changed in the brief but never reached the project."""
import json

from alembic import op
import sqlalchemy as sa

revision = "0023_project_tags"
down_revision = "0022_video_limits"
branch_labels = None
depends_on = None


def _title(content):
    try:
        data = json.loads(content or "")
    except ValueError:
        return ""
    title = data.get("title") if isinstance(data, dict) else None
    return title.strip()[:160] if isinstance(title, str) else ""


def upgrade():
    op.add_column("projects", sa.Column("tags", sa.JSON(), nullable=False, server_default="[]"))
    projects = sa.table("projects", sa.column("id", sa.Uuid()), sa.column("title", sa.String()))
    files = sa.table("project_files", sa.column("project_id", sa.Uuid()), sa.column("path", sa.String()),
                     sa.column("content", sa.Text()))
    versions = sa.table("file_versions", sa.column("project_id", sa.Uuid()), sa.column("path", sa.String()),
                        sa.column("version", sa.Integer()), sa.column("content", sa.Text()))
    connection = op.get_bind()
    rows = connection.execute(sa.select(projects.c.id, projects.c.title, files.c.content)
                              .join(files, files.c.project_id == projects.c.id)
                              .where(files.c.path == "activity.json")).all()
    for project_id, title, content in rows:
        current = _title(content)
        if not current or current == title:
            continue
        # Only when the project still has the name the brief started with: copies («… (copia)») and projects renamed
        # on their own keep their name.
        first = connection.execute(sa.select(versions.c.content).where(
            versions.c.project_id == project_id, versions.c.path == "activity.json")
            .order_by(versions.c.version).limit(1)).scalar()
        if _title(first) == title:
            connection.execute(projects.update().where(projects.c.id == project_id).values(title=current))


def downgrade():
    op.drop_column("projects", "tags")
