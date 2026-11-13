"""Free image banks searched and downloaded server-side.

The browser never contacts a provider: search, thumbnails and downloads go through this API, so the content security
policy keeps its current origins. Only PNG and JPEG are accepted; every download is checked by signature and size
before it reaches the project image library.

ARASAAC pictograms are CC BY-NC-SA 4.0 (attribution required, no commercial use). Openverse aggregates CC0, CC BY
and CC BY-SA images; Openverse results are filtered to those commercial-friendly licences and the attribution returned
by the provider is stored in the project credit.
"""

import re
import time
from urllib.parse import quote

import httpx
from fastapi import HTTPException

ARASAAC = "arasaac"
OPENVERSE = "openverse"

# ARASAAC
API_URL = "https://api.arasaac.org/api"
STATIC_URL = "https://static.arasaac.org/pictograms"
SOURCE_URL = "https://arasaac.org/pictograms/{identifier}"
LICENSE = "CC BY-NC-SA 4.0"
LICENSE_URL = "https://creativecommons.org/licenses/by-nc-sa/4.0/"
CREDIT = "Sergio Palao / ARASAAC / CC BY-NC-SA 4.0"
COMMERCIAL_USE = False
TIMEOUT = 15
MAX_RESULTS = 40

# Openverse
OPENVERSE_API = "https://api.openverse.org/v1/images/"
OPENVERSE_TIMEOUT = 30
OPENVERSE_LICENSES = {"cc0", "by", "by-sa"}
OPENVERSE_LICENSE = "CC0, CC BY y CC BY-SA"
OPENVERSE_LICENSE_URL = "https://openverse.org"
OPENVERSE_CACHE_SECONDS = 1800
OPENVERSE_CACHE_MAX = 400
_openverse_cache: dict[str, tuple[float, dict]] = {}

MAX_BYTES = 2 * 1024 * 1024
MAX_PROXY_BYTES = 4 * 1024 * 1024
USER_AGENT = "Mozilla/5.0 (compatible; EduCrea/0.1; +https://crea.edutictac.es)"
LANGUAGES = {"es": "es", "ca": "ca", "va": "ca", "en": "en"}
UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


def client() -> httpx.Client:  # replaced in tests
    return httpx.Client(timeout=TIMEOUT, follow_redirects=True, headers={"User-Agent": USER_AGENT})


def openverse_client() -> httpx.Client:  # replaced in tests
    return httpx.Client(timeout=OPENVERSE_TIMEOUT, follow_redirects=True, headers={"User-Agent": USER_AGENT})


def language(value: str) -> str:
    return LANGUAGES.get((value or "").strip().lower(), "es")


def _query(query: str) -> str:
    text = (query or "").strip()
    if not text:
        raise HTTPException(422, "Escribe qué quieres buscar")
    if len(text) > 80:
        raise HTTPException(422, "La búsqueda es demasiado larga")
    return text


def providers() -> list[dict]:
    return [
        {"id": ARASAAC, "name": "ARASAAC",
         "description": "Pictogramas del portal aragonés de comunicación aumentativa y alternativa",
         "license": LICENSE, "license_url": LICENSE_URL, "commercial_use": COMMERCIAL_USE, "requires_key": False},
        {"id": OPENVERSE, "name": "Openverse",
         "description": "Fotos e ilustraciones con licencias Creative Commons",
         "license": OPENVERSE_LICENSE, "license_url": OPENVERSE_LICENSE_URL, "commercial_use": True,
         "requires_key": False},
    ]


def search(query: str, language_code: str = "es", provider: str = ARASAAC) -> dict:
    if provider == ARASAAC:
        return _search_arasaac(query, language_code)
    if provider == OPENVERSE:
        return _search_openverse(query, language_code)
    raise HTTPException(422, "Banco de imágenes no admitido")


def _search_arasaac(query: str, language_code: str) -> dict:
    text = _query(query)
    url = f"{API_URL}/pictograms/{language(language_code)}/search/{quote(text, safe='')}"
    try:
        with client() as http:
            response = http.get(url)
    except httpx.TimeoutException as exc:
        raise HTTPException(504, "El banco de imágenes ha tardado demasiado en responder") from exc
    except httpx.RequestError as exc:
        raise HTTPException(502, "No se ha podido consultar el banco de imágenes") from exc
    if response.status_code == 404:
        return {"provider": ARASAAC, "license": LICENSE, "license_url": LICENSE_URL,
                "commercial_use": COMMERCIAL_USE, "items": []}
    if response.status_code >= 400:
        raise HTTPException(502, f"El banco de imágenes respondió {response.status_code}")
    try:
        rows = response.json()
    except ValueError as exc:
        raise HTTPException(502, "El banco de imágenes devolvió una respuesta ilegible") from exc
    if not isinstance(rows, list):
        raise HTTPException(502, "El banco de imágenes devolvió una respuesta inesperada")
    items = [item for row in rows[:MAX_RESULTS] if isinstance(row, dict) if (item := _arasaac_item(row, text)) is not None]
    return {"provider": ARASAAC, "license": LICENSE, "license_url": LICENSE_URL,
            "commercial_use": COMMERCIAL_USE, "items": items}


def _arasaac_item(row: dict, fallback: str) -> dict | None:
    try:
        identifier = int(row["_id"])
    except (KeyError, TypeError, ValueError):
        return None
    keywords: list[str] = []
    for keyword in row.get("keywords") or []:
        word = str(keyword.get("keyword", "")).strip() if isinstance(keyword, dict) else ""
        if word and word not in keywords:
            keywords.append(word)
    title = keywords[0] if keywords else fallback
    return {
        "provider": ARASAAC,
        "id": identifier,
        "title": title,
        "keywords": keywords[:8],
        "thumbnail_url": f"/api/image-banks/{ARASAAC}/{identifier}/thumbnail",
        "content_url": f"/api/image-banks/{ARASAAC}/{identifier}/content",
        "license": LICENSE,
        "license_url": LICENSE_URL,
        "source_url": SOURCE_URL.format(identifier=identifier),
        "credit": credit_for(identifier),
        "media_type": "image/png",
    }


def credit_for(identifier: int) -> str:
    return f"{CREDIT} · {SOURCE_URL.format(identifier=identifier)}"


def pictogram(identifier: int, size: int = 500) -> bytes:
    if identifier < 1 or identifier > 10_000_000:
        raise HTTPException(422, "Pictograma no válido")
    url = f"{STATIC_URL}/{identifier}/{identifier}_{size}.png"
    chunks: list[bytes] = []
    total = 0
    try:
        with client() as http:
            with http.stream("GET", url) as response:
                if response.status_code == 404:
                    raise HTTPException(404, "Pictograma no encontrado")
                if response.status_code >= 400:
                    raise HTTPException(502, f"El banco de imágenes respondió {response.status_code}")
                media_type = (response.headers.get("content-type") or "").split(";")[0].strip().lower()
                if media_type != "image/png":
                    raise HTTPException(502, "El banco de imágenes no devolvió un PNG")
                for chunk in response.iter_bytes():
                    total += len(chunk)
                    if total > MAX_BYTES:
                        raise HTTPException(413, "La imagen del banco supera los 2 MB")
                    chunks.append(chunk)
    except httpx.TimeoutException as exc:
        raise HTTPException(504, "El banco de imágenes ha tardado demasiado en responder") from exc
    except httpx.RequestError as exc:
        raise HTTPException(502, "No se ha podido descargar la imagen del banco") from exc
    data = b"".join(chunks)
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise HTTPException(502, "El banco de imágenes no devolvió un PNG válido")
    return data


def _openverse_get(url: str, params: dict | None = None) -> httpx.Response:
    """Openverse sometimes returns transient 502/504; retry once before giving up."""
    last: httpx.Response | None = None
    for attempt in range(2):
        try:
            with openverse_client() as http:
                last = http.get(url, params=params, headers={"Accept": "application/json"})
        except httpx.TimeoutException as exc:
            raise HTTPException(504, "Openverse ha tardado demasiado en responder") from exc
        except httpx.RequestError as exc:
            raise HTTPException(502, "No se ha podido consultar Openverse") from exc
        if last.status_code not in (502, 504):
            return last
        if attempt == 0:
            time.sleep(0.5)
    return last  # type: ignore[return-value]


def _openverse_license(row: dict) -> str:
    code = str(row.get("license") or "").strip().lower()
    version = str(row.get("license_version") or "").strip()
    if code == "cc0":
        return "CC0 1.0"
    if code:
        return f"CC {code.upper()} {version}".strip()
    return "Licencia Creative Commons"


def _openverse_credit(row: dict) -> str:
    attribution = str(row.get("attribution") or "").strip()
    if attribution:
        return attribution[:300]
    creator = str(row.get("creator") or "").strip()
    source = str(row.get("source") or "").strip()
    return " · ".join(part for part in (creator, _openverse_license(row), source) if part)[:300]


def _cache_openverse(row: dict) -> None:
    identifier = str(row.get("id") or "").strip()
    if not identifier:
        return
    now = time.monotonic()
    expired = [key for key, (when, _) in _openverse_cache.items() if now - when > OPENVERSE_CACHE_SECONDS]
    for key in expired:
        _openverse_cache.pop(key, None)
    if len(_openverse_cache) >= OPENVERSE_CACHE_MAX:
        oldest = min(_openverse_cache, key=lambda key: _openverse_cache[key][0])
        _openverse_cache.pop(oldest, None)
    _openverse_cache[identifier] = (now, row)


def _cached_openverse(identifier: str) -> dict | None:
    cached = _openverse_cache.get(identifier)
    if cached is None:
        return None
    when, row = cached
    if time.monotonic() - when > OPENVERSE_CACHE_SECONDS:
        _openverse_cache.pop(identifier, None)
        return None
    return row


def _openverse_item(row: dict, fallback: str) -> dict | None:
    identifier = str(row.get("id") or "").strip()
    if not UUID.match(identifier) or str(row.get("license") or "").strip().lower() not in OPENVERSE_LICENSES:
        return None
    _cache_openverse(row)
    tags: list[str] = []
    for tag in row.get("tags") or []:
        name = str(tag.get("name", "")).strip() if isinstance(tag, dict) else ""
        if name and name not in tags:
            tags.append(name)
    title = str(row.get("title") or "").strip() or fallback
    return {
        "provider": OPENVERSE,
        "id": identifier,
        "title": title[:200],
        "keywords": tags[:8],
        "thumbnail_url": f"/api/image-banks/{OPENVERSE}/{identifier}/thumbnail",
        "content_url": f"/api/image-banks/{OPENVERSE}/{identifier}/content",
        "license": _openverse_license(row),
        "license_url": str(row.get("license_url") or OPENVERSE_LICENSE_URL),
        "source_url": str(row.get("foreign_landing_url") or row.get("detail_url") or OPENVERSE_LICENSE_URL),
        "credit": _openverse_credit(row),
        "media_type": "image/jpeg",
    }


def _search_openverse(query: str, language_code: str) -> dict:
    text = _query(query)
    params = {"q": text, "page_size": 20, "license_type": "commercial", "mature": "false",
              "language": language(language_code)}
    response = _openverse_get(OPENVERSE_API, params=params)
    if response.status_code == 400:  # some Openverse sources reject the language filter
        params.pop("language", None)
        response = _openverse_get(OPENVERSE_API, params=params)
    if response.status_code == 404:
        return {"provider": OPENVERSE, "license": OPENVERSE_LICENSE, "license_url": OPENVERSE_LICENSE_URL,
                "commercial_use": True, "items": []}
    if response.status_code >= 400:
        raise HTTPException(502, f"Openverse respondió {response.status_code}")
    try:
        data = response.json()
    except ValueError as exc:
        raise HTTPException(502, "Openverse devolvió una respuesta ilegible") from exc
    rows = data.get("results") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        raise HTTPException(502, "Openverse devolvió una respuesta inesperada")
    items = [item for row in rows if isinstance(row, dict) if (item := _openverse_item(row, text)) is not None]
    return {"provider": OPENVERSE, "license": OPENVERSE_LICENSE, "license_url": OPENVERSE_LICENSE_URL,
            "commercial_use": True, "items": items}


def _openverse_detail(identifier: str) -> dict:
    if not UUID.match(str(identifier)):
        raise HTTPException(422, "Imagen no válida")
    cached = _cached_openverse(str(identifier))
    if cached is not None:
        return cached
    response = _openverse_get(f"{OPENVERSE_API}{identifier}/")
    if response.status_code == 404:
        raise HTTPException(404, "Imagen no encontrada")
    if response.status_code >= 400:
        raise HTTPException(502, f"Openverse respondió {response.status_code}")
    try:
        data = response.json()
    except ValueError as exc:
        raise HTTPException(502, "Openverse devolvió una respuesta ilegible") from exc
    if not isinstance(data, dict):
        raise HTTPException(502, "Openverse devolvió una respuesta inesperada")
    _cache_openverse(data)
    return data


def _download(url: str, max_bytes: int = MAX_BYTES) -> tuple[bytes, str]:
    chunks: list[bytes] = []
    total = 0
    try:
        with openverse_client() as http:
            with http.stream("GET", url) as response:
                if response.status_code == 404:
                    raise HTTPException(404, "Imagen no encontrada")
                if response.status_code >= 400:
                    raise HTTPException(502, f"Openverse respondió {response.status_code}")
                for chunk in response.iter_bytes():
                    total += len(chunk)
                    if total > max_bytes:
                        raise HTTPException(413, "La imagen del banco supera el tamaño permitido")
                    chunks.append(chunk)
    except httpx.TimeoutException as exc:
        raise HTTPException(504, "La imagen ha tardado demasiado en descargarse") from exc
    except httpx.RequestError as exc:
        raise HTTPException(502, "No se ha podido descargar la imagen") from exc
    data = b"".join(chunks)
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return data, "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return data, "image/jpeg"
    raise HTTPException(422, "La imagen no es PNG o JPEG")


def _openverse_image(identifier: str, size: int) -> tuple[bytes, str]:
    detail = _openverse_detail(identifier)
    urls = [detail.get("thumbnail")] if size <= 300 else [detail.get("url"), detail.get("thumbnail")]
    for url in urls:
        if not url:
            continue
        try:
            return _download(str(url), MAX_BYTES if size <= 300 else MAX_PROXY_BYTES)
        except HTTPException as exc:
            if exc.status_code in (404, 413, 422, 502, 504):
                continue
            raise
    raise HTTPException(502, "No se ha podido descargar la imagen")


def image(provider: str, identifier: str, size: int = 500) -> tuple[bytes, str]:
    if provider == ARASAAC:
        try:
            value = int(identifier)
        except (TypeError, ValueError) as exc:
            raise HTTPException(422, "Pictograma no válido") from exc
        return pictogram(value, size), "image/png"
    if provider == OPENVERSE:
        return _openverse_image(str(identifier), size)
    raise HTTPException(422, "Banco de imágenes no admitido")


def import_asset(provider: str, identifier: int | str) -> tuple[bytes, str, str]:
    if provider == ARASAAC:
        value = int(identifier)
        return pictogram(value, 500), f"arasaac-{value}.png", credit_for(value)
    if provider == OPENVERSE:
        detail = _openverse_detail(str(identifier))
        credit = _openverse_credit(detail)
        for url in (detail.get("url"), detail.get("thumbnail")):
            if not url:
                continue
            try:
                data, _ = _download(str(url), MAX_BYTES)
                return data, f"openverse-{identifier}", credit
            except HTTPException as exc:
                if exc.status_code in (404, 413, 422, 502, 504):
                    continue
                raise
        raise HTTPException(502, "No se ha podido descargar la imagen")
    raise HTTPException(422, "Banco de imágenes no admitido")
