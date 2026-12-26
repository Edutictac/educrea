import json

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from conftest import engine
from educrea_api.models import AiUsage
from educrea_api.services import templates
from educrea_api.services.ai import included, proofread
from educrea_api.services.ai.providers.base import ProviderError
from test_included_ai import Stub, account, settings  # noqa: F401

BRIEF = {"title": "Sumas", "language": "es", "level": "primaria", "template": "cuestionario", "instructions": "Sumas"}


def quiz(text="¿2 + 2?", answer=1):
    data = templates.parse_data(templates.initial_files("cuestionario", BRIEF)["datos.js"])
    data["questions"] = [{"text": text, "options": ["3", "4", "5"], "answer": answer, "feedback": "2 + 2 = 4"}]
    return templates.data_js(data)


def fix(find, replace):
    return proofread.Fix(find=find, replace=replace)


def test_only_unambiguous_corrections_are_applied():
    text = "uno dos uno tres"
    assert proofread.correct(text, [fix("uno", "x"), fix("dos", "DOS"), fix("nada", "y"), fix("tres", "tres")], "ficha.md", "ficha") \
        == ("uno DOS uno tres", 1)


@pytest.mark.parametrize("find,replace", [
    ('"answer": 0', '"answer": 9'), ('"language": "es"', '"language": "va"'), ('"answer": 0', '"answer": '),
    ('"high_contrast": false', '"high_contrast": true')])
def test_corrections_that_would_break_the_activity_are_discarded(find, replace):
    content = quiz(answer=0)
    assert content.count(find) == 1
    assert proofread.correct(content, [fix(find, replace)], "datos.js", "cuestionario") == (content, 0)


@pytest.mark.parametrize("stream", ["", "/stream"])
def test_a_new_material_gets_a_second_reading_that_counts_as_one_request(client, settings, monkeypatch, stream):  # noqa: F811
    headers, project, _ = account(client)
    base = f"/api/projects/{project}"
    assert client.post(f"{base}/template", headers=headers, json={"template": "cuestionario", "brief": BRIEF}).status_code in (200, 201)
    answers = [json.dumps({"summary": "Cuestionario", "changes": [{"path": "datos.js", "content": quiz(answer=0)}]}),
               json.dumps({"fixes": [{"find": '"answer": 0', "replace": '"answer": 1', "why": "2 + 2 = 4"}]})]
    shapes = []
    monkeypatch.setattr(included, "adapter", lambda plan: shapes.append(plan.schema) or Stub(answers.pop(0)))
    response = client.post(f"{base}/ai/from-brief{stream}", headers=headers, json={})
    assert response.status_code in (200, 201) and "Segunda lectura: 1 correcciones" in response.text, response.text
    assert shapes == [None, proofread.SCHEMA]  # Gemini cannot return corrections in the shape of a proposal
    if stream:
        assert '"stage": "reviewing"' in response.text and "event: proposal" in response.text
    listed = {f["path"]: f["id"] for f in client.get(f"{base}/files").json()}
    saved = client.get(f"{base}/files/{listed['datos.js']}").json()["content"]
    assert templates.parse_data(saved)["questions"][0]["answer"] == 1
    with Session(engine) as db:
        rows = list(db.scalars(select(AiUsage)))
        assert len(rows) == 2 and len({row.request_id for row in rows}) == 1


@pytest.mark.parametrize("second", [ProviderError("busy", 503), "no es JSON", None])
def test_a_failed_or_disabled_second_reading_keeps_the_first_version(client, settings, monkeypatch, second):  # noqa: F811
    headers, project, _ = account(client)
    base = f"/api/projects/{project}"
    client.post(f"{base}/template", headers=headers, json={"template": "cuestionario", "brief": BRIEF})
    settings.free_ai_proofread = second is not None
    first = json.dumps({"summary": "Cuestionario", "changes": [{"path": "datos.js", "content": quiz()}]})
    calls = []

    class Failing(Stub):
        async def generate(self, *args):
            raise second

        async def stream(self, *args):
            raise second
            yield

    def adapter(plan):
        calls.append(1)
        return Stub(first) if len(calls) == 1 else Failing() if isinstance(second, ProviderError) else Stub(second)
    monkeypatch.setattr(included, "adapter", adapter)
    response = client.post(f"{base}/ai/from-brief", headers=headers, json={})
    assert response.status_code == 201 and response.json()["status"] == "applied", response.text
    assert response.json()["summary"] == "Cuestionario"
    assert len(calls) == (1 if second is None else 2)


def test_an_unreadable_review_is_an_error_for_the_caller_only():
    with pytest.raises(HTTPException):
        proofread.parse("nada")
    assert proofread.parse('```json\n{"fixes": []}\n```') == []


def test_the_review_of_a_situation_cannot_touch_its_headings():
    from educrea_api.services.ai.engine import SITUATION_PATH
    text = "## Competencias específicas\n\nTexto con herror.\n\n### Anexo 1: caso\n\nDatos."
    fixes = [proofread.Fix(find="## Competencias específicas", replace="## Resultados de aprendizaje"),
             proofread.Fix(find="### Anexo 1: caso\n", replace=""), proofread.Fix(find="herror", replace="error")]
    assert proofread.correct(text, fixes, SITUATION_PATH, None) == (text.replace("herror", "error"), 1)


@pytest.mark.parametrize("stream", ["", "/stream"])
@pytest.mark.parametrize("changes", [
    [{"path": "../fuera.js", "content": "x"}],
    [{"path": "datos.js", "content": "x"}, {"path": "datos.js", "content": "y"}]])
def test_an_answer_that_cannot_be_saved_is_not_charged(client, settings, monkeypatch, stream, changes):  # noqa: F811
    headers, project, _ = account(client)
    base = f"/api/projects/{project}"
    client.post(f"{base}/template", headers=headers, json={"template": "cuestionario", "brief": BRIEF})
    calls = []

    def adapter(plan):
        calls.append(1)
        return Stub(json.dumps({"summary": "x", "changes": changes}))
    monkeypatch.setattr(included, "adapter", adapter)
    response = client.post(f"{base}/ai/from-brief{stream}", headers=headers, json={})
    assert response.status_code == 422 or "event: error" in response.text
    with Session(engine) as db:
        rows = list(db.scalars(select(AiUsage)))
        assert len(calls) == len(rows) == 1 and not rows[0].actual_credits and rows[0].status != "completed"


def test_a_draft_already_charged_survives_a_cancelled_second_reading(client, settings, monkeypatch):  # noqa: F811
    import asyncio

    from educrea_api.services.ai import generation

    headers, project, user_id = account(client)
    base = f"/api/projects/{project}"
    client.post(f"{base}/template", headers=headers, json={"template": "cuestionario", "brief": BRIEF})
    first = json.dumps({"summary": "Cuestionario", "changes": [{"path": "datos.js", "content": quiz()}]})
    monkeypatch.setattr(included, "adapter", lambda plan: Stub(first))

    async def slow(*_args, **_kwargs):
        await asyncio.sleep(60)
    monkeypatch.setattr(proofread, "review", slow)

    async def cancel():
        with Session(engine) as db:
            from uuid import UUID
            data = generation.included_request("Crea un cuestionario de sumas", True)
            data.context_paths = ["datos.js"]
            events = generation.included_events(db, UUID(project), user_id, data, proofread=True)
            async for event in events:
                if event[1].get("stage") == "reviewing":
                    break
            waiting = asyncio.ensure_future(events.__anext__())
            await asyncio.sleep(0.05)
            waiting.cancel()
            with pytest.raises(asyncio.CancelledError):
                await waiting
    asyncio.run(cancel())
    saved = client.get(f"{base}/ai/proposals").json()
    assert [row["status"] for row in saved] == ["pending"] and saved[0]["changes"][0]["path"] == "datos.js"


@pytest.mark.parametrize("cut_at,written", [("Secuencia de sesiones", 5), ("reviewing", 9)])
def test_a_cancelled_situation_keeps_the_sections_already_charged(client, settings, monkeypatch, cut_at, written):  # noqa: F811
    import asyncio
    import re
    from uuid import UUID

    from educrea_api.services.ai.schemas import SectionsInput
    from educrea_api.services.ai.situation import SituationWriter

    headers, project, user_id = account(client)
    base = f"/api/projects/{project}"
    client.post(f"{base}/files", headers=headers, json={"path": "activity.json", "content": json.dumps(
        {"kind": "situacion", "title": "Las notas", "language": "es", "level": "primaria"})})

    class Writer(Stub):
        async def stream(self, _key, _model, prompt):
            section = re.search(r"escribe SOLO la sección «([^»]+)»", prompt)
            if section is None or section.group(1) == cut_at:
                await asyncio.sleep(60)
            body = f"Texto desarrollado de {section.group(1)}. " + "Detalle del aula. " * 8
            self.text = json.dumps({"summary": "ok", "changes": [{"path": "seccion.md", "content": body}]})
            async for chunk in super().stream():
                yield chunk
    monkeypatch.setattr(included, "adapter", lambda plan: Writer())

    async def cancel():
        with Session(engine) as db:
            events = SituationWriter(db, UUID(project), user_id, SectionsInput(auto_apply=True), None).events()
            async for name, value in events:
                if name == "status" and cut_at in (value.get("section"), value["stage"]):
                    break
            waiting = asyncio.ensure_future(events.__anext__())
            await asyncio.sleep(0.05)
            waiting.cancel()
            with pytest.raises(asyncio.CancelledError):
                await waiting
    asyncio.run(cancel())
    with Session(engine) as db:
        assert sum(bool(row.actual_credits) for row in db.scalars(select(AiUsage))) == written
    saved = client.get(f"{base}/ai/proposals").json()
    assert [row["status"] for row in saved] == ["pending"]
    detail = client.get(f"{base}/ai/proposals/{saved[0]['id']}").json()
    assert detail["changes"][0]["after_content"].count("Texto desarrollado de") == written
    problems = " ".join(detail["grounding"]["template_problems"])
    assert "se ha detenido" in problems and (cut_at in problems) == (written < 9)
