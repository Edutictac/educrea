import re

import pytest
from fastapi.testclient import TestClient

from educrea_api.services import templates, to_ficha, worksheet
from test_auth_projects import register


def sample(template_id: str, language: str = "va") -> str:
    return templates.initial_files(template_id, {"title": "Prova", "language": language})[templates.DATA_PATH]


@pytest.mark.parametrize("template_id", to_ficha.SUPPORTED)
def test_every_supported_template_becomes_a_worksheet_with_answer_key(template_id):
    out = to_ficha.ficha_from_data(template_id, sample(template_id))
    assert out.startswith("# ")
    assert [line for line in out.splitlines() if line.startswith("## ")] == [
        "## Objectiu", "## Recorda", "## Activitats", "## Per a acabar: autoavaluació", "## Solucionari"]
    exercises = templates.count_exercises(out)
    key = out.split("## Solucionari", 1)[1]
    assert exercises >= 1 and sum(1 for line in key.splitlines() if line[:1].isdigit()) == exercises
    body = worksheet.worksheet_body("ficha.md", out, "ca")
    student, teacher = body.split('class="sheet answer-key"')
    assert "Solucionari" in teacher and "<script" not in body
    assert to_ficha.ficha_from_data(template_id, sample(template_id)) == out  # deterministic


def test_conversion_is_localised_and_rejects_documents_and_bad_data():
    assert "## Answer key" in to_ficha.ficha_from_data("cuestionario", sample("cuestionario", "en"))
    with pytest.raises(to_ficha.Unsupported):
        to_ficha.ficha_from_data("infografia", sample("cuestionario"))
    with pytest.raises(ValueError):
        to_ficha.ficha_from_data("cuestionario", "window.EDUCREA_DATA = {};")


def test_markdown_in_activity_text_cannot_break_the_layout():
    data = templates.parse_data(sample("cuestionario"))
    data["questions"][0]["text"] = "## Fals títol | amb taula\n\n1. llista"
    out = to_ficha.ficha_from_data("cuestionario", templates.data_js(data))
    assert "\n## Fals" not in out and "| amb" not in out


def test_order_and_match_are_shuffled_but_keep_a_correct_key():
    data = templates.parse_data(sample("ordenar"))
    out = to_ficha.ficha_from_data("ordenar", sample("ordenar"))
    rows = [line.split("|")[2].strip() for line in out.splitlines() if line.startswith("   |  |")]
    assert rows != [item["text"] for item in data["items"]] and sorted(rows) == sorted(item["text"] for item in data["items"])


def test_convert_endpoint_writes_ficha_md_and_keeps_the_activity(client: TestClient):
    headers = {"X-CSRF-Token": register(client, "convert@example.org")}
    base = f"/api/projects/{client.post('/api/projects', headers=headers, json={'title': 'C'}).json()['id']}"
    client.post(f"{base}/template", headers=headers, json={"template": "verdadero_falso", "brief": {"title": "C", "language": "va"}})
    first = client.post(f"{base}/convert/ficha", headers=headers)
    assert first.status_code == 200 and first.json()["path"] == "ficha.md"
    again = client.post(f"{base}/convert/ficha", headers=headers).json()
    assert again["id"] == first.json()["id"] and again["version"] == first.json()["version"]
    paths = {item["path"] for item in client.get(f"{base}/files").json()}
    assert {"ficha.md", "datos.js", "script.js"} <= paths
    pdf_student = client.get(f"{base}/files/{again['id']}/export.html?answers=false")
    assert pdf_student.status_code == 200 and 'class="sheet answer-key"' not in pdf_student.text
    assert client.post(f"{base}/convert/ficha").status_code in (401, 403)  # CSRF
    other = {"X-CSRF-Token": register(client, "other@example.org")}
    assert client.post(f"{base}/convert/ficha", headers=other).status_code == 404


def test_convert_endpoint_refuses_documents(client: TestClient):
    headers = {"X-CSRF-Token": register(client, "refuse@example.org")}
    for template_id in ("ficha", "calculo"):
        base = f"/api/projects/{client.post('/api/projects', headers=headers, json={'title': 'R'}).json()['id']}"
        client.post(f"{base}/template", headers=headers, json={"template": template_id, "brief": {"title": "R"}})
        assert client.post(f"{base}/convert/ficha", headers=headers).status_code == 409


def test_catalan_uses_its_own_labels():
    from educrea_api.services import calc, cards_print, templates, to_ficha
    for texts in (calc.TEXT, to_ficha.TEXT):
        assert set(texts["ca"]) == set(texts["va"]) and texts["ca"]["goal"] == "Objectiu"
    assert "Llegeix" in to_ficha.TEXT["ca"]["read"] and "Llig" in to_ficha.TEXT["va"]["read"]
    assert "## Solucionari" in calc.worksheet({"title": "C", "language": "ca"})
    assert templates.ANSWER_KEY["ca"] == "Solucionari"
    for language, tag in (("ca", "ca"), ("va", "ca-ES-valencia")):
        data = templates.initial_files("tarjetas", {"title": "T", "language": language})["datos.js"]
        page = cards_print.document("tarjetas", data)
        assert f'<html lang="{tag}">' in page and "Retalla" in page


@pytest.mark.parametrize("language", ["es", "va", "ca", "en"])
def test_printed_reading_omits_interactive_navigation(language):
    content = sample("lectura", language)
    sheet = to_ficha.ficha_from_data("lectura", content)
    assert templates.parse_data(content)["instructions"] not in sheet
    assert to_ficha.TEXT[language]["text"] in sheet


def test_word_search_uses_valencian_demonstrative():
    assert "Busca estes paraules" in to_ficha.ficha_from_data("sopa_letras", sample("sopa_letras"))
    assert "Busca aquestes paraules" in to_ficha.ficha_from_data("sopa_letras", sample("sopa_letras", "ca"))


@pytest.mark.parametrize("language,label", [("es", "Saber más"), ("va", "Saber-ne més"), ("ca", "Saber-ne més"), ("en", "Learn more")])
def test_printed_reading_includes_the_extra_text_of_each_part(language, label):
    data = templates.parse_data(sample("lectura", language))
    question = {"text": "Q?", "options": ["A", "B"], "answer": 0}
    data["sections"] = [{"heading": "U", "text": "PRIMERA", "more": "AMPLIADA\n\n# u", "question": question},
                        {"heading": "Dos", "text": "SEGONA", "more": " ", "question": question},
                        {"heading": "Tres", "text": "TERCERA", "more": "FINAL"}]
    sheet = to_ficha.ficha_from_data("lectura", templates.data_js(data))
    assert f"> **{label}.** AMPLIADA # u" in sheet and sheet.count(f"**{label}.**") == 2
    assert sheet.index("PRIMERA") < sheet.index("AMPLIADA") < sheet.index("1. **Q?**") < sheet.index("SEGONA")
    assert templates.count_exercises(sheet) == 2
    body = worksheet.worksheet_body("ficha.md", sheet, language)
    assert body.count("<blockquote>") == 2
    outside = re.sub(r"<ol.*?</ol>", "", body, flags=re.DOTALL)
    assert all(text in outside for text in ("AMPLIADA", "TERCERA", "FINAL"))  # not in the box of a question


def test_printed_reading_keeps_custom_instructions_without_the_button():
    data = templates.parse_data(sample("lectura"))
    data["instructions"] = "Subratlla els verbs. Prem Continuar."
    sheet = to_ficha.ficha_from_data("lectura", templates.data_js(data))
    assert "Subratlla els verbs." in sheet and "Prem Continuar" not in sheet


@pytest.mark.parametrize("intro,paper", [
    ("Llig cada part i prem «Continuar» per a seguir.", "Llig cada part."),
    ("Lee cada parte y pulsa «Continuar» para avanzar.", "Lee cada parte."),
    ("Lee el texto. Pulsa el botón Continuar para pasar a la siguiente parte.", "Lee el texto."),
    ("Prem Continuar quan acabes cada part.", ""),
    ("Cuando termines cada parte, pulsa Continuar. Subraya los verbos.", "Subraya los verbos."),
    ("Pulsa «Continuar» y responde a las preguntas.", "Responde a las preguntas."),
    ("Llig el text, prem Continuar i contesta les preguntes.", "Llig el text i contesta les preguntes."),
    ("Read each part and press “Continue” to go on.", "Read each part."),
    ("Llig el text i pensa com pot continuar.", "Llig el text i pensa com pot continuar."),
])
def test_paper_instructions_are_whole_sentences(intro, paper):
    assert to_ficha.paper_intro(intro) == paper
