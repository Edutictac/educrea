"""Markdown teaching materials: safe rendering and export. Nothing here runs user code."""

import html
import io
import re
import zipfile
from pathlib import Path

from markdown_it import MarkdownIt

ALLOWED_LINK_SCHEMES = ("http://", "https://", "mailto:", "#")
EXPORT_CSP = "default-src 'none'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'"
EXPORT_STYLE = (
    "body{font-family:system-ui,sans-serif;line-height:1.6;max-width:46rem;margin:2rem auto;padding:0 1rem;color:#1a1a1a}"
    "table{border-collapse:collapse}th,td{border:1px solid #888;padding:.3rem .6rem}"
    "pre{background:#f3f3f3;padding:.8rem;overflow:auto}code{font-family:ui-monospace,monospace}"
    "blockquote{border-left:4px solid #bbb;margin-left:0;padding-left:1rem;color:#444}img{max-width:100%;height:auto}"
    ".credits{border-top:1px solid #bbb;margin-top:2rem;padding-top:.8rem;font-size:.9rem;color:#444}"
)


def _parser() -> MarkdownIt:
    # html=False: raw HTML in the source is escaped, never emitted. linkify off: no implicit links.
    md = MarkdownIt("commonmark", {"html": False, "linkify": False, "typographer": False}).enable("table")

    def image(self, tokens, idx, options, env):
        # Only images of the project library are shown, embedded as data: URIs. Anything else (remote URLs
        # included) becomes its alternative text, so nothing is ever fetched from another server.
        token = tokens[idx]
        src = (token.attrGet("src") or "").removeprefix("./")
        image = (env or {}).get("images", {}).get(src)
        alt = token.content or (image or {}).get("alt", "")
        if image is None:
            return html.escape(alt)
        return f'<img src="{image["uri"]}" alt="{html.escape(alt, quote=True)}">'

    def link_open(self, tokens, idx, options, env):
        token = tokens[idx]
        href = token.attrGet("href") or ""
        if not href.lower().startswith(ALLOWED_LINK_SCHEMES):
            token.attrSet("href", "#")
        token.attrSet("rel", "noopener noreferrer nofollow")
        return self.renderToken(tokens, idx, options, env)

    def softbreak(self, tokens, idx, options, env):
        # Worksheets keep the line breaks of their activities (steps to order, options…). Images are already blocks.
        beside = tokens[max(0, idx - 1):idx] + tokens[idx + 1:idx + 2]
        keep = (env or {}).get("line_breaks") and not any(token.type == "image" for token in beside)
        return "<br>\n" if keep else "\n"

    md.add_render_rule("softbreak", softbreak)
    md.add_render_rule("image", image)
    md.add_render_rule("link_open", link_open)
    return md


_MD = _parser()

TABLE_RULE = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)*\|?\s*$")
LIST_ITEM = re.compile(r"^(\s*)(\d{1,3}[.)]|[-*+])(\s+)")
FENCE = re.compile(r"^\s*(?:```|~~~)")


def tidy_tables(source: str) -> str:
    """Models often write a table right under a sentence or a numbered activity. Markdown does not see a table there
    (it would print the bars), so a blank line is added and the table is indented into its list item."""
    lines, out, indent, fenced = source.splitlines(), [], "", False
    position = 0
    while position < len(lines):
        line = lines[position]
        if FENCE.match(line):
            fenced = not fenced
        item = LIST_ITEM.match(line)
        if item:
            indent = " " * len(item.group(0))
        elif not line.strip():
            indent = ""
        following = lines[position + 1] if position + 1 < len(lines) else ""
        previous = out[-1] if out else ""
        if (not fenced and "|" in line and "|" in following and TABLE_RULE.match(following)
                and previous.strip() and not item):
            out.append("")
            pad = "" if line.startswith(indent) else indent
            while position < len(lines) and "|" in lines[position]:
                out.append(pad + lines[position])
                position += 1
            if position < len(lines) and lines[position].strip():
                out.append("")
                if pad and not LIST_ITEM.match(lines[position]):
                    lines[position] = pad + lines[position].lstrip()
            continue
        out.append(line)
        position += 1
    return "\n".join(out) + ("\n" if source.endswith("\n") else "")


def render_markdown(source: str, assets: list | None = None) -> str:
    from .assets import data_uri

    images = {asset.path: {"uri": data_uri(asset), "alt": asset.alt} for asset in assets or []}
    return _MD.render(tidy_tables(source), {"images": images})


CREDIT_LABELS = {"es": ("Créditos de las imágenes", "sin crédito indicado"),
                 "ca": ("Crèdits de les imatges", "sense crèdit indicat"),
                 "en": ("Image credits", "no credit given")}
# Only the credits written by EduCrea itself are translated; those of the banks are shown as their authors ask.
OWN_CREDITS = {
    "ca": (("Generada con IA", "Generada amb IA"), ("Pictogramas ", "Pictogrames "), (" combinados. Autor:", " combinats. Autoria:"),
           (" Licencia:", " Llicència:"), (" Propiedad: Gobierno de Aragón", " Propietat: Govern d'Aragó")),
    "en": (("Generada con IA", "Generated with AI"), ("Pictogramas ", "Pictograms "), (" combinados. Autor:", " combined. Author:"),
           (" Origen:", " Source:"), (" Licencia:", " Licence:"), (" Propiedad: Gobierno de Aragón", " Owner: Government of Aragon")),
}


def label_language(lang: str) -> str:
    """«ca-ES-valencia» uses the same labels as «ca»."""
    return lang.split("-")[0]


def credit_in(credit: str, lang: str) -> str:
    if credit.startswith(("Generada con IA", "Pictogramas ")):
        for spanish, translated in OWN_CREDITS.get(label_language(lang), ()):
            credit = credit.replace(spanish, translated, 1)
    return credit


def credits_html(assets: list | None = None, lang: str = "es") -> str:
    heading, missing = CREDIT_LABELS.get(label_language(lang), CREDIT_LABELS["es"])
    rows = [f"<li>{html.escape(asset.path)}: {html.escape(asset.alt)} — "
            f"{html.escape(credit_in(asset.credit, lang) if asset.credit else missing)}</li>" for asset in assets or []]
    if not rows:
        return ""
    return f'<footer class="credits"><h2>{heading}</h2><ul>' + "".join(rows) + "</ul></footer>"


def title_of(path: str, source: str, fallback: str = "") -> str:
    """The first level-1 heading; without one, the title given by the caller (brief or project), not the file name."""
    for line in source.splitlines():
        if line.startswith("# "):
            return line[2:].strip()[:160] or path
    return fallback.strip()[:160] or path


def export_html(path: str, source: str, lang: str = "es", assets: list | None = None, title: str = "") -> str:
    title = html.escape(title_of(path, source, title))
    return (f'<!doctype html>\n<html lang="{html.escape(lang)}">\n<head>\n<meta charset="utf-8">\n'
            f'<meta http-equiv="Content-Security-Policy" content="{EXPORT_CSP}">\n'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f"<title>{title}</title>\n<style>{EXPORT_STYLE}</style>\n</head>\n<body>\n"
            f"<main>\n{render_markdown(source, assets)}</main>\n{credits_html(assets, lang)}</body>\n</html>\n")


LUCIDE_LICENSE = Path(__file__).resolve().parent.parent / "data" / "lucide-LICENSE.txt"
LUCIDE_NOTICE_PATH = "LICENSES/lucide-LICENSE.txt"


def uses_lucide(files: list[tuple[str, str]]) -> bool:
    return any("lucide" in content.lower() for _, content in files)


def export_zip(files: list[tuple[str, str]], assets: list | None = None, audios: list | None = None) -> bytes:
    from .assets import credits_text

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path, content in files:
            archive.writestr(path, content.encode("utf-8"))
        for asset in assets or []:  # same relative paths as in the HTML/Markdown, so the ZIP works offline
            archive.writestr(asset.path, asset.data)
        if assets:
            archive.writestr("imagenes/CREDITOS.txt", credits_text(assets).encode("utf-8"))
        for audio in audios or []:
            archive.writestr(audio.path, audio.data)
        if audios:
            from .audios import credits_text as audio_credits
            archive.writestr("audios/CREDITOS.txt", audio_credits(audios).encode("utf-8"))
        # ISC/MIT require the notice to travel with copies of the icons.
        if uses_lucide(files) and LUCIDE_NOTICE_PATH not in {path for path, _ in files}:
            archive.writestr(LUCIDE_NOTICE_PATH, LUCIDE_LICENSE.read_bytes())
    return buffer.getvalue()
