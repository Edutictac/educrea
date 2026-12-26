"""Reference sources: extraction (sandboxed), structure-aware chunking, BM25 retrieval and quote verification.

Only the extracted text is stored (never the original file). Extraction of untrusted PDFs/DOCX runs inside the same
bubblewrap sandbox as the document converter: no network, read-only system, private temp dir, time and size limits.
Retrieval is lexical (BM25 with accent folding and light stemming for Spanish/Catalan), so it needs no external
embedding service and works the same on SQLite and PostgreSQL.
"""

import math
import re
import shutil
import subprocess
import tempfile
import threading
import time
import unicodedata
from collections import Counter
from pathlib import Path
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Source, SourceChunk
from ..models.entities import utcnow
from .converter import _sandbox

MAX_UPLOAD_BYTES = 25 * 1024 * 1024
MAX_TEXT_CHARS = 3_000_000
MAX_SOURCES = 5
CHUNK_TARGET = 1400
CHUNK_MAX = 2000
RETRIEVAL_BUDGET = 60_000
MAX_RETRIEVED = 40
WHOLE_MAX_CHUNKS = 80
MIN_QUOTE_CHARS = 15
PANDOC_FORMATS = {".docx": "docx", ".odt": "odt", ".epub": "epub", ".html": "html", ".htm": "html", ".rtf": "rtf"}
PLAIN = {".md", ".txt"}
ALLOWED = {".pdf", *PANDOC_FORMATS, *PLAIN}

STOPWORDS = frozenset("""
de la el en y a los las del se que por con para un una al lo como mas pero sus le ya o fue este si porque esta son
entre cuando muy sin sobre tambien me hasta hay donde quien desde todo nos durante todos uno les ni contra otros ese
eso ante ellos e esto mi antes algunos que unos yo otro otras otra el tanto esa estos mucho quienes nada muchos cual
poco ella estar estas algunas algo nosotros es son ser han has ha
i els les dels amb per una uns unes al del es son que com mes pero seus seu seva seves ja o va aquest aquesta aquests
aquestes entre quan molt sense sobre tambe fins hi on qui des tot ens durant tots un uns altres aquest eixe eixa
the and of to in a is that for with as on are be this it from or by an at was were which their has have not
but they you we can will would should there what when who how all any our your its been more most such only
""".split())


def norm(text: str) -> str:
    folded = unicodedata.normalize("NFD", text.lower().replace("·", ""))
    return "".join(c for c in folded if not unicodedata.combining(c))


def tokens(text: str) -> list[str]:
    return [word[:6] for word in re.findall(r"[a-z0-9]+", norm(text)) if len(word) > 1 and word not in STOPWORDS]


# ---------------------------------------------------------------- extraction

# A small file can unpack into gigabytes: memory (bytes) and written files are capped for every tool. Pandoc's runtime
# reserves far more address space than it uses, so its limit is the one of its own heap.
MAX_TOOL_MEMORY = 1024**3
MAX_TOOL_FILE = 64 * 1024 * 1024
PANDOC_HEAP = ["+RTS", "-M1g", "-RTS"]
_slots = threading.BoundedSemaphore(2)
SLOT_SECONDS = 10


def _limited(command: list[str]) -> list[str]:
    if command[0] == "pandoc":
        return ["prlimit", f"--fsize={MAX_TOOL_FILE}", "pandoc", *PANDOC_HEAP, *command[1:]]
    # One thread: with a busy processor Tesseract's threads wait for each other and a page takes minutes, not seconds.
    return ["env", "OMP_THREAD_LIMIT=1", "prlimit", f"--fsize={MAX_TOOL_FILE}", f"--as={MAX_TOOL_MEMORY}", *command]


def _run(workdir: Path, command: list[str], timeout: int) -> None:
    try:
        done = subprocess.run(_sandbox(workdir, _limited(command)), capture_output=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(504, "La extracción del texto ha tardado demasiado") from exc
    if done.returncode != 0:
        raise HTTPException(422, "No se ha podido leer el documento. ¿Está dañado o protegido con contraseña?")


def extract(filename: str, data: bytes) -> list[tuple[int | None, str]]:
    """Returns [(page or None, text)]."""
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED:
        raise HTTPException(422, "Formato no admitido. Usa PDF, DOCX, ODT, EPUB, HTML, Markdown o TXT")
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "El archivo supera los 25 MB")
    if ext in PLAIN:
        return [(None, data.decode("utf-8", errors="replace"))]
    needed = "pdftotext" if ext == ".pdf" else "pandoc"
    if not (shutil.which(needed) and shutil.which("bwrap")):
        raise HTTPException(503, "El conversor de documentos no está disponible en este servidor")
    if not _slots.acquire(timeout=SLOT_SECONDS):
        raise HTTPException(429, "Hay demasiadas conversiones en curso. Inténtalo de nuevo en unos segundos")
    try:
        text = _converted_text(ext, data)
    finally:
        _slots.release()
    if ext == ".pdf":
        pages = [(number, page) for number, page in enumerate(text.split("\f"), 1) if page.strip()]
        if not pages or sum(len(p) for _, p in pages) / max(len(text.split("\f")), 1) < 100:
            return ocr_pdf(data)
        return pages
    return [(None, text)]


def _converted_text(ext: str, data: bytes) -> str:
    with tempfile.TemporaryDirectory(prefix="educrea-source-") as tmp:
        workdir = Path(tmp)
        (workdir / f"input{ext}").write_bytes(data)
        if ext == ".pdf":
            _run(workdir, ["pdftotext", "-enc", "UTF-8", "input.pdf", "output.txt"], 180)
        else:
            _run(workdir, ["pandoc", "--sandbox", "-f", PANDOC_FORMATS[ext], "-t", "markdown-header_attributes-link_attributes-bracketed_spans-fenced_divs-native_divs", "--wrap=none",
                           "-o", "output.txt", f"input{ext}"], 120)
        output = workdir / "output.txt"
        if not output.is_file() or output.stat().st_size > MAX_TEXT_CHARS * 4:
            raise HTTPException(413, "El documento contiene demasiado texto")
        return output.read_text(encoding="utf-8", errors="replace")


OCR_MAX_PAGES = 40
OCR_LANGUAGES = "spa+cat+eng"
OCR_PAGE_TIMEOUT = 60
OCR_TOTAL_SECONDS = 300
_ocr_slots = threading.BoundedSemaphore(1)  # OCR is CPU heavy: one document at a time per server process


def ocr_available() -> bool:
    return all(shutil.which(tool) for tool in ("pdftoppm", "tesseract", "bwrap"))


def ocr_pdf(data: bytes) -> list[tuple[int | None, str]]:
    """Scanned PDF: render each page to an image and read it with Tesseract, inside the same sandbox."""
    if not ocr_available():
        raise HTTPException(422, "El PDF parece escaneado (casi no tiene texto) y este servidor no tiene OCR")
    if not _ocr_slots.acquire(blocking=False):
        raise HTTPException(429, "Ya se está leyendo otro documento escaneado. Inténtalo de nuevo en unos minutos")
    try:
        with tempfile.TemporaryDirectory(prefix="educrea-ocr-") as tmp:
            workdir = Path(tmp)
            (workdir / "input.pdf").write_bytes(data)
            _run(workdir, ["pdftoppm", "-r", "200", "-gray", "-png", "-l", str(OCR_MAX_PAGES), "input.pdf", "page"], 180)
            images = sorted(workdir.glob("page-*.png"), key=lambda path: int(path.stem.rsplit("-", 1)[1]))
            deadline = time.monotonic() + OCR_TOTAL_SECONDS
            pages: list[tuple[int | None, str]] = []
            for image in images:
                if time.monotonic() > deadline:
                    raise HTTPException(504, "El OCR ha tardado demasiado. Prueba con un PDF de menos páginas")
                number = int(image.stem.rsplit("-", 1)[1])
                _run(workdir, ["tesseract", image.name, f"ocr-{number}", "-l", OCR_LANGUAGES], OCR_PAGE_TIMEOUT)
                image.unlink()
                result = workdir / f"ocr-{number}.txt"
                text = result.read_text(encoding="utf-8", errors="replace") if result.is_file() else ""
                if text.strip():
                    pages.append((number, text))
    finally:
        _ocr_slots.release()
    if sum(len(text.strip()) for _, text in pages) < 100:
        raise HTTPException(422, "No se ha podido reconocer texto en el PDF escaneado")
    return pages


# ------------------------------------------------------------------ chunking

HEADING_WORDS = re.compile(
    r"^(art[ií]culo|cap[ií]tulo|t[ií]tulo|anexo|[aàá]rea|materia|mat[eè]ria|bloque|saberes|competencia|criterios|curso|"
    r"ciclo|nivel|disposici[oó]n|secci[oó]n|unidad)\b", re.I)
NUMBERED = re.compile(r"^\d+(\.\d+)*[.)]?\s+\S")


def is_heading(line: str) -> str | None:
    text = line.strip()
    if not text or len(text) > 110:
        return None
    if text.startswith("#"):
        return text.lstrip("# ").strip() or None
    if HEADING_WORDS.match(text) and not text.endswith((",", ";")):
        return text
    if text.isupper() and len(text) >= 4 and not text.endswith("."):
        return text
    if NUMBERED.match(text) and len(text) <= 90 and not text.endswith((".", ",", ";")):
        return text
    return None


def _split_long(paragraph: str) -> list[str]:
    if len(paragraph) <= CHUNK_MAX:
        return [paragraph]
    pieces, current = [], ""
    for sentence in re.split(r"(?<=[.!?;:])\s+", paragraph):
        while len(sentence) > CHUNK_MAX:  # pathological: no punctuation
            pieces.append(sentence[:CHUNK_MAX])
            sentence = sentence[CHUNK_MAX:]
        if current and len(current) + len(sentence) + 1 > CHUNK_TARGET:
            pieces.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current:
        pieces.append(current)
    return pieces


ATTRIBUTES = re.compile(r"\s*\{[#.][^{}]{0,80}\}")
MD_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")


def breadcrumb(stack: dict[int, str]) -> str:
    path = " › ".join(stack[level] for level in sorted(stack))
    return path if len(path) <= 300 else "…" + path[-299:]


def chunk_pages(pages: list[tuple[int | None, str]]) -> list[dict]:
    """Heading-aware chunks of about CHUNK_TARGET characters; a new heading always starts a new chunk."""
    chunks: list[dict] = []
    stack: dict[int, str] = {}
    heading = ""
    state = {"lines": [], "size": 0, "heading": "", "page": None, "body": False}

    def flush() -> None:
        body = "\n".join(state["lines"]).strip()
        if body:
            chunks.append({"heading": state["heading"][:300], "page": state["page"], "text": body})
        state.update(lines=[], size=0, body=False)

    def add(text: str, page: int | None, is_body: bool) -> None:
        if not state["lines"]:
            state["heading"], state["page"] = heading, page
        state["lines"].append(text)
        state["size"] += len(text)
        state["body"] = state["body"] or is_body

    for page, text in pages:
        for block in re.split(r"\n\s*\n", text):
            paragraph = ATTRIBUTES.sub("", " ".join(block.split()))
            if not paragraph:
                continue
            title = is_heading(paragraph)
            if title:
                if state["body"]:
                    flush()
                marked = MD_HEADING.match(paragraph)
                level = len(marked.group(1)) if marked else 3  # heuristic headings (PDF) share one level
                stack = {lvl: text for lvl, text in stack.items() if lvl < level}
                stack[level] = title[:120]
                heading = breadcrumb(stack)
                add(paragraph, page, False)
                continue
            for piece in _split_long(paragraph):
                if state["body"] and state["size"] + len(piece) > CHUNK_TARGET:
                    flush()
                add(piece, page, True)
    flush()
    return chunks


def checked_size(pages: list[tuple[int | None, str]]) -> int:
    total = sum(len(text) for _, text in pages)
    if total > MAX_TEXT_CHARS:
        raise HTTPException(413, "El documento contiene demasiado texto (máximo unos 3 millones de caracteres)")
    return total


def ingest(db: Session, project_id: UUID, title: str, filename: str, pages: list[tuple[int | None, str]],
           url: str | None = None) -> Source:
    total = checked_size(pages)
    chunks = chunk_pages(pages)
    if not chunks:
        raise HTTPException(422, "El documento no contiene texto utilizable")
    source = Source(project_id=project_id, title=title[:200], filename=filename[:200],
                    kind=Path(filename).suffix.lower().lstrip(".")[:10], pages=max((p or 0) for p, _ in pages),
                    chars=total, chunk_count=len(chunks), url=url, fetched_at=utcnow() if url else None)
    db.add(source)
    db.flush()
    db.add_all(SourceChunk(source_id=source.id, project_id=project_id, ordinal=index, heading=chunk["heading"],
                           page=chunk["page"], text=chunk["text"]) for index, chunk in enumerate(chunks))
    db.commit()
    db.refresh(source)
    return source


def reingest(db: Session, source: Source) -> Source:
    """Re-downloads a URL source and replaces its text, keeping the same id and title."""
    from . import fetch_url  # local import: avoids a cycle at module import time

    url = source.url or ""
    db.rollback()  # the connection goes back while the other server answers
    final_url, extension, data = fetch_url.fetch(url)
    pages = extract(fetch_url.filename(final_url, extension), data)
    total = checked_size(pages)
    chunks = chunk_pages(pages)
    if not chunks:
        raise HTTPException(422, "La URL no contiene texto utilizable")
    db.query(SourceChunk).filter(SourceChunk.source_id == source.id).delete()
    source.pages = max((p or 0) for p, _ in pages)
    source.chars, source.chunk_count = total, len(chunks)
    source.fetched_at = utcnow()
    db.add_all(SourceChunk(source_id=source.id, project_id=source.project_id, ordinal=index, heading=chunk["heading"],
                           page=chunk["page"], text=chunk["text"]) for index, chunk in enumerate(chunks))
    db.commit()
    db.refresh(source)
    return source


# ----------------------------------------------------------------- retrieval

def load_chunks(db: Session, project_id: UUID, source_ids: list[UUID]) -> list[tuple[SourceChunk, str]]:
    rows = db.execute(select(SourceChunk, Source.title).join(Source, Source.id == SourceChunk.source_id).where(
        SourceChunk.project_id == project_id, SourceChunk.source_id.in_(source_ids))
        .order_by(Source.created_at, SourceChunk.ordinal)).all()
    return [(chunk, title) for chunk, title in rows]


def retrieve(db: Session, project_id: UUID, source_ids: list[UUID], query: str,
             budget: int = RETRIEVAL_BUDGET, limit: int = MAX_RETRIEVED, whole_if_fits: bool = False) -> list[dict]:
    """Top passages for the query, labelled F1, F2... and returned in document order.

    With whole_if_fits (creating content FROM the teacher's material) a material that fits the budget is sent
    entire, in order, instead of only the passages that match the query."""
    rows = load_chunks(db, project_id, source_ids)
    if whole_if_fits and rows and len(rows) <= WHOLE_MAX_CHUNKS and sum(len(c.text) for c, _ in rows) <= budget:
        return [{"label": f"F{number}", "chunk_id": str(chunk.id), "source": title, "page": chunk.page,
                 "heading": chunk.heading, "text": chunk.text} for number, (chunk, title) in enumerate(rows, 1)]
    query_terms = set(tokens(query))
    if not rows or not query_terms:
        return []
    documents = [Counter(tokens(chunk.heading) * 2 + tokens(chunk.text)) for chunk, _ in rows]
    lengths = [sum(doc.values()) or 1 for doc in documents]
    average = sum(lengths) / len(lengths)
    frequency = Counter(term for doc in documents for term in query_terms if term in doc)
    discriminative = {term for term in query_terms if frequency[term] <= 0.3 * len(documents)}
    query_terms = discriminative or query_terms  # drop words that appear almost everywhere (e.g. "primaria")
    scored = []
    for index, doc in enumerate(documents):
        score = 0.0
        for term in query_terms:
            tf = doc.get(term, 0)
            if not tf:
                continue
            idf = math.log(1 + (len(documents) - frequency[term] + 0.5) / (frequency[term] + 0.5))
            score += idf * tf * 2.5 / (tf + 1.5 * (0.25 + 0.75 * lengths[index] / average))
        if score > 0:
            scored.append((score, index))
    chosen, used = [], 0
    for score, index in sorted(scored, reverse=True)[:limit]:
        size = len(rows[index][0].text)
        if used + size > budget:
            continue
        chosen.append(index)
        used += size
    chosen.sort()
    return [{"label": f"F{number}", "chunk_id": str(rows[index][0].id), "source": rows[index][1],
             "page": rows[index][0].page, "heading": rows[index][0].heading, "text": rows[index][0].text}
            for number, index in enumerate(chosen, 1)]


# -------------------------------------------------------------- verification

def verify_quotes(db: Session, project_id: UUID, source_ids: list[UUID], quotes: list[str]) -> list[dict]:
    """Checks that each quote appears verbatim (ignoring case, accents, punctuation and spacing) in the sources."""
    if not quotes:
        return []  # nothing to look for: reading a long source again would hold everybody else
    rows = load_chunks(db, project_id, source_ids)
    folded = [(" ".join(re.findall(r"[a-z0-9]+", norm(chunk.text))), chunk, title) for chunk, title in rows]
    joined = " ".join(text for text, _, _ in folded)
    results = []
    for quote in quotes:
        wanted = " ".join(re.findall(r"[a-z0-9]+", norm(quote)))
        found = None
        if len(wanted) >= MIN_QUOTE_CHARS:
            found = next(((chunk, title) for text, chunk, title in folded if wanted in text), None)
            if found is None and wanted in joined:  # quote spans two chunks
                found = (None, None)
        results.append({"verified": found is not None,
                        "source": found[1] if found and found[1] else None,
                        "page": found[0].page if found and found[0] else None})
    return results
