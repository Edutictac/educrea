import io
from pathlib import Path

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image

from educrea_api.services import image_banks
from educrea_api.services.bank_engine import ENGINE
from educrea_api.vendor.edutictac_banks import testing
from test_ai import setup_user

FIXTURES = Path(__file__).parent / "fixtures"
PNG = (FIXTURES / "trompeta.png").read_bytes()
JPG = (FIXTURES / "sol.jpg").read_bytes()
OPENVERSE_ID = "19b9a242-407f-42f9-98cc-dca245c58ae2"


def install(monkeypatch, handler, addresses=None):
    testing.install(monkeypatch, handler, addresses=addresses)


@pytest.fixture(autouse=True)
def clear_bank_cache():
    ENGINE.cache.clear()


def search_ok(request: httpx.Request) -> httpx.Response:
    if request.url.path.endswith("/pictograms/ca/search/casa"):
        return httpx.Response(200, json=[{"_id": 2249, "keywords": [{"keyword": "casa"}, {"keyword": "edificio"}],
                                         "categories": ["building"], "tags": ["place", "building"]}])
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
    assert item["id"] == 2249 and item["title"] == "casa" and item["topics"] == ["building", "place"]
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

    install(monkeypatch, handler)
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
    identifiers = {provider["id"] for provider in client.get("/api/image-banks").json()["providers"]}
    assert {"arasaac", "openverse", "wikimedia", "met"} <= identifiers


def test_openverse_images_are_proxied(client: TestClient, monkeypatch):
    install(monkeypatch, openverse_search)
    headers, project_id = setup_user(client)
    assert client.get("/api/image-banks/openverse/search", params={"q": "casa"}).status_code == 200
    for size in ("thumbnail", "content"):
        response = client.get(f"/api/image-banks/openverse/{OPENVERSE_ID}/{size}")
        assert response.status_code == 200 and response.content == JPG
        assert response.headers["content-type"] == "image/jpeg"
        assert response.headers["x-content-type-options"] == "nosniff"


def test_openverse_import_uses_the_search_metadata(client: TestClient, monkeypatch):
    install(monkeypatch, openverse_search)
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

    install(monkeypatch, handler)
    headers, project_id = setup_user(client)
    base = f"/api/projects/{project_id}"
    assert client.get("/api/image-banks/openverse/search", params={"q": "casa"}).status_code == 200
    created = client.post(f"{base}/assets/from-bank", headers=headers,
                          json={"provider": "openverse", "id": OPENVERSE_ID, "alt": "Casa"})
    assert created.status_code == 201, created.text
    assert client.get(f"{base}/assets/{created.json()['id']}/content").content == JPG


WIKIMEDIA_PAGE = {"query": {"pages": {"12127693": {
    "pageid": 12127693, "title": "File:Cat.jpg",
    "imageinfo": [{
        "url": "https://upload.wikimedia.org/cat.jpg",
        "thumburl": "https://thumb.wikimedia.org/cat.jpg",
        "descriptionurl": "https://commons.wikimedia.org/wiki/File:Cat.jpg",
        "mime": "image/jpeg", "width": 1200, "height": 800,
        "extmetadata": {
            "LicenseShortName": {"value": "CC BY-SA 4.0"},
            "LicenseUrl": {"value": "https://creativecommons.org/licenses/by-sa/4.0"},
            "Artist": {"value": "<a href=\"#\">Alvesgaspar</a>"},
        },
    }],
}}}}


def wikimedia_handler(request: httpx.Request) -> httpx.Response:
    if request.url.host == "commons.wikimedia.org":
        return httpx.Response(200, json=WIKIMEDIA_PAGE)
    if request.url.host in ("upload.wikimedia.org", "thumb.wikimedia.org"):
        return httpx.Response(200, content=JPG, headers={"content-type": "image/jpeg"})
    return httpx.Response(404)


def test_wikimedia_search_and_import(client: TestClient, monkeypatch):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(dict(request.url.params))
        return wikimedia_handler(request)

    install(monkeypatch, handler)
    headers, project_id = setup_user(client)
    base = f"/api/projects/{project_id}"
    result = client.get("/api/image-banks/wikimedia/search", params={"q": "cat"})
    assert result.status_code == 200, result.text
    data = result.json()
    assert data["provider"] == "wikimedia" and data["commercial_use"] is True
    item = data["items"][0]
    assert item["id"] == 12127693 and item["license"] == "CC BY-SA 4.0"
    assert "Alvesgaspar" in item["credit"] and item["source_url"].endswith("File:Cat.jpg")
    assert "filetype:bitmap" in seen["gsrsearch"]
    assert client.get("/api/image-banks/wikimedia/12127693/thumbnail").content == JPG
    created = client.post(f"{base}/assets/from-bank", headers=headers,
                          json={"provider": "wikimedia", "id": 12127693, "alt": "Gato"})
    assert created.status_code == 201, created.text
    assert created.json()["path"].startswith("imagenes/wikimedia-12127693")
    assert "Alvesgaspar" in created.json()["credit"]


def met_handler(request: httpx.Request) -> httpx.Response:
    if request.url.path == "/public/collection/v1.1/search":
        return httpx.Response(200, json={"total": 2, "objectIDs": [552027, 91120]})
    if request.url.path == "/public/collection/v1/objects/552027":
        return httpx.Response(200, json={
            "objectID": 552027, "isPublicDomain": True,
            "primaryImage": "https://images.metmuseum.org/cat.jpg",
            "primaryImageSmall": "https://images.metmuseum.org/cat-small.jpg",
            "title": "Cat", "artistDisplayName": "", "objectDate": "664–30 BCE",
            "medium": "Cupreous metal", "department": "Egyptian Art",
            "objectURL": "https://www.metmuseum.org/art/collection/search/552027",
        })
    if request.url.path == "/public/collection/v1/objects/91120":
        return httpx.Response(200, json={"objectID": 91120, "isPublicDomain": False,
                                         "primaryImage": "", "primaryImageSmall": ""})
    if request.url.host == "images.metmuseum.org":
        return httpx.Response(200, content=JPG, headers={"content-type": "image/jpeg"})
    return httpx.Response(404)


def test_met_search_keeps_public_domain_with_images_and_imports(client: TestClient, monkeypatch):
    install(monkeypatch, met_handler)
    headers, project_id = setup_user(client)
    base = f"/api/projects/{project_id}"
    result = client.get("/api/image-banks/met/search", params={"q": "cat"})
    assert result.status_code == 200, result.text
    data = result.json()
    assert data["provider"] == "met" and data["commercial_use"] is True
    assert [item["id"] for item in data["items"]] == [552027]
    item = data["items"][0]
    assert item["license"] == "CC0 1.0 (dominio público)"
    assert "The Met" in item["credit"] and "664" in item["credit"]
    assert client.get("/api/image-banks/met/552027/thumbnail").content == JPG
    created = client.post(f"{base}/assets/from-bank", headers=headers,
                          json={"provider": "met", "id": 552027, "alt": "Gato egipcio"})
    assert created.status_code == 201, created.text
    assert created.json()["path"].startswith("imagenes/met-552027")
    assert "The Met" in created.json()["credit"]


def test_pictogram_strip_joins_several_pictograms_with_credit(client: TestClient, monkeypatch):
    import io
    from PIL import Image
    install(monkeypatch, images_ok)
    headers, project_id = setup_user(client)
    route = f"/api/projects/{project_id}/assets/pictogram-strip"
    sizes = []
    for arrows in (False, True):
        response = client.post(route, headers=headers, json={"ids": [2249, 6964, 2249], "alt": "Una niña riega", "arrows": arrows})
        assert response.status_code == 201, response.text
        asset = response.json()
        assert "2249, 6964" in asset["credit"] and "CC BY-NC-SA 4.0" in asset["credit"] and asset["alt"] == "Una niña riega"
        sizes.append(Image.open(io.BytesIO(client.get(f"/api/projects/{project_id}/assets/{asset['id']}/content").content)).size)
    assert sizes[0][0] > 3 * sizes[0][1] and sizes[1][0] > sizes[0][0]
    again = client.post(route, headers=headers, json={"ids": [2249, 6964, 2249], "alt": "Otra"})
    assert again.status_code == 409 and "imagenes/tira-arasaac-2249-6964-2249.png" in again.json()["detail"]
    for ids in ([2249], [1, 2, 3, 4, 5]):
        assert client.post(route, headers=headers, json={"ids": ids, "alt": "x"}).status_code == 422


def test_mulberry_is_stored_as_png_and_inaturalist_keeps_its_author(client: TestClient, monkeypatch):
    label = {"id": 7, "text": "Agua", "picto": {"id": 9, "symbolset_id": 13, "native_format": "svg",
                                              "image_url": "https://globalsymbols.com/uploads/9.svg"}}
    photo = {"id": 5, "license_code": "cc-by", "attribution": "(c) Ana Pi, some rights reserved (CC BY)",
             "url": "https://inaturalist-open-data.s3.amazonaws.com/photos/5/square.jpg"}

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.startswith("https://globalsymbols.com/api/v1/labels/search"):
            return httpx.Response(200, json=[label])
        if url == "https://globalsymbols.com/uploads/9.svg":
            return httpx.Response(200, content=b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 9 9" overflow="visible">'
                                               b'<style>.a{fill:#f00}</style><path class="a" d="M0 0h9v9H0z"/></svg>')
        if url.startswith("https://api.inaturalist.org/v2/observations/70"):
            return httpx.Response(200, json={"results": [{"id": 70, "taxon": {"id": 1}, "photos": [photo]}]})
        if url == "https://inaturalist-open-data.s3.amazonaws.com/photos/5/large.jpg":
            return httpx.Response(200, content=JPG)
        return httpx.Response(404)

    install(monkeypatch, handler)
    headers, project_id = setup_user(client)
    item = client.get("/api/image-banks/mulberry/search", params={"q": "agua"}).json()["items"][0]
    assert item["media_type"] == "image/png"
    assert client.get(item["thumbnail_url"]).headers["content-type"] == "image/png"
    base = f"/api/projects/{project_id}/assets"
    symbol = client.post(f"{base}/from-bank", headers=headers, json={"provider": "mulberry", "id": item["id"], "alt": "Agua"}).json()
    assert symbol["path"] == "imagenes/mulberry-7.png" and "Steve Lee" in symbol["credit"]
    animal = client.post(f"{base}/from-bank", headers=headers, json={"provider": "inaturalist", "id": 70, "alt": "Gato"}).json()
    assert animal["path"] == "imagenes/inaturalist-70.jpg"
    assert animal["credit"].startswith("Ana Pi · CC BY 4.0 · iNaturalist")


def openverse_with(original: bytes, thumbnail: bytes = JPG, asked: list | None = None):
    def handler(request: httpx.Request) -> httpx.Response:
        if asked is not None:
            asked.append(request.url.host)
        if request.url.path == "/moved":
            return httpx.Response(302, headers={"location": "https://intranet.test/cat.png"})
        if request.url.path == f"/v1/images/{OPENVERSE_ID}/":
            return httpx.Response(200, json={"id": OPENVERSE_ID, "license": "by", "license_version": "4.0", "creator": "Ana",
                                             "url": "https://bank.test/moved" if original is None else "https://bank.test/cat",
                                             "thumbnail": "https://bank.test/thumb"})
        return httpx.Response(200, content=thumbnail if request.url.path == "/thumb" else original)
    return handler


def webp(mode: str = "RGB") -> bytes:
    output = io.BytesIO()
    Image.new(mode, (30, 20), (200, 30, 30, 90)[:len(mode)]).save(output, "WEBP")
    return output.getvalue()


def test_downloads_never_reach_an_internal_address(monkeypatch):
    asked = []
    install(monkeypatch, openverse_with(None, asked=asked),
            lambda host: ["10.0.0.7"] if host == "intranet.test" else [testing.PUBLIC_IP])
    assert image_banks.import_asset("openverse", OPENVERSE_ID)[0] == JPG  # the thumbnail, from the public address
    assert "bank.test" in asked and "intranet.test" not in asked


@pytest.mark.parametrize("mode, media_type", [("RGB", "image/jpeg"), ("RGBA", "image/png")])
def test_webp_images_enter_the_library_as_jpeg_or_png(monkeypatch, mode, media_type):
    install(monkeypatch, openverse_with(webp(mode)))
    data, _, credit = image_banks.import_asset("openverse", OPENVERSE_ID)
    with Image.open(io.BytesIO(data)) as picture:
        assert picture.size == (30, 20) and picture.get_format_mimetype() == media_type
    assert "Ana" in credit and "CC BY 4.0" in credit
    assert image_banks.image("openverse", OPENVERSE_ID, 500)[1] == "image/webp"  # the browser can show it as it is


def test_an_original_the_library_would_reject_is_replaced_by_the_reduced_version(monkeypatch):
    too_large = PNG + b"0" * image_banks.MAX_IMAGE_BYTES
    for original in (too_large, webp()[:24]):
        ENGINE.cache.clear()
        install(monkeypatch, openverse_with(original))
        assert image_banks.import_asset("openverse", OPENVERSE_ID)[0] == JPG
    for bad, status in ((too_large, 413), (webp()[:24], 422)):  # neither version can be used
        ENGINE.cache.clear()
        install(monkeypatch, openverse_with(bad, bad))
        with pytest.raises(HTTPException) as caught:
            image_banks.import_asset("openverse", OPENVERSE_ID)
        assert caught.value.status_code == status


def test_a_huge_webp_is_not_decoded(monkeypatch):
    install(monkeypatch, openverse_with(webp(), webp()))
    monkeypatch.setattr(image_banks, "MAX_PIXELS", 100)
    with pytest.raises(HTTPException) as caught:
        image_banks.import_asset("openverse", OPENVERSE_ID)
    assert caught.value.status_code == 413


def test_only_the_banks_offered_here_answer(monkeypatch):
    install(monkeypatch, lambda request: pytest.fail("no request expected"))
    for call in (lambda: image_banks.search("casa", "es", "icons"), lambda: image_banks.image("icons", "tabler:home"),
                 lambda: image_banks.import_asset("icons", "tabler:home")):
        with pytest.raises(HTTPException) as caught:
            call()
        assert caught.value.status_code == 422
