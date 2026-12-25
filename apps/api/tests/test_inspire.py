import base64
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from educrea_api.config import get_settings
from educrea_api.services import inspire, templates, worksheet
from test_ai import register

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
URI = "data:image/png;base64," + base64.b64encode(PNG).decode()
QUIZ, SHEET, CLOSED = "a" * 32, "b" * 32, "c" * 32
FICHA = """# L'hort

## Objectiu

Conéixer l'hort.

## Recorda

- Regar **poc** i bé.

## Activitats · Nivell 1

1. Ordena els passos: a * b.
   ![Una regadora](imagenes/hort.png)
   ______ Regar

2. Completa la taula:

   | Eina | Ús |
   | --- | --- |
   | Aixada | ______ |

## Activitats · Nivell 2

1. Explica com es planta.

   ____

## Autoavaluació

- [ ] Sé regar.

## Solucionari

1. Primer, cavar.
"""


def row(identifier, template, **extra):
    return {"provider": "edutictac-educrea", "external_id": identifier, "title": "L'hort", "description": "Prova",
            "author": "Equip docent", "license": "CC BY-NC-SA 4.0", "language": ["va"], "subject": "Ciencias Naturales",
            "educational_stage": "Primaria", "thumbnail_url": "/api/game-thumb/x.png", "metadata_json": {"template": template}, **extra}


def quiz_page(**changes):
    data = templates.parse_data(templates.initial_files("cuestionario", {"title": "Quiz de l'hort", "language": "va"})["datos.js"])
    data["questions"][0].update(image=URI, alt="Una regadora")
    data.update(changes)
    return ("<!doctype html><html><body><p class=\"origen\">Adaptació de «Antic» (autoria: Una mestra)</p><script>window.EDUCREA_DATA = "
            + json.dumps(data) + ";</script><script>window.ALTRE = {}</script></body></html>")


def sheet_page():
    from types import SimpleNamespace

    asset = SimpleNamespace(path="imagenes/hort.png", alt="Una regadora", credit="Autoria: ARASAAC", media_type="image/png", data=PNG)
    return worksheet.worksheet_document("ficha.md", FICHA, "ca", [asset])


@pytest.fixture
def bank(client: TestClient, monkeypatch):
    inspire._cache.clear()
    state = {"calls": [], "rows": [row(QUIZ, "cuestionario"), row(SHEET, "ficha"), row(CLOSED, "ficha", license="CC BY-NC-ND 4.0"),
                                   row("../../etc", "ficha"), row("d" * 32, "ficha", provider="other")],
             "pages": {QUIZ: quiz_page(), SHEET: sheet_page()}, "down": False}

    def handler(request):
        state["calls"].append(request.url.path)
        assert request.url.host == "recursos.edutictac.es"
        if state["down"]:
            raise httpx.ConnectError("down")
        if request.url.path == "/api/resources":
            return httpx.Response(200, json={"total": len(state["rows"]), "items": state["rows"]})
        if request.url.path.startswith("/api/game-thumb/"):
            return httpx.Response(200, content=PNG, headers={"content-type": state.get("type", "image/png")})
        page = state["pages"].get(request.url.path.split("/")[4])
        return httpx.Response(200, text=page) if page else httpx.Response(404)

    monkeypatch.setattr(inspire, "client", lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    state["headers"] = {"X-CSRF-Token": register(client, "teacher@example.org")}
    yield state
    inspire._cache.clear()


def make(client, bank, identifier):
    return client.post(f"/api/inspire/{identifier}/version", headers=bank["headers"])


def project_files(client, project):
    return {item["path"]: client.get(f"/api/projects/{project}/files/{item['id']}").json()["content"]
            for item in client.get(f"/api/projects/{project}/files").json()}


def test_the_catalogue_is_the_banks_filtered_and_cached(client, bank):
    items = client.get("/api/inspire").json()["items"]
    assert [(item["id"], item["adaptable"]) for item in items] == [(QUIZ, True), (SHEET, True), (CLOSED, False)]
    client.get("/api/inspire")
    assert bank["calls"] == ["/api/resources"]
    assert client.get(f"/api/inspire/{QUIZ}/thumbnail").content == PNG
    bank["type"] = "text/html"
    assert client.get(f"/api/inspire/{QUIZ}/thumbnail").status_code == 502


def test_an_old_list_is_kept_when_the_bank_fails(client, bank, monkeypatch):
    bank["down"] = True
    assert client.get("/api/inspire").status_code == 502
    bank["down"] = False
    client.get("/api/inspire")
    bank["down"] = True
    monkeypatch.setattr(inspire, "CACHE_SECONDS", 0)
    assert len(client.get("/api/inspire").json()["items"]) == 3


def test_an_interactive_activity_becomes_an_editable_project(client, bank):
    response = make(client, bank, QUIZ)
    assert response.status_code == 201, response.text
    project = response.json()
    assert project["title"] == "Quiz de l'hort" and "Equip docent" in project["description"] and project["kind"] == "cuestionario"
    files = project_files(client, project["id"])
    assert set(files) == {"activity.json", "index.html", "style.css", "comun.js", "script.js", "datos.js"}
    data = templates.parse_data(files["datos.js"])
    assert data["questions"][0]["image"] == "imagenes/banco-1.png" and "base64" not in files["datos.js"]
    assert "CC BY-NC-SA 4.0" in files["index.html"] and "Una mestra" in files["index.html"]  # also the earlier authors
    assert [asset["path"] for asset in client.get(f"/api/projects/{project['id']}/assets").json()] == ["imagenes/banco-1.png"]


def test_a_worksheet_is_rebuilt_with_levels_tables_pictures_and_answers(client, bank):
    project = make(client, bank, SHEET).json()["id"]
    text = project_files(client, project)["ficha.md"]
    for part in ("## Activitats · Nivell 1", "## Activitats · Nivell 2", "- Regar **poc** i bé.", r"a \* b", "______ Regar",
                 "![Una regadora](imagenes/banco-1.png)", "| Aixada | ______ |", "## Solucionari\n\n1. Primer, cavar.", "Equip docent"):
        assert part in text, part
    assert {item["path"]: item["version"] for item in client.get(f"/api/projects/{project}/files").json()}["ficha.md"] == 2
    assert text.count("## Recorda") == 1 and text.index("Equip docent") < text.index("## Solucionari")
    assets = client.get(f"/api/projects/{project}/assets").json()
    assert [asset["credit"] for asset in assets] == ["Autoria: ARASAAC"]
    # The rebuilt worksheet prints like the published one.
    again = worksheet.worksheet_document("ficha.md", text, "ca")
    assert again.count('class="sheet leveled"') == 2 and again.count("<td") == sheet_page().count("<td")


@pytest.mark.parametrize("page", ["<!doctype html><p>res</p>", quiz_page(questions=[]),
                                  "<script>window.EDUCREA_DATA = {\"a\": " + "[" * 5000])
def test_unexpected_pages_create_nothing(client, bank, page):
    bank["pages"][QUIZ] = page
    assert make(client, bank, QUIZ).status_code == 422
    assert client.get("/api/projects").json() == []


def test_licence_identifier_session_and_csrf_are_checked(client, bank):
    assert make(client, bank, CLOSED).status_code == 422
    assert make(client, bank, "d" * 32).status_code == 404
    assert make(client, bank, "zz").status_code == 404
    assert client.post(f"/api/inspire/{QUIZ}/version").status_code == 403
    client.cookies.clear()
    assert client.get("/api/inspire").status_code == 401
    assert [inspire.may_adapt(text) for text in ("CC BY-SA 4.0", "CC0 1.0", "cc-by-nd-4.0", "", "Todos los derechos reservados")] \
        == [True, True, False, False, False]


def test_a_failed_picture_leaves_no_project(client, bank, monkeypatch):
    from fastapi import HTTPException
    from educrea_api.services import assets

    def fail(*args):
        raise HTTPException(409, "x")
    monkeypatch.setattr(assets, "add", fail)
    assert make(client, bank, QUIZ).status_code == 409
    assert client.get("/api/projects").json() == []


def test_it_can_be_switched_off(client, bank, monkeypatch):
    monkeypatch.setattr(get_settings(), "banc_url", "")
    assert client.get("/api/inspire").status_code == 404 and bank["calls"] == []
