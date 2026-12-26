"""Pandoc conversion of Markdown to DOCX/PDF inside a bubblewrap sandbox.

The worker sees only a private temp directory: no network, read-only system, no secrets,
no database. Raw HTML/TeX in the source is disabled. Time, size and concurrency are capped.
"""

import json
import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

from fastapi import HTTPException

from . import emoji, materials

FORMATS = {
    "docx": ("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    "pdf": ("pdf", "application/pdf"),
}
TIMEOUTS = {"docx": 30, "pdf": 90}
MAX_OUTPUT_BYTES = 20 * 1024 * 1024
EMOJI_DIR = "emoji-drawings"
# Robust, so that it also works inside a heading.
DRAWING_COMMAND = (r"\DeclareRobustCommand{\edudrawing}[2]{\raisebox{-0.2\height}{\includegraphics[height=#1]{#2}}"
                   r"\allowbreak{}}")
READER = "commonmark+pipe_tables-raw_html"
LUA_FILTER = """
local function safe(target)
  local t = target:lower()
  return t:match('^https?://') or t:match('^mailto:') or t:sub(1, 1) == '#'
end
-- Annexes are handouts: each one starts a page, and so does its answer key, which is not for the students.
function Header(el)
  local text = pandoc.utils.stringify(el)
  local annex = el.level == 3 and (text:match('^Anexo %d') or text:match('^Annex %d') or text:match('^Appendix %d'))
  local key = el.level == 4 and (text:match('^Para el docente') or text:match('^Per al docent') or text:match('^For the teacher'))
  if not (annex or key) then return nil end
  if FORMAT == 'docx' then
    return {pandoc.RawBlock('openxml', '<w:p><w:r><w:br w:type="page"/></w:r></w:p>'), el}
  end
  return {pandoc.RawBlock('latex', [[\\newpage]]), el}
end
local emojis = {EMOJIS} -- longest first: a family is one drawing, not three
local PICTURE = '\\\\edudrawing{%s}{%s}'
local MARKS = {['☐'] = '$\\\\square$', ['□'] = '$\\\\square$', ['☑'] = '$\\\\boxtimes$', ['✓'] = '$\\\\checkmark$', ['✔'] = '$\\\\checkmark$', ['✗'] = '$\\\\times$'}
-- The PDF font has neither boxes to tick nor emojis.
function Str(el)
  if FORMAT ~= 'latex' or not el.text:find('[\\128-\\255]') then return nil end
  local parts, plain, text, changed = pandoc.List(), '', el.text, false
  local function flush() if plain ~= '' then parts:insert(pandoc.Str(plain)) plain = '' end end
  while text ~= '' do
    local step, raw
    for _, emoji in ipairs(emojis) do
      if text:sub(1, #emoji[1]) == emoji[1] then step, raw = #emoji[1], PICTURE:format('1.25em', emoji[2]) break end
    end
    if not raw and MARKS[text:sub(1, 3)] then step, raw = 3, MARKS[text:sub(1, 3)] end
    if raw then
      flush() parts:insert(pandoc.RawInline('latex', raw)) changed = true
    else
      step = utf8.offset(text, 2) and utf8.offset(text, 2) - 1 or #text
      plain = plain .. text:sub(1, step)
    end
    text = text:sub(step + 1)
  end
  flush()
  return changed and parts or nil
end
local function is_picture(el) return el.t == 'RawInline' and el.text:find('\\\\edudrawing', 1, true) == 1 end
local function resize(inlines, height)
  return inlines:map(function(el)
    if is_picture(el) then el.text = el.text:gsub('{[%d.]+em}', '{' .. height .. '}') end
    return el
  end)
end
-- Drawings are there to be looked at, counted, cut out or circled: large when alone or beside a few words.
local function enlarge(alone, beside)
  return function(el)
    local count, letters = 0, 0
    for _, inline in ipairs(el.content) do
      if is_picture(inline) then count = count + 1
      elseif inline.t ~= 'Space' and inline.t ~= 'SoftBreak' then letters = letters + (utf8.len(pandoc.utils.stringify(inline)) or 40) end
    end
    if count == 0 or letters > 32 or (letters > 0 and not is_picture(el.content[1])) then return nil end
    el.content = resize(el.content, letters > 0 and beside or count > 6 and '2em' or alone)
    return el
  end
end
Para, Plain = enlarge('3.5em', '2.5em'), enlarge('3em', '2em')
-- A crossword needs its squares drawn, and Word tables made by pandoc have no borders.
local function crossword(el)
  local rows, blocked = {}, false
  for _, body in ipairs(el.bodies) do
    for _, row in ipairs(body.body) do
      local squares = {}
      for _, cell in ipairs(row.cells) do
        local text = pandoc.utils.stringify(cell.contents)
        if text == '■' then blocked = true elseif not (text:match('^%d*$') or utf8.len(text) == 1) then return nil end
        table.insert(squares, text)
      end
      table.insert(rows, squares)
    end
  end
  if not blocked then return nil end
  local size = math.floor(math.min(480, 9000 / #rows[1]))
  local out = {'<w:tbl><w:tblPr><w:jc w:val="center"/><w:tblLayout w:type="fixed"/></w:tblPr><w:tblGrid>',
    string.rep(string.format('<w:gridCol w:w="%d"/>', size), #rows[1]), '</w:tblGrid>'}
  for _, squares in ipairs(rows) do
    table.insert(out, string.format('<w:tr><w:trPr><w:cantSplit/><w:trHeight w:val="%d" w:hRule="exact"/></w:trPr>', size))
    for _, text in ipairs(squares) do
      local borders, number = '', text:match('^%d+$')
      if text ~= '■' then
        for _, side in ipairs({'top', 'left', 'bottom', 'right'}) do
          borders = borders .. '<w:' .. side .. ' w:val="single" w:sz="6" w:space="0" w:color="000000"/>'
        end
      end
      table.insert(out, string.format('<w:tc><w:tcPr><w:tcW w:w="%d" w:type="dxa"/><w:tcBorders>%s</w:tcBorders><w:tcMar>' ..
        '<w:left w:w="30" w:type="dxa"/><w:right w:w="30" w:type="dxa"/></w:tcMar></w:tcPr><w:p><w:pPr><w:keepNext/>' ..
        '<w:spacing w:before="0" w:after="0"/><w:jc w:val="%s"/></w:pPr><w:r><w:rPr><w:sz w:val="%d"/></w:rPr><w:t>%s</w:t></w:r></w:p></w:tc>',
        size, borders, number and 'left' or 'center', number and 12 or 22, text == '■' and '' or text))
    end
    table.insert(out, '</w:tr>')
  end
  table.insert(out, '</w:tbl><w:p/>')
  return pandoc.RawBlock('openxml', table.concat(out))
end
-- Without widths a table is as wide as its longest cells and runs off the page: share the line among the columns.
local card = enlarge('3.5em', '3em')
function Table(el)
  local squares = FORMAT == 'docx' and crossword(el)
  if squares then return squares end
  if FORMAT == 'latex' then el = el:walk({Plain = card, Para = card}) end
  local LINE = 74 -- characters that fit in a line of the page, more or less
  local longest, fixed, extra = {}, {}, {}
  for i = 1, #el.colspecs do longest[i], fixed[i] = 1, 3 end
  local function measure(rows)
    for _, row in ipairs(rows) do
      local column = 1
      for _, cell in ipairs(row.cells) do
        if cell.col_span == 1 then
          local text = pandoc.utils.stringify(cell.contents)
          longest[column] = math.max(longest[column], utf8.len(text) or #text)
          cell.contents:walk({RawInline = function(raw)
            if is_picture(raw) then fixed[column] = math.max(fixed[column], 7) longest[column] = longest[column] + 5 end
          end})
          for piece in text:gmatch('%S+') do fixed[column] = math.max(fixed[column], math.min(utf8.len(piece) or #piece, 20) + 3) end
        end
        column = column + cell.col_span
      end
    end
  end
  measure(el.head.rows)
  for _, body in ipairs(el.bodies) do measure(body.body) end
  local text, words, wish = 0, 0, 0
  for i = 1, #longest do
    text, words = text + longest[i] + 2, words + fixed[i]
    extra[i] = math.max(math.min(longest[i], 60) - fixed[i], 0)
    wish = wish + extra[i]
  end
  if text < LINE then return nil end
  -- Every column gets room for its longest word; what is left goes to the ones with more text.
  local spare = math.max(LINE - words, 0)
  for i, spec in ipairs(el.colspecs) do
    local share = fixed[i] + (wish > 0 and spare * extra[i] / wish or 0)
    el.colspecs[i] = {spec[1], share / math.max(LINE, words)}
  end
  return el
end
function Link(el) if not safe(el.target) then return el.content end end
local allowed = {ALLOWED_IMAGES}
function Image(el)
  local src = el.src:gsub('^%./', '')
  if allowed[src] then el.src = src return el end
  return el.caption
end
"""
_slots = threading.BoundedSemaphore(2)
# A small file can unpack into gigabytes: memory (bytes) and written files are capped for every tool. Pandoc's runtime
# reserves far more address space than it uses, so its limit is the one of its own heap.
MAX_TOOL_MEMORY = 1024**3
MAX_TOOL_FILE = 64 * 1024 * 1024
PANDOC_HEAP = ["+RTS", "-M1g", "-RTS"]


def limited(command: list[str]) -> list[str]:
    if command[0] == "pandoc":
        return ["prlimit", f"--fsize={MAX_TOOL_FILE}", "pandoc", *PANDOC_HEAP, *command[1:]]
    # One thread: with a busy processor Tesseract's threads wait for each other and a page takes minutes, not seconds.
    return ["env", "OMP_THREAD_LIMIT=1", "prlimit", f"--fsize={MAX_TOOL_FILE}", f"--as={MAX_TOOL_MEMORY}", *command]


def _sandbox(workdir: Path, command: list[str], extra_ro: tuple[str, ...] = ()) -> list[str]:
    extra = [part for path in extra_ro for part in ("--ro-bind", path, path)]
    return ["bwrap", "--unshare-all", "--die-with-parent", "--new-session",
            "--ro-bind", "/usr", "/usr", "--ro-bind", "/etc", "/etc", "--ro-bind", "/var/lib", "/var/lib",
            "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
            "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", *extra, "--bind", str(workdir), "/work",
            "--chdir", "/work", "--clearenv", "--setenv", "HOME", "/tmp", "--setenv", "PATH", "/usr/bin",
            "--setenv", "LANG", "C.UTF-8", "--setenv", "LC_ALL", "C.UTF-8", *command]


def _markdown_text(value: str) -> str:
    return re.sub(r"([\\`*_{}\[\]()<>#!|])", r"\\\1", " ".join(str(value).split()))


def credits_markdown(assets: list | None = None, lang: str = "es") -> str:
    heading, missing = materials.CREDIT_LABELS.get(materials.label_language(lang), materials.CREDIT_LABELS["es"])
    rows = [f"- {_markdown_text(asset.path)}: {_markdown_text(asset.alt)} — "
            f"{_markdown_text(materials.credit_in(asset.credit, lang) if asset.credit else missing)}" for asset in assets or []]
    if not rows:
        return ""
    return f"\n\n---\n\n**{heading}**\n\n" + "\n".join(rows) + "\n"


def lua_filter(image_paths: list[str], emojis: list[str] | None = None) -> str:
    # Asset paths only contain [a-z0-9._/-] (see services/assets.py), so they are safe inside a Lua string.
    table = ", ".join(f'["{path}"] = true' for path in image_paths if all(c.isalnum() or c in "._/-" for c in path))
    drawings = ", ".join(f'{{"{emoji}", "{EMOJI_DIR}/{index}.png"}}' for index, emoji in enumerate(emojis or []))
    return LUA_FILTER.replace("{ALLOWED_IMAGES}", "{" + table + "}").replace("{EMOJIS}", "{" + drawings + "}")


def convert(source: str, title: str, fmt: str, assets: list | None = None, lang: str = "es",
            line_breaks: bool = False) -> bytes:
    if fmt not in FORMATS:
        raise HTTPException(422, "Formato no admitido")
    if not (shutil.which("pandoc") and shutil.which("bwrap")):
        raise HTTPException(503, "El conversor no está disponible en este servidor")
    if fmt == "pdf" and not shutil.which("xelatex"):
        raise HTTPException(503, "La exportación a PDF no está disponible en este servidor")
    if not _slots.acquire(blocking=False):
        raise HTTPException(429, "Hay demasiadas conversiones en curso. Inténtalo de nuevo en unos segundos")
    try:
        with tempfile.TemporaryDirectory(prefix="educrea-convert-") as tmp:
            workdir = Path(tmp)
            (workdir / "input.md").write_text(materials.tidy_tables(source) + credits_markdown(assets, lang), encoding="utf-8")
            (workdir / "metadata.yaml").write_text(json.dumps({"title": title}, ensure_ascii=False), encoding="utf-8")
            drawings = emoji.pictures(source + credits_markdown(assets, lang)) if fmt == "pdf" else {}
            names = sorted(drawings, key=len, reverse=True)
            (workdir / EMOJI_DIR).mkdir()
            for index, name in enumerate(names):
                (workdir / EMOJI_DIR / f"{index}.png").write_bytes(drawings[name])
            (workdir / "filter.lua").write_text(lua_filter([asset.path for asset in assets or []], names), encoding="utf-8")
            for asset in assets or []:  # only library images are copied; pandoc reads nothing else
                target = workdir / asset.path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(asset.data)
            args = ["pandoc", "-f", READER + ("+hard_line_breaks" if line_breaks else ""), "--lua-filter=filter.lua", "--metadata-file=metadata.yaml", "-o", f"output.{fmt}"]
            if fmt == "pdf":
                args += ["--pdf-engine=xelatex", "-V", "mainfont=DejaVu Serif", "-V", "geometry:margin=2.5cm", "-V", "graphics=true",
                         "-V", "header-includes=" + DRAWING_COMMAND]
            try:
                done = subprocess.run(_sandbox(workdir, limited([*args, "input.md"])), capture_output=True,
                                      timeout=TIMEOUTS[fmt], check=False)
            except subprocess.TimeoutExpired as exc:
                raise HTTPException(504, "La conversión ha tardado demasiado") from exc
            output = workdir / f"output.{fmt}"
            if done.returncode != 0 or not output.is_file():
                raise HTTPException(422, "No se ha podido convertir el documento; revisa el Markdown")
            if output.stat().st_size > MAX_OUTPUT_BYTES:
                raise HTTPException(413, "El resultado es demasiado grande")
            return output.read_bytes()
    finally:
        _slots.release()
