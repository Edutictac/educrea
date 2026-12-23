import re

import pytest
from fastapi.testclient import TestClient

from educrea_api.services import templates, versions
from test_auth_projects import register

HEAD = "# Examen\n\n## Objetivo\n\nX\n\n## Recuerda\n\n- X\n\n## Actividades\n\n"
SELF = "\n\n## Autoevaluación\n\n- X\n\n## Solucionario\n\n"
MIXED = HEAD + """1. **¿Capital de Francia?**

   - [ ] a) Roma
   - [ ] b) París
   - [ ] c) Berlín

2. **¿Verdadero o falso?**

   | Afirmación | V | F |
   |---|---|---|
   | El agua hierve a 100 °C. |  |  |
   | El Sol es un planeta. |  |  |
   | La Luna es un satélite. |  |  |

3. **Completa.**

   a) El perro ___ mucho.

   b) El gato ___ leche.

   c) El pez ___ rápido.

4. **Explica qué es un volcán.**

----
----""" + SELF + """1. b) París
2. a) V; b) F; c) V
3. a) ladra; b) bebe; c) nada
4. Respuesta orientativa: una abertura de la corteza."""

TRUTH = {"agua": "V", "Sol": "F", "Luna": "V", "perro": "ladra", "gato": "bebe", "pez": "nada"}


def solve(sheet: str) -> dict[str, str]:
    """What each question says is right, reading the sheet as a teacher would: number, letter and answer key."""
    body, key = sheet.split("## Actividades")[1].split("## Solucionario")
    answers = dict(re.findall(r"^(\d+)\. (.*)$", key, re.MULTILINE))
    found = {}
    for number, block in re.findall(r"^(\d+)\. (.*?)(?=^\d+\. |^## )", body, re.MULTILINE | re.DOTALL):
        answer = answers[number]
        if "Francia" in block:
            found["Francia"] = re.search(rf"{answer[0]}\) (\S+)", block)[1]
            assert answer[3:] == found["Francia"]
        elif "volcán" in block:
            assert "corteza" in answer
        else:
            parts = dict(re.findall(r"([a-c])\) ([^;]+)", answer))
            items = re.findall(r"^\s+\| ([A-Z][^|]+) \|  \|  \|$", block, re.MULTILINE) or re.findall(r"[a-c]\) (.+)", block)
            for letter, item in zip("abc", items):
                found[next(word for word in TRUTH if word in item)] = parts[letter]
    return found


def test_every_version_keeps_a_correct_key_and_a_different_order():
    sheets = versions.make(MIXED, 3)
    assert sheets[0] == MIXED and len({sheet.split("## Actividades")[1] for sheet in sheets}) == 3
    for sheet in sheets:
        assert solve(sheet) == {"Francia": "París", **TRUTH}
    assert versions.make(MIXED, 3) == sheets  # same worksheet, same versions


def test_uncertain_answers_leave_the_exercise_untouched():
    for options, answer in (("- [ ] a) Uno\n   - [ ] b) Dos\n   - [ ] c) Todas las anteriores", "c) Todas las anteriores"),
                            ("- [ ] a) Uno\n   - [ ] b) Dos\n   - [ ] c) Tres", "a y c"),
                            ("- [ ] a) Uno\n   - [ ] b) Dos\n   - [ ] c) Tres", "b) Dos, porque a) es menor")):
        source = HEAD + f"1. **P**\n\n   {options}\n\n2. **Explica.**\n\n   ____" + SELF + f"1. {answer}\n2. Libre"
        sheet = versions.make(source, 2)[1]
        assert options.replace("[ ]", "☐") in sheet and f"2. {answer}" in sheet


def test_linked_exercises_keep_their_order():
    options = "\n\n   - [ ] a) Uno\n   - [ ] b) Dos\n   - [ ] c) Tres\n\n"
    source = HEAD + f"1. **Primera**{options}**Texto 2**\n\nLee.\n\n2. **Segunda**{options}" + SELF + "1. a) Uno\n2. b) Dos"
    for sheet in versions.make(source, 3)[1:]:
        assert sheet.index("Primera") < sheet.index("Texto 2") < sheet.index("Segunda")
    source = HEAD + "1. **Primera**\n\n   ____\n\n2. **Justifica la respuesta del ejercicio anterior.**\n\n   ____" + SELF + "1. X\n2. Y"
    with pytest.raises(versions.NotPossible):
        versions.make(source, 2)


def test_calculation_sheets_move_the_operations_with_their_results():
    source = templates.initial_files("calculo", {"title": "C", "language": "es", "calc_count": 40, "calc_ops": ["add"]})["ficha.md"]
    for sheet in versions.make(source, 3):
        key = dict(re.findall(r"^(\d+)\. (a\).*)$", sheet.split("## Solucionario")[1], re.MULTILINE))
        checked = 0
        for number, block in re.findall(r"^(\d+)\. (.*?)(?=^\d+\. |^## )", sheet.split("## Actividades")[1], re.MULTILINE | re.DOTALL):
            results = dict(re.findall(r"([a-z]'*)\) (\d+)", key[number]))
            for letter, a, sign, b in re.findall(r"([a-z]'*)\) (\d+) ([+−]) (\d+) = ___", block):
                assert int(results[letter]) == (int(a) + int(b) if sign == "+" else int(a) - int(b))
                checked += 1
        assert checked == 40


@pytest.mark.parametrize("source", [
    HEAD + "1. **Una**\n\n   ____\n\n2. **Dos**\n\n   ____" + SELF + "1. Solo una",
    HEAD.replace("Actividades", "Actividades · Nivel 1") + "1. **A**\n\n## Actividades · Nivel 2\n\n1. **B**" + SELF + "1. X",
    HEAD + "1. **Única**\n\n   ____" + SELF + "1. X",
    "# Sin secciones\n",
])
def test_sheets_that_cannot_be_versioned_are_refused(source):
    with pytest.raises(versions.NotPossible):
        versions.make(source, 2)


def test_versions_endpoint(client: TestClient):
    headers = {"X-CSRF-Token": register(client, "versions@example.org")}
    base = f"/api/projects/{client.post('/api/projects', headers=headers, json={'title': 'V'}).json()['id']}"
    client.post(f"{base}/template", headers=headers, json={"template": "calculo", "brief": {"title": "V", "language": "va"}})
    file = next(item for item in client.get(f"{base}/files").json() if item["path"] == "ficha.md")
    url = f"{base}/files/{file['id']}/export.versions"
    page = client.get(f"{url}.html").text
    assert [page.count(f">Versió {letter}<") for letter in "ABC"] == [2, 2, 2]
    assert page.rindex('class="sheet leveled"') < page.index('class="sheet answer-key"')  # keys last, for the teacher
    assert 'class="sheet answer-key"' not in client.get(f"{url}.html?answers=false").text
    assert client.get(f"{url}.docx").status_code == 404 and client.get(f"{url}.html?count=9").status_code == 422
    client.cookies.clear()
    assert client.get(f"{url}.html").status_code == 401
