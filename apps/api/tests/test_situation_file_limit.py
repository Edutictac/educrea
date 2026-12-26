import json
from unittest.mock import Mock
from uuid import UUID

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from conftest import engine
from educrea_api.models import AiUsage, ProjectFile
from educrea_api.services.ai import included
from educrea_api.services.project_files import MAX_FILES
from test_included_ai import Stub, account, settings  # noqa: F401


def situation_project(client, count, existing=False):
    headers, project, user_id = account(client)
    files = {"activity.json": json.dumps({"kind": "situacion", "title": "Las notas", "language": "es"})}
    if existing:
        files["situacion.md"] = "# Las notas\n\n## Saberes básicos\n\nTexto anterior."
    files.update({f"nota-{i}.md": "Nota" for i in range(count - len(files))})
    with Session(engine) as db:
        db.add_all(ProjectFile(project_id=UUID(project), path=path, content=text) for path, text in files.items())
        db.commit()
    return headers, project, user_id


def section_provider(plan):
    if plan.schema:
        return Stub('{"fixes": []}')
    return Stub(json.dumps({"summary": "Sección", "changes": [
        {"path": "seccion.md", "content": "Texto desarrollado. " * 10}]}))


@pytest.mark.parametrize("sections", [["Evaluación"], []])
def test_full_project_rejects_new_situation_before_reserving(client, settings, monkeypatch, sections):  # noqa: F811
    headers, project, _ = situation_project(client, MAX_FILES)
    base = f"/api/projects/{project}"
    reserve = Mock(wraps=included.reserve)
    adapter = Mock(side_effect=section_provider)
    monkeypatch.setattr(included, "reserve", reserve)
    monkeypatch.setattr(included, "adapter", adapter)

    response = client.post(f"{base}/ai/sections/stream", headers=headers, json={"sections": sections})
    used = client.get("/api/ai/included").json()["monthly_credits_used"]
    assert (response.status_code, reserve.call_count, adapter.call_count, used) == (409, 0, 0, 0)
    assert "límite de archivos" in response.json()["detail"].lower()
    assert client.get(f"{base}/ai/proposals").json() == []
    with Session(engine) as db:
        assert db.scalar(select(AiUsage)) is None
