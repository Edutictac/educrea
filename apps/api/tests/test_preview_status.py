import pytest

from educrea_api.services import templates
from test_auth_projects import register


@pytest.mark.parametrize("template,expected", [("calculo", False), ("ficha", True)])
def test_only_empty_worksheets_are_pending(client, template, expected):
    headers = {"X-CSRF-Token": register(client, "preview@example.org")}
    project = client.post("/api/projects", headers=headers, json={"title": "Prova"}).json()
    base = f"/api/projects/{project['id']}"
    client.post(f"{base}/template", headers=headers, json={"template": template})
    files = {f["path"]: f for f in client.get(f"{base}/files").json()}
    assert files["ficha.md"]["version"] == 1
    assert files["ficha.md"]["is_sample"] is expected


def test_converted_sheet_does_not_hide_the_finished_activity(client):
    headers = {"X-CSRF-Token": register(client, "preview@example.org")}
    project = client.post("/api/projects", headers=headers, json={"title": "Prova"}).json()
    base = f"/api/projects/{project['id']}"
    client.post(f"{base}/template", headers=headers, json={"template": "lectura"})
    files = {f["path"]: f for f in client.get(f"{base}/files").json()}
    data = files["datos.js"]
    assert data["is_sample"]
    path = f"{base}/files/{data['id']}"
    content = templates.parse_data(client.get(path).json()["content"])
    content["sections"][0]["text"] = "La lluna."
    client.put(path, headers=headers, json={"expected_version": 1, "content": templates.data_js(content)})
    assert client.post(f"{base}/convert/ficha", headers=headers).status_code == 200
    files = {f["path"]: f for f in client.get(f"{base}/files").json()}
    assert files["ficha.md"]["version"] == 1
    assert not files["ficha.md"]["is_sample"] and not files["datos.js"]["is_sample"]
