"""What the teacher's brief (activity.json) decides: the options a new project keeps, what a proposal has to respect and
what happens when the file cannot be read."""
import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient

from educrea_api.main import app
from educrea_api.services import templates
from educrea_api.services.ai.providers.gemini import get_gemini_provider
from educrea_api.services.ai.schemas import DraftChange
from test_ai import StubGemini, setup_user

BLOCKS = [{"type": "choice", "questions": [{"text": "¿2 + 2?", "options": ["4", "5"], "answer": 0}]},
          {"type": "true_false", "statements": [{"text": "El Sol es una estrella.", "answer": True, "feedback": "Da luz."}]}]
SHEET = "# Fitxa\n\n## Objectiu\n\nA\n\n## Recorda\n\nB\n\n## Activitats\n\n1. **a**\n2. **b**\n\n## Autoavaluació\n\nC\n"
CALC = {"calc_ops": ["add", "sub"], "calc_digits": 2, "calc_count": 12, "calc_format": "line", "calc_carry": "any",
        "calc_remainder": False, "calc_multiplier": 1}


def content(client: TestClient, base: str, path: str) -> dict:
    file = next(f for f in client.get(f"{base}/files").json() if f["path"] == path)
    return client.get(f"{base}/files/{file['id']}").json()


def start(client: TestClient, template: str, brief: dict | None = None) -> tuple[dict, str]:
    headers, project_id = setup_user(client)
    base = f"/api/projects/{project_id}"
    created = client.post(f"{base}/template", headers=headers, json={"template": template, "brief": brief or {}})
    assert created.status_code == 201, created.text
    return headers, base


@pytest.mark.parametrize("template,sent,kept", [
    # Options of other templates and unknown keys are dropped; the kind comes from the template.
    ("cuestionario", {"title": "Rius", "language": "va", "kind": "situacion", "other": 1, "answer_key": True, "levels": 3,
                      "reading": True, "exercise_types": ["gap"], "exercise_count": 5, "calc_digits": 3, "calc_problems": 2},
     {"title": "Rius", "language": "va", "kind": "actividad", "template": "cuestionario"}),
    ("huecos", {"title": "A", "language": "fr", "gap_mode": "other"},
     {"title": "A", "gap_mode": "bank", "language": "es", "kind": "actividad", "template": "huecos"}),
    ("huecos", {"title": "A", "gap_mode": "text"},
     {"title": "A", "gap_mode": "text", "language": "es", "kind": "actividad", "template": "huecos"}),
    ("bateria", {"title": "A", "mix": ["gap", "other", "choice"], "gap_mode": "text"},
     {"title": "A", "gap_mode": "text", "mix": ["choice", "gap"], "language": "es", "kind": "actividad", "template": "bateria"}),
    ("bateria", {"title": "A", "mix": "gap"},
     {"title": "A", "mix": ["choice", "true_false", "gap"], "gap_mode": "bank", "language": "es", "kind": "actividad",
      "template": "bateria"}),
    ("ficha", {"title": "A", "exercise_types": ["gap", "other", "choice"], "exercise_count": 99, "levels": 2, "reading": "yes"},
     {"title": "A", "exercise_types": ["choice", "gap"], "answer_key": True, "language": "es", "kind": "ficha", "template": "ficha"}),
    ("ficha", {"title": "A", "answer_key": False, "exercise_types": ["gap"], "exercise_count": 2, "levels": 3, "reading": True},
     {"title": "A", "answer_key": False, "exercise_types": [], "exercise_count": 3, "levels": 3, "reading": True,
      "language": "es", "kind": "ficha", "template": "ficha"}),
    ("calculo", {"title": "A", "calc_seed": 7, "answer_key": False, "exercise_types": ["gap"], "exercise_count": 5, "levels": 3,
                 "reading": True, "calc_digits": 9, "calc_problems": 99, "calc_carry": "other"},
     {"title": "A", "answer_key": True, "calc_seed": 7, "calc_problems": 3, **CALC, "language": "es", "kind": "ficha",
      "template": "calculo"}),
    ("infografia", {"title": "A", "illustrations": "draw a cat", "level": "infantil", "accessibility": {"large_text": True}},
     {"title": "A", "level": "infantil", "accessibility": {"large_text": True}, "illustrations": False, "language": "es",
      "kind": "actividad", "template": "infografia"}),
])
def test_a_new_project_keeps_only_the_options_of_its_template(client: TestClient, template, sent, kept):
    _, base = start(client, template, sent)
    saved = content(client, base, "activity.json")
    assert json.loads(saved["content"]) == kept
    assert saved["content"] == json.dumps(json.loads(saved["content"]), ensure_ascii=False, indent=2) + "\n"


def test_a_new_calculation_sheet_draws_its_own_operations(client: TestClient):
    _, base = start(client, "calculo", {"calc_seed": "x"})
    brief = json.loads(content(client, base, "activity.json")["content"])
    assert isinstance(brief["calc_seed"], int) and 0 <= brief["calc_seed"] < 10**9
    assert list(brief)[-3:] == ["language", "kind", "template"]


@pytest.mark.parametrize("sent,title", [({}, "Fracciones"), ({"title": ""}, "Fracciones"), ({"title": "x" * 200}, "x" * 160), ({"title": 12}, "12")])
def test_a_new_brief_without_title_takes_the_one_of_the_project(client: TestClient, sent, title):
    _, base = start(client, "ficha", sent)
    assert json.loads(content(client, base, "activity.json")["content"])["title"] == title


def problems(template: str, files: dict[str, str], brief: dict | None = None, audio: list[dict] | None = None) -> list[str]:
    report = templates.check_proposal(template, [DraftChange(path=path, content=text) for path, text in files.items()], audio, brief)
    assert report == {"mode": "template", "kind": "plantilla", "template": template, "sources": [], "passages_used": [],
                      "citations": [], "verified": 0, "unverified": 0, "not_covered": [],
                      "template_problems": report["template_problems"], "supported": not report["template_problems"]}
    return report["template_problems"]


def test_a_proposal_for_an_interactive_template_only_brings_valid_data():
    battery = templates.data_js({"title": "A", "blocks": BLOCKS})
    assert problems("bateria", {"datos.js": battery}) == problems("bateria", {"datos.js": battery}, {"mix": "gap"}) == []
    assert problems("bateria", {"datos.js": battery}, {"mix": ["choice"]}) == ["incluye bloques no elegidos: true_false"]
    assert problems("bateria", {"style.css": "a", "script.js": "b"}) == [
        "modifica el motor de la plantilla: script.js, style.css", "no modifica datos.js"]
    # With invalid data the other checks have nothing to say.
    invalid = problems("bateria", {"datos.js": "window.EDUCREA_DATA = {\"title\": \"A\"};"}, {"mix": ["choice"]})
    assert invalid == templates.validate_data("bateria", "window.EDUCREA_DATA = {\"title\": \"A\"};") != []


def test_a_listening_proposal_keeps_the_audio_and_its_transcript():
    data = templates.parse_data(templates.initial_files("escucha", {"language": "es"})["datos.js"])
    data.update(audio="audios/a.mp3", transcript="Hola")
    files = {"datos.js": templates.data_js(data)}
    assert problems("escucha", files, audio=[{"path": "audios/a.mp3", "transcript": "Hola"}]) == []
    assert problems("escucha", files) == ["elige un audio existente de la biblioteca del proyecto"]
    assert problems("escucha", files, audio=[{"path": "audios/a.mp3", "transcript": "Adiós"}]) == [
        "conserva la transcripción o descripción revisada del audio sin modificarla"]


def test_a_worksheet_proposal_follows_the_brief():
    va = {"language": "va"}
    assert problems("ficha", {"otro.md": "x"}, {**va, "answer_key": True, "reading": True}) == ["no modifica ficha.md"]
    assert problems("ficha", {"ficha.md": SHEET}) == problems("ficha", {"ficha.md": SHEET}, va) == []
    assert problems("ficha", {"ficha.md": SHEET}, {**va, "exercise_count": 4, "answer_key": True}) == [
        "«Actividades» tiene 2 ejercicios numerados y se pidieron 4",
        "falta la sección «Solucionari» con las soluciones numeradas"]
    levels = SHEET.replace("## Activitats\n", "## Activitats · Nivell 1\n") + "\n## Activitats · Nivell 2\n\n1. **a**\n"
    assert problems("ficha", {"ficha.md": levels}, {**va, "levels": 3, "exercise_count": 2}) == [
        "«Activitats · Nivell 2» tiene 1 ejercicios numerados y se pidieron 2",
        "falta la sección «Activitats · Nivell 3» con ejercicios numerados"]
    assert problems("ficha", {"ficha.md": SHEET}, {**va, "reading": True}) == [
        "falta el texto de lectura al principio de «Activitats»", *(
            f"en «Activitats» falta alguna pregunta de tipo «{kind}»" for kind in templates.reading_labels(va))]


def test_a_calculation_proposal_only_has_to_keep_the_operations():
    brief = {"language": "va", "answer_key": True, "reading": True, "exercise_count": 4}
    sheet = templates.initial_files("calculo", brief)["ficha.md"]
    assert problems("calculo", {"ficha.md": sheet}, brief) == []
    assert problems("calculo", {"ficha.md": "# Res"}, brief) == ["las operaciones generadas o su solucionario han cambiado"]
    assert problems("infografia", {"otro.html": "x"}, brief) == []


@pytest.mark.parametrize("quote,verified", [("El agua se evapora con el calor del sol.", True), ("Una frase inventada.", False)])
@pytest.mark.parametrize("engine_touched", [False, True])
def test_a_proposal_with_sources_passes_both_checks(client: TestClient, quote, verified, engine_touched):
    headers, base = start(client, "cuestionario", {"title": "Aigua", "instructions": "Preguntas sobre el agua"})
    source = client.post(f"{base}/sources", headers={**headers, "Content-Type": "application/octet-stream"},
                         params={"filename": "agua.txt", "title": "Agua"},
                         content="# Agua\n\nEl agua se evapora con el calor del sol. Después forma las nubes.\n".encode())
    assert source.status_code == 201, source.text
    data = templates.data_js({"title": "Aigua", "questions": [{"text": "¿?", "options": ["a", "b"], "answer": 0}]})
    changes = [{"path": "datos.js", "content": data}, *([{"path": "style.css", "content": "a{}"}] if engine_touched else [])]
    app.dependency_overrides[get_gemini_provider] = lambda: StubGemini(json.dumps({
        "summary": "A", "changes": changes, "citations": [{"chunk": "F1", "quote": quote, "used_for": "1"}]}))
    body = client.post(f"{base}/ai/from-brief", headers=headers).json()
    grounding = body["grounding"]
    assert grounding["mode"] == "sources_only" and grounding["kind"] == "actividad" and "template" not in grounding
    assert (grounding["verified"], grounding["unverified"]) == ((1, 0) if verified else (0, 1))
    assert grounding["template_problems"] == (["modifica el motor de la plantilla: style.css"] if engine_touched else [])
    assert grounding["supported"] is (verified and not engine_touched)
    assert body["status"] == ("applied" if grounding["supported"] else "pending")


@pytest.mark.parametrize("broken", ["{", "[1]", "null", "", "7"])
def test_an_unreadable_brief_never_blocks_the_project(client: TestClient, broken):
    headers, base = start(client, "cuestionario", {"title": "Rius", "language": "va"})
    data = content(client, base, "datos.js")
    brief = content(client, base, "activity.json")
    saved = client.put(f"{base}/files/{brief['id']}", headers=headers, json={"content": broken, "expected_version": 1})
    assert saved.status_code == 200
    assert content(client, base, "datos.js") == data
    assert client.get(f"{base}/template").json() == {"template": None, "outdated": []}
    assert client.post(f"{base}/template/update", headers=headers).status_code == 409
    assert client.post(f"{base}/convert/ficha", headers=headers).status_code == 409
    assert client.post(f"{base}/calc", headers=headers).status_code == 409
    assert client.get(f"{base}/export.cards.html").status_code == 422
    package = client.get(f"{base}/export.scorm.zip")
    assert package.status_code == 200
    manifest = zipfile.ZipFile(io.BytesIO(package.content)).read("imsmanifest.xml").decode()
    assert "<title>Rius</title>" in manifest  # the project keeps the name that its brief gave it
    note = client.post(f"{base}/files", headers=headers, json={"path": "ficha.md", "content": "Hola"}).json()
    assert client.get(f"{base}/files/{note['id']}/render").json()["html"].count("Rius") >= 1


def propose(client: TestClient, base: str, headers: dict, changes: list[dict], paths: list[str]) -> dict:
    app.dependency_overrides[get_gemini_provider] = lambda: StubGemini(json.dumps({"summary": "A", "changes": changes}))
    made = client.post(f"{base}/ai/proposals", headers=headers, json={"instruction": "Cambia solo el encargo", "context_paths": paths,
                                                                              "model": "gemini-test-free"})
    assert made.status_code == 201, made.text
    return made.json()


def test_a_proposal_that_only_changes_the_brief_brings_its_options_to_the_activity(client: TestClient):
    headers, base = start(client, "cuestionario", {"title": "Aigua", "language": "va"})
    files = ("activity.json", "datos.js", "index.html")
    before = {path: content(client, base, path)["content"] for path in files}
    brief = json.dumps({**json.loads(before["activity.json"]), "language": "en"})
    body = propose(client, base, headers, [{"path": "activity.json", "content": brief}], ["activity.json"])
    # The teacher sees every file that will change before accepting, and that the exercises are not translated.
    assert [change["path"] for change in body["changes"]] == ["activity.json", "datos.js", "index.html"]
    assert body["status"] == "pending" and body["grounding"]["template_problems"] == [
        "cambia el idioma del encargo, pero los ejercicios siguen en el idioma anterior"]
    route = f"{base}/ai/proposals/{body['id']}"
    assert client.post(f"{route}/apply", headers=headers).status_code == 200
    data = templates.parse_data(content(client, base, "datos.js")["content"])
    old = templates.parse_data(before["datos.js"])
    assert data["language"] == "en" and data["labels"] != old["labels"] and data["questions"] == old["questions"]
    assert '<html lang="en">' in content(client, base, "index.html")["content"]
    assert client.post(f"{route}/restore", headers=headers).status_code == 200
    assert {path: content(client, base, path)["content"] for path in files} == before


def test_a_proposal_with_the_same_options_adds_no_files(client: TestClient):
    headers, base = start(client, "cuestionario", {"title": "Aigua", "language": "va"})
    brief = json.dumps({**json.loads(content(client, base, "activity.json")["content"]), "instructions": "Més curt"})
    body = propose(client, base, headers, [{"path": "activity.json", "content": brief}], ["activity.json"])
    assert [change["path"] for change in body["changes"]] == ["activity.json"]
