"""Calculation worksheet («Fitxa de càlcul»): operations and their results are generated here, never by the AI.

The teacher chooses the operations, the size of the numbers and how many; the seed makes the sheet reproducible and
«New operations» just changes it. The result is a normal ficha.md (same layout, PDF, student PDF and DOCX), with one
numbered exercise per kind of operation and the answer key on the teacher page. The AI may later add word problems
after these exercises, but the engine checks that the generated operations and their answers stay untouched.
"""

import random

OPS = ("add", "sub", "mul", "div", "mixed")
MIN_COUNT, MAX_COUNT, DEFAULT_COUNT = 4, 40, 12
COLUMNS = 3
TIMES, DIVIDE, MINUS = "×", ":", "−"

TEXT = {
    "es": {"goal": "Objetivo", "remember": "Recuerda", "activities": "Actividades",
           "self": "Para terminar: autoevaluación", "key": "Solucionario",
           "aim": "Practicar el cálculo: {ops}.",
           "names": {"add": "sumas", "sub": "restas", "mul": "multiplicaciones", "div": "divisiones",
                     "mixed": "operaciones combinadas"},
           "do": {"add": "Resuelve las sumas.", "sub": "Resuelve las restas.", "mul": "Resuelve las multiplicaciones.",
                  "div": "Resuelve las divisiones.", "mixed": "Resuelve las operaciones combinadas."},
           "tips": {"add": "En las sumas, empieza por las unidades y acuérdate de lo que te llevas.",
                    "sub": "En las restas, el número mayor va arriba; comprueba sumando el resultado y el sustraendo.",
                    "mul": "Repasa las tablas de multiplicar que necesites.",
                    "div": "Comprueba la división: divisor × cociente = dividendo.",
                    "mixed": "Primero los paréntesis, después multiplicaciones y divisiones, y al final sumas y restas."},
           "selfeval": ["Sé resolver las operaciones sin ayuda.", "Compruebo los resultados.",
                        "Escribo los números de forma clara y ordenada."]},
    "va": {"goal": "Objectiu", "remember": "Recorda", "activities": "Activitats",
           "self": "Per a acabar: autoavaluació", "key": "Solucionari",
           "aim": "Practicar el càlcul: {ops}.",
           "names": {"add": "sumes", "sub": "restes", "mul": "multiplicacions", "div": "divisions",
                     "mixed": "operacions combinades"},
           "do": {"add": "Resol les sumes.", "sub": "Resol les restes.", "mul": "Resol les multiplicacions.",
                  "div": "Resol les divisions.", "mixed": "Resol les operacions combinades."},
           "tips": {"add": "En les sumes, comença per les unitats i recorda el que te'n portes.",
                    "sub": "En les restes, el número més gran va dalt; comprova-ho sumant el resultat i el subtrahend.",
                    "mul": "Repassa les taules de multiplicar que necessites.",
                    "div": "Comprova la divisió: divisor × quocient = dividend.",
                    "mixed": "Primer els parèntesis, després multiplicacions i divisions, i al final sumes i restes."},
           "selfeval": ["Sé resoldre les operacions sense ajuda.", "Comprove els resultats.",
                        "Escric els números de manera clara i ordenada."]},
    "en": {"goal": "Objective", "remember": "Remember", "activities": "Activities",
           "self": "To finish: self-assessment", "key": "Answer key",
           "aim": "Practise calculation: {ops}.",
           "names": {"add": "additions", "sub": "subtractions", "mul": "multiplications", "div": "divisions",
                     "mixed": "mixed operations"},
           "do": {"add": "Solve the additions.", "sub": "Solve the subtractions.", "mul": "Solve the multiplications.",
                  "div": "Solve the divisions.", "mixed": "Solve the mixed operations."},
           "tips": {"add": "In additions, start with the units and remember what you carry.",
                    "sub": "In subtractions, the bigger number goes on top; check by adding the result and the subtrahend.",
                    "mul": "Review the times tables you need.",
                    "div": "Check the division: divisor × quotient = dividend.",
                    "mixed": "First brackets, then multiplications and divisions, and finally additions and subtractions."},
           "selfeval": ["I can solve the operations on my own.", "I check my results.",
                        "I write the numbers clearly and neatly."]},
}


def settings(brief: dict | None) -> dict:
    """Valid calculation settings from the brief, with defaults."""
    brief = brief or {}
    raw = brief.get("calc_ops")
    ops = [op for op in OPS if isinstance(raw, list) and op in raw] or ["add", "sub"]

    def integer(key: str, low: int, high: int, default: int) -> int:
        value = brief.get(key)
        return value if isinstance(value, int) and not isinstance(value, bool) and low <= value <= high else default

    return {"calc_ops": ops, "calc_digits": integer("calc_digits", 1, 4, 2),
            "calc_count": integer("calc_count", MIN_COUNT, MAX_COUNT, DEFAULT_COUNT),
            "calc_seed": integer("calc_seed", 0, 10**9, 1)}


def _number(rng: random.Random, digits: int) -> int:
    return rng.randint(2 if digits == 1 else 10 ** (digits - 1), 10 ** digits - 1)


def _operation(rng: random.Random, op: str, digits: int) -> tuple[str, int]:
    if op == "add":
        a, b = _number(rng, digits), _number(rng, digits)
        return f"{a} + {b}", a + b
    if op == "sub":
        a, b = sorted((_number(rng, digits), _number(rng, digits)), reverse=True)
        return f"{a} {MINUS} {b}", a - b
    if op == "mul":
        a, b = _number(rng, digits), rng.randint(2, 9)
        return f"{a} {TIMES} {b}", a * b
    if op == "div":  # always exact: the dividend is built from divisor and quotient
        divisor, quotient = rng.randint(2, 9), _number(rng, digits)
        return f"{divisor * quotient} {DIVIDE} {divisor}", quotient
    small = lambda: rng.randint(2, 9 if digits == 1 else 20)  # noqa: E731
    digit = lambda: rng.randint(2, 9)  # noqa: E731
    pattern = rng.randrange(7)
    if pattern == 0:
        a, b, c = small(), digit(), digit()
        return f"{a} + {b} {TIMES} {c}", a + b * c
    if pattern == 1:
        b, c = digit(), digit()
        a = b * c + small()
        return f"{a} {MINUS} {b} {TIMES} {c}", a - b * c
    if pattern == 2:
        a, b, c = small(), small(), digit()
        return f"({a} + {b}) {TIMES} {c}", (a + b) * c
    if pattern == 3:
        b, c = small(), digit()
        a = b + small()
        return f"({a} {MINUS} {b}) {TIMES} {c}", (a - b) * c
    if pattern == 4:
        a, b, c, d = digit(), digit(), digit(), digit()
        return f"{a} {TIMES} {b} + {c} {TIMES} {d}", a * b + c * d
    if pattern == 5:  # (a + b) is built as a multiple of c, so the division is exact
        c, k = digit(), digit()
        a = rng.randint(1, c * k - 1)
        return f"({a} + {c * k - a}) {DIVIDE} {c}", k
    c, k = digit(), digit()
    a = small()
    return f"{a} + {c * k} {DIVIDE} {c}", a + k


def operations(brief: dict | None) -> list[tuple[str, list[tuple[str, int]]]]:
    """[(op, [(expression, result), ...]), ...]: the count is shared out among the chosen operations, no repeats."""
    chosen = settings(brief)
    rng = random.Random(chosen["calc_seed"] * 7919 + chosen["calc_digits"])
    ops, total = chosen["calc_ops"], chosen["calc_count"]
    shares = [total // len(ops) + (1 if i < total % len(ops) else 0) for i in range(len(ops))]
    out = []
    for op, amount in zip(ops, shares):
        items, seen, tries = [], set(), 0
        while len(items) < amount and tries < amount * 50:
            tries += 1
            expression, result = _operation(rng, op, chosen["calc_digits"])
            if expression not in seen and result >= 0:
                seen.add(expression)
                items.append((expression, result))
        if items:
            out.append((op, items))
    return out


def _letter(index: int) -> str:
    return chr(97 + index % 26) + ("'" * (index // 26))


def _grid(items: list[tuple[str, int]]) -> list[str]:
    cells = [f"{_letter(i)}) {expression} = ___" for i, (expression, _) in enumerate(items)]
    cells += [""] * (-len(cells) % COLUMNS)
    rows = ["   |" + "  |" * COLUMNS, "   |" + "---|" * COLUMNS]  # empty header: the layout hides it
    rows += ["   | " + " | ".join(cells[i:i + COLUMNS]) + " |" for i in range(0, len(cells), COLUMNS)]
    return rows


def exercises(brief: dict | None, language: str) -> tuple[list[str], list[str]]:
    """Numbered exercise lines and answer key lines for the generated operations."""
    t = TEXT.get(language, TEXT["es"])
    lines, key = [], []
    for number, (op, items) in enumerate(operations(brief), 1):
        lines += [f"{number}. **{t['do'][op]}**", ""] + _grid(items) + [""]
        key.append(f"{number}. " + "; ".join(f"{_letter(i)}) {result}" for i, (_, result) in enumerate(items)))
    return lines, key


def worksheet(brief: dict | None) -> str:
    """The whole ficha.md of a calculation worksheet."""
    brief = brief or {}
    language = brief.get("language") if brief.get("language") in TEXT else "es"
    t = TEXT[language]
    chosen = settings(brief)
    title = str(brief.get("title") or "").strip()[:160] or t["names"][chosen["calc_ops"][0]].capitalize()
    names = ", ".join(t["names"][op] for op in chosen["calc_ops"])
    lines, key = exercises(brief, language)
    tips = "\n".join(f"- {t['tips'][op]}" for op in chosen["calc_ops"])
    self_eval = "\n".join(f"- {line}" for line in t["selfeval"])
    activities = "\n".join(lines).strip()
    return (f"# {title}\n\n## {t['goal']}\n\n{t['aim'].format(ops=names)}\n\n## {t['remember']}\n\n{tips}\n\n"
            f"## {t['activities']}\n\n{activities}\n\n## {t['self']}\n\n{self_eval}\n\n## {t['key']}\n\n"
            + "\n".join(key) + "\n")
