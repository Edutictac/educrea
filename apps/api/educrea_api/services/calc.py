"""Calculation worksheet («Fitxa de càlcul»): operations and their results are generated here, never by the AI.

The teacher chooses the operations, the size of the numbers and how many; the seed makes the sheet reproducible and
«New operations» just changes it. The result is a normal ficha.md (same layout, PDF, student PDF and DOCX), with one
numbered exercise per kind of operation and the answer key on the teacher page. The AI may later add word problems
after these exercises, but the engine checks that the generated operations and their answers stay untouched.

Column format: the Markdown keeps the same table («a) 345 + 278 = ___») under a header of arrows (COLUMN_MARK), and the
layout (services/worksheet.py) draws each operation in column. So the versions A/B/C and the AI check work as they are.
"""

import random
import re

OPS = ("add", "sub", "mul", "div", "mixed")
MIN_COUNT, MAX_COUNT, DEFAULT_COUNT = 4, 40, 12
COLUMNS = 3
TIMES, DIVIDE, MINUS = "×", ":", "−"
FORMATS = ("line", "column")
CARRIES = ("any", "with", "without")  # additions and subtractions: as they come, all with carrying, none with it
COLUMN_MARK = "↓"

TEXT = {
    "es": {"goal": "Objetivo", "remember": "Recuerda", "activities": "Actividades",
           "self": "Para terminar: autoevaluación", "key": "Solucionario",
           "aim": "Practicar el cálculo: {ops}.", "remainder": "resto",
           "names": {"add": "sumas", "sub": "restas", "mul": "multiplicaciones", "div": "divisiones",
                     "mixed": "operaciones combinadas"},
           "do": {"add": "Resuelve las sumas.", "sub": "Resuelve las restas.", "mul": "Resuelve las multiplicaciones.",
                  "div": "Resuelve las divisiones.", "mixed": "Resuelve las operaciones combinadas.",
                  "rest": "Resuelve las divisiones y escribe el cociente y el resto."},
           "tips": {"add": "En las sumas, empieza por las unidades y acuérdate de lo que te llevas.",
                    "sub": "En las restas, el número mayor va arriba; comprueba sumando el resultado y el sustraendo.",
                    "mul": "Repasa las tablas de multiplicar que necesites.",
                    "mul2": "Multiplica primero por las unidades y después por las decenas, un lugar más a la izquierda. Suma los dos resultados.",
                    "div": "Comprueba la división: divisor × cociente = dividendo.",
                    "rest": "Comprueba la división: divisor × cociente + resto = dividendo. El resto siempre es menor que el divisor.",
                    "mixed": "Primero los paréntesis, después multiplicaciones y divisiones, y al final sumas y restas."},
           "selfeval": ["Sé resolver las operaciones sin ayuda.", "Compruebo los resultados.",
                        "Escribo los números de forma clara y ordenada."]},
    "va": {"goal": "Objectiu", "remember": "Recorda", "activities": "Activitats",
           "self": "Per a acabar: autoavaluació", "key": "Solucionari",
           "aim": "Practicar el càlcul: {ops}.", "remainder": "residu",
           "names": {"add": "sumes", "sub": "restes", "mul": "multiplicacions", "div": "divisions",
                     "mixed": "operacions combinades"},
           "do": {"add": "Resol les sumes.", "sub": "Resol les restes.", "mul": "Resol les multiplicacions.",
                  "div": "Resol les divisions.", "mixed": "Resol les operacions combinades.",
                  "rest": "Resol les divisions i escriu el quocient i el residu."},
           "tips": {"add": "En les sumes, comença per les unitats i recorda el que te'n portes.",
                    "sub": "En les restes, el número més gran va dalt; comprova-ho sumant el resultat i el subtrahend.",
                    "mul": "Repassa les taules de multiplicar que necessites.",
                    "mul2": "Multiplica primer per les unitats i després per les desenes, un lloc més a l’esquerra. Suma els dos resultats.",
                    "div": "Comprova la divisió: divisor × quocient = dividend.",
                    "rest": "Comprova la divisió: divisor × quocient + residu = dividend. El residu sempre és menor que el divisor.",
                    "mixed": "Primer els parèntesis, després multiplicacions i divisions, i al final sumes i restes."},
           "selfeval": ["Sé resoldre les operacions sense ajuda.", "Comprove els resultats.",
                        "Escric els números de manera clara i ordenada."]},
    "en": {"goal": "Objective", "remember": "Remember", "activities": "Activities",
           "self": "To finish: self-assessment", "key": "Answer key",
           "aim": "Practise calculation: {ops}.", "remainder": "remainder",
           "names": {"add": "additions", "sub": "subtractions", "mul": "multiplications", "div": "divisions",
                     "mixed": "mixed operations"},
           "do": {"add": "Solve the additions.", "sub": "Solve the subtractions.", "mul": "Solve the multiplications.",
                  "div": "Solve the divisions.", "mixed": "Solve the mixed operations.",
                  "rest": "Solve the divisions and write the quotient and the remainder."},
           "tips": {"add": "In additions, start with the units and remember what you carry.",
                    "sub": "In subtractions, the bigger number goes on top; check by adding the result and the subtrahend.",
                    "mul": "Review the times tables you need.",
                    "mul2": "Multiply by the units first and then by the tens, one place further left. Add the two results.",
                    "div": "Check the division: divisor × quotient = dividend.",
                    "rest": "Check the division: divisor × quotient + remainder = dividend. The remainder is always smaller than the divisor.",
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
            "calc_seed": integer("calc_seed", 0, 10**9, 1),
            "calc_format": "column" if brief.get("calc_format") == "column" else "line",
            "calc_carry": brief["calc_carry"] if brief.get("calc_carry") in CARRIES else "any",
            "calc_remainder": brief.get("calc_remainder") is True,
            "calc_multiplier": integer("calc_multiplier", 1, 2, 1)}


def _number(rng: random.Random, digits: int) -> int:
    return rng.randint(2 if digits == 1 else 10 ** (digits - 1), 10 ** digits - 1)


def carries(op: str, a: int, b: int, into_figures: bool = False) -> bool:
    """Whether a + b carries, or a − b borrows, in any column. With `into_figures`, only when the next column has figures
    to add it to: 947 + 428 does, 33 + 75 = 108 just writes it down."""
    if op == "sub":  # borrowing in a − b is carrying in (a − b) + b
        a -= b
    while a or b:
        if a % 10 + b % 10 >= 10 and (not into_figures or a >= 10 or b >= 10):
            return True
        a, b = a // 10, b // 10
    return False


def _operation(rng: random.Random, op: str, digits: int, carry: str = "any", remainder: bool = False,
               multiplier: int = 1) -> tuple[str, int]:
    if op == "sub" and carry == "with" and digits == 1:  # 13 − 7: one digit from another never borrows
        result, b = _number(rng, 1), _number(rng, 1)
        return f"{result + b} {MINUS} {b}", result
    if op == "div" and remainder:
        divisor, quotient = rng.randint(2, 9), _number(rng, digits)
        return f"{divisor * quotient + rng.randint(1, divisor - 1)} {DIVIDE} {divisor}", quotient
    if op == "add":
        a, b = _number(rng, digits), _number(rng, digits)
        return f"{a} + {b}", a + b
    if op == "sub":
        a, b = sorted((_number(rng, digits), _number(rng, digits)), reverse=True)
        return f"{a} {MINUS} {b}", a - b
    if op == "mul" and multiplier == 2 and digits > 1:  # never ending in 0: both partial products have to be worked out
        a, b = _number(rng, digits), rng.randint(1, 9) * 10 + rng.randint(1, 9)
        return f"{a} {TIMES} {b}", a * b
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
        carry = chosen["calc_carry"] if op in ("add", "sub") else "any"
        limit = amount * (50 if carry == "any" else 1000)  # few long numbers have no carrying at all
        while len(items) < amount and tries < limit:
            tries += 1
            expression, result = _operation(rng, op, chosen["calc_digits"], carry, chosen["calc_remainder"],
                                            chosen["calc_multiplier"])
            if carry != "any":
                a, b = (int(number) for number in re.findall(r"\d+", expression))
                # Numbers of one figure have no next column: 7 + 8 and 13 − 7 are their operations with carrying.
                if carries(op, a, b, into_figures=carry == "with" and chosen["calc_digits"] > 1) != (carry == "with"):
                    continue
            if expression not in seen and result >= 0:
                seen.add(expression)
                items.append((expression, result))
        if items:
            out.append((op, items))
    return out


def _letter(index: int) -> str:
    return chr(97 + index % 26) + ("'" * (index // 26))


def _grid(items: list[tuple[str, int]], column: bool = False) -> list[str]:
    cells = [f"{_letter(i)}) {expression} = ___" for i, (expression, _) in enumerate(items)]
    cells += [""] * (-len(cells) % COLUMNS)
    # An empty header, or one with the column marks: the layout hides both.
    rows = ["   |" + (f" {COLUMN_MARK} |" if column else "  |") * COLUMNS, "   |" + "---|" * COLUMNS]
    rows += ["   | " + " | ".join(cells[i:i + COLUMNS]) + " |" for i in range(0, len(cells), COLUMNS)]
    return rows


def _name(op: str, chosen: dict) -> str:
    """Key of the wording: divisions with remainder and multiplications by two figures have their own."""
    if op == "mul" and chosen["calc_multiplier"] == 2 and chosen["calc_digits"] > 1:
        return "mul2"
    return "rest" if op == "div" and chosen["calc_remainder"] else op


def _answer(op: str, expression: str, result: int, t: dict) -> str:
    if op == "div":
        dividend, divisor = (int(number) for number in expression.split(f" {DIVIDE} "))
        if dividend % divisor:
            return f"{result}, {t['remainder']} {dividend % divisor}"
    return str(result)


def exercises(brief: dict | None, language: str) -> tuple[list[str], list[str]]:
    """Numbered exercise lines and answer key lines for the generated operations."""
    t = TEXT.get(language, TEXT["es"])
    lines, key, chosen = [], [], settings(brief)
    for number, (op, items) in enumerate(operations(brief), 1):
        column = chosen["calc_format"] == "column" and op != "mixed"  # mixed operations are always written in a line
        lines += [f"{number}. **{t['do'].get(_name(op, chosen), t['do'][op])}**", ""] + _grid(items, column) + [""]
        key.append(f"{number}. " + "; ".join(f"{_letter(i)}) {_answer(op, expression, result, t)}"
                                             for i, (expression, result) in enumerate(items)))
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
    tips = "\n".join(f"- {t['tips'][_name(op, chosen)]}" for op in chosen["calc_ops"])
    self_eval = "\n".join(f"- {line}" for line in t["selfeval"])
    activities = "\n".join(lines).strip()
    return (f"# {title}\n\n## {t['goal']}\n\n{t['aim'].format(ops=names)}\n\n## {t['remember']}\n\n{tips}\n\n"
            f"## {t['activities']}\n\n{activities}\n\n## {t['self']}\n\n{self_eval}\n\n## {t['key']}\n\n"
            + "\n".join(key) + "\n")
