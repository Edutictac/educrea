"""Free image banks searched and downloaded server-side.

The browser never contacts a provider: search, thumbnails and downloads go through this API, so the content security
policy keeps its current origins. Only PNG and JPEG are accepted; every download is checked by signature and size
before it reaches the project image library.

ARASAAC pictograms are CC BY-NC-SA 4.0 (attribution required, no commercial use). Openverse aggregates CC0, CC BY
and CC BY-SA images; Openverse results are filtered to those commercial-friendly licences and the attribution returned
by the provider is stored in the project credit.

Mulberry and iNaturalist come from the shared package `edutictac-banks` (`vendor/edutictac_banks`), which has its own
network defences and SVG sanitiser. Mulberry symbols are stored as PNG: the project library does not accept SVG.
"""

import html
import io
import re
import time
from typing import Literal
from urllib.parse import quote

import httpx
from fastapi import HTTPException
from PIL import Image

from ..vendor.edutictac_banks import INATURALIST, MULBERRY, Banks, net
from .bank_engine import ENGINE, run
from .pinned_http import pinned

ARASAAC = "arasaac"
OPENVERSE = "openverse"
WIKIMEDIA = "wikimedia"
MET = "met"
SHARED = (MULBERRY, INATURALIST)
Provider = Literal["arasaac", "mulberry", "wikimedia", "inaturalist", "met", "openverse"]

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

# Wikimedia Commons
WIKIMEDIA_API = "https://commons.wikimedia.org/w/api.php"
WIKIMEDIA_LICENSE = "Licencias libres de Wikimedia Commons"
WIKIMEDIA_LICENSE_URL = "https://commons.wikimedia.org/wiki/Commons:Licensing"
_wikimedia_cache: dict[str, tuple[float, dict]] = {}

# The Met
MET_API = "https://collectionapi.metmuseum.org/public/collection/v1"
MET_SEARCH_API = "https://collectionapi.metmuseum.org/public/collection/v1.1/search"
MET_LICENSE = "CC0 1.0 (dominio público)"
MET_LICENSE_URL = "https://creativecommons.org/publicdomain/zero/1.0/"
_met_cache: dict[str, tuple[float, dict]] = {}

MAX_BYTES = 2 * 1024 * 1024
MAX_PROXY_BYTES = 4 * 1024 * 1024
MAX_REDIRECTS = 3
MAX_PIXELS = 40_000_000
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
        {"id": MULBERRY, "name": "Mulberry",
         "description": "Pictogramas que complementan los de ARASAAC y permiten uso comercial",
         "license": "CC BY-SA 4.0", "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
         "commercial_use": True, "requires_key": False},
        {"id": INATURALIST, "name": "iNaturalist",
         "description": "Fotografías de animales, plantas y hongos, por su nombre común",
         "license": "CC0, CC BY y CC BY-SA", "license_url": "https://www.inaturalist.org/pages/terms",
         "commercial_use": True, "requires_key": False},
        {"id": OPENVERSE, "name": "Openverse",
         "description": "Fotos e ilustraciones con licencias Creative Commons",
         "license": OPENVERSE_LICENSE, "license_url": OPENVERSE_LICENSE_URL, "commercial_use": True,
         "requires_key": False},
        {"id": WIKIMEDIA, "name": "Wikimedia Commons",
         "description": "Fotografías, ilustraciones y patrimonio con licencias libres",
         "license": WIKIMEDIA_LICENSE, "license_url": WIKIMEDIA_LICENSE_URL, "commercial_use": True,
         "requires_key": False},
        {"id": MET, "name": "The Met",
         "description": "Obras de arte en dominio público del Metropolitan Museum of Art",
         "license": MET_LICENSE, "license_url": MET_LICENSE_URL, "commercial_use": True,
         "requires_key": False},
    ]


def _symbol_png(identifier: str, size: int) -> bytes:
    svg, _ = run(ENGINE.image, MULBERRY, identifier, 500)  # already sanitised by the package
    import cairosvg  # only needed to rasterise

    try:
        return cairosvg.svg2png(bytestring=svg, output_height=size, unsafe=False)
    except Exception as exc:  # malformed SVG
        raise HTTPException(502, "No se ha podido convertir el pictograma a PNG") from exc


def search(query: str, language_code: str = "es", provider: str = ARASAAC) -> dict:
    if provider in SHARED:
        return run(ENGINE.search, provider, query, language_code)
    if provider == ARASAAC:
        return _search_arasaac(query, language_code)
    if provider == OPENVERSE:
        return _search_openverse(query, language_code)
    if provider == WIKIMEDIA:
        return _search_wikimedia(query, language_code)
    if provider == MET:
        return _search_met(query, language_code)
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
        "topics": Banks.arasaac_topics(row),  # tells the senses of a word apart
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
        raise HTTPException(502, f"El banco de imágenes respondió {response.status_code}")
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
        raise HTTPException(502, f"El banco de imágenes respondió {response.status_code}")
    try:
        data = response.json()
    except ValueError as exc:
        raise HTTPException(502, "Openverse devolvió una respuesta ilegible") from exc
    if not isinstance(data, dict):
        raise HTTPException(502, "Openverse devolvió una respuesta inesperada")
    _cache_openverse(data)
    return data


def _fetch(url: str, max_bytes: int) -> bytes:
    """The address of an image comes from the bank's answer, so every hop must be https and public."""
    with openverse_client() as http:
        for _hop in range(MAX_REDIRECTS + 1):
            url, address = run(net.check_url, url)
            with http.stream("GET", **pinned(url, address)) as response:
                if response.status_code in (301, 302, 303, 307, 308) and response.headers.get("location"):
                    url = str(httpx.URL(url).join(response.headers["location"]))
                    continue
                if response.status_code == 404:
                    raise HTTPException(404, "Imagen no encontrada")
                if response.status_code >= 300:
                    raise HTTPException(502, f"El banco de imágenes respondió {response.status_code}")
                chunks: list[bytes] = []
                total = 0
                for chunk in response.iter_bytes():
                    total += len(chunk)
                    if total > max_bytes:
                        raise HTTPException(413, "La imagen del banco supera el tamaño permitido")
                    chunks.append(chunk)
                return b"".join(chunks)
    raise HTTPException(502, "No se ha podido descargar la imagen")


def _from_webp(data: bytes) -> tuple[bytes, str]:
    """Openverse serves its thumbnails as WebP whatever it is asked for; the library and the exports use PNG or JPEG."""
    try:
        with Image.open(io.BytesIO(data), formats=["WEBP"]) as picture:
            if picture.width * picture.height > MAX_PIXELS:
                raise HTTPException(413, "La imagen del banco supera el tamaño permitido")
            output = io.BytesIO()
            if picture.has_transparency_data:
                picture.convert("RGBA").save(output, "PNG", optimize=True)
                return output.getvalue(), "image/png"
            picture.convert("RGB").save(output, "JPEG", quality=88, optimize=True)
            return output.getvalue(), "image/jpeg"
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise HTTPException(422, "La imagen no es PNG o JPEG") from exc


def _download(url: str, max_bytes: int = MAX_BYTES) -> tuple[bytes, str]:
    try:
        data = _fetch(url, max_bytes)
    except httpx.TimeoutException as exc:
        raise HTTPException(504, "La imagen ha tardado demasiado en descargarse") from exc
    except httpx.RequestError as exc:
        raise HTTPException(502, "No se ha podido descargar la imagen") from exc
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return data, "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return data, "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        data, media_type = _from_webp(data)
        if len(data) > max_bytes:
            raise HTTPException(413, "La imagen del banco supera el tamaño permitido")
        return data, media_type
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


def _remember(cache: dict[str, tuple[float, dict]], key: str, row: dict) -> None:
    now = time.monotonic()
    expired = [name for name, (when, _) in cache.items() if now - when > OPENVERSE_CACHE_SECONDS]
    for name in expired:
        cache.pop(name, None)
    if len(cache) >= OPENVERSE_CACHE_MAX:
        oldest = min(cache, key=lambda name: cache[name][0])
        cache.pop(oldest, None)
    cache[key] = (now, row)


def _recall(cache: dict[str, tuple[float, dict]], key: str) -> dict | None:
    cached = cache.get(key)
    if cached is None:
        return None
    when, row = cached
    if time.monotonic() - when > OPENVERSE_CACHE_SECONDS:
        cache.pop(key, None)
        return None
    return row


def _plain(value) -> str:
    text = html.unescape(re.sub(r"<[^>]+>", " ", str(value or "")))
    return re.sub(r"\s+", " ", text).strip()


def _wikimedia_get(params: dict) -> dict:
    try:
        with openverse_client() as http:
            response = http.get(WIKIMEDIA_API, params=params, headers={"Accept": "application/json"})
    except httpx.TimeoutException as exc:
        raise HTTPException(504, "Wikimedia Commons ha tardado demasiado en responder") from exc
    except httpx.RequestError as exc:
        raise HTTPException(502, "No se ha podido consultar Wikimedia Commons") from exc
    if response.status_code == 404:
        raise HTTPException(404, "Imagen no encontrada")
    if response.status_code >= 400:
        raise HTTPException(502, f"Wikimedia Commons respondió {response.status_code}")
    try:
        data = response.json()
    except ValueError as exc:
        raise HTTPException(502, "Wikimedia Commons devolvió una respuesta ilegible") from exc
    if not isinstance(data, dict):
        raise HTTPException(502, "Wikimedia Commons devolvió una respuesta inesperada")
    return data


def _wikimedia_meta(info: dict, name: str) -> str:
    value = (info.get("extmetadata") or {}).get(name)
    return _plain(value.get("value")) if isinstance(value, dict) else _plain(value)


def _wikimedia_credit(info: dict) -> str:
    artist = _wikimedia_meta(info, "Artist") or "Wikimedia Commons"
    licence = _wikimedia_meta(info, "LicenseShortName") or "Licencia libre"
    return f"{artist} · {licence} · Wikimedia Commons"[:300]


def _wikimedia_item(page: dict, fallback: str) -> dict | None:
    pageid = page.get("pageid")
    info = (page.get("imageinfo") or [{}])[0]
    mime = str(info.get("mime") or "").lower()
    if not pageid or mime not in ("image/jpeg", "image/png"):
        return None
    url, thumb = info.get("url"), info.get("thumburl")
    if not url and not thumb:
        return None
    licence = _wikimedia_meta(info, "LicenseShortName") or "Licencia libre"
    if re.search(r"\b(?:nc|nd)\b|non[- ]commercial|no derivatives", licence, re.I):
        return None
    title = _plain(page.get("title") or fallback).removeprefix("File:") or fallback
    _remember(_wikimedia_cache, str(pageid), info)
    return {
        "provider": WIKIMEDIA, "id": pageid, "title": title[:200], "keywords": [title[:80]],
        "thumbnail_url": f"/api/image-banks/{WIKIMEDIA}/{pageid}/thumbnail",
        "content_url": f"/api/image-banks/{WIKIMEDIA}/{pageid}/content",
        "license": licence, "license_url": _wikimedia_meta(info, "LicenseUrl") or WIKIMEDIA_LICENSE_URL,
        "source_url": info.get("descriptionurl") or f"https://commons.wikimedia.org/wiki/{page.get('title', '')}",
        "credit": _wikimedia_credit(info), "media_type": mime,
    }


def _search_wikimedia(query: str, language_code: str) -> dict:
    text = _query(query)
    data = _wikimedia_get({
        "action": "query", "format": "json", "generator": "search",
        "gsrsearch": f"{text} filetype:bitmap", "gsrnamespace": 6, "gsrlimit": 20,
        "prop": "imageinfo", "iiprop": "url|mime|size|extmetadata", "iiurlwidth": 300,
    })
    pages = (data.get("query") or {}).get("pages") or {}
    items = [item for page in pages.values() if isinstance(page, dict)
             if (item := _wikimedia_item(page, text)) is not None]
    return {"provider": WIKIMEDIA, "license": WIKIMEDIA_LICENSE, "license_url": WIKIMEDIA_LICENSE_URL,
            "commercial_use": True, "items": items}


def _wikimedia_detail(identifier: str) -> dict:
    try:
        pageid = int(identifier)
    except (TypeError, ValueError) as exc:
        raise HTTPException(422, "Imagen no válida") from exc
    cached = _recall(_wikimedia_cache, str(pageid))
    if cached is not None:
        return cached
    data = _wikimedia_get({
        "action": "query", "format": "json", "pageids": pageid, "prop": "imageinfo",
        "iiprop": "url|mime|size|extmetadata", "iiurlwidth": 500,
    })
    pages = (data.get("query") or {}).get("pages") or {}
    page = pages.get(str(pageid)) or next(iter(pages.values()), {})
    info = (page.get("imageinfo") or [{}])[0]
    if not info:
        raise HTTPException(404, "Imagen no encontrada")
    _remember(_wikimedia_cache, str(pageid), info)
    return info


def _wikimedia_image(identifier: str, size: int) -> tuple[bytes, str]:
    info = _wikimedia_detail(identifier)
    urls = [info.get("thumburl")] if size <= 300 else [info.get("url"), info.get("thumburl")]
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


def _met_get(url: str, params: dict | None = None) -> dict:
    try:
        with openverse_client() as http:
            response = http.get(url, params=params, headers={"Accept": "application/json"})
    except httpx.TimeoutException as exc:
        raise HTTPException(504, "The Met ha tardado demasiado en responder") from exc
    except httpx.RequestError as exc:
        raise HTTPException(502, "No se ha podido consultar The Met") from exc
    if response.status_code == 404:
        raise HTTPException(404, "Obra no encontrada")
    if response.status_code >= 400:
        raise HTTPException(502, f"The Met respondió {response.status_code}")
    try:
        data = response.json()
    except ValueError as exc:
        raise HTTPException(502, "The Met devolvió una respuesta ilegible") from exc
    if not isinstance(data, dict):
        raise HTTPException(502, "The Met devolvió una respuesta inesperada")
    return data


def _met_credit(obj: dict) -> str:
    artist = _plain(obj.get("artistDisplayName")) or "The Metropolitan Museum of Art"
    date = _plain(obj.get("objectDate"))
    return (f"{artist} · {MET_LICENSE} · The Met" + (f" · {date}" if date else ""))[:300]


def _met_item(obj: dict) -> dict | None:
    if not obj.get("isPublicDomain") or not (obj.get("primaryImage") or obj.get("primaryImageSmall")):
        return None
    identifier = obj.get("objectID")
    if not identifier:
        return None
    title = _plain(obj.get("title")) or "Obra del Metropolitan"
    keywords = [value for value in (_plain(obj.get("objectDate")), _plain(obj.get("medium")),
                                    _plain(obj.get("department"))) if value]
    _remember(_met_cache, str(identifier), obj)
    return {
        "provider": MET, "id": identifier, "title": title[:200], "keywords": keywords[:8],
        "thumbnail_url": f"/api/image-banks/{MET}/{identifier}/thumbnail",
        "content_url": f"/api/image-banks/{MET}/{identifier}/content",
        "license": MET_LICENSE, "license_url": MET_LICENSE_URL,
        "source_url": obj.get("objectURL") or "https://www.metmuseum.org/art/collection",
        "credit": _met_credit(obj), "media_type": "image/jpeg",
    }


def _search_met(query: str, language_code: str) -> dict:
    text = _query(query)
    data = _met_get(MET_SEARCH_API, {"q": text, "hasImages": "true", "limit": 12})
    identifiers = data.get("objectIDs") or []
    items: list[dict] = []
    for identifier in identifiers[:12]:
        try:
            obj = _met_detail(str(identifier))
        except HTTPException:
            continue
        item = _met_item(obj)
        if item is not None:
            items.append(item)
        if len(items) >= 8:
            break
    return {"provider": MET, "license": MET_LICENSE, "license_url": MET_LICENSE_URL,
            "commercial_use": True, "items": items}


def _met_detail(identifier: str) -> dict:
    try:
        object_id = int(identifier)
    except (TypeError, ValueError) as exc:
        raise HTTPException(422, "Obra no válida") from exc
    cached = _recall(_met_cache, str(object_id))
    if cached is not None:
        return cached
    obj = _met_get(f"{MET_API}/objects/{object_id}")
    if not obj.get("objectID"):
        raise HTTPException(404, "Obra no encontrada")
    _remember(_met_cache, str(object_id), obj)
    return obj


def _met_image(identifier: str, size: int) -> tuple[bytes, str]:
    obj = _met_detail(identifier)
    urls = [obj.get("primaryImageSmall")] if size <= 300 else [obj.get("primaryImage"), obj.get("primaryImageSmall")]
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
    if provider == MULBERRY:
        return _symbol_png(str(identifier), 300 if size <= 300 else 512), "image/png"
    if provider == INATURALIST:
        return run(ENGINE.image, provider, str(identifier), size)
    if provider == ARASAAC:
        try:
            value = int(identifier)
        except (TypeError, ValueError) as exc:
            raise HTTPException(422, "Pictograma no válido") from exc
        return pictogram(value, size), "image/png"
    if provider == OPENVERSE:
        return _openverse_image(str(identifier), size)
    if provider == WIKIMEDIA:
        return _wikimedia_image(str(identifier), size)
    if provider == MET:
        return _met_image(str(identifier), size)
    raise HTTPException(422, "Banco de imágenes no admitido")


def import_asset(provider: str, identifier: int | str) -> tuple[bytes, str, str]:
    if provider == MULBERRY:
        return _symbol_png(str(identifier), 512), f"mulberry-{identifier}.png", run(ENGINE.credit_of, provider, identifier)
    if provider == INATURALIST:
        data, _, credit, _ = run(ENGINE.import_asset, provider, identifier)
        return data, f"inaturalist-{identifier}", credit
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
    if provider == WIKIMEDIA:
        info = _wikimedia_detail(str(identifier))
        credit = _wikimedia_credit(info)
        for url in (info.get("url"), info.get("thumburl")):
            if not url:
                continue
            try:
                data, _ = _download(str(url), MAX_BYTES)
                return data, f"wikimedia-{identifier}", credit
            except HTTPException as exc:
                if exc.status_code in (404, 413, 422, 502, 504):
                    continue
                raise
        raise HTTPException(502, "No se ha podido descargar la imagen")
    if provider == MET:
        obj = _met_detail(str(identifier))
        credit = _met_credit(obj)
        for url in (obj.get("primaryImage"), obj.get("primaryImageSmall")):
            if not url:
                continue
            try:
                data, _ = _download(str(url), MAX_BYTES)
                return data, f"met-{identifier}", credit
            except HTTPException as exc:
                if exc.status_code in (404, 413, 422, 502, 504):
                    continue
                raise
        raise HTTPException(502, "No se ha podido descargar la imagen")
    raise HTTPException(422, "Banco de imágenes no admitido")
