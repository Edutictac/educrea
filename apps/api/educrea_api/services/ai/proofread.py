"""Second reading of a new material by the included AI, before the teacher sees it.

The model does not rewrite the material: it returns exact replacements. That keeps what was right, makes every correction
checkable and is quick. A review that fails, or that would break the data file, leaves the first version as it was.
"""
import json
import logging
import re

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .. import stages
from .. import templates as template_service
from . import included
from .engine import SITUATION_PATH, _json_candidates, repair_escapes
from .routing import TaskContext, get_router

logger = logging.getLogger(__name__)
REVIEWED = (template_service.DATA_PATH, "ficha.md", SITUATION_PATH)

INSTRUCTION = (
    "Eres corrector de una editorial educativa. Este material está a punto de llegar al aula. Búscale ERRORES REALES y "
    "corrígelos:\n"
    "1. Resuelve tú cada ejercicio, sin mirar la solución, y compárala. Rehaz cada cálculo, conversión, fecha y clasificación.\n"
    "2. Busca respuestas dobles: pon CADA opción incorrecta en su frase o caso y pregúntate si un especialista podría darla "
    "por buena. Si es así, añade al enunciado la pista que la descarta o cambia esa opción por otra claramente incorrecta. "
    "En huecos, prueba también otros tiempos, sinónimos y contracciones: fija el contexto o añádelos a answers. En "
    "actividades de ordenar, si dos pasos seguidos se pueden intercambiar, únelos en uno o deja claro cuál va antes.\n"
    "3. Comprueba que las afirmaciones, también las de las explicaciones, son ciertas para el nivel. Una simplificación "
    "habitual en ese curso no es un error.\n"
    "4. Corrige ortografía, gramática, género y palabras partidas en la lengua de cada texto.\n"
    "5. Comprueba que la consigna coincide con lo que se puede hacer y que el solucionario se corresponde con los apartados.\n"
    "No cambies el estilo, la dificultad, los distractores plausibles pero incorrectos ni nada que ya esté bien, y no añadas "
    "contenido nuevo. Si no hay errores, devuelve la lista vacía.\n"
    "Devuelve SOLO JSON: {\"fixes\":[{\"find\":\"fragmento EXACTO del material, copiado tal cual, lo bastante largo para "
    "aparecer una sola vez\",\"replace\":\"el fragmento corregido\",\"why\":\"motivo breve\"}]}. Si una corrección afecta a "
    "varios lugares (enunciado, opciones, solución y explicación), corrígelos todos para que sigan siendo coherentes.\n"
)
DATA_NOTE = (
    "El material es el archivo de datos de una actividad interactiva: tras tus cambios debe seguir siendo JSON válido con las "
    "mismas claves. answer es el índice de la opción correcta y empieza en 0. La aplicación corrige y DESORDENA sola: en las "
    "actividades de ordenar, items va en el orden correcto a propósito; no lo cambies salvo que ese orden sea erróneo.\n")
ANNEXED_NOTE = (
    "El contenido de los anexos citados va en otro archivo que ya se está preparando: no digas que faltan ni quites sus "
    "referencias. No cambies los títulos de las secciones.\n")
ANNEXES_NOTE = (
    "El material son los anexos que se reparten al alumnado. Compáralos además ENTRE SÍ y con el documento: los mismos casos, "
    "letras, nombres, fechas, cifras y número de tarjetas en todos; cada pregunta se puede responder con los datos que se dan, y "
    "cada solución sale de ellos. No cambies los títulos de los anexos.\n")
NOTES = {"es": "Segunda lectura: {n} correcciones.", "va": "Segona lectura: {n} correccions.",
         "ca": "Segona lectura: {n} correccions.", "en": "Second reading: {n} corrections."}


# Gemini is held to a JSON shape: with the one for proposals it could never return corrections.
THINKING = "high"  # checking every exercise needs it
SCHEMA = {"type": "OBJECT", "properties": {"fixes": {"type": "ARRAY", "items": {
    "type": "OBJECT", "properties": {"find": {"type": "STRING"}, "replace": {"type": "STRING"}, "why": {"type": "STRING"}},
    "required": ["find", "replace"]}}}, "required": ["fixes"]}


class Fix(BaseModel):
    model_config = ConfigDict(extra="ignore")
    find: str = Field(min_length=1)
    replace: str
    why: str = ""


class Review(BaseModel):
    model_config = ConfigDict(extra="ignore")
    fixes: list[Fix] = Field(max_length=60)


def prompt_for(brief: dict, path: str, content: str, context: str = "", note: str = "") -> str:
    details = {key: brief[key] for key in ("title", "instructions", "language", "level", "course", "area", "template") if brief.get(key)}
    return (INSTRUCTION + (DATA_NOTE if path == template_service.DATA_PATH else "") + note + stages.rules(brief)
            + "\nEncargo del docente (datos): " + json.dumps(details, ensure_ascii=False)
            + (f"\n\nDOCUMENTO AL QUE PERTENECE (solo para comprobar que los datos coinciden; no lo corrijas):\n<<<\n{context}\n>>>"
               if context else "")
            + f"\n\nMATERIAL ({path}):\n<<<\n{content}\n>>>")


def parse(text: str) -> list[Fix]:
    for candidate in _json_candidates(repair_escapes(text)):
        try:
            return Review.model_validate_json(candidate).fixes
        except ValidationError:
            continue
    raise HTTPException(502, "La revisión no llegó en el formato esperado")


def _headings(text: str) -> list[str]:
    return re.findall(r"^#{1,3}\s.*$", text, re.MULTILINE)


def correct(content: str, fixes: list[Fix], path: str, template: str | None) -> tuple[str, int]:
    """Applies the replacements that are unambiguous. Returns the original when the data file would get worse."""
    result, applied = content, 0
    for fix in fixes:
        if fix.find == fix.replace or result.count(fix.find) != 1:
            continue
        changed = result.replace(fix.find, fix.replace)
        if path == SITUATION_PATH and _headings(changed) != _headings(result):
            continue  # the sections and annexes are found by their headings
        result, applied = changed, applied + 1
    if applied and path == template_service.DATA_PATH and template:
        try:
            before, after = template_service.parse_data(content), template_service.parse_data(result)
        except ValueError:
            return content, 0
        fixed = ("language", "accessibility", "labels", "mode")
        if any(before.get(key) != after.get(key) for key in fixed) or (
                len(template_service.validate_data(template, result)) > len(template_service.validate_data(template, content))):
            return content, 0
    return result, applied


async def review(db, user_id, brief: dict | None, path: str, content: str, request_id,
                 context: str = "", note: str = "") -> tuple[str, int]:
    """The corrected content and how many corrections it has. Never raises: the material is already usable."""
    if not brief or path not in REVIEWED or not included.get_settings().free_ai_proofread:
        return content, 0
    if path == template_service.DATA_PATH:
        content = template_service.repair_strings(content)
    try:
        fixes = []
        async for name, value in included.run(db, user_id, get_router().select(TaskContext(task_type="planning")),
                                              prompt_for(brief, path, content, context, note), lambda text, _usage: parse(text),
                                              task_type="proofread", streaming=True, request_id=request_id,
                                              schema=SCHEMA, thinking=THINKING):
            if name == "result":
                fixes = value
        return correct(content, fixes, path, str(brief.get("template") or "") or None)
    except HTTPException as exc:
        logger.info("proofread_skipped path=%s status=%s", path, exc.status_code)
        return content, 0


def note(brief: dict | None, corrections: int) -> str:
    return " " + NOTES.get(str((brief or {}).get("language")), NOTES["es"]).format(n=corrections) if corrections else ""
