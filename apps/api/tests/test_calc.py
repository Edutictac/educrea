import json
import re

from fastapi.testclient import TestClient

from educrea_api.services import calc, templates, worksheet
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
        "calc_ops": ["add", "sub"], "calc_digits": 2, "calc_count": calc.DEFAULT_COUNT, "calc_seed": 1}
    ops = calc.operations({"calc_ops": ["add", "mul", "div"], "calc_count": 10, "calc_seed": 3})
    assert [op for op, _ in ops] == ["add", "mul", "div"] and [len(items) for _, items in ops] == [4, 3, 3]
    assert calc.operations({"calc_seed": 3}) == calc.operations({"calc_seed": 3})
    assert calc.operations({"calc_seed": 3}) != calc.operations({"calc_seed": 4})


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
        "title": "Taules", "language": "va", "calc_ops": ["mul"], "calc_digits": 1, "calc_count": 9,
        "exercise_types": ["open"]}})
    assert response.status_code == 201
    files = {item["path"]: item for item in client.get(f"{base}/files").json()}
    brief = json.loads(client.get(f"{base}/files/{files['activity.json']['id']}").json()["content"])
    assert brief["kind"] == "ficha" and brief["calc_ops"] == ["mul"] and isinstance(brief["calc_seed"], int)
    assert "exercise_types" not in brief and brief["answer_key"] is True
    before = client.get(f"{base}/files/{files['ficha.md']['id']}").json()["content"]
    assert "Resol les multiplicacions" in before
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
