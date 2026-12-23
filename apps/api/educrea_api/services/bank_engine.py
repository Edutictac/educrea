"""Motor de bancos compartido (paquete `edutictac-banks`, copiado en `vendor/`) configurado para EduCrea.

La lógica de proveedores, la red segura (anti SSRF y DNS rebinding), el saneado de SVG y las firmas viven en el paquete.
Aquí solo se fijan los prefijos de URL de EduCrea y se traducen los errores a respuestas HTTP en castellano."""
from fastapi import HTTPException

from ..vendor.edutictac_banks import Banks, BankError

ENGINE = Banks(image_prefix="/api/image-banks", icon_media_type="image/png")

MESSAGES = {
    "bank_query": "Escribe qué quieres buscar (máximo 80 caracteres)",
    "bank_provider": "Banco no admitido",
    "bank_invalid_id": "Recurso no válido",
    "bank_not_found": "Recurso no encontrado en el banco",
    "bank_unavailable": "No se ha podido consultar el banco",
    "bank_timeout": "El banco ha tardado demasiado en responder",
    "bank_too_large": "El recurso del banco supera el tamaño permitido",
    "bank_invalid_image": "El banco no devolvió una imagen válida (PNG, JPEG o WebP)",
    "bank_rate_limited": "Demasiadas peticiones; espera un momento",
}


def http_error(error: BankError) -> HTTPException:
    return HTTPException(error.status, MESSAGES.get(error.code, "No se ha podido consultar el banco"))


def run(function, *args, **kwargs):
    """Llama al motor y convierte BankError en HTTPException."""
    try:
        return function(*args, **kwargs)
    except BankError as error:
        raise http_error(error) from error
