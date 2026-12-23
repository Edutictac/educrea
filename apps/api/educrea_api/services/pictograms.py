"""Strips of ARASAAC pictograms: two to four side by side tell an idea or a sequence that no single one shows."""
import io

from fastapi import HTTPException
from PIL import Image, ImageDraw, UnidentifiedImageError

MAX_PICTOGRAMS = 4
CELL = 360
GAP = 24
ARROW = 84
ARROW_COLOR = (55, 65, 81, 255)


def strip(images: list[bytes], arrows: bool = False) -> bytes:
    """One transparent PNG with the pictograms in reading order, optionally joined by arrows."""
    space = ARROW if arrows else GAP
    canvas = Image.new("RGBA", (len(images) * CELL + (len(images) - 1) * space, CELL), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    for index, data in enumerate(images):
        try:
            picture = Image.open(io.BytesIO(data)).convert("RGBA")
        except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError) as exc:
            raise HTTPException(502, "ARASAAC ha devuelto una imagen no válida") from exc
        picture.thumbnail((CELL, CELL), Image.Resampling.LANCZOS)
        left = index * (CELL + space)
        canvas.alpha_composite(picture, (left + (CELL - picture.width) // 2, (CELL - picture.height) // 2))
        if arrows and index:
            start, end, middle = left - space + 12, left - 12, CELL // 2
            draw.line((start, middle, end - 18, middle), fill=ARROW_COLOR, width=10)
            draw.polygon(((end, middle), (end - 28, middle - 20), (end - 28, middle + 20)), fill=ARROW_COLOR)
    buffer = io.BytesIO()
    canvas.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


def filename(ids: list[int]) -> str:
    return "tira-arasaac-" + "-".join(map(str, ids)) + ".png"


def credit(ids: list[int]) -> str:
    """The strip is an adaptation, so it keeps the same licence and says it was combined."""
    return (f"Pictogramas {', '.join(map(str, ids))} combinados. Autor: Sergio Palao. Origen: ARASAAC "
            "(https://arasaac.org). Licencia: CC BY-NC-SA 4.0. Propiedad: Gobierno de Aragón")
