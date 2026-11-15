"""Printable worksheet (ficha.md): A4 layout for screen preview, HTML export and PDF (headless Chromium).

The Markdown stays the single source of truth; this module only dresses it as a professional sheet:
name/date/group header, coloured section cards, numbered exercise boxes, real answer lines and
self-assessment checkboxes. Nothing here runs user code (raw HTML in the source is escaped).
"""
import html
import re

from .materials import EXPORT_CSP, _MD, credits_html, title_of

LABELS = {
    "es": {"name": "Nombre", "date": "Fecha", "group": "Curso / grupo", "mark": "Nota"},
    "ca": {"name": "Nom", "date": "Data", "group": "Curs / grup", "mark": "Nota"},
    "en": {"name": "Name", "date": "Date", "group": "Class / group", "mark": "Mark"},
}
LINE = "\u0001LINE\u0001"

STYLE = """
:root{--ink:#15232f;--brand:#126382;--brand-soft:#e6f1f5;--warm:#fff6dc;--warm-line:#e0b83a;--rule:#9aa9b3}
*{box-sizing:border-box}
html{background:#e9eef1}
body{margin:0;color:var(--ink);font:11pt/1.5 "Atkinson Hyperlegible","Liberation Sans","DejaVu Sans",Arial,sans-serif}
.sheet{background:#fff;width:210mm;min-height:297mm;margin:12px auto;padding:16mm 16mm 14mm;box-shadow:0 2px 12px rgba(0,0,0,.18)}
.sheet-head{display:flex;gap:12mm;align-items:flex-end;border-bottom:3px solid var(--brand);padding-bottom:4mm;margin-bottom:6mm}
.sheet-head h1{margin:0;flex:1;font-size:21pt;line-height:1.15;color:var(--brand)}
.fields{display:grid;grid-template-columns:1fr 1fr 22mm;gap:3mm 6mm;margin:0 0 7mm}
.field{display:flex;gap:2mm;align-items:flex-end;font-size:9.5pt;color:#44566a}
.field i{flex:1;border-bottom:1px solid var(--ink);height:6mm}
.field.wide{grid-column:1 / 3}
.block{margin:0 0 6mm;break-inside:avoid-page}
.block>h2{margin:0 0 2.5mm;font-size:12.5pt;color:var(--brand);text-transform:uppercase;letter-spacing:.04em;display:flex;align-items:center;gap:2.5mm}
.block>h2::before{content:"";width:3mm;height:3mm;border-radius:50%;background:var(--brand)}
.block.goal,.block.remember{padding:3.5mm 5mm;border-radius:3mm}
.block.goal{background:var(--brand-soft);border-left:1.5mm solid var(--brand)}
.block.remember{background:var(--warm);border-left:1.5mm solid var(--warm-line)}
.block.remember>h2{color:#7a5a00}.block.remember>h2::before{background:var(--warm-line)}
.block p{margin:0 0 2mm}.block ul{margin:0 0 2mm;padding-left:5mm}.block li{margin:0 0 1mm}
.block.activities{break-inside:auto}
.block.activities ol{list-style:none;counter-reset:ex;margin:0;padding:0}
.block.activities ol>li{counter-increment:ex;position:relative;margin:0 0 5mm;padding:3.5mm 4mm 3mm 14mm;border:1.2px solid var(--rule);border-radius:3mm;break-inside:avoid-page}
.block.activities ol>li::before{content:counter(ex);position:absolute;left:3.5mm;top:3mm;width:7mm;height:7mm;border-radius:50%;background:var(--brand);color:#fff;font-weight:700;text-align:center;line-height:7mm;font-size:11pt}
.line{display:inline-block;min-width:35mm;width:100%;border-bottom:1px solid var(--ink);height:7.5mm;vertical-align:bottom}
.block table{border-collapse:collapse;width:100%;margin:2mm 0 3mm;break-inside:avoid}
.block th{background:var(--brand-soft);color:var(--brand);text-align:left}
.block th,.block td{border:1px solid var(--rule);padding:2mm 3mm;vertical-align:top;height:9mm}
.block.selfeval ul{list-style:none;padding:0}
.block.selfeval li{display:flex;gap:3mm;align-items:center;margin:0 0 2.5mm}
.block.selfeval li::before{content:"";flex:none;width:5mm;height:5mm;border:1.3px solid var(--ink);border-radius:1mm}
.block img{max-width:100%;max-height:70mm;height:auto;display:block;margin:2mm auto}
.block blockquote{margin:0 0 2mm;padding-left:4mm;border-left:2mm solid var(--rule);color:#44566a}
.credits{font-size:8pt;color:#556;margin-top:6mm}
@page{size:A4;margin:0}
@media print{html{background:#fff}.sheet{margin:0;box-shadow:none;width:auto;min-height:0;padding:0}
 @page{margin:14mm 15mm}}
@media (max-width:215mm){.sheet{width:auto;margin:0;padding:6mm}}
"""


def _kind(index: int, total: int) -> str:
    """Role of a section by position: the template fixes the order (objective, remember, activities, self-assessment)."""
    if index == 0:
        return "goal"
    if index == 1:
        return "remember"
    if index == total - 1 and total >= 4:
        return "selfeval"
    return "activities" if index == 2 else "extra"


def _sections(source: str) -> tuple[str, list[tuple[str, str]]]:
    title, preface, sections, current = "", [], [], None
    for line in source.splitlines():
        if line.startswith("# ") and not title:
            title = line[2:].strip()
        elif line.startswith("## "):
            current = (line[3:].strip(), [])
            sections.append(current)
        elif current is not None:
            current[1].append(line)
        else:
            preface.append(line)
    return "\n".join(preface).strip(), [(name, "\n".join(body).strip()) for name, body in sections]


def worksheet_body(path: str, source: str, lang: str = "es", assets: list | None = None) -> str:
    labels = LABELS.get(lang, LABELS["es"])
    from .assets import data_uri

    env = {"images": {asset.path: {"uri": data_uri(asset), "alt": asset.alt} for asset in assets or []}}
    preface, sections = _sections(source)
    out = [f'<article class="sheet"><header class="sheet-head"><h1>{html.escape(title_of(path, source))}</h1></header>',
           '<div class="fields">'
           f'<div class="field wide">{html.escape(labels["name"])}<i></i></div>'
           f'<div class="field">{html.escape(labels["mark"])}<i></i></div>'
           f'<div class="field">{html.escape(labels["date"])}<i></i></div>'
           f'<div class="field">{html.escape(labels["group"])}<i></i></div></div>']
    if preface:
        out.append(f'<section class="block extra">{_render(preface, env)}</section>')
    for index, (name, body) in enumerate(sections):
        out.append(f'<section class="block {_kind(index, len(sections))}"><h2>{html.escape(name)}</h2>{_render(body, env)}</section>')
    return "".join(out) + "</article>"


def _render(markdown: str, env: dict) -> str:
    markdown = re.sub(r"_{3,}", LINE, markdown)  # blanks become real lines, not emphasis or rules
    rendered = _MD.render(markdown, env)
    rendered = re.sub(r"<p>\s*" + LINE + r"\s*</p>", '<p><span class="line"></span></p>', rendered)
    return rendered.replace(LINE, '<span class="line"></span>')


def worksheet_document(path: str, source: str, lang: str = "es", assets: list | None = None) -> str:
    title = html.escape(title_of(path, source))
    return (f'<!doctype html>\n<html lang="{html.escape(lang)}">\n<head>\n<meta charset="utf-8">\n'
            f'<meta http-equiv="Content-Security-Policy" content="{EXPORT_CSP}">\n'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f"<title>{title}</title>\n<style>{STYLE}</style>\n</head>\n<body>\n"
            f'{worksheet_body(path, source, lang, assets)}{credits_html(assets)}</body>\n</html>\n')
