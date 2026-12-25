"""Free image banks searched and downloaded server-side.

The browser never contacts a provider: search, thumbnails and downloads go through this API, so the content security
policy keeps its current origins. Providers, licence filters, credits and the network defences live in the shared package
`edutictac-banks` (`vendor/edutictac_banks`); this module lists the banks EduCrea offers and turns what they return into
something the project library accepts: PNG or JPEG of up to 2 MB.

ARASAAC pictograms are CC BY-NC-SA 4.0 (attribution required, no commercial use). Openverse results are filtered to CC0,
CC BY and CC BY-SA.
"""
import io
from typing import Literal

from fastapi import HTTPException
from PIL import Image

from ..vendor.edutictac_banks import ARASAAC, INATURALIST, MET, MULBERRY, OPENVERSE, WIKIMEDIA
from .assets import MAX_IMAGE_BYTES
from .bank_engine import ENGINE, run

Provider = Literal["arasaac", "mulberry", "wikimedia", "inaturalist", "met", "openverse"]
DESCRIPTIONS = {
    ARASAAC: "Pictogramas del portal aragonés de comunicación aumentativa y alternativa",
    MULBERRY: "Pictogramas que complementan los de ARASAAC y permiten uso comercial",
    WIKIMEDIA: "Fotografías, ilustraciones y patrimonio con licencias libres",
    INATURALIST: "Fotografías de animales, plantas y hongos, por su nombre común",
    MET: "Obras de arte en dominio público del Metropolitan Museum of Art",
    OPENVERSE: "Fotos e ilustraciones con licencias Creative Commons",
}
MAX_PIXELS = 40_000_000


def _check(provider: str) -> None:
    if provider not in DESCRIPTIONS:  # the package knows more banks than the ones offered here
        raise HTTPException(422, "Banco de imágenes no admitido")


def providers() -> list[dict]:
    known = {entry["id"]: entry for entry in ENGINE.providers()}
    return [{"id": identifier, "description": description, "requires_key": False,
             **{key: known[identifier][key] for key in ("name", "license", "license_url", "commercial_use")}}
            for identifier, description in DESCRIPTIONS.items()]


def search(query: str, language_code: str = "es", provider: str = ARASAAC) -> dict:
    _check(provider)
    return run(ENGINE.search, provider, query, language_code)


def _symbol_png(identifier: str, size: int) -> bytes:
    svg, _ = run(ENGINE.image, MULBERRY, identifier, 500)  # already sanitised by the package
    import cairosvg  # only needed to rasterise

    try:
        return cairosvg.svg2png(bytestring=svg, output_height=size, unsafe=False)
    except Exception as exc:  # malformed SVG
        raise HTTPException(502, "No se ha podido convertir el pictograma a PNG") from exc


def image(provider: str, identifier: int | str, size: int = 500) -> tuple[bytes, str]:
    """Bytes and type of the thumbnail (size ≤ 300) or of the full image, to be shown in the browser."""
    _check(provider)
    if provider == MULBERRY:
        return _symbol_png(str(identifier), 300 if size <= 300 else 512), "image/png"
    return run(ENGINE.image, provider, str(identifier), size)


def _from_webp(data: bytes) -> bytes:
    """Some banks serve WebP; the library and the exports use PNG or JPEG."""
    try:
        with Image.open(io.BytesIO(data), formats=["WEBP"]) as picture:
            if picture.width * picture.height > MAX_PIXELS:
                raise HTTPException(413, "La imagen del banco supera el tamaño permitido")
            output = io.BytesIO()
            if picture.has_transparency_data:
                picture.convert("RGBA").save(output, "PNG", optimize=True)
            else:
                picture.convert("RGB").save(output, "JPEG", quality=88, optimize=True)
            return output.getvalue()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise HTTPException(422, "La imagen del banco no es válida") from exc


def _for_library(provider: str, identifier: str) -> bytes:
    """The original, or its reduced version when the original is too large or unreadable for the project library."""
    problem = HTTPException(502, "No se ha podido descargar la imagen")
    for size in (500, 300):
        data, media_type = image(provider, identifier, size)
        try:
            data = _from_webp(data) if media_type == "image/webp" else data
        except HTTPException as exc:
            problem = exc
            continue
        if len(data) <= MAX_IMAGE_BYTES:
            return data
        problem = HTTPException(413, "La imagen del banco supera el tamaño permitido")
    raise problem


def import_asset(provider: str, identifier: int | str) -> tuple[bytes, str, str]:
    """Bytes, suggested file name and credit for the project library."""
    data = _for_library(provider, str(identifier))
    return data, f"{provider}-{identifier}", run(ENGINE.credit_of, provider, identifier)
