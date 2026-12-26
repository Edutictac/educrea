"""A learning situation written (or developed) one section at a time and saved as a single proposal."""
import json
from contextlib import aclosing
from uuid import UUID, uuid4

from fastapi import HTTPException
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...models import ProjectFile, Source
from .. import assets as asset_service
from .. import sources as source_service
from ..project_files import MAX_FILES
from ..projects import project_for_owner
from . import engine, included
from . import proofread as proofreader
from . import sections as text_of
from .generation import (NO_FREE_AI, CallFailed, Fallback, GenerationError, Target, call, error_code, message_of,
                         wants_included)
from .providers import registry
from .routing import TaskContext, get_router
from .schemas import SectionsInput

ATTEMPTS = 3
PASSAGE_BUDGET = 30_000
MATERIALS = "Materiales y recursos"
EMPTY_GROUNDING = {"mode": "template", "kind": "situacion", "sources": [], "passages_used": [], "citations": [],
                   "verified": 0, "unverified": 0, "not_covered": []}


class SituationWriter:
    """Checks the request when it is created (HTTPException) and writes in `events`, which yields (name, value)."""

    def __init__(self, db: Session, project_id: UUID, user_id: UUID, data: SectionsInput, gemini) -> None:
        self.db, self.project_id, self.user_id, self.data, self.gemini = db, project_id, user_id, data, gemini
        project = project_for_owner(db, project_id, user_id)
        self.brief = engine.read_brief(db, project_id) or {}
        if engine.brief_kind(self.brief) != "situacion":
            raise HTTPException(409, "La redacción por secciones es para situaciones de aprendizaje")
        if any(name not in engine.SITUATION_SECTIONS for name in data.sections):
            raise HTTPException(422, "Sección desconocida")
        self.targets = [name for name in engine.SITUATION_SECTIONS if not data.sections or name in data.sections]
        self.institutional = wants_included(db, user_id, data)
        self.explicit = self.institutional or bool(data.provider and data.model)
        available = (("educrea", "", "") if self.institutional else
                     registry.preferred_free(db, user_id, data.provider, data.model))
        if available is None:
            raise HTTPException(409, NO_FREE_AI)
        self.target = Target(*available)
        self.fallback = Fallback(db, user_id)
        files = db.scalars(select(ProjectFile).where(ProjectFile.project_id == project_id))
        self.snapshot = {row.path: {"content": row.content, "version": row.version} for row in files}
        if engine.SITUATION_PATH not in self.snapshot and len(self.snapshot) >= MAX_FILES:
            raise HTTPException(409, "La propuesta supera el límite de archivos")
        self.images = asset_service.for_prompt(asset_service.metadata_for(db, project_id))
        self.source_ids = list(db.scalars(select(Source.id).where(Source.project_id == project_id).order_by(Source.created_at)))
        self.language = self.brief.get("language") if self.brief.get("language") in ("es", "ca", "va", "en") else "es"
        self.local = text_of.titles(self.language)
        self.title = str(self.brief.get("title") or project.title)
        self.preamble, self.parts = text_of.split(self.snapshot.get(engine.SITUATION_PATH, {}).get("content", ""))
        # Only the included AI writes the handouts: a free key would need two more long answers.
        self.with_annexes = self.institutional and MATERIALS in self.targets
        self.total = len(self.targets) + self.with_annexes
        self.request_id = uuid4()  # all the sections count as one request in the teacher's limits
        self.citations: list[dict] = []
        self.not_covered: list[str] = []
        self.used: dict[str, dict] = {}
        self.failed: list[str] = []
        self.rescued: list[str] = []
        self.annexes: dict[int, str] = {}
        self.pending_annexes: list[int] = []
        self.written = 0
        self.done: set[str] = set()
        self.stopped = ""  # why the writing ended early
        self.saving = False
        db.rollback()

    async def events(self):
        try:
            async with aclosing(self._write()) as events:
                async for event in events:
                    yield event
        except BaseException:
            self._keep_paid()
            raise

    def _keep_paid(self) -> None:
        """Every section of the included AI is charged when it arrives: if the writing is cut off, what there is stays as
        a pending proposal instead of being lost."""
        if not self.institutional or not self.written or self.saving:
            return
        self.db.rollback()
        self.stopped = self.stopped or "se ha cancelado o se ha cortado la conexión"
        self.failed += [self.local[name] for name in self.targets
                        if name not in self.done and self.local[name] not in self.failed]
        if self.annexes:
            self.parts[MATERIALS] = text_of.join_annexes(self.parts.get(MATERIALS, ""), self.annexes, self.language)
        try:
            self._save(self._document(), 0)
        except HTTPException:  # the project may be gone: the reason of the cut matters more
            self.db.rollback()

    async def _write(self):
        for index, section in enumerate(self.targets, 1):
            async with aclosing(self._section(index, section)) as events:
                async for event in events:
                    yield event
            if self.stopped:
                self.failed += [self.local[name] for name in self.targets[index:]]
                break
        if not self.written:
            raise GenerationError(502, "No se ha podido redactar ninguna sección. Vuelve a intentarlo o elige otra IA.",
                                  code="provider_error", provider=self.target.provider)
        if self.with_annexes and not self.stopped:
            async with aclosing(self._annexes()) as events:
                async for event in events:
                    yield event
        document, corrections = self._document(), 0
        if self.institutional and not self.stopped and not self.data.sections:
            yield "status", {"stage": "reviewing", "provider": self.target.provider}
            document, corrections = await self._review(document, note=proofreader.ANNEXED_NOTE if self.annexes else "")
        if self.annexes:
            yield "status", {"stage": "reviewing", "provider": self.target.provider}
            self.preamble, self.parts = text_of.split(document)
            text, count = await self._review("\n\n".join(self.annexes[number] for number in sorted(self.annexes)),
                                             context=text_of.annex_context(self.parts, self.language),
                                             note=proofreader.ANNEXES_NOTE)
            corrections += count
            self.parts[MATERIALS] = text_of.join_annexes(self.parts[MATERIALS],
                                                         text_of.annex_parts(text, self.language), self.language)
            document = self._document()
        yield "proposal", engine.apply_if_requested(self.db, self.project_id, self._save(document, corrections),
                                                    self.data.auto_apply)

    def _document(self) -> str:
        return text_of.join(self.title, self.preamble, self.parts, self.language)

    def _review(self, text: str, **options):
        return proofreader.review(self.db, self.user_id, {**self.brief, "title": self.title}, engine.SITUATION_PATH, text,
                                  self.request_id, **options)

    async def _passages(self, query: str) -> list[dict] | None:
        if not self.source_ids:
            return None
        # Searching a long source takes a second of processor: outside the event loop, everybody else goes on.
        return await run_in_threadpool(source_service.retrieve, self.db, self.project_id, self.source_ids, query,
                                       budget=PASSAGE_BUDGET, whole_if_fits=True)

    def _cite(self, draft, passages: list[dict] | None) -> None:
        self.citations += [citation.model_dump() for citation in draft.citations]
        self._use(passages)

    def _use(self, passages: list[dict] | None) -> None:
        for passage in passages or []:
            self.used.setdefault(passage["chunk_id"],
                                 {key: passage[key] for key in ("label", "source", "page", "heading")})

    def _ask(self, prompt: str, finish):
        if not self.institutional:
            return call(self.db, self.user_id, self.target, self.gemini, prompt, finish)
        return included.run(self.db, self.user_id, get_router().select(TaskContext(task_type="planning")), prompt, finish,
                            task_type="planning", request_id=self.request_id)

    # --- Sections ---

    async def _section(self, index: int, section: str):
        """Writes one section into `parts`, or notes it as failed. Raises when nothing at all could be written."""
        name = self.local[section]
        passages = await self._passages(" ".join([section, self.title, str(self.brief.get("area") or ""),
                                                  str(self.brief.get("challenge") or ""), self.data.request]))
        prompt = text_of.section_prompt(self.brief, section, self._document(), passages, self.data.request,
                                        images=self.images or None, annexes=self.institutional)
        self.db.rollback()

        def finish(text, _usage):
            draft = engine.parse_draft(text, self.target.provider)
            content = text_of.clean(draft.changes[0].content, name)
            if len(content) < text_of.MIN_SECTION_CHARS:
                raise HTTPException(502, "La sección llegó vacía")
            return content, draft
        for attempt in range(ATTEMPTS):
            yield "status", {"stage": "generating", "provider": self.target.provider, "model": self.target.model,
                             "passages": len(passages or []), "retry": self.fallback.retrying,
                             "section": name, "index": index, "total": self.total}
            try:
                if self.institutional and len(prompt.encode()) + 512 > included.get_settings().free_ai_max_context_tokens:
                    raise HTTPException(413, "El contexto supera el límite de IA EduCrea.")
                async with aclosing(self._ask(prompt, finish)) as events:
                    async for event, value in events:
                        if event == "token":
                            yield event, value
                        elif event == "result":
                            self.parts[section], draft = value
                            self._cite(draft, passages)
                            self.not_covered += draft.not_covered
            except (CallFailed, HTTPException) as failure:
                self.db.rollback()
                if not self._rescue(failure, section, passages):
                    if self._try_again(failure, attempt):
                        continue
                    self.failed.append(name)
                    return
            self.written += 1
            self.done.add(section)
            yield "section", {"index": index, "total": self.total, "section": name, "chars": len(self.parts[section])}
            return
        self.failed.append(name)

    def _rescue(self, failure: Exception, section: str, passages: list[dict] | None) -> bool:
        """An answer that arrived cut still brings most of the section."""
        text = failure.text if isinstance(failure, CallFailed) else ""
        salvaged = engine.salvage_document(text, "seccion.md") if text else None
        if not salvaged:
            return False
        self.parts[section] = text_of.clean(salvaged, self.local[section])
        self.rescued.append(self.local[section])
        self._use(passages)
        return True

    def _try_again(self, failure: Exception, attempt: int) -> bool:
        """Whether to ask again, with `target` already changed if needed. Without another AI to turn to, it stops the
        writing: what is already written becomes a proposal pending review."""
        exc = failure.error if isinstance(failure, CallFailed) else failure
        limited = not isinstance(failure, CallFailed) and not self.institutional  # our own limit: nothing was sent
        retryable = self.fallback.can_help(exc, self.target)
        if retryable and not self.explicit and not limited:
            alternative = self.fallback.next(self.target)
            if alternative is not None:
                self.target = alternative
                return True
        if self.institutional and attempt == 0 and exc.status_code == 502:
            return True  # an unreadable answer is usually a one-off: do not lose the document for it
        if self.institutional or limited or (self.explicit and retryable):
            if not self.written:
                raise GenerationError(exc.status_code, message_of(exc), code=error_code(exc),
                                      provider=self.target.provider, explicit=True) from exc
            self.stopped = message_of(exc)
        return False

    # --- Handouts ---

    async def _annexes(self):
        """The handouts the sessions name. What is missing after the first answer is asked for once more."""
        context = text_of.annex_context(self.parts, self.language)
        self.pending_annexes = text_of.announced(context, self.language)[:text_of.MAX_ANNEXES]

        def finish(text, _usage):
            draft = engine.parse_draft(text, "educrea")
            found = text_of.annex_parts(draft.changes[0].content, self.language)
            if not found:
                raise HTTPException(502, "Los anexos llegaron vacíos.")
            return found, draft
        for retry in (False, True):
            if not self.pending_annexes:
                break
            yield "status", {"stage": "generating", "provider": self.target.provider, "retry": retry, "index": self.total,
                             "total": self.total, "section": text_of.ANNEX_TITLE[self.language]}
            passages = await self._passages(f"{self.title} {context[:1000]}")
            prompt = text_of.annex_prompt(self.brief, self.parts, self.pending_annexes, passages)
            self.db.rollback()
            try:
                async with aclosing(self._ask(prompt, finish)) as events:
                    async for event, value in events:
                        if event == "token":
                            yield event, value
                        elif event == "result":
                            found, draft = value
                            self.annexes.update({n: text for n, text in found.items() if n in self.pending_annexes})
                            self._cite(draft, passages)
            except HTTPException as exc:
                self.db.rollback()
                if exc.status_code != 502:
                    break
            self.pending_annexes = [number for number in self.pending_annexes if number not in self.annexes]

    # --- The proposal ---

    def _save(self, document: str, corrections: int):
        self.saving = True
        names = ", ".join(self.local[section] for section in self.targets)
        draft = json.dumps({"summary": f"Redactada por secciones ({self.written} de {len(self.targets)}): {names}."[:940]
                            + proofreader.note(self.brief, corrections),
                            "changes": [{"path": engine.SITUATION_PATH, "content": document}],
                            "citations": self.citations[:40], "not_covered": self.not_covered[:20]}, ensure_ascii=False)
        proposal = engine.persist(self.db, self.project_id, self.user_id, self.target.model, draft, {}, self.snapshot,
                                  {engine.SITUATION_PATH}, provider=self.target.provider,
                                  source_ids=self.source_ids or None, passages_used=list(self.used.values()))
        problems = []
        if self.stopped:
            problems.append("la redacción se ha detenido: " + self.stopped)
        if self.failed:
            problems.append("no se han podido redactar: " + ", ".join(self.failed) + " (se conserva el texto anterior)")
        if self.pending_annexes:
            problems.append("no se han podido redactar los anexos: " + ", ".join(map(str, self.pending_annexes)))
        if self.rescued:
            problems.append("respuesta cortada en: " + ", ".join(self.rescued) + " (revisa su final)")
        if problems:
            grounding = dict(proposal.grounding or EMPTY_GROUNDING)
            grounding.update(template_problems=[*grounding.get("template_problems", []), *problems], supported=False,
                             salvaged=bool(self.rescued))
            proposal.grounding = grounding
            self.db.commit()
            self.db.refresh(proposal)
        return proposal
