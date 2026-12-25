from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import ProjectAsset, ProjectFile, User
from ..security import require_csrf
from ..services.ai import engine, generation, illustrations, included
from ..services.ai.providers import registry
from ..services.ai.providers.gemini import GeminiProvider, get_gemini_provider
from ..services.ai.schemas import PreferredModel
from ..services.ai.routing import TaskContext, get_router
from ..services.projects import project_for_owner
from .ai import shortcut_events, streaming

router = APIRouter(tags=["illustrations"])


class IllustrationRequest(BaseModel):
    count: int = Field(ge=1, le=illustrations.MAX_ILLUSTRATIONS)
    style: illustrations.Style = "plana"
    # «Ilustrar este recurso»: describe the images from the current content too, not only the brief.
    from_content: bool = False
    model_config = ConfigDict(extra="forbid")


class PlacementInput(PreferredModel):
    paths: list[str] = Field(min_length=1, max_length=illustrations.MAX_ILLUSTRATIONS)


def _brief(db: Session, project_id: UUID) -> dict:
    brief = engine.read_brief(db, project_id)
    if not brief:
        raise HTTPException(409, "El proyecto no tiene encargo (activity.json)")
    return brief


@router.post("/projects/{project_id}/ai/illustrations/prompts")
async def illustration_prompts(project_id: UUID, data: IllustrationRequest, user: User = Depends(require_csrf),
                               db: Session = Depends(get_db),
                               provider: GeminiProvider = Depends(get_gemini_provider)) -> list[dict]:
    """Free text AI (automatic mode, with fallback) writes the image descriptions; nothing is paid here."""
    user_id = user.id
    project_for_owner(db, project_id, user_id)
    brief = _brief(db, project_id)
    content = ""
    if data.from_content:
        path = illustrations.main_path(brief)
        stored = db.scalar(select(ProjectFile.content).where(ProjectFile.project_id == project_id,
                                                             ProjectFile.path == path))
        content = illustrations.readable(stored or "", path)
    prompt = illustrations.instruction(brief, data.count, content)

    def finish(provider_name: str):
        return lambda text, _usage: illustrations.parse(text, provider_name, data.count, data.style)
    available = registry.first_free(db, user_id)
    if generation.wants_included(db, user_id):
        # Invited accounts: IA EduCrea writes the descriptions (as the rest of the text); if it is paused or out of
        # quota, the teacher's own free AI takes over when there is one.
        try:
            chosen = get_router().select(TaskContext(task_type="planning"))
            return await generation.answer(included.run(db, user_id, chosen, prompt, finish("educrea"),
                                                        task_type="planning", streaming=False))
        except HTTPException:
            if available is None:
                raise
    if available is None:
        raise HTTPException(409, "Configura una IA gratuita para que pueda describir las ilustraciones")
    target = generation.Target(*available)
    fallback = generation.Fallback(db, user_id)
    while True:
        try:
            return await generation.answer(generation.call(db, user_id, target, provider, prompt, finish(target.provider),
                                                           streaming=False))
        except generation.CallFailed as failure:
            if not fallback.can_help(failure.error, target):
                raise HTTPException(failure.error.status_code, generation.message_of(failure.error)) from None
            target = fallback.next(target)
            if target is None:
                if isinstance(failure.error, HTTPException):
                    raise failure.error from None
                raise HTTPException(502, "Ninguna IA gratuita ha podido describir las ilustraciones ahora. "
                                         "Vuelve a intentarlo en unos minutos.") from None


@router.post("/projects/{project_id}/ai/illustrations/place/stream")
async def place_illustrations(project_id: UUID, data: PlacementInput, user: User = Depends(require_csrf),
                              db: Session = Depends(get_db),
                              provider: GeminiProvider = Depends(get_gemini_provider)) -> StreamingResponse:
    """Teacher shortcut: a proposal (applied, with history and «Deshacer») that inserts the new images."""
    project_for_owner(db, project_id, user.id)
    brief = _brief(db, project_id)
    if not illustrations.can_illustrate(brief):
        raise HTTPException(409, "Este tipo de recurso no admite ilustraciones")
    wanted = list(dict.fromkeys(data.paths))
    found = {asset.path: asset.alt for asset in db.scalars(
        select(ProjectAsset).where(ProjectAsset.project_id == project_id, ProjectAsset.path.in_(wanted)))}
    if set(found) != set(wanted):
        raise HTTPException(422, "Alguna imagen no está en la biblioteca del proyecto")
    instruction = illustrations.placement_instruction(brief, [{"path": path, "alt": found[path]} for path in wanted])
    choice = PreferredModel(provider=data.provider, model=data.model)
    return streaming(await shortcut_events(db, project_id, user.id, provider, instruction, True, choice))
