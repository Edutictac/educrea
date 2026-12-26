"""Crossword on paper: the grid of the interactive engine, numbered and empty, and solved for the teacher."""

import html
import json
import random
import re
import shutil
import subprocess

import pytest

from educrea_api.services import converter, inspire, puzzles, templates, to_ficha, worksheet
from test_templates import BROWSER, run_in_browser

WORDS = [("Evaporació", "De líquid a vapor."), ("Condensació", "De vapor a líquid."), ("Núvol", "Gotetes en l’aire."),
         ("Pluja", "Cau en gotes."), ("Neu", "Cau en flocs."), ("Riu", "Va a la mar."), ("Mar", "Aigua salada."),
         ("Gel", "Aigua sòlida.")]
ENGINE = """
const fs = require('fs'), vm = require('vm'); global.window = {EDU: {shuffle: words => words}};
vm.runInThisContext(fs.readFileSync(process.argv[1], 'utf8'));
process.stdout.write(JSON.stringify(JSON.parse(process.argv[2]).map(words => window.EDU.puzzles.crossword(words))));
"""


def ficha(words, language="va") -> str:
    data = templates.parse_data(templates.initial_files("crucigrama", {"title": "Aigua", "language": language})["datos.js"])
    data["words"] = [{"word": word, "clue": clue} for word, clue in words]
    return to_ficha.ficha_from_data("crucigrama", templates.data_js(data))


def random_sets(count: int) -> list[list[str]]:
    rng = random.Random(5)
    return [list(dict.fromkeys("".join(rng.choice("AEIOSRNLTÑÇ") for _ in range(rng.randint(2, 14)))
                               for _ in range(rng.randint(2, 12)))) for _ in range(count)]


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_paper_uses_the_same_grid_as_the_screen_when_it_fits():
    sets = [[templates.puzzle_word(word) for word, _ in WORDS], ["SOL", "LUNA", "TIERRA"], ["AB", "CD", "EF"], *random_sets(40)]
    done = subprocess.run(["node", "-e", ENGINE, str(templates.TEMPLATE_DIR / "pasatiempos.js"), json.dumps(sets)],
                          capture_output=True, text=True, timeout=60, check=True)
    same = 0
    for words, screen in zip(sets, json.loads(done.stdout)):
        paper = puzzles.crossword(words)
        assert paper["groups"] == screen["groups"]
        if screen["cols"] <= puzzles.PAPER_COLUMNS:
            same += 1
            assert paper == screen
        else:
            assert paper["cols"] <= screen["cols"]
    assert same > 20


def test_every_word_is_in_the_grid_and_touches_only_where_it_crosses():
    for words in random_sets(40):
        board = puzzles.crossword(words)
        assert board == puzzles.crossword(words)
        squares, runs = {}, []
        for p in board["placements"]:
            for i, letter in enumerate(p["word"]):
                where = p["row"] + p["dr"] * i, p["col"] + p["dc"] * i
                assert squares.setdefault(where, letter) == letter
                assert 0 <= where[0] < board["rows"] and 0 <= where[1] < board["cols"]
        # Reading the finished grid gives exactly the words: no accidental ones.
        for lines in ([[(r, c) for c in range(board["cols"] + 1)] for r in range(board["rows"])],
                      [[(r, c) for r in range(board["rows"] + 1)] for c in range(board["cols"])]):
            for line in lines:
                run = ""
                for where in line:
                    run += squares.get(where, " ")
                runs += [word for word in run.split() if len(word) > 1]
        assert sorted(runs) == sorted(words)
        assert len({p["number"] for p in board["placements"]}) == len({(p["row"], p["col"]) for p in board["placements"]})


def test_worksheet_has_an_empty_numbered_grid_clues_and_the_solution_apart():
    out = ficha(WORDS)
    assert templates.count_exercises(out) == 1 and "completa els mots encreuats" in out
    student, teacher = worksheet.worksheet_body("ficha.md", out, "ca").split('class="sheet answer-key"')
    assert student.count('<table class="crossword"') == teacher.count('<table class="crossword"') == 1
    grid = re.search(r'<table class="crossword".*?</table>', student, re.S)[0]
    solved = re.search(r'<table class="crossword".*?</table>', teacher, re.S)[0]
    assert not re.search(r"<td>[^<]", grid) and re.findall(r'class="start">(\d+)<', grid)
    letters = sum(1 for _ in re.finditer(r"<td>[A-ZÑÇ]</td>", solved))
    assert letters == grid.count("<td>") + grid.count('<td class="start">')
    assert "Horitzontals" in student and "Verticals" in student and "Va a la mar." in student
    assert "NÚVOL" in teacher and "NÚVOL" not in student


@pytest.mark.parametrize("language,across", [("es", "Horizontales"), ("ca", "Horitzontals"), ("en", "Across")])
def test_words_that_do_not_cross_are_announced_in_every_language(language, across):
    out = ficha([("ab", "x"), ("cd", "y"), ("ef", "z")], language)
    assert f"**{across}**" in out and templates.PUZZLE_LABELS[language]["separateGroups"] in out


def test_published_crosswords_come_back_with_their_grid():
    out = ficha(WORDS)
    page = worksheet.worksheet_document("ficha.md", out, "ca-ES-valencia")
    item = {"title": "Aigua", "language": "va", "author": "x", "license": "y", "id": "1", "url": "", "stage": ""}
    back = inspire.worksheet_files(page, item)[0]["ficha.md"]
    assert back.count(to_ficha.BLOCKED) == out.count(to_ficha.BLOCKED)


@pytest.mark.skipif(not (shutil.which("pandoc") and shutil.which("bwrap")), reason="pandoc/bwrap not installed")
def test_word_draws_the_squares():
    import io
    import zipfile
    source = worksheet.tidy_answers(ficha(WORDS), for_docx=True)
    archive = zipfile.ZipFile(io.BytesIO(converter.convert(source, "Aigua", "docx", None, "ca", True)))
    document = archive.read("word/document.xml").decode()
    assert document.count('<w:tblLayout w:type="fixed"') == 2 and "■" not in document
    assert 'w:val="single"' in document


def crossword_page(words: list[tuple[str, str]], font: str = "normal") -> str:
    data = templates.parse_data(templates.initial_files("crucigrama", {"title": "Aigua", "language": "va"})["datos.js"])
    data["words"] = [{"word": word, "clue": clue} for word, clue in words]
    return worksheet.worksheet_document("ficha.md", to_ficha.ficha_from_data("crucigrama", templates.data_js(data)), "ca", font=font)


def test_clues_go_beside_a_narrow_grid_and_below_when_they_are_long():
    page = crossword_page([("Núvol", "Gotetes en l’aire."), ("Pluja", "Cau dels núvols."), ("Llac", "Aigua envoltada de terra.")])
    assert page.count('class="crossword-set beside"') == 1  # not in the answer key, which has no clues
    beside = page.split('class="crossword-set beside"')[1].split("</section>")[0]
    assert beside.index("<table") < beside.index('class="clues"') < beside.index("Horitzontals") < beside.index("Verticals")
    long = crossword_page([(f"ABABABABAB{letter}", "Pista molt llarga. " * 15) for letter in "CDEFGHIJ"])
    assert 'class="crossword-set"' in long and "--square:8.50mm" in long  # the clues will not fit: the grid keeps its size
    assert ".crossword-set.many{display:block" in crossword_page([("Mar", "Aigua salada."), ("Riu", "Aigua dolça.")], "dyslexia")


@pytest.mark.skipif(not (BROWSER and shutil.which("bwrap")), reason="chromium/bwrap not installed")
def test_the_sheet_fits_a_phone_without_scrolling_sideways():
    wide = crossword_page([(word, clue * 3) for word, clue in WORDS] + [("Constel·lacions", "Al cel."), ("Programadores", "Fan codi.")])
    narrow = crossword_page([("Núvol", "Gotetes en l’aire."), ("Pluja", "Cau dels núvols."), ("Llac", "Aigua envoltada de terra.")])
    frames = "".join(f'<iframe width="{width}" height="600" style="border:0" srcdoc="{html.escape(page)}"></iframe>'
                     for page in (wide, narrow) for width in (320, 390))
    dom = run_in_browser(f"""<!doctype html><body>{frames}<script>onload = () => document.body.dataset.out = [...document.querySelectorAll('iframe')]
      .map(f => {{ const d = f.contentDocument, box = d.querySelector('.activities li').getBoundingClientRect().right
        return Math.max(d.documentElement.scrollWidth - f.width, ...[...d.querySelectorAll('.crossword-set, .crossword-set *')]
          .map(e => Math.round(e.getBoundingClientRect().right - box))) }}).join(' ')</script></body>""")
    assert all(int(extra) <= 0 for extra in re.search(r'data-out="([^"]+)"', dom)[1].split()), dom[-200:]


def test_an_option_with_its_box_has_no_bullet():
    body = worksheet.worksheet_body("ficha.md", "# T\n\n## A\n\nx\n\n## B\n\n- y\n\n## C\n\n1. **P**\n\n   - ☐ a) u\n   - [ ] b) dos\n   - tres\n\n## D\n\n- z\n", "es")
    assert body.count('<li class="option">') == 2 and "<li>tres" in body
