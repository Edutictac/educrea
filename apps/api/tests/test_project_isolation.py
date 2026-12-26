"""Every route of a project, present or future, belongs to its owner: nobody else reads or changes anything."""
import re
from uuid import uuid4

from fastapi.testclient import TestClient

from educrea_api.main import app
from test_ai import setup_user
from test_auth_projects import register

BODIES = {"files": {"path": "a.md", "content": "x"}, "from-bank": {"provider": "arasaac", "id": 1, "alt": "x"},
          "pictogram-strip": {"ids": [1, 2], "alt": "x"}, "template": {"template": "cuestionario"},
          "url": {"url": "https://example.org/a"}, "dua": {"path": "a.md"}, "images": {"prompt": "Un sol", "model": "x"}, "place": {"paths": ["imagenes/a.png"]}}
GENERATE = {"instruction": "Una instrucción cualquiera", "model": "gemini-test-free"}
QUERY = {"path": "a.md", "filename": "a.md", "alt": "x", "q": "texto", "expected_version": 1, "game": "memory"}


def project_routes() -> list[tuple[str, str]]:
    # OpenAPI lists the routes as they are really served, also those of nested routers.
    return [(method.upper(), path) for path, item in app.openapi()["paths"].items() if "{project_id}" in path
            for method in item]


def body(path: str) -> dict:
    parts = [part for part in path.split("/") if part and part != "stream"]
    if "ai" in parts and parts[-1] in ("proposals", "estimate"):
        return {**GENERATE, "mode": "paid", "prompt": "Un sol"} if parts[-1] == "estimate" else GENERATE
    if parts[-1] == "prompts":
        return {"count": 1}
    return {"title": "Otro", "content": "x", "expected_version": 1, "alt": "x", "description": "x", "transcript": "x",
            **BODIES.get(parts[-1], {})}


def test_other_accounts_visitors_and_strangers_are_rejected_everywhere(client: TestClient):
    headers, project_id = setup_user(client)
    base = f"/api/projects/{project_id}"
    assert client.post(f"{base}/files", headers=headers, json={"path": "a.md", "content": "# Mío"}).status_code == 201
    owner = dict(client.cookies)
    routes = project_routes()
    assert len(routes) > 45
    addresses = [(method, path, re.sub(r"\{\w+\}", str(uuid4()), path.replace("{project_id}", project_id)
                                      .replace("{fmt}", "html").replace("{name}", "project.list_files")))
                 for method, path in routes]

    def visitor():
        return client.post("/api/auth/guest").json()["csrf_token"]

    for who in (lambda: register(client, "other@example.org"), visitor, None):
        client.cookies.clear()
        sent = {"X-CSRF-Token": who()} if who else {}
        for method, path, address in addresses:
            response = client.request(method, address, headers=sent, params=QUERY,
                                      json=None if method == "GET" else body(path))
            assert response.status_code == (404 if who else 401), (method, path, response.status_code, response.text[:200])

    client.cookies.clear()
    client.cookies.update(owner)
    for method, path, address in addresses:  # the owner's cookie alone, as a forged request from another site would do
        if method != "GET":
            assert client.request(method, address, params=QUERY, json=body(path)).status_code == 403, (method, path)
    files = client.get(f"{base}/files").json()
    assert [(file["path"], file["version"]) for file in files] == [("a.md", 1)]
