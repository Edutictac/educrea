from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from educrea_api.services import image_banks
from test_ai import setup_user

FIXTURES = Path(__file__).parent / "fixtures"
PNG = (FIXTURES / "trompeta.png").read_bytes()
JPG = (FIXTURES / "sol.jpg").read_bytes()
OPENVERSE_ID = "19b9a242-407f-42f9-98cc-dca245c58ae2"


def install(monkeypatch, handler):
    monkeypatch.setattr(image_banks, "client", lambda: httpx.Client(transport=httpx.MockTransport(handler)))


def install_openverse(monkeypatch, handler):
    monkeypatch.setattr(image_banks, "openverse_client",
                        lambda: httpx.Client(transport=httpx.MockTransport(handler)))


@pytest.fixture(autouse=True)
def clear_openverse_cache():
    image_banks._openverse_cache.clear()


def search_ok(request: httpx.Request) -> httpx.Response:
    if request.url.path.endswith("/pictograms/ca/search/casa"):
        return httpx.Response(200, json=[{"_id": 2249, "keywords": [{"keyword": "casa"}, {"keyword": "edificio"}]}])
    if request.url.path.endswith("/pictograms/es/search/nada"):
        return httpx.Response(200, json=[])
    return httpx.Response(404)


def images_ok(request: httpx.Request) -> httpx.Response:
    if request.url.host == "static.arasaac.org":
        return httpx.Response(200, content=PNG, headers={"content-type": "image/png"})
    return httpx.Response(404)


def test_search_maps_languages_and_normalises_results(client: TestClient, monkeypatch):
    install(monkeypatch, search_ok)
    headers, project_id = setup_user(client)
    result = client.get("/api/image-banks/arasaac/search", params={"q": "casa", "language": "va"})
    assert result.status_code == 200, result.text
    data = result.json()
    assert data["license"] == "CC BY-NC-SA 4.0" and data["commercial_use"] is False
    item = data["items"][0]
    assert item["id"] == 2249 and item["title"] == "casa"
    assert item["thumbnail_url"] == "/api/image-banks/arasaac/2249/thumbnail"
    assert "Sergio Palao" in item["credit"] and "arasaac.org/pictograms/2249" in item["credit"]
    assert client.get("/api/image-banks/arasaac/search", params={"q": "nada"}).json()["items"] == []
    assert client.get("/api/image-banks/arasaac/search", params={"q": ""}).status_code == 422
    assert client.get("/api/image-banks/arasaac/search", params={"q": "casa", "language": "xx"}).status_code == 200


def test_thumbnail_and_content_are_proxied_as_png(client: TestClient, monkeypatch):
    install(monkeypatch, images_ok)
    headers, project_id = setup_user(client)
    for size in ("thumbnail", "content"):
        response = client.get(f"/api/image-banks/arasaac/2249/{size}")
        assert response.status_code == 200 and response.content == PNG
        assert response.headers["content-type"] == "image/png"
        assert response.headers["x-content-type-options"] == "nosniff"
        assert "sandbox" in response.headers["content-security-policy"]


def test_import_stores_the_image_with_attribution(client: TestClient, monkeypatch):
    install(monkeypatch, images_ok)
    headers, project_id = setup_user(client)
    base = f"/api/projects/{project_id}"
    created = client.post(f"{base}/assets/from-bank", headers=headers,
                          json={"provider": "arasaac", "id": 2249, "alt": "Casa"})
    assert created.status_code == 201, created.text
    asset = created.json()
    assert asset["path"] == "imagenes/arasaac-2249.png" and asset["alt"] == "Casa"
    assert "Sergio Palao" in asset["credit"] and "CC BY-NC-SA 4.0" in asset["credit"]
    assert client.get(f"{base}/assets/{asset['id']}/content").content == PNG
    md = "# Casa\n\n![Casa](imagenes/arasaac-2249.png)\n"
    file = client.post(f"{base}/files", headers=headers, json={"path": "ficha.md", "content": md}).json()
    exported = client.get(f"{base}/files/{file['id']}/export.html").text
    assert "Sergio Palao" in exported and "CC BY-NC-SA 4.0" in exported
    assert client.post(f"{base}/assets/from-bank", headers=headers,
                       json={"provider": "arasaac", "id": 2249, "alt": "Otra casa"}).status_code == 409
    assert client.post(f"{base}/assets/from-bank", json={"provider": "arasaac", "id": 2249, "alt": "x"}).status_code == 403
    assert client.post(f"{base}/assets/from-bank", headers=headers,
                       json={"provider": "otro", "id": 2249, "alt": "x"}).status_code == 422
    assert client.post(f"{base}/assets/from-bank", headers=headers,
                       json={"provider": "arasaac", "id": 2249, "alt": " "}).status_code == 422


def test_download_rejects_non_png_and_provider_errors(client: TestClient, monkeypatch):
    headers, project_id = setup_user(client)

    def html(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"<html></html>", headers={"content-type": "text/html"})

    install(monkeypatch, html)
    assert client.get("/api/image-banks/arasaac/2249/content").status_code == 502

    def broken(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500)

    install(monkeypatch, broken)
    assert client.get("/api/image-banks/arasaac/search", params={"q": "casa"}).status_code == 502
    assert client.get("/api/image-banks/arasaac/2249/content").status_code == 502
    assert client.get("/api/image-banks/arasaac/0/content").status_code == 422


def test_search_requires_a_session(client: TestClient, monkeypatch):
    install(monkeypatch, search_ok)
    assert client.get("/api/image-banks/arasaac/search", params={"q": "casa"}).status_code == 401
    assert client.get("/api/image-banks").status_code == 401


def openverse_search(request: httpx.Request) -> httpx.Response:
    if request.url.path == "/v1/images/" and request.url.host == "api.openverse.org":
        return httpx.Response(200, json={"results": [{
            "id": OPENVERSE_ID, "title": "Casa", "creator": "alvaro_qc",
            "license": "by-sa", "license_version": "2.0",
            "license_url": "https://creativecommons.org/licenses/by-sa/2.0/",
            "foreign_landing_url": "https://example.org/casa",
            "url": "https://images.example.org/casa.jpg",
            "thumbnail": f"https://api.openverse.org/v1/images/{OPENVERSE_ID}/thumb/",
            "attribution": '"Casa" by alvaro_qc is licensed under CC BY-SA 2.0.',
            "tags": [{"name": "casa"}, {"name": "edificio"}],
        }]})
    if request.url.path == f"/v1/images/{OPENVERSE_ID}/thumb/":
        return httpx.Response(200, content=JPG, headers={"content-type": "image/jpeg"})
    if request.url.host == "images.example.org":
        return httpx.Response(200, content=JPG, headers={"content-type": "image/jpeg"})
    return httpx.Response(404)


def test_openverse_search_normalises_and_filters_licences(client: TestClient, monkeypatch):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["licence"] = request.url.params.get("license_type")
        seen["language"] = request.url.params.get("language")
        return openverse_search(request)

    install_openverse(monkeypatch, handler)
    headers, project_id = setup_user(client)
    result = client.get("/api/image-banks/openverse/search", params={"q": "casa", "language": "es"})
    assert result.status_code == 200, result.text
    data = result.json()
    assert data["provider"] == "openverse" and data["commercial_use"] is True
    item = data["items"][0]
    assert item["provider"] == "openverse" and item["id"] == OPENVERSE_ID
    assert item["title"] == "Casa" and item["license"] == "CC BY-SA 2.0"
    assert "alvaro_qc" in item["credit"] and item["source_url"] == "https://example.org/casa"
    assert seen == {"licence": "commercial", "language": "es"}
    assert any(provider["id"] == "openverse" for provider in client.get("/api/image-banks").json()["providers"])


def test_openverse_images_are_proxied(client: TestClient, monkeypatch):
    install_openverse(monkeypatch, openverse_search)
    headers, project_id = setup_user(client)
    assert client.get("/api/image-banks/openverse/search", params={"q": "casa"}).status_code == 200
    for size in ("thumbnail", "content"):
        response = client.get(f"/api/image-banks/openverse/{OPENVERSE_ID}/{size}")
        assert response.status_code == 200 and response.content == JPG
        assert response.headers["content-type"] == "image/jpeg"
        assert response.headers["x-content-type-options"] == "nosniff"


def test_openverse_import_uses_the_search_metadata(client: TestClient, monkeypatch):
    install_openverse(monkeypatch, openverse_search)
    headers, project_id = setup_user(client)
    base = f"/api/projects/{project_id}"
    assert client.get("/api/image-banks/openverse/search", params={"q": "casa"}).status_code == 200
    created = client.post(f"{base}/assets/from-bank", headers=headers,
                          json={"provider": "openverse", "id": OPENVERSE_ID, "alt": "Casa"})
    assert created.status_code == 201, created.text
    asset = created.json()
    assert asset["path"].startswith("imagenes/openverse-") and asset["media_type"] == "image/jpeg"
    assert "alvaro_qc" in asset["credit"] and "CC BY-SA 2.0" in asset["credit"]
    assert client.get(f"{base}/assets/{asset['id']}/content").content == JPG
    assert client.post(f"{base}/assets/from-bank", headers=headers,
                       json={"provider": "openverse", "id": OPENVERSE_ID, "alt": "Otra"}).status_code == 409
    assert client.get(f"/api/image-banks/openverse/no-es-uuid/content").status_code == 422
    assert client.get("/api/image-banks/otro/search", params={"q": "casa"}).status_code == 422


def test_openverse_import_falls_back_to_the_thumbnail(client: TestClient, monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "images.example.org":
            return httpx.Response(200, content=b"<html>no</html>", headers={"content-type": "text/html"})
        return openverse_search(request)

    install_openverse(monkeypatch, handler)
    headers, project_id = setup_user(client)
    base = f"/api/projects/{project_id}"
    assert client.get("/api/image-banks/openverse/search", params={"q": "casa"}).status_code == 200
    created = client.post(f"{base}/assets/from-bank", headers=headers,
                          json={"provider": "openverse", "id": OPENVERSE_ID, "alt": "Casa"})
    assert created.status_code == 201, created.text
    assert client.get(f"{base}/assets/{created.json()['id']}/content").content == JPG
