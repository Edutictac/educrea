from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response

from ..models import User
from ..security import current_user, user_without_connection
from ..services import image_banks

router = APIRouter(prefix="/image-banks", tags=["image-banks"])

HEADERS = {"X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'; sandbox",
           "Cache-Control": "private, max-age=86400", "Content-Disposition": "inline"}


@router.get("")
def providers(user: User = Depends(current_user)) -> dict:
    return {"providers": image_banks.providers()}


@router.get("/{provider}/search")
def search(provider: image_banks.Provider, q: str = Query(min_length=1, max_length=80),
           language: str = Query(default="es", max_length=2), user: User = Depends(user_without_connection)) -> dict:
    return image_banks.search(q, language, provider)


@router.get("/{provider}/{identifier}/thumbnail")
def thumbnail(provider: image_banks.Provider, identifier: str,
              user: User = Depends(user_without_connection)) -> Response:
    data, media_type = image_banks.image(provider, identifier, 300)
    return Response(data, media_type=media_type, headers=HEADERS)


@router.get("/{provider}/{identifier}/content")
def content(provider: image_banks.Provider, identifier: str,
            user: User = Depends(user_without_connection)) -> Response:
    data, media_type = image_banks.image(provider, identifier, 500)
    return Response(data, media_type=media_type, headers=HEADERS)
