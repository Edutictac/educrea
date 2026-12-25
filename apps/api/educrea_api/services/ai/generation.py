"""One generation with AI, whoever asks for it: the assistant, the first version, DUA, the sections or the illustrations.

`call` is the only place that reserves, calls the provider and settles; `Fallback` is the only one that decides whether
another free AI can help. Everything here yields (name, value) events and raises HTTPException: the routers turn them into
server-sent events or into a plain answer.
"""
import hashlib
import json
from contextlib import aclosing, contextmanager
from dataclasses import dataclass, field, replace
from uuid import UUID, uuid4

from fastapi import HTTPException
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from . import agent, engine, included, pricing, quotas
from . import proofread as proofreader
from .providers import registry
from .providers.base import ProviderError
from .routing import TaskContext, get_router
from .schemas import GenerateInput, PreferredModel

NO_FREE_AI = "Configura un proveedor gratuito y confirma un modelo antes de generar"


class GenerationError(HTTPException):
    """An error the web can explain better: which AI failed, why, and whether the teacher had chosen it."""

    def __init__(self, status_code: int, detail: str, retryable: bool = False, model: str = "", **details) -> None:
        super().__init__(status_code, detail)
        self.retryable = retryable  # another free AI could have helped
        self.model = model
        self.details = details


@dataclass(frozen=True)
class Target:
    provider: str
    model: str
    key: str = field(default="", repr=False)


@dataclass(frozen=True)
class Terms:
    """What is reserved before calling. The defaults are those of a free model."""
    maximum_cost: int = 0
    price: pricing.Price | None = None
    maximum_tokens: int = quotas.RESERVED_TOKENS


@dataclass
class Prepared:
    data: GenerateInput
    target: Target
    prompt: str
    snapshot: dict[str, dict]
    selected: set[str]
    passages: list[dict]
    terms: Terms = Terms()
    dua_target: str | None = None


# --- One call and the change of provider ---

class CallFailed(Exception):
    """A call that was sent and already settled as failed, with what had arrived."""

    def __init__(self, error: ProviderError | HTTPException, text: str, usage: dict) -> None:
        super().__init__(str(error))
        self.error, self.text, self.usage = error, text, usage

    @property
    def unusable(self) -> bool:
        """The answer arrived cut or invalid, as opposed to a failure of the service."""
        if isinstance(self.error, HTTPException):
            return self.error.status_code == 502
        return self.error.truncated


def _adapter(target: Target, gemini):
    return gemini if target.provider == "gemini" else registry.adapter(target.provider)


async def call(db: Session, user_id: UUID, target: Target, gemini, prompt: str, finish, *, terms: Terms = Terms(),
               streaming: bool = True):
    """Reserves, calls the provider, checks the answer with `finish(text, usage)` and settles, also when cancelled.

    Yields ("token", {"text"}) while it arrives and ("result", what finish returned). Our own limits raise HTTPException
    before sending anything; whatever fails afterwards raises CallFailed."""
    reservation = quotas.reserve(db, user_id, target.provider, target.model, terms.maximum_cost, terms.price,
                                 terms.maximum_tokens)
    parts: list[str] = []
    usage: dict = {}
    try:
        adapter = _adapter(target, gemini)
        if streaming:
            size = 0
            async for chunk in adapter.stream(target.key, target.model, prompt):
                if chunk.text:
                    parts.append(chunk.text)
                    size += len(chunk.text.encode())
                    if size > engine.MAX_RESPONSE_BYTES:
                        raise HTTPException(502, "El proveedor devolvió una propuesta demasiado grande")
                    yield "token", {"text": chunk.text}
                if chunk.usage:
                    usage = chunk.usage
        else:
            result = await adapter.generate(target.key, target.model, prompt)
            parts, usage = [result.text], result.usage
        value = finish("".join(parts), usage)
        quotas.reconcile(db, reservation, usage)
    except BaseException as exc:  # cancelled too: do not leave the teacher blocked
        db.rollback()
        quotas.reconcile(db, reservation, usage, failed=True)
        if isinstance(exc, (ProviderError, HTTPException)):
            raise CallFailed(exc, "".join(parts), usage) from exc
        raise
    yield "result", value


async def answer(events):
    """The result of `call` or `included.run` when nobody is watching the progress."""
    async with aclosing(events):
        async for name, value in events:
            if name == "result":
                return value


class Fallback:
    """Which AIs have already failed in this generation, and the next free one worth trying."""

    def __init__(self, db: Session, user_id: UUID) -> None:
        self.db, self.user_id = db, user_id
        self.providers: set[str] = set()
        self.models: set[tuple[str, str]] = set()

    @property
    def retrying(self) -> bool:
        return bool(self.providers or self.models)

    def can_help(self, exc: Exception, target: Target) -> bool:
        """Truncated or invalid drafts skip only that model; quota, saturation or communication failures skip the
        whole provider. Any other error would repeat itself."""
        if isinstance(exc, HTTPException):
            if exc.status_code != 502:
                return False
            self.models.add((target.provider, target.model))
            return True
        if exc.truncated:
            self.models.add((target.provider, target.model))
            return True
        if exc.status_code in (429, 500, 502, 503, 504):
            self.providers.add(target.provider)
            return True
        return False

    def next(self, target: Target) -> Target | None:
        found = registry.next_free(self.db, self.user_id, self.providers, self.models, prefer_provider=target.provider)
        self.db.rollback()
        return Target(*found) if found else None


def error_code(exc: Exception) -> str:
    if isinstance(exc, ProviderError):
        if exc.truncated:
            return "provider_truncated"
        if exc.status_code == 429:
            return "provider_quota"
        if exc.status_code in (503, 504):
            return "provider_busy"
        return "provider_error"
    if isinstance(exc, HTTPException) and exc.status_code == 502:
        return "provider_invalid"
    return "ai_error"


def message_of(exc: Exception) -> str:
    return str(exc.detail if isinstance(exc, HTTPException) else exc)


# --- What is going to be asked ---

def estimate_fingerprint(data: GenerateInput, prompt: str, price: pricing.Price) -> str:
    value = json.dumps({"provider": data.provider, "model": data.model, "prompt": prompt,
                        "input_rate": price.input_rate, "output_rate": price.output_rate},
                       ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(value.encode()).hexdigest()


def paid_terms(data: GenerateInput, prompt: str) -> Terms:
    if data.mode == "free":
        return Terms()
    price = pricing.price_for(data.provider, data.model)
    estimate = pricing.estimate(prompt, price)
    maximum = estimate["maximum_cost_microusd"]
    if (not data.paid_authorized or data.approved_max_cost_microusd != maximum or
            data.approved_estimate_fingerprint != estimate_fingerprint(data, prompt, price)):
        raise HTTPException(403, "Confirma la estimación actual antes de usar un modelo de pago")
    return Terms(maximum, price, estimate["max_input_tokens"] + estimate["max_output_tokens"])


async def prepare(db: Session, project_id: UUID, user_id: UUID, data: GenerateInput,
                  dua_target: str | None = None) -> Prepared:
    key, prompt, snapshot, selected, passages = await run_in_threadpool(engine.prepare, db, project_id, user_id, data)
    return Prepared(data, Target(data.provider, data.model, key), prompt, snapshot, selected, passages,
                    paid_terms(data, prompt), dua_target)


async def prepare_shortcut(db: Session, project_id: UUID, user_id: UUID, instruction: str, auto_apply: bool,
                           choice: PreferredModel | None, source_ids: list[UUID] | None = None,
                           dua_target: str | None = None) -> Prepared:
    """Request built by the backend for the teacher shortcuts (first version, DUA, illustrations) with the AI of the
    selector. «IA automática» may switch to the next free AI; an AI chosen explicitly is respected."""
    chosen = (choice.provider, choice.model) if choice else (None, None)
    available = registry.preferred_free(db, user_id, *chosen)
    if available is None:
        raise HTTPException(409, NO_FREE_AI)
    # The 4000-character limit for text typed in the assistant does not apply here: model_construct skips it and keeps
    # the other defaults.
    data = GenerateInput.model_construct(
        **{**GenerateInput.model_construct().model_dump(), "instruction": instruction, "provider": available[0],
           "model": available[1], "automatic": True, "auto_apply": auto_apply, "mode": "free",
           "source_ids": source_ids or [], "whole_sources": bool(source_ids), "allow_fallback": not all(chosen)})
    return await prepare(db, project_id, user_id, data, dua_target)


# --- Proposals with the teacher's own AI ---

async def _consult(db: Session, user_id: UUID, project_id: UUID, job: Prepared, gemini) -> tuple[Prepared, list[dict]]:
    """Optional step (free automatic mode): the model asks for capabilities, the backend runs the read-only ones and adds
    their results to the prompt. A failed consultation never blocks the generation."""
    tools = agent.tools_for_prompt()
    try:
        text = await answer(call(db, user_id, job.target, gemini, agent.consult_prompt(job.prompt, tools),
                                 lambda text, _usage: text, streaming=False))
    except CallFailed:
        return job, []
    calls = agent.parse_round(text)
    if not calls:
        return job, []
    addition, trace, selected = agent.execute(db, user_id, project_id, calls, tools, job.snapshot, job.selected)
    db.rollback()
    return replace(job, prompt=job.prompt + addition, selected=selected), trace


async def proposal_events(db: Session, project_id: UUID, user_id: UUID, job: Prepared, gemini, *, streaming: bool = True):
    """Consultation, generation with real stages, automatic switch to the next free AI when allowed, rescue of cut
    documents and the final proposal (applied when requested)."""
    data, target, trace = job.data, job.target, []
    if agent.should_consult(data, job.snapshot, job.selected):
        yield "status", {"stage": "consulting", "provider": target.provider, "model": target.model}
        job, trace = await _consult(db, user_id, project_id, job, gemini)
        if trace:
            yield "consulted", {"capabilities": trace}
    fallback = Fallback(db, user_id)
    while True:
        yield "status", {"stage": "generating", "provider": target.provider, "model": target.model,
                         "passages": len(job.passages), "retry": fallback.retrying}

        def save(text, usage):
            return engine.persist(db, project_id, user_id, target.model, text, usage, job.snapshot, job.selected,
                                  provider=target.provider, source_ids=data.source_ids, passages_used=job.passages,
                                  agent_trace=trace, dua_target=job.dua_target)
        proposal = None
        try:
            async with aclosing(call(db, user_id, target, gemini, job.prompt, save, terms=job.terms,
                                     streaming=streaming)) as events:
                async for name, value in events:
                    if name == "result":
                        proposal = value
                    else:
                        yield name, value
        except (CallFailed, HTTPException) as failure:
            exc = failure.error if isinstance(failure, CallFailed) else failure
            text = failure.text if isinstance(failure, CallFailed) else ""
            unusable = isinstance(failure, CallFailed) and failure.unusable
            if unusable and text and not job.dua_target:
                # Keep the long work for review instead of starting again elsewhere.
                rescued = engine.salvage(db, project_id, user_id, target.model, target.provider, text, job.snapshot,
                                         job.selected, failure.usage)
                if rescued is not None:
                    yield "proposal", rescued
                    return
            retryable = fallback.can_help(exc, target)
            alternative = (fallback.next(target) if data.mode == "free" and data.allow_fallback and retryable
                           and (not text or unusable) else None)
            if alternative is None:
                raise GenerationError(exc.status_code, message_of(exc), retryable, target.model,
                                      code=error_code(exc), provider=target.provider, explicit=not data.allow_fallback) from exc
            target = alternative
            continue
        yield "proposal", engine.apply_if_requested(db, project_id, proposal, data.auto_apply)
        return


# --- Proposals with IA EduCrea ---

def wants_included(db, user_id, choice=None) -> bool:
    # Explicit BYOK stays BYOK, even when the included service is paused.
    return (choice is not None and choice.provider == "educrea") or (
        (choice is None or not choice.provider) and included.get_settings().free_ai_enabled
        and included.access.status(db, user_id) == "invited")


def included_request(instruction, auto_apply, source_ids=None) -> GenerateInput:
    return GenerateInput.model_construct(instruction=instruction, provider="educrea", model="",
        mode="included", automatic=True, auto_apply=auto_apply, source_ids=source_ids or [],
        whole_sources=bool(source_ids))


async def _second_reading(db, user_id, brief, draft, request_id) -> str:
    """The draft as JSON, with the corrections of the second reading in its document or data file."""
    corrections = 0
    for change in draft.changes:
        change.content, count = await proofreader.review(db, user_id, brief, change.path, change.content, request_id)
        corrections += count
    draft.summary = (draft.summary[:940] + proofreader.note(brief, corrections)).strip()
    return draft.model_dump_json()


@contextmanager
def _paid_draft(db, draft, save):
    """The answer is already charged when its second reading starts: if that is cut off, the draft stays as a pending
    proposal instead of being lost."""
    original = draft.model_dump_json()
    try:
        yield
    except BaseException:
        db.rollback()
        save(original)
        raise


async def included_events(db: Session, project_id: UUID, user_id: UUID, data: GenerateInput, *,
                          dua_target: str | None = None, proofread: bool = False, streaming: bool = True):
    """Same context, structured output, ownership, proposal history and apply/undo as with the teacher's own AI."""
    try:
        _, prompt, snapshot, selected, passages = await run_in_threadpool(engine.prepare, db, project_id, user_id, data)
        brief = engine.read_brief(db, project_id)
        path = dua_target or (data.context_paths[0] if len(data.context_paths) == 1 else "")
        chosen = get_router().select(TaskContext.from_project(data.task_type, data.output_type, data.generator_type, path, brief))

        def save(content):
            return engine.persist(db, project_id, user_id, "", content, {}, snapshot, selected, provider="educrea",
                                  source_ids=data.source_ids, passages_used=passages, dua_target=dua_target)

        def finish(content, _usage):
            if not proofread:
                return save(content)
            draft = engine.parse_draft(content, "educrea")
            engine.check_draft(draft, snapshot, selected)  # an answer that cannot be saved must not be charged
            return draft
        request_id = uuid4()  # both readings count as one request in the teacher's limits
        async with aclosing(included.run(db, user_id, chosen, prompt, finish, task_type=data.task_type,
                                         streaming=streaming, request_id=request_id)) as events:
            async for name, value in events:
                if name != "result":
                    yield name, value
                    continue
                if proofread:
                    with _paid_draft(db, value, save):
                        yield "status", {"stage": "reviewing", "provider": "educrea"}
                        content = await _second_reading(db, user_id, brief, value, request_id)
                    value = save(content)
                yield "proposal", engine.apply_if_requested(db, project_id, value, data.auto_apply)
    except HTTPException as exc:
        raise GenerationError(exc.status_code, exc.detail, provider="educrea") from exc


# --- Short answers that are not proposals ---

async def short_answer(db: Session, user_id: UUID, gemini, prompt: str, parse, *, missing: str, exhausted: str):
    """What `parse(text, provider)` reads from an answer: IA EduCrea for invited accounts and, if it is paused or out of
    quota, the teacher's own free AIs one after another. `missing` and `exhausted` are the messages when there is no AI
    and when none could answer. Nothing is paid here."""
    available = registry.first_free(db, user_id)
    if wants_included(db, user_id):
        try:
            return await answer(included.run(db, user_id, get_router().select(TaskContext(task_type="planning")), prompt,
                                             lambda text, _usage: parse(text, "educrea"), task_type="planning",
                                             streaming=False))
        except HTTPException:
            if available is None:
                raise
    if available is None:
        raise HTTPException(409, missing)
    target, fallback = Target(*available), Fallback(db, user_id)
    while True:
        try:
            return await answer(call(db, user_id, target, gemini, prompt,
                                     lambda text, _usage: parse(text, target.provider), streaming=False))
        except CallFailed as failure:
            if not fallback.can_help(failure.error, target):
                raise HTTPException(failure.error.status_code, message_of(failure.error)) from None
            target = fallback.next(target)
            if target is None:
                if isinstance(failure.error, HTTPException):
                    raise failure.error from None
                raise HTTPException(502, exhausted) from None
