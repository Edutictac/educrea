import json
import re
from pathlib import Path

from fastapi.testclient import TestClient

from educrea_api.main import app
from educrea_api.services.ai import sections as section_service
from educrea_api.services.ai.engine import SITUATION_SECTIONS
from educrea_api.services.ai.providers.base import ProviderChunk, ProviderError
from educrea_api.services.ai.providers.gemini import get_gemini_provider
from test_ai import setup_user, stream_events


class PerSection:
    """Fake AI that writes a recognisable body for the section named in the prompt."""

    def __init__(self, fail: str | None = None, quote: str | None = None):
        self.fail, self.quote, self.prompts = fail, quote, []

    async def stream(self, _key, _model, prompt):
        self.prompts.append(prompt)
        section = re.search(r"escribe SOLO la sección «([^»]+)»", prompt).group(1)
        if section == self.fail:
            raise ProviderError("error del proveedor", 400)
        body = f"## {section}\n\nTexto desarrollado de {section}. " + "Detalle del aula. " * 8
        draft = {"summary": "ok", "changes": [{"path": "seccion.md", "content": body}],
                 **({"citations": [{"chunk": "F1", "quote": self.quote}]} if self.quote else {})}
        yield ProviderChunk(text=json.dumps(draft, ensure_ascii=False), usage={"input_tokens": 5, "output_tokens": 50})


def situation(client, language="es", content="# Las notas\n\n## Evaluación\n\nCorta.\n\n## Saberes básicos\n\nTexto previo que se conserva.\n"):
    headers, project_id = setup_user(client)
    base = f"/api/projects/{project_id}"
    client.post(f"{base}/files", headers=headers, json={"path": "activity.json", "content": json.dumps(
        {"kind": "situacion", "title": "Las notas", "language": language, "level": "primaria"})})
    if content:
        client.post(f"{base}/files", headers=headers, json={"path": "situacion.md", "content": content})
    return headers, base


def read_document(client, base):
    row = next(f for f in client.get(f"{base}/files").json() if f["path"] == "situacion.md")
    return client.get(f"{base}/files/{row['id']}").json()["content"]


def test_whole_situation_is_written_section_by_section(client: TestClient):
    headers, base = situation(client, language="va", content="")
    fake = PerSection()
    app.dependency_overrides[get_gemini_provider] = lambda: fake
    events = stream_events(client.post(f"{base}/ai/sections/stream", headers=headers, json={}))
    statuses = [data for name, data in events if name == "status"]
    assert [s["index"] for s in statuses] == list(range(1, 10)) and statuses[0]["total"] == 9
    assert statuses[7]["section"] == "Atenció a la diversitat (DUA)"
    assert len([1 for name, _ in events if name == "section"]) == 9
    proposal = events[-1][1]
    assert events[-1][0] == "proposal" and proposal["status"] == "applied"
    assert proposal["grounding"]["sections_missing"] == []
    document = read_document(client, base)
    assert document.startswith("# Las notas") and document.count("\n## ") == 9
    assert document.count("Texto desarrollado de Avaluació") == 1  # the repeated heading was removed
    # Each later section sees the sections already written (coherence).
    assert "Texto desarrollado de Dades de la situació" in fake.prompts[-1]


def test_only_the_chosen_section_is_developed_and_the_rest_is_kept(client: TestClient):
    headers, base = situation(client)
    fake = PerSection()
    app.dependency_overrides[get_gemini_provider] = lambda: fake
    events = stream_events(client.post(f"{base}/ai/sections/stream", headers=headers, json={
        "sections": ["Evaluación"], "request": "Añade una rúbrica más completa"}))
    assert len(fake.prompts) == 1 and "Añade una rúbrica más completa" in fake.prompts[0]
    document = read_document(client, base)
    assert "Texto desarrollado de Evaluación" in document and "Corta." not in document
    assert "Texto previo que se conserva." in document
    assert events[-1][1]["status"] == "applied"  # what the teacher asked for; undoable from the history
    assert document.count("\n## ") == 9  # the missing headings are added (empty) in the right order
    assert client.post(f"{base}/ai/sections/stream", headers=headers, json={"sections": ["Inventada"]}).status_code == 422


def test_a_failing_section_keeps_its_previous_text_and_waits_for_review(client: TestClient):
    headers, base = situation(client)
    app.dependency_overrides[get_gemini_provider] = lambda: PerSection(fail="Saberes básicos")
    proposal = stream_events(client.post(f"{base}/ai/sections/stream", headers=headers, json={}))[-1][1]
    assert proposal["status"] == "pending"
    assert "no se han podido redactar: Saberes básicos" in " ".join(proposal["grounding"]["template_problems"])
    after = proposal["changes"][0]["after_content"]
    assert "Texto previo que se conserva." in after and "Texto desarrollado de Evaluación" in after


def test_sections_are_grounded_in_the_teachers_material(client: TestClient):
    headers, base = situation(client, content="")
    client.post(f"{base}/sources", headers={**headers, "Content-Type": "application/octet-stream"},
                params={"filename": "curriculo.md", "title": "Currículo"},
                content="# Música\n\nInterpretar canciones sencillas con la voz y con instrumentos de percusión.".encode())
    fake = PerSection(quote="Interpretar canciones sencillas con la voz y con instrumentos de percusión")
    app.dependency_overrides[get_gemini_provider] = lambda: fake
    proposal = stream_events(client.post(f"{base}/ai/sections/stream", headers=headers, json={}))[-1][1]
    assert "FUENTES DE REFERENCIA" in fake.prompts[0] and "instrumentos de percusión" in fake.prompts[0]
    assert proposal["grounding"]["verified"] >= 1 and proposal["grounding"]["unverified"] == 0
    assert proposal["status"] == "applied"


def test_section_prompt_includes_project_images(client: TestClient):
    headers, base = situation(client, content="")
    png = (Path(__file__).parent / "fixtures" / "trompeta.png").read_bytes()
    assert client.post(f"{base}/assets", headers={**headers, "Content-Type": "application/octet-stream"},
                       params={"filename": "trompeta.png", "alt": "Trompeta"}, content=png).status_code == 201
    fake = PerSection()
    app.dependency_overrides[get_gemini_provider] = lambda: fake
    stream_events(client.post(f"{base}/ai/sections/stream", headers=headers, json={"sections": ["Evaluación"]}))
    assert "imagenes/trompeta.png" in fake.prompts[0] and "Trompeta" in fake.prompts[0]
    assert "base64" not in fake.prompts[0]


def test_split_and_join_keep_order_and_tolerate_translated_headings():
    preamble, parts = section_service.split("# T\n\nIntro\n\n## Avaluació\n\nA\n\n### Rúbrica\n\nR\n\n## Dades de la situació\n\nD\n")
    assert preamble == "# T\n\nIntro" and parts["Evaluación"].startswith("A") and "### Rúbrica" in parts["Evaluación"]
    joined = section_service.join("T", preamble, parts, "es")
    assert joined.index("## Datos de la situación") < joined.index("## Evaluación") and joined.count("\n## ") == len(SITUATION_SECTIONS)


def test_reaching_the_daily_limit_midway_keeps_what_is_written(client: TestClient, monkeypatch):
    from educrea_api.config import get_settings

    headers, base = situation(client, content="")
    app.dependency_overrides[get_gemini_provider] = lambda: PerSection()
    monkeypatch.setattr(get_settings(), "ai_daily_personal_requests", 3)
    name, proposal = stream_events(client.post(f"{base}/ai/sections/stream", headers=headers, json={}))[-1]
    assert name == "proposal" and proposal["status"] == "pending"
    text = proposal["changes"][0]["after_content"]
    assert text.count("Texto desarrollado de") == 3
    assert any("Límite de seguridad diario" in problem for problem in proposal["grounding"]["template_problems"])
    # With nothing written there is nothing to keep: a readable error instead of a broken connection.
    name, error = stream_events(client.post(f"{base}/ai/sections/stream", headers=headers, json={}))[-1]
    assert name == "error" and error["status_code"] == 429


def test_cancelling_a_situation_does_not_block_the_next_generation(client: TestClient):
    import asyncio

    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from conftest import engine
    from educrea_api.models import AiUsage, Project, User
    from educrea_api.routers import ai
    from educrea_api.services.ai.schemas import SectionsInput

    headers, base = situation(client, content="")

    class Slow:
        async def stream(self, *_):
            yield ProviderChunk(text="{")
            await asyncio.sleep(60)

    async def cancel():
        with Session(engine) as db:
            response = await ai.stream_sections(db.scalar(select(Project.id)), SectionsInput(), db.scalar(select(User)), db, Slow())
            events = response.body_iterator
            await events.__anext__()
            await events.__anext__()
            waiting = asyncio.ensure_future(events.__anext__())
            await asyncio.sleep(0.05)
            waiting.cancel()
            try:
                await waiting
            except asyncio.CancelledError:
                pass
            await events.aclose()
    asyncio.run(cancel())
    with Session(engine) as db:
        assert [row.status for row in db.scalars(select(AiUsage))] == ["failed"]
    app.dependency_overrides[get_gemini_provider] = lambda: PerSection()
    assert stream_events(client.post(f"{base}/ai/sections/stream", headers=headers, json={}))[-1][0] == "proposal"


def test_a_reservation_of_a_stopped_server_expires_but_keeps_counting(client: TestClient):
    from datetime import datetime, timedelta, timezone

    import pytest
    from fastapi import HTTPException
    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from conftest import engine
    from educrea_api.models import AiUsage, User
    from educrea_api.services.ai import quotas

    setup_user(client)
    now = datetime.now(timezone.utc)
    with Session(engine) as db:
        user = db.scalar(select(User.id))
        db.add(AiUsage(user_id=user, provider="gemini", model="m", mode="free", reserved_tokens=7, status="reserved",
                       created_at=now))
        db.commit()
        with pytest.raises(HTTPException):
            quotas.reserve(db, user, "gemini", "m")
        old = db.scalar(select(AiUsage))
        assert not quotas._abandoned(old, now) and quotas._abandoned(old, now + timedelta(minutes=31))
        quotas_ttl, quotas.RESERVATION_TTL = quotas.RESERVATION_TTL, timedelta(0)
        try:
            quotas.reserve(db, user, "gemini", "m")
        finally:
            quotas.RESERVATION_TTL = quotas_ttl
        db.refresh(old)
        assert (old.status, old.actual_tokens) == ("expired", 7)
