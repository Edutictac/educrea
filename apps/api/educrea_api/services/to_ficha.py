"""«Convertir en ficha»: printable worksheet (ficha.md) from the validated data of an interactive activity.

Deterministic, no AI call: the same datos.js that feeds the SCORM/HTML activity becomes the paper version, with the
usual four sections of the printable worksheet and an answer key that the layout prints on a teacher page. Shuffles
(matching, ordering) use a seed taken from the title, so converting twice gives the same sheet.
"""

import random
import re

from . import templates

SUPPORTED = ("cuestionario", "escucha", "verdadero_falso", "huecos", "bateria", "emparejar", "ordenar",
             "clasificar", "tarjetas", "lectura", "sopa_letras", "crucigrama")

TEXT = {
    "es": {"goal": "Objetivo", "remember": "Recuerda", "activities": "Actividades",
           "self": "Para terminar: autoevaluación", "key": "Solucionario",
           "practise": "Repasar «{title}» en papel.", "read": "Lee con atención cada enunciado antes de responder.",
           "choose": "Elige la respuesta correcta.", "tf": "Marca si cada afirmación es verdadera (V) o falsa (F).",
           "statement": "Afirmación", "gaps": "Completa los huecos.", "words": "Palabras",
           "match": "Une cada elemento de la columna A con su pareja de la columna B: escribe la letra.",
           "order": "Ordena los pasos: escribe 1, 2, 3… en la columna «Orden».", "step": "Paso",
           "orderhead": "Orden", "classify": "Clasifica cada elemento en su grupo.", "cards": "Responde.",
           "text": "Lee el texto y responde.", "listen": "Lee la transcripción y responde.",
           "selfeval": ["Sé responder a las preguntas sin mirar los apuntes.", "Puedo explicar mis respuestas.",
                        "He revisado la ficha antes de entregarla."],
           "true": "V", "false": "F", "open": "Respuesta orientativa: ",
           "search": "Busca estas palabras en la sopa de letras. Están en horizontal, en vertical o en diagonal, siempre "
                     "de izquierda a derecha o de arriba abajo, y sin tildes.", "clues": "Escribe la palabra que corresponde a cada pista.",
           "found": "Solución de la sopa de letras:", "row": "fila", "col": "columna",
           "cross": "Lee las pistas y completa el crucigrama.", "across": "Horizontales", "down": "Verticales",
           "solved": "Solución del crucigrama:"},
    "va": {"goal": "Objectiu", "remember": "Recorda", "activities": "Activitats",
           "self": "Per a acabar: autoavaluació", "key": "Solucionari",
           "practise": "Repassar «{title}» en paper.", "read": "Llig amb atenció cada enunciat abans de respondre.",
           "choose": "Tria la resposta correcta.", "tf": "Marca si cada afirmació és vertadera (V) o falsa (F).",
           "statement": "Afirmació", "gaps": "Completa els buits.", "words": "Paraules",
           "match": "Uneix cada element de la columna A amb la seua parella de la columna B: escriu la lletra.",
           "order": "Ordena els passos: escriu 1, 2, 3… en la columna «Ordre».", "step": "Pas",
           "orderhead": "Ordre", "classify": "Classifica cada element en el seu grup.", "cards": "Respon.",
           "text": "Llig el text i respon.", "listen": "Llig la transcripció i respon.",
           "selfeval": ["Sé respondre les preguntes sense mirar els apunts.", "Puc explicar les meues respostes.",
                        "He revisat la fitxa abans d'entregar-la."],
           "true": "V", "false": "F", "open": "Resposta orientativa: ",
           "search": "Busca estes paraules en la sopa de lletres. Estan en horitzontal, en vertical o en diagonal, "
                     "sempre d'esquerra a dreta o de dalt a baix, i sense accents.", "clues": "Escriu la paraula que correspon a cada pista.",
           "found": "Solució de la sopa de lletres:", "row": "fila", "col": "columna",
           "cross": "Llig les pistes i completa els mots encreuats.", "across": "Horitzontals", "down": "Verticals",
           "solved": "Solució dels mots encreuats:"},
    "en": {"goal": "Objective", "remember": "Remember", "activities": "Activities",
           "self": "To finish: self-assessment", "key": "Answer key",
           "practise": "Review «{title}» on paper.", "read": "Read each question carefully before answering.",
           "choose": "Choose the correct answer.", "tf": "Mark each statement as true (T) or false (F).",
           "statement": "Statement", "gaps": "Fill in the gaps.", "words": "Words",
           "match": "Match each item in column A with its pair in column B: write the letter.",
           "order": "Put the steps in order: write 1, 2, 3… in the «Order» column.", "step": "Step",
           "orderhead": "Order", "classify": "Classify each item into its group.", "cards": "Answer.",
           "text": "Read the text and answer.", "listen": "Read the transcript and answer.",
           "selfeval": ["I can answer the questions without looking at my notes.", "I can explain my answers.",
                        "I checked the worksheet before handing it in."],
           "true": "T", "false": "F", "open": "Sample answer: ",
           "search": "Find these words in the word search. They run across, down or diagonally, always left to right "
                     "or top to bottom, without accents.", "clues": "Write the word that matches each clue.",
           "found": "Word search solution:", "row": "row", "col": "column",
           "cross": "Read the clues and complete the crossword.", "across": "Across", "down": "Down",
           "solved": "Crossword solution:"},
}
TEXT["ca"] = templates.catalanise(TEXT["va"])


# Square of a crossword that is not part of any word. The layout and the DOCX filter leave it blank.
BLOCKED = "■"


def _grid_table(rows: list[list[str]]) -> list[str]:
    return ["   |" + " |" * len(rows[0]), "   |" + "---|" * len(rows[0])] + ["   | " + " | ".join(row) + " |" for row in rows]


class Unsupported(ValueError):
    pass


def _clean(value: str) -> str:
    """One line of plain text: no Markdown headings, tables or blanks that would break the layout."""
    value = re.sub(r"\s+", " ", str(value)).strip()
    value = value.replace("|", "/")
    return re.sub(r"^(#+|[-*+]|\d{1,2}[.)])\s", "", value)


def _image(item: dict, indent: str = "   ") -> list[str]:
    path = item.get("image") or ""
    return [f"{indent}![{_clean(item.get('alt') or '')}]({path})", ""] if path else []


def _letter(index: int) -> str:
    return chr(97 + index)


class _Sheet:
    def __init__(self, language: str):
        self.t = TEXT.get(language, TEXT["es"])
        self.lines: list[str] = []
        self.key: list[str] = []
        self.key_extra: list[str] = []

    def exercise(self, prompt: str, body: list[str], answer: str) -> None:
        self.lines += [f"{len(self.key) + 1}. **{_clean(prompt)}**", ""] + body + [""]
        self.key.append(f"{len(self.key) + 1}. {answer}")

    # One numbered exercise per question: options as a sub-list with a box to tick.
    def questions(self, questions: list[dict]) -> None:
        for question in questions:
            options = [f"   - ☐ {_letter(i)}) {_clean(option)}" for i, option in enumerate(question["options"])]
            right = question["answer"]
            self.exercise(question["text"], _image(question) + options,
                          f"{_letter(right)}) {_clean(question['options'][right])}")

    def true_false(self, statements: list[dict]) -> None:
        t = self.t
        rows = [f"   | {t['statement']} | {t['true']} | {t['false']} |", "   |---|---|---|"]
        rows += [f"   | {_clean(item['text'])} |  |  |" for item in statements]
        self.exercise(t["tf"], rows, "; ".join(f"{_letter(i)}) {t['true'] if item['answer'] else t['false']}"
                                               for i, item in enumerate(statements)))

    def gaps(self, items: list[dict], mode: str, seed: str) -> None:
        body = []
        if mode == "bank":
            words = [item["answers"][0] for item in items]
            random.Random(seed).shuffle(words)
            body += [f"   *{self.t['words']}: {' – '.join(_clean(word) for word in words)}*", ""]
        for i, item in enumerate(items):
            body += [f"   {_letter(i)}) {_clean(item['text'])}", ""]
        self.exercise(self.t["gaps"], body, "; ".join(f"{_letter(i)}) {_clean(item['answers'][0])}"
                                                      for i, item in enumerate(items)))

    def match(self, pairs: list[dict], seed: str) -> None:
        right = list(range(len(pairs)))
        random.Random(seed).shuffle(right)
        rows = ["   | A |  | B |", "   |---|---|---|"]
        rows += [f"   | {i + 1}. {_clean(pair['left'])} |  | {_letter(i)}) {_clean(pairs[right[i]]['right'])} |"
                 for i, pair in enumerate(pairs)]
        where = {original: position for position, original in enumerate(right)}
        self.exercise(self.t["match"], rows, "; ".join(f"{i + 1} – {_letter(where[i])}" for i in range(len(pairs))))

    def order(self, items: list[dict], seed: str) -> None:
        shown = list(range(len(items)))
        random.Random(seed).shuffle(shown)
        if shown == sorted(shown):  # never print it already ordered
            shown = shown[1:] + shown[:1]
        rows = [f"   | {self.t['orderhead']} | {self.t['step']} |", "   |---|---|"]
        rows += [f"   |  | {_clean(items[i]['text'])} |" for i in shown]
        self.exercise(self.t["order"], rows, "; ".join(f"{position + 1}. {_clean(items[i]['text'])}"
                                                       for position, i in enumerate(range(len(items)))))

    def classify(self, groups: list[str], items: list[dict], seed: str) -> None:
        names = [_clean(item["text"]) for item in items]
        random.Random(seed).shuffle(names)
        height = max(sum(1 for item in items if item["group"] == g) for g in range(len(groups)))
        rows = [f"   *{' – '.join(names)}*", "", "   | " + " | ".join(_clean(g) for g in groups) + " |",
                "   |" + "---|" * len(groups)]
        rows += ["   |" + "  |" * len(groups)] * height
        answer = "; ".join(f"{_clean(group)}: " + ", ".join(_clean(item["text"]) for item in items if item["group"] == g)
                           for g, group in enumerate(groups))
        self.exercise(self.t["classify"], rows, answer)

    def cards(self, cards: list[dict]) -> None:
        for card in cards:
            self.exercise(card["front"], _image(card) + ["   ____", "", "   ____"], _clean(card["back"]))

    def word_search(self, entries: list[dict], seed: str, language: str) -> None:
        from . import puzzles
        t, words = self.t, [entry["word"] for entry in entries]
        grid, placements = puzzles.word_search(words, seed, language)
        arrows = {(0, 1): "→", (1, 0): "↓", (1, 1): "↘", (-1, 1): "↗"}

        listed = sorted(_clean(word).upper() for word in words)
        self.exercise(t["search"], [f"   *{' – '.join(listed)}*", ""] + _grid_table(grid), "; ".join(
            f"{_clean(word).upper()} ({t['row']} {p['row'] + 1}, {t['col']} {p['col'] + 1} {arrows[(p['dr'], p['dc'])]})"
            for word, p in zip(words, placements)))
        clues = [entries[i] for i in random.Random(seed + "clues").sample(range(len(entries)), len(entries))]
        self.exercise(t["clues"], [f"   - {_clean(entry['clue'])} ____" for entry in clues],
                      "; ".join(f"{_clean(entry['clue'])} → {_clean(entry['word']).upper()}" for entry in clues))
        used = set().union(*(puzzles.cells(p) for p in placements))
        solved = [[letter if (r, c) in used else "·" for c, letter in enumerate(row)] for r, row in enumerate(grid)]
        self.key_extra += ["", f"**{t['found']}**", ""] + [line[3:] for line in _grid_table(solved)]

    def crossword(self, entries: list[dict], language: str) -> None:
        from . import puzzles
        t, words = self.t, [entry["word"] for entry in entries]
        hints = templates.PUZZLE_LABELS[language]
        board = puzzles.crossword(words)
        blank = [[BLOCKED] * board["cols"] for _ in range(board["rows"])]
        solved = [list(row) for row in blank]
        for p in board["placements"]:
            for i, letter in enumerate(p["word"]):
                row, col = p["row"] + p["dr"] * i, p["col"] + p["dc"] * i
                solved[row][col] = letter
                if blank[row][col] == BLOCKED:
                    blank[row][col] = ""
        for p in board["placements"]:
            blank[p["row"]][p["col"]] = str(p["number"])
        body, answer = [f"   *{hints['puzzleHint']}*", ""] + _grid_table(blank) + [""], []
        if board["groups"] > 1:
            body += [f"   *{hints['separateGroups']}*", ""]
        for heading, down in ((t["across"], 0), (t["down"], 1)):
            group = [p for p in board["placements"] if p["dr"] == down]
            if group:
                body += [f"   **{heading}**", ""] + [f"   - **{p['number']}** {_clean(entries[p['index']]['clue'])}" for p in group] + [""]
                answer.append(f"{heading}: " + "; ".join(f"{p['number']} {_clean(words[p['index']]).upper()}" for p in group))
        self.exercise(t["cross"], body, ". ".join(answer))
        self.key_extra += ["", f"**{t['solved']}**", ""] + [line[3:] for line in _grid_table(solved)]

    def reading(self, sections: list[dict], language: str) -> None:
        more = templates.LABELS[language]["more"]
        for section in sections:
            # A heading closes the box of the previous question; bold text would stay inside it.
            self.lines += [f"### {_clean(section['heading'])}", ""] + _image(section, "") + [_clean(section["text"]), ""]
            if (section.get("more") or "").strip():  # on screen it unfolds; it may hold what the question asks about
                self.lines += [f"> **{more}.** {_clean(section['more'])}", ""]
            if section.get("question"):
                self.questions([section["question"]])

    def markdown(self, title: str, intro: str, preface: list[str]) -> str:
        t = self.t
        self_eval = "\n".join(f"- {line}" for line in t["selfeval"])
        activities = "\n".join(preface + self.lines).strip()
        return (f"# {_clean(title)}\n\n## {t['goal']}\n\n{t['practise'].format(title=_clean(title))}\n\n"
                f"## {t['remember']}\n\n- {_clean(intro) or t['read']}\n\n## {t['activities']}\n\n{activities}\n\n"
                f"## {t['self']}\n\n{self_eval}\n\n## {t['key']}\n\n" + "\n".join(self.key + self.key_extra) + "\n")


NEXT_BUTTON = re.compile(r'\b(?:prem|pulsa|press|tap|click)\s+(?:(?:el bot(?:ó|ón)|the)\s+)?'
                         r'[«“"]?continu(?:ar|e)\b[»”"]?(?:\s+button)?', re.I)
WHEN = re.compile(r"(?:quan|cuando|when|en acabar|al acabar|al terminar|después de|després de|after|once|si|if|per a|para|to)\b", re.I)


def paper_intro(text: str) -> str:
    """The reading task without the instruction to advance on screen, always in whole sentences."""
    if not NEXT_BUTTON.search(text):
        return text
    kept = []
    for sentence in re.split(r"(?<=[.!?])\s+", text.strip()):
        button = NEXT_BUTTON.search(sentence)
        if button is None:
            kept.append(sentence)
            continue
        task = re.sub(r"[\s,;:]*(?:\b(?:i|y|and)\s*)?$", "", sentence[:button.start()], flags=re.I)
        if WHEN.match(task):  # «Cuando termines, pulsa Continuar» says nothing on paper
            task = ""
        then = re.match(r",?\s*(i|y|and)\s+(.+)", sentence[button.end():], re.I | re.S)
        if then:
            kept.append(f"{task} {then[1]} {then[2]}" if task else then[2][0].upper() + then[2][1:])
        elif task:
            kept.append(task + ".")
    return " ".join(kept)


def ficha_from_data(template_id: str, content: str) -> str:
    """ficha.md for an interactive activity. Raises Unsupported or ValueError (invalid data)."""
    if template_id not in SUPPORTED:
        raise Unsupported(template_id)
    problems = templates.validate_data(template_id, content)
    if problems:
        raise ValueError("; ".join(problems))
    data = templates.parse_data(content)
    language = data.get("language") if data.get("language") in TEXT else "es"
    sheet, seed, preface = _Sheet(language), data["title"], []
    if template_id in ("cuestionario", "escucha"):
        if template_id == "escucha" and data.get("transcript"):
            preface = [f"*{sheet.t['listen']}*", "", _clean(data["transcript"]), ""]
        sheet.questions(data["questions"])
    elif template_id == "verdadero_falso":
        sheet.true_false(data["statements"])
    elif template_id == "huecos":
        sheet.gaps(data["items"], data.get("mode", "bank"), seed)
    elif template_id == "bateria":
        for block in data["blocks"]:
            if block["type"] == "choice":
                sheet.questions(block["questions"])
            elif block["type"] == "true_false":
                sheet.true_false(block["statements"])
            else:
                sheet.gaps(block["items"], block.get("mode", "bank"), seed)
    elif template_id == "emparejar":
        sheet.match(data["pairs"], seed)
    elif template_id == "ordenar":
        sheet.order(data["items"], seed)
    elif template_id == "clasificar":
        sheet.classify(data["groups"], data["items"], seed)
    elif template_id == "tarjetas":
        sheet.cards(data["cards"])
    elif template_id == "sopa_letras":
        sheet.word_search(data["words"], seed, language)
    elif template_id == "crucigrama":
        sheet.crossword(data["words"], language)
    else:
        preface = [f"*{sheet.t['text']}*", ""]
        sheet.reading(data["sections"], language)
    intro = data.get("instructions", "")
    if template_id == "lectura":
        intro = paper_intro(intro)
    return sheet.markdown(data["title"], intro, preface)
