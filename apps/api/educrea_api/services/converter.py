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

from . import materials

FORMATS = {
    "docx": ("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    "pdf": ("pdf", "application/pdf"),
}
TIMEOUTS = {"docx": 30, "pdf": 90}
MAX_OUTPUT_BYTES = 20 * 1024 * 1024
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
-- Without widths a table is as wide as its longest cells and runs off the page: share the line among the columns.
function Table(el)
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
-- The PDF font has no box to tick.
function Str(el)
  if FORMAT ~= 'latex' or not (el.text:find('☐', 1, true) or el.text:find('□', 1, true)) then return nil end
  local text = el.text:gsub('□', '☐')
  local parts = pandoc.List()
  while true do
    local first, last = text:find('☐', 1, true)
    if not first then break end
    if first > 1 then parts:insert(pandoc.Str(text:sub(1, first - 1))) end
    parts:insert(pandoc.RawInline('latex', '$\\\\square$'))
    text = text:sub(last + 1)
  end
  if text ~= '' then parts:insert(pandoc.Str(text)) end
  return parts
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


def lua_filter(image_paths: list[str]) -> str:
    # Asset paths only contain [a-z0-9._/-] (see services/assets.py), so they are safe inside a Lua string.
    table = ", ".join(f'["{path}"] = true' for path in image_paths if all(c.isalnum() or c in "._/-" for c in path))
    return LUA_FILTER.replace("{ALLOWED_IMAGES}", "{" + table + "}")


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
            (workdir / "filter.lua").write_text(lua_filter([asset.path for asset in assets or []]), encoding="utf-8")
            for asset in assets or []:  # only library images are copied; pandoc reads nothing else
                target = workdir / asset.path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(asset.data)
            args = ["pandoc", "-f", READER + ("+hard_line_breaks" if line_breaks else ""), "--lua-filter=filter.lua", "--metadata-file=metadata.yaml", "-o", f"output.{fmt}"]
            if fmt == "pdf":
                args += ["--pdf-engine=xelatex", "-V", "mainfont=DejaVu Serif", "-V", "geometry:margin=2.5cm"]
            try:
                done = subprocess.run(_sandbox(workdir, [*args, "input.md"]), capture_output=True,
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
