"""Versions A/B/C of a printable worksheet (ficha.md), each with its own answer key. No AI call, nothing is stored.

Version A is the worksheet as written. The others change the order of the exercises, of the options in multiple choice
questions and of the statements or sentences inside an exercise. A wrong answer key is worse than a less shuffled sheet,
so an exercise is only shuffled inside when its answer can be rewritten for certain; otherwise it is left untouched.
"""
import html
import random
import re

from . import worksheet
from .calc import _letter as _label
from .materials import credits_html, label_language, title_of

LETTERS = "ABC"
LABEL = {"es": "Versión", "ca": "Versió", "en": "Version"}
NUMBERED = re.compile(r"^(\d{1,2})([.)]\s+)")
ITEM = re.compile(r"^(\s*(?:[-*+]\s+)?(?:☐\s*)?)([a-h])(\)\s+)(.*)$")
BOX = re.compile(r"^(\s*[-*+]\s+☐\s*)(.*)$")
# An exercise that mentions another one, or options such as «all of the above», only make sense in their place.
CROSS = re.compile(r"\b(?:ejercicios?|actividad(?:es)?|preguntas?|apartados?|exercicis?|activitats?|preguntes|apartats?|"
                   r"exercises?|questions?|activit(?:y|ies))\s+(?:n\.?º\s*)?(?:\d|[a-h]\)|anterior|siguiente|següent)|"
                   r"\banterior(?:es|s)?\b|\bprevious\b|\babove\b", re.IGNORECASE)
RELATIVE = re.compile(r"\b(?:todas|ninguna|ambas|totes|cap|ambdues|all|none|both)\b.*\b(?:anterior|correct|above|of (?:them|these)|"
                      r"les dues|las dos)|\b[a-h]\)?\s+(?:y|i|and|o|or)\s+[a-h]\b", re.IGNORECASE)
KEY_LETTER = re.compile(r"^(\**)([a-h])(\)?\**[).:]?\**)(?=\s|$)\s*(.*)$", re.DOTALL)
KEY_PART = re.compile(r"(?:^|(?<=[\s;,.]))\**([a-h])\)\**\s*")

CELL = re.compile(r"(?<=\| )([a-z]'*)\) ([^|]*?_{3,})(?= \|)")


class NotPossible(ValueError):
    """The worksheet cannot be turned into versions; the message is shown to the teacher."""


def _split(lines: list[str]) -> tuple[list[str], list[list[str]]]:
    """Lines before the first numbered item, and one block per item. Items must be numbered 1, 2, 3…"""
    preface, blocks = [], []
    for line in lines:
        match = NUMBERED.match(line)
        if match:
            if int(match.group(1)) != len(blocks) + 1:
                raise NotPossible("la numeración no es correlativa")
            blocks.append([line])
        else:
            (blocks[-1] if blocks else preface).append(line)
    return preface, blocks


def _split_key(lines: list[str]) -> tuple[list[str], list[list[str]], list[str]]:
    """As _split, plus a tail for what follows the last answer under its own bold title (a solved word search)."""
    preface, blocks = _split(lines)
    tail: list[str] = []
    if blocks:
        last = blocks[-1]
        for i in range(1, len(last)):
            if last[i].startswith("**"):
                blocks[-1], tail = last[:i], last[i:]
                break
    return preface, blocks, tail


def _in_order(preface: list[str], blocks: list[list[str]]) -> bool:
    """False when the exercises depend on each other: cross references, or shared text or headings between them."""
    if CROSS.search("\n".join(preface + [line for block in blocks for line in block if not (ITEM.match(line) or BOX.match(line))])):
        return False
    for block in blocks:
        answered = False
        for line in block[1:]:
            if line.startswith("**") or (line.strip() == "---" and line[:1] == "-"):
                return False
            special = ITEM.match(line) or BOX.match(line) or line.lstrip()[:1] in ("|", "!") or "___" in line
            if special:
                answered = True
            elif answered and line.strip() and not line[0].isspace() and not re.match(r"[-*+]\s", line):
                return False
    return True


def _order(count: int, rng: random.Random) -> list[int]:
    """A random order different from the original one."""
    order = list(range(count))
    while count > 1 and order == sorted(order):
        rng.shuffle(order)
    return order


def _items(block: list[str], pattern: re.Pattern) -> tuple[int, list[list[str]], list[str]] | None:
    """Consecutive items of an exercise: (first line, one list of lines per item, lines after them)."""
    starts = [i for i, line in enumerate(block) if i and pattern.match(line)]
    if len(starts) < 2:
        return None
    ends = starts[1:] + [len(block)]
    items = [block[a:b] for a, b in zip(starts, ends)]
    extra = [any(line.strip() for line in item[1:]) for item in items]
    after: list[str] = []
    if not any(extra[:-1]):  # one line each: whatever follows the last one is not part of it
        items[-1], after = items[-1][:1], items[-1][1:]
    return starts[0], items, after


def _rebuild(block: list[str], first: int, items: list[list[str]], after: list[str], order: list[int]) -> list[str]:
    """Items in the new order; each position keeps its letter and its blank lines."""
    out = block[:first]
    for position, source in enumerate(order):
        lines = list(items[source])
        while len(lines) > 1 and not lines[-1].strip():
            lines.pop()
        match = ITEM.match(lines[0])
        if match:
            lines[0] = f"{match[1]}{chr(97 + position)}{match[3]}{match[4]}"
        blanks = 0
        for line in reversed(items[position][1:]):
            if line.strip():
                break
            blanks += 1
        out += lines + [""] * blanks
    return out + after


def _plain(text: str) -> str:
    return re.sub(r"[\W_]+", " ", text).strip().casefold()


def _shuffle_options(block: list[str], answer: str | None, rng: random.Random) -> tuple[list[str], str | None] | None:
    """Multiple choice with one right option, known by its letter or by its exact text."""
    lettered = _items(block, ITEM)
    found = lettered or _items(block, BOX)
    if not found:
        return None
    first, items, after = found
    texts = [(ITEM.match(item[0])[4] if lettered else BOX.match(item[0])[2]) for item in items]
    if any(RELATIVE.search(text) or CROSS.search(text) or "___" in text for text in texts):
        return None
    if lettered and [ITEM.match(item[0])[2] for item in items] != [chr(97 + i) for i in range(len(items))]:
        return None
    order = _order(len(items), rng)
    shuffled = _rebuild(block, first, items, after, order)
    if answer is None:
        return (shuffled, None) if all("☐" in item[0] for item in items) else None
    match = KEY_LETTER.match(answer) if lettered else None
    if match:
        right = ord(match[2]) - 97
        # After the letter, only that option's text (and perhaps a comment): «a y c» has two right answers.
        if right >= len(items) or re.search(r"\b[a-h]\)", match[4]) or (
                _plain(match[4]) and not f"{_plain(match[4])} ".startswith(f"{_plain(texts[right])} ")):
            return None
        return shuffled, f"{match[1]}{chr(97 + order.index(right))}{match[3]} {match[4]}".rstrip()
    if [_plain(text) for text in texts].count(_plain(answer)) == 1:
        return shuffled, answer
    return None


def _answer_parts(answer: str, count: int) -> list[str] | None:
    """«a) V; b) F» as ["V", "F"], only if there is exactly one part per item."""
    pieces = KEY_PART.split(answer)
    if pieces[0].strip() or pieces[1::2] != [chr(97 + i) for i in range(count)]:
        return None
    parts = [piece.strip().rstrip(";,").strip() for piece in pieces[2::2]]
    return parts if all(parts) else None


def _shuffle_parts(block: list[str], answer: str | None, rng: random.Random) -> tuple[list[str], str | None] | None:
    """Statements of a true/false table, or lettered sentences with gaps. Questions keep their order: they may build up."""
    rows = [i for i, line in enumerate(block) if line.lstrip().startswith("|")]
    if rows:
        if len(rows) < 4 or rows != list(range(rows[0], rows[-1] + 1)):
            return None
        body = rows[2:]
        cells = [[cell.strip() for cell in block[i].strip().strip("|").split("|")] for i in body]
        if any(len(row) != 3 or not row[0] or any(cell not in ("", "☐") for cell in row[1:]) for row in cells):
            return None
        if any(re.match(r"(?:\d+|[a-h])[.)]\s", row[0]) for row in cells):
            return None
        first, items, after = body[0], [[block[i]] for i in body], block[body[-1] + 1:]
    else:
        found = _items(block, ITEM)
        if not found:
            return None
        first, items, after = found
        if [ITEM.match(item[0])[2] for item in items] != [chr(97 + i) for i in range(len(items))]:
            return None
        if any("?" in "".join(item) or not re.search(r"_{3,}", item[0]) for item in items):
            return None
    order = _order(len(items), rng)
    shuffled = _rebuild(block, first, items, after, order)
    if answer is None:
        return shuffled, None
    parts = _answer_parts(answer, len(items))
    if parts is None:
        return None
    return shuffled, "; ".join(f"{chr(97 + i)}) {parts[source]}" for i, source in enumerate(order))


def _shuffle_grid(block: list[str], answer: str | None, rng: random.Random) -> tuple[list[str], str | None] | None:
    """Calculation sheets: a table whose cells are «a) 75 + 47 = ___». The operations move, the letters stay."""
    rows = [i for i, line in enumerate(block) if line.lstrip().startswith("|")][2:]
    cells = [(i, match) for i in rows for match in CELL.finditer(block[i])]
    count = len(cells)
    if count < 2 or [match[1] for _, match in cells] != [_label(i) for i in range(count)]:
        return None
    if any(len(CELL.findall(block[i])) != sum(1 for cell in block[i].strip().strip("|").split("|") if cell.strip()) for i in rows):
        return None
    order = _order(count, rng)
    queue = iter(order)
    out = list(block)
    for i in rows:
        out[i] = CELL.sub(lambda match: f"{match[1]}) {cells[next(queue)][1][2]}", block[i])
    if answer is None:
        return out, None
    pieces = re.split(r"(?:^|;\s*)([a-z]'*)\)\s*", answer)
    if pieces[0].strip() or pieces[1::2] != [_label(i) for i in range(count)]:
        return None
    results = [piece.strip() for piece in pieces[2::2]]
    return out, "; ".join(f"{_label(i)}) {results[source]}" for i, source in enumerate(order))


def _shuffle_inside(block: list[str], key: list[str] | None, rng: random.Random) -> tuple[list[str], list[str] | None]:
    if CROSS.search("\n".join(block)):
        return block, key
    answer = None
    if key is not None:
        if any(line.lstrip()[:1] in ("|", "!") for line in key):
            return block, key
        answer = " ".join(line.strip() for line in [NUMBERED.sub("", key[0])] + key[1:] if line.strip())
    done = _shuffle_options(block, answer, rng) or _shuffle_grid(block, answer, rng) or _shuffle_parts(block, answer, rng)
    if not done:
        return block, key
    return done[0], None if key is None else [f"{NUMBERED.match(key[0])[0]}{done[1]}"]


def _join(preface: list[str], blocks: list[list[str]], tail: list[str] = []) -> str:
    out = list(preface)
    for number, block in enumerate(blocks, 1):
        out += [NUMBERED.sub(lambda match: f"{number}{match[2]}", block[0])] + block[1:]
        if len(block) > 1 and block[-1].strip():
            out.append("")
    return "\n".join(out + ([""] if tail else []) + tail).strip()


def make(source: str, count: int) -> list[str]:
    """`count` worksheets in Markdown; the first is the original."""
    preface, sections = worksheet._sections(worksheet.tidy_answers(source))
    students = [i for i, (name, _) in enumerate(sections) if not worksheet.is_answer_key(name)]
    keys = [i for i, (name, _) in enumerate(sections) if worksheet.is_answer_key(name)]
    if any(worksheet.level_name(sections[i][0]) for i in students):
        raise NotPossible("la ficha multinivel ya reparte hojas distintas")
    if len(students) < 3 or len(keys) > 1:
        raise NotPossible("no se reconoce la sección de actividades")
    where = students[2]
    intro, exercises = _split(sections[where][1].splitlines())
    key_intro, answers, tail = _split_key(sections[keys[0]][1].splitlines()) if keys else ([], None, [])
    if not exercises:
        raise NotPossible("no hay actividades numeradas")
    if answers is not None and len(answers) != len(exercises):
        raise NotPossible("el solucionario no tiene una respuesta por actividad")
    movable = _in_order(intro, exercises)
    title = next((line[2:] for line in source.splitlines() if line.startswith("# ")), "")

    def build(blocks: list[list[str]], replies: list[list[str]] | None) -> str:
        body = {where: _join(intro, blocks)}
        if keys:
            body[keys[0]] = _join(key_intro, replies or [], tail)
        return "\n\n".join(([f"# {title}"] if title else []) + ([preface] if preface else [])
                           + [f"## {name}\n\n{body.get(i, text)}" for i, (name, text) in enumerate(sections)]) + "\n"

    sheets, seen = [source], {_join(intro, exercises)}
    for attempt in range(40):
        if len(sheets) == count:
            break
        rng = random.Random(f"{title}|{attempt}")
        pairs = [_shuffle_inside(block, answers[i] if answers is not None else None, rng) for i, block in enumerate(exercises)]
        if movable:
            pairs = [pairs[i] for i in _order(len(pairs), rng)]
        blocks = [block for block, _ in pairs]
        shown = _join(intro, blocks)
        if shown not in seen:
            seen.add(shown)
            sheets.append(build(blocks, [reply for _, reply in pairs if reply is not None] if keys else None))
    if len(sheets) < count:
        raise NotPossible("no hay bastantes preguntas u opciones que cambiar de orden")
    return sheets


def document(path: str, source: str, count: int, lang: str = "es", assets: list | None = None, title: str = "",
             answers: bool = True, font: str = "normal") -> str:
    """One printable document: the student sheets first and then, for the teacher, one answer key per version."""
    label = LABEL.get(label_language(lang), LABEL["es"])
    students, teacher = [], []
    for letter, sheet in zip(LETTERS, make(source, count)):
        student, _, key = worksheet.worksheet_body(path, sheet, lang, assets, title, answers, f"{label} {letter}").partition(
            '<article class="sheet answer-key">')
        students.append(student)
        if key:
            teacher.append('<article class="sheet answer-key">' + key)
    heading = html.escape(title_of(path, source, title))
    return worksheet.page(heading, "".join(students + teacher) + credits_html(assets, lang), lang, font)
