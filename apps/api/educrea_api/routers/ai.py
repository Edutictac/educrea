import json
from contextlib import aclosing
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import AiCredential, AiProposal, ProjectFile, Source, User
from ..models.entities import utcnow
from ..security import current_user, require_csrf
from ..services.ai import engine, generation, included, pricing, quotas, videos
from ..services.ai.credentials import encrypt_key, personal_credential
from ..services.ai.providers import registry
from ..services.ai.providers.gemini import GeminiProvider, get_gemini_provider
from ..services.ai.schemas import (BudgetInput, CredentialInput, DuaInput, FreeConfirmation, GenerateInput,
                                   PreferredModel, ProposalOut, ProposalSummaryOut, SectionsInput, WaitlistInput)
from ..services.ai.situation import SituationWriter
from ..services.projects import project_for_owner

router = APIRouter(tags=["ai"])


@router.get("/ai/included")
def included_status(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    user_id = user.id
    result = included.summary(db, user_id)
    # An unavailable optional media catalog must not hide the account's text quota.
    for name, load in (("images", included.image_status), ("videos", videos.quota_status)):
        try:
            result[name] = load(db, user_id)
        except HTTPException:
            result[name] = None
    return result


@router.get("/ai/included/notice")
def included_notice() -> dict | None:
    """Public: the landing page tells visitors where the included AI processes their requests."""
    return included.notice()


@router.get("/ai/included/history")
def included_history(user: User = Depends(current_user), db: Session = Depends(get_db)) -> list:
    return included.history(db, user.id)


@router.get("/ai/included/waitlist")
def waitlist_status(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return included.access.waitlist_status(db, user.id)


@router.post("/ai/included/waitlist")
def join_waitlist(data: WaitlistInput, user: User = Depends(require_csrf), db: Session = Depends(get_db)) -> dict:
    return included.access.join_waitlist(db, user.id, data.teaching_context, data.intended_use)


@router.get("/ai/quota")
def quota_status(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return quotas.summary(db, user.id)


@router.get("/ai/budget")
def budget_status(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return quotas.budget_summary(db, user.id)


@router.put("/ai/budget")
def update_budget(data: BudgetInput, user: User = Depends(require_csrf), db: Session = Depends(get_db)) -> dict:
    return quotas.set_budget(db, user.id, data.monthly_limit_microusd)


@router.get("/ai/providers")
def providers_status(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return {name: registry.status(db, user.id, name) for name in registry.PROVIDERS}


@router.get("/ai/providers/{provider_name}")
def provider_status(provider_name: str, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    if provider_name not in registry.PROVIDERS:
        raise HTTPException(404, "Proveedor no encontrado")
    return registry.status(db, user.id, provider_name)


@router.put("/ai/providers/{provider_name}/key", status_code=204)
def save_provider_key(provider_name: str, data: CredentialInput, user: User = Depends(require_csrf),
                      db: Session = Depends(get_db)) -> None:
    if user.is_guest:
        raise HTTPException(403, "Regístrate para guardar claves de API. Sin cuenta puedes usarlas de forma temporal.")
    if provider_name not in ("gemini", "openrouter", "groq", "mistral", "openai", "anthropic", "deepseek"):
        raise HTTPException(404, "Proveedor no encontrado")
    value = data.api_key.get_secret_value().strip()
    if len(value) < 10:
        raise HTTPException(422, "Clave no válida")
    credential = personal_credential(db, user.id, provider_name)
    if credential is None:
        db.add(AiCredential(user_id=user.id, provider=provider_name, ciphertext=encrypt_key(value),
                            free_confirmations={}))
    else:
        credential.ciphertext = encrypt_key(value)
        credential.free_confirmations = {}
    db.commit()


@router.post("/ai/providers/{provider_name}/free-models/{model:path}/confirm", status_code=204)
def confirm_provider_model(provider_name: str, model: str, data: FreeConfirmation,
                           user: User = Depends(require_csrf), db: Session = Depends(get_db)) -> None:
    if user.is_guest:
        raise HTTPException(403, "Regístrate para guardar claves de API. Sin cuenta puedes usarlas de forma temporal.")
    if provider_name not in ("gemini", "openrouter", "groq") or model not in registry.free_models(provider_name):
        raise HTTPException(403, "Modelo no autorizado en modo gratuito")
    credential = personal_credential(db, user.id, provider_name)
    if credential is None:
        raise HTTPException(409, "Configura tu clave antes de confirmar")
    credential.free_confirmations = {**credential.free_confirmations, model: utcnow().isoformat()}
    db.commit()


@router.delete("/ai/providers/{provider_name}/free-models/{model:path}/confirm", status_code=204)
def disable_provider_model(provider_name: str, model: str, user: User = Depends(require_csrf),
                           db: Session = Depends(get_db)) -> None:
    """Stop using a confirmed free model (e.g. the key now has billing): «IA automática» skips it from now on."""
    if user.is_guest:
        raise HTTPException(403, "Sin cuenta la confirmación es temporal: se desactiva en tu navegador.")
    credential = personal_credential(db, user.id, provider_name)
    if credential is None or model not in credential.free_confirmations:
        return  # idempotent: already disabled
    credential.free_confirmations = {k: v for k, v in credential.free_confirmations.items() if k != model}
    db.commit()


@router.delete("/ai/providers/{provider_name}/key", status_code=204)
def revoke_provider_key(provider_name: str, user: User = Depends(require_csrf),
                        db: Session = Depends(get_db)) -> None:
    if user.is_guest:
        raise HTTPException(403, "Regístrate para guardar claves de API. Sin cuenta puedes usarlas de forma temporal.")
    if provider_name not in ("gemini", "openrouter", "groq", "mistral", "openai", "anthropic", "deepseek"):
        raise HTTPException(404, "Proveedor no encontrado")
    credential = personal_credential(db, user.id, provider_name)
    if credential:
        db.delete(credential)
        db.commit()


@router.get("/projects/{project_id}/ai/proposals", response_model=list[ProposalSummaryOut])
def list_proposals(project_id: UUID, user: User = Depends(current_user),
                   db: Session = Depends(get_db)) -> list[AiProposal]:
    """Without the text of each file: thirty proposals may weigh several megabytes. The detail has it."""
    project_for_owner(db, project_id, user.id)
    return list(db.scalars(select(AiProposal).where(AiProposal.project_id == project_id,
                                                    AiProposal.user_id == user.id)
                           .order_by(AiProposal.created_at.desc()).limit(30)))


@router.get("/projects/{project_id}/ai/proposals/{proposal_id}", response_model=ProposalOut)
def get_proposal(project_id: UUID, proposal_id: UUID, user: User = Depends(current_user),
                 db: Session = Depends(get_db)) -> AiProposal:
    return engine.proposal_for_owner(db, project_id, proposal_id, user.id)


@router.post("/projects/{project_id}/ai/estimate")
def estimate_paid(project_id: UUID, data: GenerateInput, user: User = Depends(require_csrf),
                  db: Session = Depends(get_db)) -> dict:
    if data.mode != "paid":
        raise HTTPException(422, "La estimación requiere un modelo de pago")
    _, prompt, _, _, _ = engine.prepare(db, project_id, user.id, data)
    price = pricing.price_for(data.provider, data.model)
    return {"provider": data.provider, "model": data.model,
            **pricing.estimate(prompt, price), "fingerprint": generation.estimate_fingerprint(data, prompt, price)}


# --- Generation: the same events, as a stream (what the web uses) or waiting for the proposal ---

def _sse(name: str, value: dict) -> str:
    return f"event: {name}\ndata: {json.dumps(value, ensure_ascii=False)}\n\n"


def streaming(events) -> StreamingResponse:
    async def body():
        try:
            async with aclosing(events):
                async for name, value in events:
                    if name == "proposal":
                        value = ProposalOut.model_validate(value).model_dump(mode="json")
                    yield _sse(name, value)
        except HTTPException as exc:
            yield _sse("error", {"status_code": exc.status_code, "message": exc.detail, **getattr(exc, "details", {})})
    return StreamingResponse(body(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


async def _proposal(events) -> AiProposal:
    async with aclosing(events):
        async for name, value in events:
            if name == "proposal":
                return value


async def shortcut_events(db: Session, project_id: UUID, user_id: UUID, gemini, instruction: str, auto_apply: bool,
                          choice: PreferredModel | None, *, source_ids: list[UUID] | None = None,
                          dua_target: str | None = None, proofread: bool = False, stream: bool = True):
    """Teacher shortcuts: IA EduCrea when it corresponds, or the AI of the selector."""
    if generation.wants_included(db, user_id, choice):
        return generation.included_events(db, project_id, user_id,
                                          generation.included_request(instruction, auto_apply, source_ids),
                                          dua_target=dua_target, proofread=proofread, streaming=stream)
    job = await generation.prepare_shortcut(db, project_id, user_id, instruction, auto_apply, choice, source_ids, dua_target)
    return generation.proposal_events(db, project_id, user_id, job, gemini, streaming=stream)


async def _shortcut_proposal(events) -> AiProposal:
    try:
        return await _proposal(events)
    except generation.GenerationError as exc:
        if not (exc.retryable and exc.details.get("explicit")):
            raise
        label = engine.PROVIDER_LABELS.get(exc.details["provider"], exc.details["provider"])
        raise HTTPException(exc.status_code, f"{label} ({exc.model}) no ha podido responder ahora (saturada, sin cuota "
                            "o con una respuesta no válida). Elige otra IA o «IA automática» en el selector y "
                            "vuelve a intentarlo.") from exc


async def _assistant_events(db: Session, project_id: UUID, user_id: UUID, data: GenerateInput, gemini, stream: bool):
    if data.mode == "included":
        project_for_owner(db, project_id, user_id)
        return generation.included_events(db, project_id, user_id, data, streaming=stream)
    job = await generation.prepare(db, project_id, user_id, data)
    return generation.proposal_events(db, project_id, user_id, job, gemini, streaming=stream)


@router.post("/projects/{project_id}/ai/proposals", response_model=ProposalOut, status_code=201)
async def generate_proposal(project_id: UUID, data: GenerateInput,
                            user: User = Depends(require_csrf), db: Session = Depends(get_db),
                            provider: GeminiProvider = Depends(get_gemini_provider)) -> AiProposal:
    return await _proposal(await _assistant_events(db, project_id, user.id, data, provider, False))


@router.post("/projects/{project_id}/ai/proposals/stream")
async def stream_proposal(project_id: UUID, data: GenerateInput,
                          user: User = Depends(require_csrf), db: Session = Depends(get_db),
                          provider: GeminiProvider = Depends(get_gemini_provider)) -> StreamingResponse:
    return streaming(await _assistant_events(db, project_id, user.id, data, provider, True))


async def _first_version(db: Session, project_id: UUID, user_id: UUID, choice: PreferredModel | None, gemini, stream: bool):
    """Teacher mode shortcut: builds the instruction from activity.json and applies the first version."""
    project_for_owner(db, project_id, user_id)
    brief = engine.read_brief(db, project_id)
    if brief is None:
        raise HTTPException(409, "Guarda primero el encargo de la actividad (activity.json)")
    source_ids = list(db.scalars(select(Source.id).where(Source.project_id == project_id).order_by(Source.created_at)))
    instruction = engine.instruction_for(brief) + (engine.MATERIAL_INSTRUCTION if source_ids else "")
    return await shortcut_events(db, project_id, user_id, gemini, instruction, True, choice, source_ids=source_ids,
                                 proofread=True, stream=stream)


@router.post("/projects/{project_id}/ai/from-brief", response_model=ProposalOut, status_code=201)
async def generate_from_brief(project_id: UUID, choice: PreferredModel | None = None,
                              user: User = Depends(require_csrf), db: Session = Depends(get_db),
                              provider: GeminiProvider = Depends(get_gemini_provider)) -> AiProposal:
    return await _shortcut_proposal(await _first_version(db, project_id, user.id, choice, provider, False))


@router.post("/projects/{project_id}/ai/from-brief/stream")
async def stream_from_brief(project_id: UUID, choice: PreferredModel | None = None,
                            user: User = Depends(require_csrf), db: Session = Depends(get_db),
                            provider: GeminiProvider = Depends(get_gemini_provider)) -> StreamingResponse:
    return streaming(await _first_version(db, project_id, user.id, choice, provider, True))


async def _dua(db: Session, project_id: UUID, user_id: UUID, data: DuaInput, gemini, stream: bool):
    """Reviews one material with the UDL principles and proposes an adapted version plus a barrier/measure report.

    Teacher mode applies it (undoable); a report missing a principle, or one that leaves the material unchanged,
    always waits for review."""
    project_for_owner(db, project_id, user_id)
    if not (data.path.lower().endswith(engine.DUA_EXTENSIONS) or data.path == engine.template_service.DATA_PATH):
        raise HTTPException(422, "Solo se pueden adaptar actividades HTML o documentos Markdown")
    exists = db.scalar(select(ProjectFile.id).where(ProjectFile.project_id == project_id, ProjectFile.path == data.path))
    if exists is None:
        raise HTTPException(404, "Archivo no encontrado")
    language = str((engine.read_brief(db, project_id) or {}).get("language") or "") or None
    return await shortcut_events(db, project_id, user_id, gemini, engine.dua_instruction(data.path, data.needs, language),
                                 data.auto_apply, data, dua_target=data.path, stream=stream)


@router.post("/projects/{project_id}/ai/dua", response_model=ProposalOut, status_code=201)
async def adapt_dua(project_id: UUID, data: DuaInput, user: User = Depends(require_csrf),
                    db: Session = Depends(get_db),
                    provider: GeminiProvider = Depends(get_gemini_provider)) -> AiProposal:
    return await _shortcut_proposal(await _dua(db, project_id, user.id, data, provider, False))


@router.post("/projects/{project_id}/ai/dua/stream")
async def stream_dua(project_id: UUID, data: DuaInput, user: User = Depends(require_csrf),
                     db: Session = Depends(get_db),
                     provider: GeminiProvider = Depends(get_gemini_provider)) -> StreamingResponse:
    return streaming(await _dua(db, project_id, user.id, data, provider, True))


@router.post("/projects/{project_id}/ai/sections/stream")
async def stream_sections(project_id: UUID, data: SectionsInput, user: User = Depends(require_csrf),
                          db: Session = Depends(get_db),
                          provider: GeminiProvider = Depends(get_gemini_provider)) -> StreamingResponse:
    return streaming(SituationWriter(db, project_id, user.id, data, provider).events())


@router.post("/projects/{project_id}/ai/proposals/{proposal_id}/apply", response_model=ProposalOut)
def apply_proposal(project_id: UUID, proposal_id: UUID, user: User = Depends(require_csrf),
                   db: Session = Depends(get_db)) -> AiProposal:
    return engine.apply(db, project_id, proposal_id, user.id)


@router.post("/projects/{project_id}/ai/proposals/{proposal_id}/reject", response_model=ProposalOut)
def reject_proposal(project_id: UUID, proposal_id: UUID, user: User = Depends(require_csrf),
                    db: Session = Depends(get_db)) -> AiProposal:
    return engine.reject(db, project_id, proposal_id, user.id)


@router.post("/projects/{project_id}/ai/proposals/{proposal_id}/restore", response_model=ProposalOut)
def restore_proposal(project_id: UUID, proposal_id: UUID, user: User = Depends(require_csrf),
                     db: Session = Depends(get_db)) -> AiProposal:
    return engine.restore(db, project_id, proposal_id, user.id)
