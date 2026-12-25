"""Reading comprehension: an option of the printable worksheet, checked before the proposal applies itself."""

import json

import pytest
from fastapi.testclient import TestClient

from educrea_api.main import app
from educrea_api.services import templates, versions, worksheet
from educrea_api.services.ai.providers.gemini import get_gemini_provider
from educrea_api.services.ai.schemas import DraftChange
from test_ai import StubGemini, setup_user

TEXT = ("### L’hort de l’escola\n\nEl dilluns, el grup de quart va trobar les tomaqueres caigudes. Havia plogut tota la nit i la "
        "terra estava plena de bassals. Noa va portar canyes del magatzem i Pau va buscar corda. Entre tots i totes van alçar les "
        "plantes abans que tocara el timbre.")
QUESTIONS = ["**Literal · Quin dia van trobar les tomaqueres caigudes?**", "**Inferencial · Per què havien caigut les plantes?**",
             "**Crítica · Hauries fet el mateix? Explica per què.**"]


def section(text: str = TEXT, questions=QUESTIONS) -> str:
    return text + "\n\n" + "\n\n".join(f"{n}. {question}\n\n   ____" for n, question in enumerate(questions, 1))


def ficha(*activities: tuple[str, str]) -> str:
    body = "\n\n".join(f"## {name}\n\n{content}" for name, content in activities or [("Activitats", section())])
    return (f"# L’hort\n\n## Objectiu\n\nEntendre un text.\n\n## Recorda\n\n- Llig el text dues vegades.\n\n{body}\n\n"
            "## Per a acabar: autoavaluació\n\n- He tornat al text.\n\n## Solucionari\n\n1. El dilluns.\n2. Per la pluja.\n"
            "3. Resposta orientativa: dona raons.\n")


def problems(content: str, **brief) -> list[str]:
    return templates.check_proposal("ficha", [DraftChange(path="ficha.md", content=content)], brief={
        "language": "va", "reading": True, "answer_key": True, **brief})["template_problems"]


def test_the_instruction_asks_for_the_text_and_the_three_kinds_of_question():
    text = templates.instruction("ficha", {"language": "en", "reading": True, "exercise_types": ["calc"], "exercise_count": 9}, "base")
    assert "COMPRENSIÓN LECTORA" in text and "**Literal · " in text and "«Inferential»" in text and "«Critical»" in text
    assert "9 preguntas" in text and "operaciones o problemas" not in text
    assert "MISMO objetivo" in templates.instruction("ficha", {"reading": True, "levels": 3}, "base")
    plain = templates.instruction("ficha", {"language": "va"}, "base")
    assert "COMPRENSIÓN" not in plain and "de 4 a 6 ejercicios" in plain


def test_a_missing_kind_of_question_or_text_is_reported():
    assert problems(ficha()) == []
    assert problems(ficha(("Activitats", section(questions=QUESTIONS[:2])))) == ["en «Activitats» falta alguna pregunta de tipo «Crítica»"]
    assert problems(ficha(("Activitats", section(text="### L’hort")))) == ["falta el texto de lectura al principio de «Activitats»"]
    assert problems(ficha(("Activitats", section(questions=QUESTIONS[:2]))), reading=False) == []
    assert problems(ficha(), exercise_count=6) == ["«Actividades» tiene 3 ejercicios numerados y se pidieron 6"]


def test_every_level_needs_its_text_and_questions():
    names = templates.level_headings({"language": "va"})
    good = ficha(*[(name, section()) for name in names])
    assert problems(good, levels=3) == []
    bad = ficha((names[0], section()), (names[1], section(questions=[QUESTIONS[0], QUESTIONS[2]])), (names[2], section()))
    assert problems(bad, levels=3) == [f"en «{names[1]}» falta alguna pregunta de tipo «Inferencial»"]


@pytest.mark.parametrize("line", ["1. **Literal · Who?**", "2) [Inferential] Why?", "3. (crítica) ¿Y tú?", "4. **Critical:** Would you?"])
def test_the_kind_is_recognised_however_the_model_writes_it(line):
    assert templates.READING_QUESTION.match(line)


def test_the_text_is_printed_before_the_questions_and_stays_there_in_every_version():
    student = worksheet.worksheet_body("ficha.md", ficha(), "ca").split('class="sheet answer-key"')[0]
    assert student.index("L’hort de l’escola") < student.index("van alçar les") < student.index("Literal · ") < student.index("Crítica · ")
    b = versions.make(ficha(), 2)[1]
    assert b.index("van alçar les") < b.index("1. **")


def test_the_teacher_is_warned_and_a_complete_sheet_applies_itself(client: TestClient):
    headers, project_id = setup_user(client)
    base = f"/api/projects/{project_id}"
    assert client.post(f"{base}/template", headers=headers, json={"template": "ficha", "brief": {
        "title": "L’hort", "language": "va", "reading": True}}).status_code == 201
    files = {item["path"]: item for item in client.get(f"{base}/files").json()}
    brief = json.loads(client.get(f"{base}/files/{files['activity.json']['id']}").json()["content"])
    assert brief["reading"] is True and brief["template"] == "ficha"

    def answer(content: str):
        app.dependency_overrides[get_gemini_provider] = lambda: StubGemini(json.dumps({
            "summary": "Fitxa", "changes": [{"path": "ficha.md", "content": content}]}))
        return client.post(f"{base}/ai/from-brief", headers=headers).json()

    pending = answer(ficha(("Activitats", section(questions=QUESTIONS[:1]))))
    assert pending["status"] == "pending"
    assert pending["grounding"]["template_problems"] == [
        f"en «Activitats» falta alguna pregunta de tipo «{kind}»" for kind in ("Inferencial", "Crítica")]
    assert answer(ficha())["status"] == "applied"


def test_the_option_belongs_only_to_the_printable_worksheet(client: TestClient):
    headers, _ = setup_user(client)
    for template_id in ("calculo", "cuestionario"):
        base = f"/api/projects/{client.post('/api/projects', headers=headers, json={'title': 'X'}).json()['id']}"
        client.post(f"{base}/template", headers=headers, json={"template": template_id, "brief": {"title": "X", "reading": True}})
        files = {item["path"]: item for item in client.get(f"{base}/files").json()}
        assert "reading" not in json.loads(client.get(f"{base}/files/{files['activity.json']['id']}").json()["content"])
