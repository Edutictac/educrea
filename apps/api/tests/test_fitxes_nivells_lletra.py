"""Multilevel worksheets, word search on paper and printable fonts (school joined handwriting, dyslexia)."""

import json

import pytest
from fastapi.testclient import TestClient

from educrea_api.services import fonts, puzzles, templates, to_ficha, worksheet
from educrea_api.services.ai.schemas import DraftChange
from test_auth_projects import register

WORDS = ["núvol", "pluja", "evaporació", "riu", "gel", "mar", "condensació", "neu", "l'aigua"]


def test_word_search_places_every_word_forward_and_is_deterministic():
    grid, placements = puzzles.word_search(WORDS, "seed")
    size = len(grid)
    assert all(len(row) == size for row in grid) and size == 13
    for word, place in zip(WORDS, placements):
        assert (place["dr"], place["dc"]) in puzzles.DIRECTIONS
        letters = "".join(grid[r][c] for r, c in sorted(puzzles.cells(place), key=lambda rc: rc[1]))
        assert letters == templates.puzzle_word(word)
    assert all(cell in puzzles.ALPHABET for row in grid for cell in row)
    assert puzzles.word_search(WORDS, "seed") == (grid, placements)
    assert puzzles.word_search(WORDS, "other")[0] != grid


@pytest.mark.parametrize("language,words,expected", [
    ("es", ["sol", "luna"], {"Ñ"}), ("va", ["sol", "lluna"], {"Ç"}), ("ca", ["sol", "lluna"], {"Ç"}), ("en", ["sun", "moon"], set()),
    ("va", ["plaça", "El Niño"], {"Ñ", "Ç"}), ("en", ["façade", "moon"], {"Ç"})])
def test_the_filling_has_the_special_letters_of_the_language_and_of_the_words(language, words, expected):
    filled = set()
    for seed in range(12):  # about 150 letters each time: enough for every one to come up
        grid, placements = puzzles.word_search(words, str(seed), language)
        taken = set().union(*(puzzles.cells(p) for p in placements))
        filled |= {letter for r, row in enumerate(grid) for c, letter in enumerate(row) if (r, c) not in taken}
    assert filled == set("ABCDEFGHIJKLMNOPQRSTUVWXYZ") | expected


def test_word_search_becomes_a_printable_worksheet():
    data = templates.parse_data(templates.initial_files("sopa_letras", {"title": "x", "language": "va"})[templates.DATA_PATH])
    data["words"] = [{"word": word, "clue": f"Pista {i}"} for i, word in enumerate(WORDS)]
    out = to_ficha.ficha_from_data("sopa_letras", "window.EDUCREA_DATA = " + json.dumps(data, ensure_ascii=False) + ";")
    assert templates.count_exercises(out) == 2 and "sense accents" in out and "CONDENSACIÓ" in out
    key = out.split("## Solucionari", 1)[1]
    assert "Solució de la sopa de lletres" in key and "fila" in key and "·" in key
    body = worksheet.worksheet_body("ficha.md", out, "ca")
    student, teacher = body.split('class="sheet answer-key"')
    assert student.count('<table class="letters">') == 1 and teacher.count('<table class="letters">') == 1
    assert "Pista 3" in student


def level_sheet(brief: dict, per_level: tuple[int, int, int] = (2, 2, 2)) -> str:
    parts = ["# Plantes", "", "## Objectiu", "", "Parts.", "", "## Recorda", "", "- Arrel.", ""]
    for heading, count in zip(templates.level_headings(brief), per_level):
        parts += [f"## {heading}", ""] + [f"{n}. **Pregunta {heading[-1]}.{n}**\n   ____" for n in range(1, count + 1)] + [""]
    parts += ["## Per a acabar: autoavaluació", "", "- Sé les parts.", "", "## Solucionari", "", "**Nivell 1:** 1. a", ""]
    return "\n".join(parts)


def test_multilevel_instruction_check_and_layout():
    brief = {"language": "va", "levels": 3, "exercise_count": 2, "answer_key": True}
    assert templates.level_headings(brief) == ["Activitats · Nivell 1", "Activitats · Nivell 2", "Activitats · Nivell 3"]
    assert "MULTINIVEL" in templates.instruction("ficha", brief, "base")
    assert "MULTINIVEL" not in templates.instruction("ficha", {"language": "va"}, "base")
    sheet = level_sheet(brief)
    report = templates.check_proposal("ficha", [DraftChange(path="ficha.md", content=sheet)], brief=brief)
    assert report["template_problems"] == []
    report = templates.check_proposal("ficha", [DraftChange(path="ficha.md", content=level_sheet(brief, (2, 3, 0)))],
                                      brief=brief)
    assert any("Nivell 2" in p and "3" in p for p in report["template_problems"])
    assert any("falta la sección «Activitats · Nivell 3»" in p for p in report["template_problems"])
    body = worksheet.worksheet_body("ficha.md", sheet, "ca")
    student = body.split('class="sheet answer-key"')[0]
    assert student.count('<article class="sheet leveled">') == 3
    for n in (1, 2, 3):
        assert f'<span class="level">Nivell {n}</span>' in student and f"Pregunta {n}.1" in student
    assert student.count("Objectiu") == 3 and student.count("autoavaluació") == 3
    assert "<h2>Activitats</h2>" in student and "Nivell 1</h2>" not in student
    # Without levels nothing changes.
    plain = worksheet.worksheet_body("ficha.md", sheet.replace(" · Nivell 2", "").replace(" · Nivell 3", "")
                                     .replace("## Activitats · Nivell 1", "## Activitats"), "ca")
    assert "leveled" not in plain


def test_fonts_are_embedded_only_when_chosen():
    assert fonts.from_brief({"accessibility": {"font": "dyslexia"}}) == "dyslexia"
    assert fonts.from_brief({"accessibility": {"font": "comic"}}) == "normal" == fonts.from_brief(None)
    assert fonts.css("normal") == ""
    for font, family in (("cursive", "Playwrite ES"), ("dyslexia", "OpenDyslexic")):
        document = worksheet.worksheet_document("ficha.md", "# T\n\n## A\n\nx\n", "ca", font=font)
        assert f'font-family:"{family}"' in document and "url(data:font/" in document
        assert "font-src data:" in document and "http" not in document.split("<style>")[1].split("</style>")[0]
    assert "@font-face" not in worksheet.worksheet_document("ficha.md", "# T\n", "ca")


def test_font_and_levels_reach_exports_and_brief(client: TestClient):
    headers = {"X-CSRF-Token": register(client, "fonts@example.org")}
    base = f"/api/projects/{client.post('/api/projects', json={'title': 'F'}, headers=headers).json()['id']}"
    brief = {"title": "Plantes", "language": "va", "levels": 3, "accessibility": {"font": "cursive"}}
    assert client.post(f"{base}/template", json={"template": "ficha", "brief": brief}, headers=headers).status_code == 201
    files = {item["path"]: item for item in client.get(f"{base}/files").json()}
    saved = json.loads(client.get(f"{base}/files/{files['activity.json']['id']}").json()["content"])
    assert saved["levels"] == 3 and saved["accessibility"]["font"] == "cursive"
    exported = client.get(f"{base}/files/{files['ficha.md']['id']}/export.html")
    assert exported.status_code == 200 and "Playwrite ES" in exported.text
    # Interactive templates drop the worksheet-only field.
    other = f"/api/projects/{client.post('/api/projects', json={'title': 'G'}, headers=headers).json()['id']}"
    client.post(f"{other}/template", json={"template": "cuestionario", "brief": {"levels": 3}}, headers=headers)
    files = {item["path"]: item for item in client.get(f"{other}/files").json()}
    assert "levels" not in json.loads(client.get(f"{other}/files/{files['activity.json']['id']}").json()["content"])
