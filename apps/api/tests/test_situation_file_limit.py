import asyncio
import json
from unittest.mock import Mock
from uuid import UUID

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from conftest import engine
from educrea_api.models import AiUsage, ProjectFile
from educrea_api.services.ai import included
from educrea_api.services.ai.schemas import SectionsInput
from educrea_api.services.ai.situation import SituationWriter
from educrea_api.services.project_files import MAX_FILES
from test_ai import stream_events
from test_included_ai import Stub, account, settings  # noqa: F401
from test_sections import read_document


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


@pytest.mark.parametrize("count,existing", [(MAX_FILES - 1, False), (MAX_FILES, True)])
@pytest.mark.parametrize("cancel", [False, True])
def test_situation_fits_at_the_file_limit(client, settings, monkeypatch, count, existing, cancel):  # noqa: F811
    headers, project, user_id = situation_project(client, count, existing)
    base = f"/api/projects/{project}"
    monkeypatch.setattr(included, "adapter", section_provider)

    async def cancel_after_first_section():
        with Session(engine) as db:
            events = SituationWriter(db, UUID(project), user_id, SectionsInput(), None).events()
            async for name, value in events:
                if name == "section":
                    assert value["index"] == 1
                    await events.aclose()
                    return
            pytest.fail("No section arrived")

    if cancel:
        asyncio.run(cancel_after_first_section())
        saved = client.get(f"{base}/ai/proposals").json()
        assert [row["status"] for row in saved] == ["pending"]
        assert len(client.get(f"{base}/files").json()) == count
        if existing:
            assert "Texto desarrollado" not in read_document(client, base)
        response = client.post(f"{base}/ai/proposals/{saved[0]['id']}/apply", headers=headers)
        assert response.json()["status"] == "applied"
    else:
        response = client.post(f"{base}/ai/sections/stream", headers=headers, json={"sections": ["Evaluación"]})
        name, proposal = stream_events(response)[-1]
        assert name == "proposal" and proposal["status"] == "applied"

    assert len(client.get(f"{base}/files").json()) == MAX_FILES
    document = read_document(client, base)
    assert "Texto desarrollado" in document
    if existing:
        assert "Texto anterior." in document
    with Session(engine) as db:
        usage = db.scalars(select(AiUsage)).one()
        assert usage.actual_credits > 0
