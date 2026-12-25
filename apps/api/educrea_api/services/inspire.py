"""«Inspírate»: public EduCrea resources of the Resource Bank, and editable versions of them.

The Bank stays the only catalogue: nothing is stored here except a short-lived cache. The published page carries what
is needed to rebuild a project (the data of an interactive activity, or the whole worksheet), so any resource whose
licence allows it can be adapted. Everything read from the Bank is treated as untrusted: size limits, fixed address,
validated data and images checked by their bytes.
"""
import base64
import binascii
import hashlib
import html
import json
import re
import threading
import time
from html.parser import HTMLParser

import httpx
from fastapi import HTTPException

from ..config import get_settings
from . import assets, templates
from .worksheet import is_answer_key

PROVIDER = "edutictac-educrea"
IDENTIFIER = re.compile(r"[a-f0-9]{32}")
THUMBNAIL = re.compile(r"/api/game-thumb/[A-Za-z0-9_-]{1,80}\.(?:png|jpe?g|webp)")
MAX_LIST_BYTES, MAX_PAGE_BYTES, MAX_THUMBNAIL_BYTES = 4 * 1024 * 1024, 9 * 1024 * 1024, 2 * 1024 * 1024
PAGE, MAX_PAGES = 200, 5
CACHE_SECONDS = 600
UNAVAILABLE = "El Banco de recursos no está disponible ahora. Inténtalo más tarde"
NOT_ADAPTABLE = "Este recurso no se puede adaptar en EduCrea"
LEVELS = {"infantil": "infantil", "primaria": "primaria", "secundaria": "secundaria"}
# Listening activities are left out: their audio would have to be copied with its own permissions.
INTERACTIVE = {key for key, item in templates.TEMPLATES.items() if item.kind == "interactiva" and key != "escucha"}
WORKSHEETS = {key for key, item in templates.TEMPLATES.items() if item.kind == "ficha"}
_cache: dict[str, tuple[float, list[dict]]] = {}
_lock = threading.Lock()


def client() -> httpx.Client:  # replaced in tests
    return httpx.Client(timeout=15, follow_redirects=False, headers={"User-Agent": "EduCrea/0.1 (resource bank)"})


def base_url() -> str:
    base = get_settings().banc_url.strip().rstrip("/")
    if not base:
        raise HTTPException(404, "El Banco de recursos no está configurado")
    return base


def download(path: str, limit: int, params: dict | None = None) -> tuple[bytes, str]:
    try:
        with client() as http, http.stream("GET", base_url() + path, params=params) as response:
            if response.status_code == 404:
                raise HTTPException(404, "Este recurso ya no está en el Banco de recursos")
            if response.status_code != 200:
                raise HTTPException(502, UNAVAILABLE)
            data = bytearray()
            for chunk in response.iter_bytes():
                data += chunk
                if len(data) > limit:
                    raise HTTPException(502, UNAVAILABLE)
            return bytes(data), response.headers.get("content-type", "").split(";")[0].strip().lower()
    except httpx.HTTPError as exc:
        raise HTTPException(502, UNAVAILABLE) from exc


def may_adapt(licence: str) -> bool:
    """Creative Commons without «no derivatives», or public domain. An unknown licence is not permission."""
    value = re.sub(r"[\s_-]+", " ", licence).strip().casefold()
    return bool(re.match(r"cc ?(by|0|zero)\b", value)) and not re.search(r"\bnd\b", value)


def _text(value, limit: int) -> str:
    return " ".join(value.split())[:limit] if isinstance(value, str) else ""


def _item(row: dict, base: str) -> dict | None:
    identifier = row.get("external_id")
    if row.get("provider") != PROVIDER or not isinstance(identifier, str) or not IDENTIFIER.fullmatch(identifier):
        return None
    metadata = row.get("metadata_json") if isinstance(row.get("metadata_json"), dict) else {}
    template = _text(metadata.get("template"), 40)
    licence = _text(row.get("license"), 80)
    languages = row.get("language") if isinstance(row.get("language"), list) else []
    thumbnail = row.get("thumbnail_url")
    return {"id": identifier, "title": _text(row.get("title"), 160), "description": _text(row.get("description"), 600),
            "author": _text(row.get("author"), 120), "license": licence, "template": template,
            "language": next((item for item in languages if item in templates.LABELS), "es"),
            "subject": _text(row.get("subject"), 80), "stage": _text(row.get("educational_stage"), 40),
            "url": f"{base}/api/educrea/public/{identifier}/index.html",
            "thumbnail": thumbnail if isinstance(thumbnail, str) and THUMBNAIL.fullmatch(thumbnail) else "",
            "adaptable": template in INTERACTIVE | WORKSHEETS and may_adapt(licence)}


def catalogue() -> list[dict]:
    base = base_url()
    with _lock:  # one request to the Bank even if many people open the tab at once
        known = _cache.get(base)
        if known and time.monotonic() - known[0] < CACHE_SECONDS:
            return known[1]
        items: list[dict] = []
        try:
            for number in range(MAX_PAGES):
                raw, _ = download("/api/resources", MAX_LIST_BYTES,
                                  {"provider": PROVIDER, "limit": PAGE, "offset": number * PAGE})
                try:
                    page = json.loads(raw)
                    rows, total = page["items"], int(page["total"])
                    items += [item for row in rows if isinstance(row, dict) and (item := _item(row, base))]
                except (ValueError, KeyError, TypeError) as exc:
                    raise HTTPException(502, UNAVAILABLE) from exc
                if not rows or (number + 1) * PAGE >= total:
                    break
        except HTTPException:
            if known:  # an old list is better than none
                return known[1]
            raise
        _cache[base] = (time.monotonic(), items)
        return items


def find(identifier: str) -> dict:
    if IDENTIFIER.fullmatch(identifier):
        for item in catalogue():
            if item["id"] == identifier:
                return item
    raise HTTPException(404, "Este recurso ya no está en el Banco de recursos")


def thumbnail(identifier: str) -> tuple[bytes, str]:
    path = find(identifier)["thumbnail"]
    if not path:
        raise HTTPException(404, "Imagen no encontrada")
    data, media_type = download(path, MAX_THUMBNAIL_BYTES)
    if media_type not in ("image/png", "image/jpeg", "image/webp"):
        raise HTTPException(502, UNAVAILABLE)
    return data, media_type


# --- Rebuilding an editable project -----------------------------------------------------------------------------------

ORIGIN = {"es": "Adaptación de «{title}» (autoría: {author}; licencia del original: {license}). {url}",
          "va": "Adaptació de «{title}» (autoria: {author}; llicència de l’original: {license}). {url}",
          "en": "Adapted from “{title}” (by {author}; licence of the original: {license}). {url}"}
ORIGIN["ca"] = ORIGIN["va"]
ORIGIN_TAG = re.compile(r'<p class="origen"[^>]*>(.*?)</p>', re.S)
IMAGE_URI = re.compile(r"data:image/(?:png|jpeg);base64,([A-Za-z0-9+/=\s]+)")


def origin_text(item: dict) -> str:
    return ORIGIN[item["language"]].format(**{**item, "author": item["author"] or "EduTicTac"})


class Pictures:
    """Images found in the published page. Identical ones are kept once; `path` is filled in when they are stored."""

    def __init__(self, credit: str):
        self.items: list[dict] = []
        self.credit = credit

    def add(self, uri: str, alt: str) -> str:
        match = IMAGE_URI.fullmatch(uri.strip())
        if not match:
            return ""
        try:
            data = base64.b64decode(match.group(1), validate=False)
        except (binascii.Error, ValueError):
            return ""
        digest = hashlib.sha256(data).hexdigest()
        for item in self.items:
            if item["digest"] == digest:
                return item["path"]
        try:
            extension = assets.EXTENSIONS[assets.sniff(data)]  # by its bytes, not by what the page says
        except HTTPException:
            return ""
        path = f"{assets.PREFIX}banco-{len(self.items) + 1}{extension}"
        self.items.append({"digest": digest, "path": path, "data": data, "alt": alt or "Imagen", "credit": self.credit})
        return path


def _credits(page: str) -> dict[str, str]:
    """Image credits printed in a worksheet («path: alt — credit»), by alternative text."""
    footer = re.search(r'<footer class="credits">(.*?)</footer>', page, re.S)
    found = {}
    for row in re.findall(r"<li>(.*?)</li>", footer.group(1), re.S) if footer else []:
        name, dash, credit = html.unescape(re.sub(r"<[^>]+>", "", row)).partition(" — ")
        if dash and ": " in name:
            found[name.split(": ", 1)[1].strip()] = credit.strip()
    return found


def interactive_files(page: str, item: dict) -> tuple[dict[str, str], Pictures, str]:
    template, language = item["template"], item["language"]
    start = page.find("window.EDUCREA_DATA")
    try:
        data, _ = json.JSONDecoder().raw_decode(page, page.index("{", start)) if start >= 0 else (None, 0)
    except (ValueError, RecursionError):
        data = None
    if not isinstance(data, dict):
        raise HTTPException(422, NOT_ADAPTABLE)
    pictures = Pictures(origin_text(item))

    def walk(value):
        if isinstance(value, list):
            return [walk(part) for part in value]
        if not isinstance(value, dict):
            return value
        alt = value.get("alt") if isinstance(value.get("alt"), str) else ""
        return {key: pictures.add(part, alt) if key == "image" and isinstance(part, str) and part else walk(part)
                for key, part in value.items()}

    data = walk(data)
    language = data["language"] if data.get("language") in templates.LABELS else language
    title = _text(data.get("title"), 160) or item["title"]  # the one people see in the activity
    files = templates.initial_files(template, {"title": title, "language": language})
    # The engine and its labels are the current ones; only the content comes from the published activity.
    data.update(title=title, language=language,
                labels=templates.parse_data(files[templates.DATA_PATH])["labels"])
    files[templates.DATA_PATH] = templates.data_js(data)
    if templates.validate_data(template, files[templates.DATA_PATH]):
        raise HTTPException(422, NOT_ADAPTABLE)
    # Attribution travels with the activity (HTML, ZIP and SCORM), including that of earlier versions.
    earlier = [html.unescape(re.sub(r"<[^>]+>", "", text)) for text in ORIGIN_TAG.findall(page)][:5]
    notes = "".join(f'<p class="origen" style="font-size:.85rem;text-align:center">{html.escape(text[:600])}</p>\n'
                    for text in [origin_text(item), *earlier])
    files["index.html"] = files["index.html"].replace("<script", notes + "<script", 1)
    return files, pictures, title


class Worksheet(HTMLParser):
    """Published worksheet → ficha.md. Reads only what EduCrea itself prints (services/worksheet.py)."""
    SKIP = {"nav", "footer", "style", "script"}
    VOID = {"img", "br", "hr", "i"}

    def __init__(self, pictures: Pictures, credits: dict[str, str]):
        super().__init__(convert_charrefs=True)
        self.pictures, self.credits = pictures, credits
        self.sheets: list[dict] = []
        self.skipping = 0
        self.lists: list[list] = []  # [kind, number]
        self.lines: list[str] = []
        self.inline = ""
        self.row: list[str] | None = None
        self.heading = ""
        self.pending = ""  # list marker waiting for its first text

    # Blocks
    def pad(self) -> str:
        return "".join("   " if kind == "ol" else "  " for kind, _ in self.lists)

    def flush(self, closing: bool = False) -> None:
        text = re.sub(r"[ \t]+", " ", self.inline).strip()
        self.inline = ""
        if self.row is not None or not (text or (self.pending and closing)):
            return
        pad = self.pad()
        lines = [line.strip() for line in text.split("\n")]
        first = (pad[:-len(self.pending)] + self.pending if self.pending else pad) + lines[0]
        self.lines += [first, *(pad + line if line else "" for line in lines[1:])]
        self.pending = ""

    def blank(self) -> None:
        if self.lines and self.lines[-1]:
            self.lines.append("")

    def handle_starttag(self, tag, attrs):
        values = {key: value or "" for key, value in attrs}
        classes = values.get("class", "").split()
        if self.skipping or tag in self.SKIP or (tag == "div" and "fields" in classes):
            self.skipping += tag not in self.VOID
            return
        if tag == "article":
            self.sheets.append({"answers": "answer-key" in classes, "level": "", "title": "", "sections": []})
        elif tag == "section" and self.sheets:
            self.lines = []
            self.sheets[-1]["sections"].append({"kind": classes[-1], "name": "", "lines": self.lines})
        elif tag in ("h1", "h2") or (tag == "span" and ("level" in classes or "teacher-note" in classes)):
            self.flush()
            self.heading = "note" if "teacher-note" in classes else "level" if tag == "span" else tag
        elif tag in ("h3", "h4", "h5"):
            self.flush(); self.blank(); self.inline = "#" * int(tag[1]) + " "
        elif tag in ("ul", "ol"):
            self.flush()
            if not self.lists:
                self.blank()
            self.lists.append([tag, int(values["start"]) - 1 if values.get("start", "").isdigit() else 0])
        elif tag == "li" and self.lists:
            self.flush()
            self.lists[-1][1] += 1
            self.pending = f"{self.lists[-1][1]}. " if self.lists[-1][0] == "ol" else "- "
        elif tag == "p":
            self.flush()
            if not self.pending:
                self.blank()
        elif tag == "table":
            self.flush(); self.blank()
        elif tag == "tr":
            self.row = []
        elif tag in ("td", "th"):
            self.inline = ""
        elif tag in ("strong", "b"):
            self.inline += "**"
        elif tag == "em":
            self.inline += "*"
        elif tag == "br":
            self.inline += " " if self.row is not None else "\n"
        elif tag == "hr":
            self.flush(); self.blank(); self.lines += ["---", ""]
        elif tag == "span" and "gap" in classes:
            self.inline += "______"
        elif tag == "span" and "line" in classes:
            self.inline += "____"
        elif tag == "img":
            alt = values.get("alt", "").strip()
            path = self.pictures.add(values.get("src", ""), alt)
            if path:
                for item in self.pictures.items:
                    if item["path"] == path and alt in self.credits:
                        item["credit"] = self.credits[alt]
                self.inline += f"![{re.sub(r'[\[\]]', '', alt)}]({path})"

    def handle_endtag(self, tag):
        if self.skipping:
            self.skipping -= tag not in self.VOID
            return
        if tag in ("h1", "h2") or (tag == "span" and self.heading in ("level", "note")):
            self.heading = ""
        elif tag in ("strong", "b"):
            self.inline = self.inline.rstrip() + "** " if self.inline.endswith(" ") else self.inline + "**"
        elif tag == "em":
            self.inline += "*"
        elif tag in ("p", "li", "h3", "h4", "h5", "section"):
            self.flush(closing=tag == "li")
            if tag != "li":
                self.blank()
        elif tag in ("ul", "ol") and self.lists:
            self.flush(); self.lists.pop()
            if not self.lists:
                self.blank()
        elif tag in ("td", "th") and self.row is not None:
            self.row.append(re.sub(r"\s+", " ", self.inline).strip().replace("|", r"\|"))
            self.inline = ""
        elif tag == "tr" and self.row is not None:
            cells, self.row = self.row, None
            pad = self.pad()
            first = not (self.lines and self.lines[-1].lstrip().startswith("|"))
            self.lines.append(f"{pad}| {' | '.join(cells)} |")
            if first:
                self.lines.append(pad + "|" + " --- |" * len(cells))
        elif tag == "table":
            self.blank()

    def handle_data(self, data):
        if self.skipping or not self.sheets:
            return
        if self.heading:
            text = " ".join(data.split())
            if self.heading == "h1":
                self.sheets[-1]["title"] += text
            elif self.heading == "h2" and self.sheets[-1]["sections"]:
                self.sheets[-1]["sections"][-1]["name"] += text
            elif self.heading == "level":
                self.sheets[-1]["level"] += text
            return
        text = re.sub(r"\s*\n\s*", "" if self.inline.endswith("\n") else "\n", data)
        self.inline += re.sub(r"([\\`*\[\]<]|_{2,})", lambda match: "".join("\\" + char for char in match.group(1)), text)


def worksheet_files(page: str, item: dict) -> tuple[dict[str, str], Pictures, str]:
    pictures = Pictures(origin_text(item))
    parser = Worksheet(pictures, _credits(page))
    parser.feed(page)
    parser.close()
    sheets = [sheet for sheet in parser.sheets if not sheet["answers"]]
    if not sheets or not any("\n".join(section["lines"]).strip() for section in sheets[0]["sections"]):
        raise HTTPException(422, NOT_ADAPTABLE)
    # A multilevel worksheet is printed as one whole sheet per level: only the activities differ.
    sections = list(sheets[0]["sections"])
    if len(sheets) > 1:
        position = next((i for i, section in enumerate(sections) if section["kind"] == "activities"), len(sections))
        activities = [{**section, "name": f"{section['name']} · {sheet['level']}"} for sheet in sheets
                      for section in sheet["sections"] if section["kind"] == "activities"]
        sections = [section for section in sections if section["kind"] != "activities"]
        sections[position:position] = activities

    def body(section: dict) -> str:
        return re.sub(r"\n{3,}", "\n\n", "\n".join(line.rstrip() for line in section["lines"])).strip()

    parts = [f"# {item['title']}"]
    parts += [f"## {section['name']}\n\n{body(section)}" if section["name"] else body(section) for section in sections]
    parts.append(f"*{origin_text(item)}*")
    answers = [body(section) for sheet in parser.sheets if sheet["answers"] for section in sheet["sections"]]
    if answers:
        parts.append(f"## {templates.ANSWER_KEY[item['language']]}\n\n" + "\n\n".join(answers))
    return {"ficha.md": "\n\n".join(parts).rstrip() + "\n"}, pictures, item["title"]


def version(identifier: str) -> tuple[str, str, dict[str, str], list[dict]]:
    """Title, attribution, files and images of an editable version of a published resource."""
    item = find(identifier)
    if not item["adaptable"]:
        raise HTTPException(422, NOT_ADAPTABLE)
    raw, _ = download(f"/api/educrea/public/{identifier}/index.html", MAX_PAGE_BYTES)
    page = raw.decode("utf-8", errors="replace")
    worksheet = item["template"] in WORKSHEETS
    files, pictures, title = (worksheet_files if worksheet else interactive_files)(page, item)
    # A calculation sheet would be rewritten from settings that the published page does not carry: plain worksheet.
    brief = {"title": title, "instructions": "", "language": item["language"],
             "level": LEVELS.get(item["stage"].casefold(), "primaria"), "accessibility": {},
             "kind": "ficha" if worksheet else "actividad", "template": "ficha" if worksheet else item["template"]}
    if worksheet:
        brief["answer_key"] = any(line.startswith("## ") and is_answer_key(line[3:]) for line in files["ficha.md"].splitlines())
    files["activity.json"] = json.dumps(brief, ensure_ascii=False, indent=2) + "\n"
    return title, origin_text(item), files, pictures.items

