"""Printable worksheet (ficha.md): A4 layout for screen preview, HTML export and PDF (headless Chromium).

The Markdown stays the single source of truth; this module only dresses it as a professional sheet:
name/date/group header, coloured section cards, numbered exercise boxes, real answer lines and
self-assessment checkboxes. Nothing here runs user code (raw HTML in the source is escaped).
"""
import html
import re

from .calc import COLUMN_MARK, DIVIDE, TIMES
from .materials import EXPORT_CSP, FENCE, _MD, credits_html, label_language, tidy_tables, title_of

LABELS = {
    "es": {"name": "Nombre", "date": "Fecha", "group": "Curso / grupo", "mark": "Nota"},
    "ca": {"name": "Nom", "date": "Data", "group": "Curs / grup", "mark": "Nota"},
    "en": {"name": "Name", "date": "Date", "group": "Class / group", "mark": "Mark"},
}
LINE = "\u0001LINE\u0001"
GAP = "\u0001GAP\u0001"
DASHES = re.compile(r"^([ \t]*)-{3,}[ \t]*$")
CHECKBOX = re.compile(r"^([ \t]*[-*+][ \t]+)\[[ xX]?\][ \t]+", re.MULTILINE)
EXERCISE = re.compile(r"^(\d{1,2}[.)]\s+)")
# Optional last section: printed on its own page, for the teacher. Its heading is fixed per language.
ANSWER_KEY = {"es": "Solucionario", "ca": "Solucionari", "en": "Answer key"}
TEACHER_NOTE = {"es": "Para el docente", "ca": "Per al docent", "en": "For the teacher"}
_ANSWER_NAMES = {name.casefold() for name in ANSWER_KEY.values()} | {"soluciones", "solucions", "answers"}


# Multilevel worksheet: several activities sections named «Activitats · Nivell 1»… Each level prints as a whole sheet
# on its own page (same objective, reminder and self-assessment), so the teacher hands out the page that fits.
LEVEL = re.compile(r"^(?:actividades|activitats|activities)\s*[·:—–-]\s*(.+)$", re.IGNORECASE)


def level_name(name: str) -> str | None:
    match = LEVEL.match(name.strip())
    return match.group(1).strip() if match else None


def is_answer_key(name: str) -> bool:
    return name.strip().rstrip(":").casefold() in _ANSWER_NAMES


def strip_answer_key(source: str) -> str:
    """The worksheet without its answer key section (student copies, DOCX for students)."""
    out, skipping = [], False
    for line in source.splitlines():
        if line.startswith("## "):
            skipping = is_answer_key(line[3:])
        if not skipping:
            out.append(line)
    return "\n".join(out).rstrip() + "\n"

STYLE = """
.pictures { font-size: 2.1em; line-height: 1.5; letter-spacing: .15em; }
.block tr:has(.pictures) td:empty { width: 50%; }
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
.block>h2{break-after:avoid-page}
.block>h2{margin:0 0 2.5mm;font-size:12.5pt;color:var(--brand);text-transform:uppercase;letter-spacing:.04em;display:flex;align-items:center;gap:2.5mm}
.block>h2::before{content:"";width:3mm;height:3mm;border-radius:50%;background:var(--brand)}
.block.goal,.block.remember{padding:3.5mm 5mm;border-radius:3mm}
.block.goal{background:var(--brand-soft);border-left:1.5mm solid var(--brand)}
.block.remember{background:var(--warm);border-left:1.5mm solid var(--warm-line)}
.block.remember>h2{color:#7a5a00}.block.remember>h2::before{background:var(--warm-line)}
.block p{margin:0 0 2mm}.block ul{margin:0 0 2mm;padding-left:5mm}.block li{margin:0 0 1mm}
.block.activities,.block.remember{break-inside:auto}
.block.activities>p{orphans:2;widows:2}.block.activities>h3{break-after:avoid-page}
.block.remember{box-decoration-break:clone;-webkit-box-decoration-break:clone}
.block.remember li{break-inside:avoid-page}
.block.activities ol{list-style:none;counter-reset:ex;margin:0;padding:0}
.block.activities ol>li{counter-increment:ex;position:relative;margin:0 0 5mm;padding:3.5mm 4mm 3mm 14mm;border:1.2px solid var(--rule);border-radius:3mm;break-inside:avoid-page}
.block.activities ol>li::before{content:counter(ex);position:absolute;left:3.5mm;top:3mm;width:7mm;height:7mm;border-radius:50%;background:var(--brand);color:#fff;font-weight:700;text-align:center;line-height:7mm;font-size:11pt}
.line{display:inline-block;min-width:35mm;width:100%;border-bottom:1px solid var(--ink);height:7.5mm;vertical-align:bottom}
.gap{display:inline-block;min-width:32mm;border-bottom:1px solid var(--ink);height:1.1em;vertical-align:baseline}
td .gap{border:0;min-width:0}
.block table{border-collapse:collapse;width:100%;margin:2mm 0 3mm;break-inside:avoid}
.block th{background:var(--brand-soft);color:var(--brand);text-align:left}
.block th,.block td{border:1px solid var(--rule);padding:2mm 3mm;vertical-align:top;height:9mm}
.block.selfeval ul{list-style:none;padding:0}
.block.selfeval li{display:flex;gap:3mm;align-items:center;margin:0 0 2.5mm}
.block.selfeval li::before{content:"";flex:none;width:5mm;height:5mm;border:1.3px solid var(--ink);border-radius:1mm}
.block img{max-width:100%;max-height:70mm;height:auto;display:block;margin:2mm auto}
.block.remember img{max-height:48mm}
.block blockquote{margin:0 0 2mm;padding-left:4mm;border-left:2mm solid var(--rule);color:#44566a}
.sheet+.sheet.leveled{break-before:page}.sheet-head .level{border:1.5px solid var(--brand);border-radius:99px;padding:.5mm 3.5mm;color:var(--brand);font-weight:700;font-size:10pt;white-space:nowrap}table.letters{width:auto;margin:2mm auto 3mm}table.letters td{width:8.5mm;height:8.5mm;padding:0;text-align:center;vertical-align:middle;font:600 13pt/1 "DejaVu Sans Mono",monospace;text-transform:uppercase}
.block.activities ol>li:has(table.columns){break-inside:auto;-webkit-box-decoration-break:clone;box-decoration-break:clone}
.block li:has(table.columns)>p{break-after:avoid-page}
table.columns{table-layout:fixed;break-inside:auto}table.columns tr{break-inside:avoid-page}
.block table.columns td{padding:2.5mm 3mm 3.5mm}table.columns .gap{border:0;min-width:0}
.operation{display:flex;gap:2mm;align-items:flex-start;font-variant-numeric:tabular-nums}
.sum,.division{font:15pt/1.3 "DejaVu Sans Mono",monospace;letter-spacing:.14em;white-space:nowrap}
.sum{margin:3mm auto 0;text-align:right}.sum>span:not(.equals){display:block}
.sum .second{border-bottom:1.6px solid var(--ink);padding:0 0 1mm 1mm}.sum .result{height:9mm}
.sum .partials{height:17mm;border-bottom:1.6px solid var(--ink)}.sum:has(.partials){min-width:24mm}
.division{margin:1mm auto 0;display:grid;grid-template-columns:auto auto;align-content:start}
.division .dividend{padding-right:1.5mm}.division .divisor{border-left:1.6px solid var(--ink);border-bottom:1.6px solid var(--ink);padding:0 5mm 1mm 1.5mm}
.division .result{grid-column:2;border-left:0}
.equals{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
table.crossword{width:auto;table-layout:fixed;margin:2mm auto 4mm}table.crossword td{width:var(--square);height:var(--square);min-width:var(--square);padding:0;text-align:center;vertical-align:middle;font:600 12pt/1 "DejaVu Sans Mono",monospace;border:1.2px solid var(--ink)}
table.crossword td.off{border:0}table.crossword td.start{vertical-align:top;text-align:left;font-size:7pt;padding:.5mm 0 0 .6mm}
.block li:has(table.crossword){break-inside:auto;-webkit-box-decoration-break:clone;box-decoration-break:clone}.block li:has(table.crossword) ul{list-style:none;padding-left:0}.block li:has(table.crossword) li{break-inside:avoid-page}.block li:has(table.crossword)>p{break-after:avoid-page}
.block li:has(.crossword-set)>p{break-inside:avoid-page}table.crossword{break-inside:avoid-page}
.clues{break-inside:avoid-page;columns:2;column-gap:8mm;font-size:10pt;line-height:1.3}.block .clues p{margin:0 0 1mm;break-after:avoid}.block .clues ul+p{margin-top:2mm}
.crossword-set.together,.crossword-set.beside{break-inside:avoid-page}
.crossword-set.beside{display:flex;gap:6mm;align-items:flex-start}.beside>.clues{flex:1;min-width:0;columns:auto}.block .beside>table{flex:none;margin:1mm 0 0}
.sheet:has(.crossword-set) .block{margin-bottom:4mm}.block.activities ol>li:has(.crossword-set){margin-bottom:2mm}
.sheet:has(.crossword-set) .selfeval{margin-bottom:0}.sheet:has(.crossword-set) .selfeval ul{display:flex;flex-wrap:wrap;gap:0 8mm;margin:0}
.block.activities li.option{list-style:none;margin-left:-4mm}
.sheet.answer-key{break-before:page}.sheet.answer-key .sheet-head h1{font-size:17pt}
.teacher-note{font-size:9pt;font-weight:700;color:#7a5a00;background:var(--warm);border:1px solid var(--warm-line);border-radius:2mm;padding:1mm 3mm;white-space:nowrap}
.answer-key ol{margin:0 0 3mm;padding-left:7mm}.answer-key li{margin:0 0 2mm}
.credits{font-size:8pt;color:#556;margin-top:6mm}
@page{size:A4;margin:0}
@media print{html{background:#fff}.sheet{margin:0;box-shadow:none;width:auto;min-height:0;padding:0}
 @page{margin:14mm 15mm}}
@media (max-width:215mm){.sheet{width:auto;margin:0;padding:6mm}.credits{padding:0 6mm}}
@media print{.sheet:has(.crossword-set){padding-bottom:0}}
@media screen and (max-width:215mm){.block.activities ol>li:has(table.crossword){padding-left:4mm}.block.activities ol>li:has(table.crossword)>p:first-child{margin-left:10mm;min-height:7mm}
 table.crossword{--fit:min(var(--square),calc((100vw - 23mm)/var(--columns)))}table.crossword td{width:var(--fit);height:var(--fit);min-width:0;font-size:min(12pt,calc(var(--fit)*.62))}table.crossword td.start{font-size:min(7pt,calc(var(--fit)*.6))}}
@media screen and (max-width:150mm){.crossword-set.beside{display:block}.block .beside>table{margin:2mm auto 4mm}.crossword-set>.clues{columns:auto}}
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


def tidy_answers(source: str, for_docx: bool = False) -> str:
    """Models vary how they write the blanks. Inside a numbered activity, a line of dashes is an answer line (Markdown
    would turn the sentence above into a heading), except a lone «---» after a blank line, which separates activities.
    «- [ ]» becomes a printed box. For DOCX the answer lines are real underscores, one per paragraph, and the operations
    in column take several rows."""
    if for_docx:
        source = _columns_for_docx(source)
    out, inside, fenced = [], False, False
    for line in source.splitlines():
        if FENCE.match(line):
            fenced = not fenced
        if not fenced:
            if line.startswith("#"):
                inside = False
            elif EXERCISE.match(line):
                inside = True
            dashes = DASHES.match(line) if inside else None
            if dashes and (line.rstrip() != "---" or (out and out[-1].strip())):
                line = dashes.group(1) + "____"
            line = CHECKBOX.sub(r"\1☐ ", line)
            if for_docx and re.fullmatch(r"[ \t]*_{3,}[ \t]*", line):
                pad = line[:len(line) - len(line.lstrip())]
                out += ["", pad + "\\_" * 60, ""]
                continue
        out.append(line)
    return "\n".join(out) + ("\n" if source.endswith("\n") else "")


def worksheet_body(path: str, source: str, lang: str = "es", assets: list | None = None, title: str = "",
                   answers: bool = True, version: str = "") -> str:
    """The student sheet; the answer key, if present, goes on a separate page (or is left out with answers=False).
    `version` («Versión B») is printed as a label on both."""
    labels = LABELS.get(label_language(lang), LABELS["es"])
    from .assets import data_uri

    env = {"images": {asset.path: {"uri": data_uri(asset), "alt": asset.alt} for asset in assets or []}}
    preface, all_sections = _sections(tidy_answers(source))
    sections = [section for section in all_sections if not is_answer_key(section[0])]
    keys = [section for section in all_sections if is_answer_key(section[0])]
    heading = html.escape(title_of(path, source, title))
    levels = [section for section in sections if level_name(section[0])]
    out: list[str] = []
    if len(levels) >= 2:
        common = [section for section in sections if not level_name(section[0])]
        first = sections.index(levels[0])
        before = [section for section in common if sections.index(section) < first]
        after = [section for section in common if sections.index(section) > first]
        for level in levels:
            out += _sheet(heading, labels, preface, before, [level], after, env, level_name(level[0]))
    else:
        out += _sheet(heading, labels, preface, sections, [], [], env, version or None)
    if answers and keys:
        key = html.escape(ANSWER_KEY.get(label_language(lang), ANSWER_KEY["es"]))
        note = html.escape(TEACHER_NOTE.get(label_language(lang), TEACHER_NOTE["es"]))
        badge = f'<span class="level">{html.escape(version)}</span>' if version else ""
        out.append(f'<article class="sheet answer-key"><header class="sheet-head"><h1>{key} · {heading}</h1>'
                   f'{badge}<span class="teacher-note">{note}</span></header>')
        out += [f'<section class="block">{_render(body, env)}</section>' for _, body in keys]
        out.append("</article>")
    return "".join(out)


def _sheet(heading: str, labels: dict, preface: str, before: list, levels: list, after: list, env: dict,
           level: str | None = None) -> list[str]:
    badge = f'<span class="level">{html.escape(level)}</span>' if level else ""
    out = [f'<article class="sheet{" leveled" if level else ""}"><header class="sheet-head"><h1>{heading}</h1>{badge}</header>',
           '<div class="fields">'
           f'<div class="field wide">{html.escape(labels["name"])}<i></i></div>'
           f'<div class="field">{html.escape(labels["mark"])}<i></i></div>'
           f'<div class="field">{html.escape(labels["date"])}<i></i></div>'
           f'<div class="field">{html.escape(labels["group"])}<i></i></div></div>']
    if preface:
        out.append(f'<section class="block extra">{_render(preface, env)}</section>')
    if levels:  # goal, remember, this level's activities (titled with the plain heading), self-assessment
        parts = [(name, body, _kind(i, len(before)) if i < 2 else "extra") for i, (name, body) in enumerate(before)]
        parts += [(name.split(level_name(name) or "", 1)[0].rstrip(" ·:—–-"), body, "activities") for name, body in levels]
        parts += [(name, body, "selfeval" if i == len(after) - 1 else "extra") for i, (name, body) in enumerate(after)]
    else:
        parts = [(name, body, _kind(i, len(before))) for i, (name, body) in enumerate(before)]
    for name, body, kind in parts:
        if kind == "selfeval":  # the layout already draws a box for every item
            body = re.sub(r"^([ \t]*[-*+][ \t]+)☐ ", r"\1", body, flags=re.MULTILINE)
        content = (_render(_exercises(body), {**env, "line_breaks": True}) if kind == "activities" else _render(body, env))
        out.append(f'<section class="block {kind}"><h2>{html.escape(name)}</h2>{content}</section>')
    out.append("</article>")
    return out


def _exercises(body: str) -> str:
    """Everything between two numbered activities belongs to the first one, even if the source did not indent it.
    Otherwise a table or an image would fall outside its box and the numbering would start again."""
    out, pad = [], ""
    for line in body.splitlines():
        match = EXERCISE.match(line)
        if match:
            pad = " " * len(match.group(1))
        elif line.startswith("#"):
            pad = ""
        elif pad and line.strip() and not line.startswith(pad):
            line = pad + line.lstrip()
        out.append(line)
    return "\n".join(out)


LETTER_CELL = re.compile(r"<td[^>]*>([^<]*)</td>")


# Calculation sheets in column format (services/calc.py): the header of the table is a row of marks.
OPERATION = re.compile(r"([a-z]'*)\) (\d+) (\S) (\d+) = (\S+)")


def _partials(sign: str, second: str) -> bool:
    """Multiplying by two figures needs room for two partial products and their addition."""
    return sign == TIMES and len(second) == 2


def _columns_for_docx(source: str) -> str:
    """The same operations for Word, which has no such layout: each one in its own column of figures, over several rows."""
    lines, out, position = source.splitlines(), [], 0
    while position < len(lines):
        marks = [cell.strip() for cell in lines[position].strip().strip("|").split("|")]
        if not all(mark == COLUMN_MARK for mark in marks):
            out.append(lines[position])
            position += 1
            continue
        pad = lines[position][:len(lines[position]) - len(lines[position].lstrip())]
        row = lambda cells: f"{pad}| " + " | ".join(cells) + " |"  # noqa: E731
        out += [row(["", ""] * len(marks)), row([":---", "---:"] * len(marks))]
        position += 2
        while position < len(lines) and lines[position].lstrip().startswith("|"):
            drawn = []
            for text in lines[position].strip().strip("|").split("|"):
                operation = OPERATION.fullmatch(text.strip())
                if not operation:
                    drawn.append([("", text.strip())])
                    continue
                letter, first, sign, second, _ = operation.groups()
                blank = r"\_" * 6
                drawn.append([(f"{letter})", rf"{first} \| {second}"), ("", blank), *[("", "")] * 5] if sign == DIVIDE
                             else [(f"{letter})", first), ("", f"{sign} {second}"), ("", blank),
                                   *([("", ""), ("", ""), ("", blank)] if _partials(sign, second) else []), ("", "")])
            for level in range(max(len(cells) for cells in drawn)):
                out.append(row([part for cells in drawn for part in (cells[level] if level < len(cells) else ("", ""))]))
            position += 1
    return "\n".join(out) + ("\n" if source.endswith("\n") else "")


def _in_columns(match: re.Match) -> str:
    """Draws «a) 345 + 278 = ___» as it is worked out on paper. The text stays in reading order for screen readers, and
    a cell that the teacher rewrote in another way is printed as it is."""
    head, _, body = match.group(1).partition("</thead>")
    marks = LETTER_CELL.findall(head.replace("th>", "td>").replace("<th", "<td"))
    if not body or not marks or any(mark.strip() != COLUMN_MARK for mark in marks):
        return match.group(0)

    def cell(found: re.Match) -> str:
        operation = OPERATION.fullmatch(found.group(1).strip())
        if not operation:
            return found.group(0)
        letter, first, sign, second, blank = operation.groups()
        if sign == DIVIDE:  # room below the dividend: two lines per figure of the quotient
            rows = 2 * len(str(int(first) // int(second or 1))) if int(second) else 2
            drawn = (f'<span class="division" style="min-height:{8 + 4.75 * rows:g}mm"><span class="dividend">{first}</span>'
                     f'<span class="equals"> {sign} </span><span class="divisor">{second}</span>'
                     f'<span class="result"><span class="equals"> = </span>{blank}</span></span>')
        else:
            partials = '<span class="partials"></span>' if _partials(sign, second) else ""
            drawn = (f'<span class="sum"><span class="first">{first}</span><span class="second"> {sign} {second}</span>{partials}'
                     f'<span class="result"><span class="equals"> = </span>{blank}</span></span>')
        return f'<td><div class="operation">{letter}) {drawn}</div></td>'

    return f'<table class="columns">{head.replace("<thead>", "<thead hidden>")}</thead>{LETTER_CELL.sub(cell, body)}</table>'


BLOCKED = "■"  # see to_ficha.py
PAPER_WIDTH = 160  # mm left for a grid inside an activity


def _crossword(table: str) -> str:
    def square(found: re.Match) -> str:
        text = found.group(1)
        if text == BLOCKED:
            return f'<td class="off"><span hidden>{BLOCKED}</span></td>'
        return f'<td class="start">{text}</td>' if text.isdigit() else f"<td>{text}</td>"

    columns = len(LETTER_CELL.findall(table.partition("</tr>")[0])) or 1
    return (f'<table class="crossword" style="--columns:{columns};--square:{min(LARGE_SQUARE, PAPER_WIDTH / columns):.2f}mm">'
            f"{LETTER_CELL.sub(square, table)}</table>")


# The grid, a possible note about separate groups and the clues, across and down.
CROSSWORD_SET = re.compile(r'(<table class="crossword" style="--columns:\d+;--square:)[\d.]+(mm">.*?</table>)\s*((?:<p><em>[^<]*</em></p>\s*)?)'
                           r"((?:<p><strong>[^<]*</strong></p>\s*<ul>.*?</ul>\s*){1,2})", re.DOTALL)
# mm: room for the grid with the self-assessment on the same page, room up to the end of the page, a line of a clue.
GRID_HEIGHT, SET_HEIGHT, CLUE_LINE = 98, 125, 5
LARGE_SQUARE, SMALL_SQUARE = 8.5, 6.5
# Wider letters: when the clues are many, the grid stays on the first page and all of them go to the next one.
WIDE_FONT = """
.crossword-set.many{display:block;break-inside:auto}.crossword-set.many>table{margin:2mm auto 4mm}.crossword-set.many>.clues{columns:2}
"""


def _crossword_set(match: re.Match) -> str:
    """Grid and clues together: side by side when the grid is narrow, otherwise the clues below in two columns. The
    squares shrink a little to keep everything on the page; if it does not fit, the clues move to the next one as a block."""
    start, table, note, clues = match.groups()
    rows, columns = table.count("<tr>"), len(LETTER_CELL.findall(table.partition("</tr>")[0])) or 1
    texts = [re.sub(r"<[^>]+>", "", item) for item in re.findall(r"<(?:li|p)>(.*?)</(?:li|p)>", note + clues, re.DOTALL)]

    def height(width: float) -> float:  # about 1.8 mm per letter
        return sum(CLUE_LINE * -(-len(text) * 1.8 // width) + 1 for text in texts)

    square = max(SMALL_SQUARE, min(LARGE_SQUARE, GRID_HEIGHT / rows))
    free = PAPER_WIDTH - 6 - columns * square
    if free >= 60 and max(rows * square, height(free)) <= SET_HEIGHT:
        kind = " beside many" if height(free) > SET_HEIGHT / 2 else " beside"
    else:
        square = min(LARGE_SQUARE, PAPER_WIDTH / columns)
        fits = (SET_HEIGHT - 8 - height(PAPER_WIDTH / 2 - 4) / 2) / rows
        kind = " together" if fits >= min(square, SMALL_SQUARE) else ""
        square = min(square, fits) if kind else square
    return (f'<div class="crossword-set{kind}">{start}{square:.2f}{table}'
            f'<div class="clues">{note}{clues}</div></div>')


def _letter_grid(match: re.Match) -> str:
    """A table of single letters (word search) prints as a square grid, and one with blocked squares as a crossword."""
    cells = LETTER_CELL.findall(match.group(1))
    if BLOCKED in cells and all(cell in ("", BLOCKED) or cell.isdigit() or len(cell) == 1 for cell in cells):
        return _crossword(match.group(1))
    if len(cells) >= 36 and all(len(cell.strip()) == 1 for cell in cells):
        return f'<table class="letters">{match.group(1)}</table>'
    return match.group(0)


# A paragraph, item or cell with nothing but pictures is something to circle, count or join: print it large.
_PICTURE = "[\U0001F000-\U0001FAFF\u2190-\u21FF\u2300-\u27BF\u2B00-\u2BFF]|[0-9#*]\uFE0F?\u20E3"
_PICTURES = re.compile(rf"(<(?:p|li|td)\b[^>]*>)\s*((?:(?:{_PICTURE})[\uFE0F\u200D\U0001F3FB-\U0001F3FF]*\s*)+)(?=</(?:p|li|td)>)")


def _large_pictures(rendered: str) -> str:
    return _PICTURES.sub(lambda match: f'{match.group(1)}<span class="pictures">{match.group(2).strip()}</span>', rendered)


def _render(markdown: str, env: dict) -> str:
    # Blanks become real lines, not emphasis or rules: a full line when alone, a short gap inside a sentence or a cell.
    markdown = re.sub(r"^([ \t]*)_{3,}[ \t]*$", lambda match: match.group(1) + LINE, tidy_tables(markdown), flags=re.MULTILINE)
    markdown = re.sub(r"_{3,}", GAP, markdown)
    rendered = _MD.render(markdown, env)
    # An all-empty header row (calculation grids) is only Markdown syntax: do not print it.
    rendered = re.sub(r"<thead>\s*<tr>(?:\s*<th[^>]*>\s*</th>)+\s*</tr>\s*</thead>", "", rendered)
    rendered = re.sub(r"<p>\s*" + LINE + r"\s*</p>", '<p><span class="line"></span></p>', rendered)
    rendered = re.sub(r"<table>(.*?)</table>", _in_columns, rendered, flags=re.DOTALL)
    rendered = re.sub(r"<table>(.*?)</table>", _letter_grid, rendered, flags=re.DOTALL)
    rendered = CROSSWORD_SET.sub(_crossword_set, rendered)
    # An option with its own box to tick does not need a bullet as well.
    rendered = re.sub(r"<li>(?=\s*(?:<p>)?\s*☐)", '<li class="option">', rendered)
    return _large_pictures(rendered).replace(LINE, '<span class="line"></span>').replace(GAP, '<span class="gap"></span>')


# Worksheets may embed their own font (school joined handwriting, dyslexia): allow data: fonts and nothing else.
WORKSHEET_CSP = EXPORT_CSP.replace("img-src data:;", "img-src data:; font-src data:;")


# Tighter print layout, used by render.render_pdf only when it saves a page: the handwriting lines keep their height.
COMPACT = """@media print{@page{margin:12mm 15mm}.sheet{padding:0}
.sheet-head{padding-bottom:2.5mm;margin-bottom:4mm}.fields{margin-bottom:4.5mm;gap:1.5mm 6mm}
.block{margin-bottom:4mm}.block.goal,.block.remember{padding:2.5mm 5mm}
.block th,.block td{height:7.5mm;padding:1.2mm 3mm}
.block.activities ol>li{margin-bottom:3mm;padding-top:2.5mm;padding-bottom:2mm}.block.activities ol>li:last-child{margin-bottom:0}
.block.activities ol>li::before{top:2mm}
.block.activities ol>li>ul:has(>.option){display:flex;flex-wrap:wrap;gap:0 9mm}
.block.selfeval{margin-bottom:0}.block.selfeval ul{display:flex;flex-wrap:wrap;gap:0 8mm;margin:0}.block.selfeval li{margin-bottom:.8mm}
.block>h2{margin-bottom:1.5mm}}
"""


def style(font: str = "normal") -> str:
    """Layout CSS plus, for the chosen font, its embedded face."""
    from . import fonts
    chosen = fonts.choice(font)
    return STYLE + ("" if chosen == "normal" else WIDE_FONT) + fonts.css(chosen)


def worksheet_document(path: str, source: str, lang: str = "es", assets: list | None = None, title: str = "",
                       answers: bool = True, font: str = "normal") -> str:
    heading = html.escape(title_of(path, source, title))
    return page(heading, worksheet_body(path, source, lang, assets, title, answers) + credits_html(assets, lang), lang, font)


def page(heading: str, body: str, lang: str, font: str = "normal") -> str:
    """Complete printable HTML document around already rendered sheets."""
    return (f'<!doctype html>\n<html lang="{html.escape(lang)}">\n<head>\n<meta charset="utf-8">\n'
            f'<meta http-equiv="Content-Security-Policy" content="{WORKSHEET_CSP}">\n'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f"<title>{heading}</title>\n<style>{style(font)}</style>\n</head>\n<body>\n"
            f'{body}</body>\n</html>\n')
