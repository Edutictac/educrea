import hashlib
import json
import re

from fastapi.testclient import TestClient

from educrea_api.services import calc, templates, versions, worksheet
from educrea_api.services.ai.schemas import DraftChange
from test_auth_projects import register


def evaluate(expression: str) -> int:
    """Independent check of the generated results (only digits, spaces, brackets and the four symbols)."""
    assert re.fullmatch(r"[0-9 ()+×:−]+", expression)
    python = expression.replace("×", "*").replace(":", "/").replace("−", "-")
    return eval(python, {"__builtins__": {}})  # noqa: S307 - checked above; true division: inexact ones fail


def test_every_result_is_right_and_divisions_are_exact():
    for seed in range(40):
        for digits in (1, 2, 3, 4):
            brief = {"calc_ops": list(calc.OPS), "calc_digits": digits, "calc_count": 40, "calc_seed": seed}
            for op, items in calc.operations(brief):
                for expression, result in items:
                    assert evaluate(expression) == result and result >= 0, expression


def test_settings_are_sanitised_and_the_count_is_shared():
    assert calc.settings({"calc_ops": ["bogus"], "calc_digits": 9, "calc_count": True}) == {
        "calc_ops": ["add", "sub"], "calc_digits": 2, "calc_count": calc.DEFAULT_COUNT, "calc_seed": 1,
        "calc_format": "line", "calc_carry": "any", "calc_remainder": False, "calc_multiplier": 1}
    ops = calc.operations({"calc_ops": ["add", "mul", "div"], "calc_count": 10, "calc_seed": 3})
    assert [op for op, _ in ops] == ["add", "mul", "div"] and [len(items) for _, items in ops] == [4, 3, 3]
    assert calc.operations({"calc_seed": 3}) == calc.operations({"calc_seed": 3})
    assert calc.operations({"calc_seed": 3}) != calc.operations({"calc_seed": 4})


def test_worksheets_already_created_come_out_exactly_the_same():
    """Text and layout of 400 sheets, fixed before the column format existed: «create again» must not change them."""
    digest = hashlib.sha256()
    for language in ("es", "ca", "va", "en"):
        for digits in (1, 2, 3, 4):
            for seed in range(25):
                md = calc.worksheet({"title": "T", "language": language, "calc_ops": list(calc.OPS), "calc_digits": digits,
                                     "calc_count": 40, "calc_seed": seed})
                digest.update(md.encode())
                digest.update(worksheet.worksheet_body("ficha.md", md, language).encode())
    assert digest.hexdigest() == "11c24d73ecf80557856f53a8afad18f0a11c8f492618448a7a8acde95e7cc790"


def written_carry(op: str, a: int, b: int) -> list[int]:
    """Columns that carry, from the units. Independent of the generator: figure by figure, as on paper."""
    width = max(len(str(a)), len(str(b)))
    pairs = list(zip(reversed(str(a).zfill(width)), reversed(str(b).zfill(width))))
    return [i for i, (x, y) in enumerate(pairs) if (int(x) < int(y) if op == "sub" else int(x) + int(y) > 9)]


def test_additions_and_subtractions_with_and_without_carrying():
    for digits in (1, 2, 3, 4):
        for seed in range(15):
            for carry in ("with", "without"):
                sheet = calc.operations({"calc_ops": ["add", "sub"], "calc_digits": digits, "calc_count": 24, "calc_seed": seed,
                                         "calc_carry": carry})
                assert [len(items) for _, items in sheet] == [12, 12]
                for op, items in sheet:
                    for expression, result in items:
                        assert evaluate(expression) == result
                        a, b = map(int, re.findall(r"\d+", expression))
                        columns = written_carry(op, a, b)
                        if carry == "with" and digits > 1:  # 33 + 75 = 108 is not enough: nothing to add it to
                            assert any(column + 1 < digits for column in columns), expression
                        else:
                            assert bool(columns) == (carry == "with"), expression


def test_divisions_with_remainder_and_their_answer_key():
    brief = {"language": "va", "calc_ops": ["div"], "calc_digits": 2, "calc_count": 20, "calc_seed": 9, "calc_remainder": True}
    [(_, items)] = calc.operations(brief)
    _, [key] = calc.exercises(brief, "va")
    answers = re.findall(r"[a-z]\) (\d+), residu (\d+)", key)
    assert len(items) == len(answers) == 20
    for (expression, _), (quotient, remainder) in zip(items, answers):
        dividend, divisor = map(int, expression.split(" : "))
        assert divmod(dividend, divisor) == (int(quotient), int(remainder)) and int(remainder) > 0
    assert "divisor × quocient + residu = dividend" in calc.worksheet(brief)


def test_multiplications_by_two_figures_have_room_for_the_partial_products():
    for digits in (2, 3, 4):
        brief = {"language": "va", "calc_ops": ["mul", "add"], "calc_digits": digits, "calc_count": 24, "calc_seed": digits,
                 "calc_multiplier": 2, "calc_format": "column"}
        items = calc.operations(brief)[1][1]
        assert len(items) == 12
        for expression, result in items:
            a, b = map(int, expression.split(" × "))
            assert a * b == result and len(str(a)) == digits and 11 <= b <= 99 and b % 10
        md = calc.worksheet(brief)
        body = worksheet.worksheet_body("ficha.md", md, "ca")
        assert body.count('class="partials"') == 12 and "les desenes" in body and "Resol les multiplicacions." in body
        assert versions.make(md, 2)[1] != md and not templates.calc_untouched(md, brief)
        assert worksheet.tidy_answers(md, for_docx=True).count(r"\_" * 6) == 12 * 2 + 12
    one = {"calc_ops": ["mul"], "calc_digits": 1, "calc_seed": 3}  # 7 × 27 would only be 27 × 7 upside down
    assert calc.worksheet({**one, "calc_multiplier": 2}) == calc.worksheet(one)


def test_column_format_in_the_layout_in_word_and_in_the_versions():
    brief = {"title": "C", "language": "es", "calc_ops": ["add", "div", "mixed"], "calc_count": 12, "calc_seed": 4,
             "calc_format": "column", "calc_remainder": True}
    md = calc.worksheet(brief)
    body = worksheet.worksheet_body("ficha.md", md, "es")
    assert body.count('<table class="columns">') == 2 and "<thead hidden>" in body  # mixed operations stay in a line
    assert body.count('class="sum"') == 4 and body.count('class="division"') == 4
    first = calc.operations(brief)[0][1][0][0]
    assert f"a) {first} = " in re.sub(r"<[^>]+>", "", body)  # still readable in order
    word = worksheet.tidy_answers(md, for_docx=True)
    assert calc.COLUMN_MARK not in word and f"| + {first.split()[2]} |" in word
    a, b = versions.make(md, 2)
    assert calc.COLUMN_MARK in b and a != b and worksheet.worksheet_body("ficha.md", b, "es").count('class="sum"') == 4
    edited = md.replace(f"a) {first} = ___", "a) Inventa una suma", 1)
    assert "Inventa una suma" in worksheet.worksheet_body("ficha.md", edited, "es")
    assert not templates.calc_untouched(md, brief) and templates.calc_untouched(edited, brief)


def test_worksheet_layout_answer_key_and_hidden_grid_header():
    md = calc.worksheet({"title": "Càlcul", "language": "va", "calc_ops": ["add", "div"], "calc_count": 6, "calc_seed": 2})
    assert "## Solucionari" in md and "1. **Resol les sumes.**" in md and "2. **Resol les divisions.**" in md
    assert templates.count_exercises(md) == 2
    body = worksheet.worksheet_body("ficha.md", md, "ca")
    student, teacher = body.split('class="sheet answer-key"')
    assert "<thead>" not in student and student.count('class="gap"') == 6
    assert "a)" in teacher


def test_ai_may_add_problems_but_not_touch_the_operations():
    brief = {"language": "va", "calc_ops": ["mul"], "calc_count": 6, "calc_seed": 5, "calc_problems": 2}
    md = calc.worksheet(brief)
    text = templates.instruction("calculo", brief, "base")
    assert "2 problemas" in text and "NO cambies" in text
    added = md.replace("## Per a acabar", "2. **Un problema**\n\n   ____\n\n## Per a acabar") + "2. 42 euros\n"
    ok = templates.check_proposal("calculo", [DraftChange(path="ficha.md", content=added)], brief=brief)
    assert not ok["template_problems"]
    first = calc.operations(brief)[0][1][0]
    broken = md.replace(f"= ___", "= 0 ___", 1)
    bad = templates.check_proposal("calculo", [DraftChange(path="ficha.md", content=broken)], brief=brief)
    assert bad["template_problems"] and first


def test_template_creation_and_new_operations(client: TestClient):
    headers = {"X-CSRF-Token": register(client, "calc@example.org")}
    base = f"/api/projects/{client.post('/api/projects', headers=headers, json={'title': 'C'}).json()['id']}"
    response = client.post(f"{base}/template", headers=headers, json={"template": "calculo", "brief": {
        "title": "Taules", "language": "va", "calc_ops": ["mul"], "calc_digits": 1, "calc_count": 9, "calc_format": "column",
        "exercise_types": ["open"]}})
    assert response.status_code == 201
    files = {item["path"]: item for item in client.get(f"{base}/files").json()}
    brief = json.loads(client.get(f"{base}/files/{files['activity.json']['id']}").json()["content"])
    assert brief["kind"] == "ficha" and brief["calc_ops"] == ["mul"] and isinstance(brief["calc_seed"], int)
    assert "exercise_types" not in brief and brief["answer_key"] is True
    before = client.get(f"{base}/files/{files['ficha.md']['id']}").json()["content"]
    assert "Resol les multiplicacions" in before and calc.COLUMN_MARK in before
    assert brief["calc_format"] == "column" and brief["calc_carry"] == "any"
    same = client.post(f"{base}/calc", headers=headers).json()
    assert client.get(f"{base}/files/{same['id']}").json()["content"] == before
    new = client.post(f"{base}/calc?new=true", headers=headers).json()
    assert new["calc_seed"] == brief["calc_seed"] % 10**9 + 1
    assert client.get(f"{base}/files/{new['id']}").json()["content"] != before
    plain = f"/api/projects/{client.post('/api/projects', headers=headers, json={'title': 'P'}).json()['id']}"
    client.post(f"{plain}/template", headers=headers, json={"template": "ficha", "brief": {"title": "P", "calc_ops": ["add"]}})
    files = {item["path"]: item for item in client.get(f"{plain}/files").json()}
    assert "calc_ops" not in json.loads(client.get(f"{plain}/files/{files['activity.json']['id']}").json()["content"])
    assert client.post(f"{plain}/calc", headers=headers).status_code == 409
    other = {"X-CSRF-Token": register(client, "calc-other@example.org")}
    assert client.post(f"{base}/calc", headers=other).status_code == 404
