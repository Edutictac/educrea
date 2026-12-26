import json
import re
import shutil
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from educrea_api.services import materials, worksheet
from test_ai import setup_user

SHEET = """## Objectiu
Cuidar l'hort.

## Recorda
- Reguem les plantes.

## Activitats
1. **Tres accions:**
____
____

2. **Completa la taula:**
| Eina | Utilitat |
| --- | --- |
| Regadora | ____ |

3. **Ordena:**
| Ordre | Acció |
| --- | --- |
| ____ | Regar |
Després, explica-ho.

Un paràgraf sense sagnar.

4. **Completa:** necessiten aigua i ____ per a créixer.

## Autoavaluació
- Sé regar.
"""


def test_tables_and_loose_paragraphs_stay_inside_their_numbered_activity():
    body = worksheet.worksheet_body("ficha.md", SHEET, "ca", title="L'hort")
    activities = body.split('class="block activities"')[1].split("</section>")[0]
    assert activities.count("<table>") == 2 and "|" not in activities
    assert activities.count("<ol") == 1 and activities.count("<li>") == 4  # one list: the numbering never restarts
    third = activities.split("<li>")[3]
    assert "<table>" in third and "sense sagnar" in third


def test_blanks_are_full_lines_alone_and_short_gaps_inside_text_or_cells():
    body = worksheet.worksheet_body("ficha.md", SHEET, "ca")
    assert body.count('class="line"') == 2 and body.count('class="gap"') == 3
    assert re.search(r'aigua i <span class="gap"></span> per a', body)


def test_steps_to_order_keep_one_line_each_in_the_activities_only():
    sheet = ("## Objectiu\nUna línia\ni una altra.\n\n## Recorda\nText.\n\n## Activitats\n1. **Ordena:**\n![Foto](imagenes/a.png)\n"
             "____ Esperar.\n____ Regar.\n____ Plantar.\n")
    body = worksheet.worksheet_body("ficha.md", sheet, "ca", [SimpleNamespace(
        path="imagenes/a.png", alt="Foto", credit="", media_type="image/png", data=b"x")])
    goal, activities = body.split('class="block activities"')
    assert "<br>" not in goal
    assert activities.count("<br>") == 2  # between the steps, not around the image
    assert re.search(r'gap"></span> Esperar\.<br>\s*<span class="gap"></span> Regar', activities)


DASHED = """## Objectiu
Text
---

## Recorda
- Un.

## Activitats
1. **Escriu tres coses.**
   ----
   ----

---

2. **Marca:**
   - [ ] Regar
   - [x] Xafar
3. **Copia:**
---

| a | b |
| --- | --- |
| 1 | |

## Autoavaluació
- [ ] Sé regar.
- Sé [collir].
"""


def test_dashes_are_answer_lines_and_checkboxes_are_not_repeated():
    body = worksheet.worksheet_body("ficha.md", DASHED, "ca")
    activities = body.split('class="block activities"')[1].split("</section>")[0]
    assert activities.count('class="line"') == 3 and "<h2>" not in activities.split("</h2>", 1)[1]
    assert activities.count("<li>") == 3 and activities.count('<li class="option">') == 2 and activities.count("<hr") == 1 and "<table>" in activities
    assert "☐ Regar" in activities and "☐ Xafar" in activities and "[ ]" not in body
    ending = body.split('class="block selfeval"')[1]
    assert "<li>Sé regar.</li>" in ending and "Sé [collir]." in ending


def test_answers_for_docx_are_real_lines_and_other_text_is_untouched():
    shown = worksheet.tidy_answers(DASHED, for_docx=True)
    assert shown.count("\\_" * 60) == 3 and "| --- | --- |" in shown and "Text\n---" in shown
    assert "- ☐ Sé regar." in shown
    code = "## Activitats\n1. Mira:\n```\n----\n- [ ] a\n```\n"
    assert worksheet.tidy_answers(code) == code and worksheet.tidy_answers(SHEET) == SHEET


def test_tidy_tables_leaves_correct_markdown_and_code_alone():
    good = "Text\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n- x\n- y\n"
    code = "```\ntext\n| a | b |\n|---|---|\n```\n"
    rule = "Títol\n---\n\na | b\n"
    for source in (good, code, rule, ""):
        assert materials.tidy_tables(source) == source
    assert materials.render_markdown("Mira:\n| a | b |\n|---|---|\n| 1 | 2 |\nFi").count("<table>") == 1


def test_title_comes_from_the_brief_when_the_sheet_has_no_heading(client: TestClient):
    headers, project_id = setup_user(client)
    base = f"/api/projects/{project_id}"
    brief = {"kind": "ficha", "template": "ficha", "title": "L'hort <b>", "language": "va"}
    client.post(f"{base}/files", headers=headers, json={"path": "activity.json", "content": json.dumps(brief)})
    file = client.post(f"{base}/files", headers=headers, json={"path": "ficha.md", "content": SHEET}).json()
    shown = client.get(f"{base}/files/{file['id']}/render").json()
    assert shown["title"] == "L'hort <b>" and "<h1>L&#x27;hort &lt;b&gt;</h1>" in shown["html"]
    page = client.get(f"{base}/files/{file['id']}/export.html").text
    assert "<title>L&#x27;hort &lt;b&gt;</title>" in page and "<h1>ficha.md" not in page
    other = client.post(f"{base}/files", headers=headers, json={"path": "notes.md", "content": "text"}).json()
    assert client.get(f"{base}/files/{other['id']}/render").json()["title"] == "notes.md"


def test_valencian_documents_use_the_valencian_labels():
    assert "Curs / grup" in worksheet.worksheet_body("ficha.md", SHEET, "ca-ES-valencia")
    page = worksheet.worksheet_document("ficha.md", SHEET, "ca-ES-valencia", title="L'hort")
    assert 'lang="ca-ES-valencia"' in page


def test_credits_follow_the_document_language_but_bank_credits_are_untouched():
    def asset(credit):
        return SimpleNamespace(path="imagenes/a.png", alt="Alt", credit=credit)

    own = asset("Pictogramas 1, 2 combinados. Autor: Sergio Palao. Origen: ARASAAC. Licencia: CC BY-NC-SA 4.0. Propiedad: Gobierno de Aragón")
    shown = materials.credits_html([own, asset("Licencia: de otro autor"), asset("")], "ca")
    assert "Crèdits de les imatges" in shown and "sense crèdit indicat" in shown
    assert "Pictogrames 1, 2 combinats. Autoria: Sergio Palao" in shown and "Llicència: CC BY-NC-SA" in shown
    assert "Licencia: de otro autor" in shown
    assert "Créditos de las imágenes" in materials.credits_html([own])


def test_compact_layout_is_used_only_when_it_saves_a_page(monkeypatch):
    from fastapi import HTTPException

    from educrea_api.services import render

    def pdf(pages: int) -> bytes:
        return b"<< /Type /Pages >>" + b"<< /Type /Page /Parent 1 0 R >>" * pages

    def fitting(usual: int, compact: int | None) -> int:
        def fake(document: str) -> bytes:
            if "COMPACT" not in document:
                return pdf(usual)
            if compact is None:
                raise HTTPException(429, "ocupado")
            return pdf(compact)
        monkeypatch.setattr(render, "render_pdf", fake)
        return render.pdf_pages(render.render_fitting_pdf("<style>a{}</style><p>x</p>", "COMPACT"))

    assert render.pdf_pages(pdf(3)) == 3
    assert fitting(2, 1) == 1
    assert fitting(2, 2) == 2
    assert fitting(1, 1) == 1
    assert fitting(2, None) == 2  # a busy server keeps the first PDF


@pytest.mark.skipif(not (shutil.which("chromium") and shutil.which("bwrap")), reason="chromium/bwrap not installed")
def test_a_short_worksheet_fits_on_one_page():
    from educrea_api.services import render

    options = "\n".join(f"   - ☐ {letter}) Opción {letter}" for letter in "abc")
    table = "   | Afirmación | V | F |\n   |---|---|---|\n" + "\n".join(f"   | {letter}) La nieve es agua. |  |  |" for letter in "abc")
    gaps = "\n\n".join(f"   {letter}) El Sol calienta el ____." for letter in "abc")
    source = ("# El agua\n\n## Objetivo\n\nReconocer los cambios de estado.\n\n## Recuerda\n\n- El Sol calienta el agua.\n"
              "- El vapor se enfría.\n- El agua vuelve.\n\n## Actividades\n\n"
              f"1. **Elige.**\n\n{options}\n\n2. **Marca.**\n\n{table}\n\n3. **Completa.**\n\n{gaps}\n\n4. **Elige.**\n\n{options}\n\n"
              "## Para terminar\n\n- Sé explicar qué es la evaporación.\n- Puedo ordenar las fases del ciclo del agua.\n"
              "- Sé decir tres formas de precipitación.\n")
    document = worksheet.worksheet_document("ficha.md", source, answers=False)
    assert render.pdf_pages(render.render_pdf(document)) == 2
    assert render.pdf_pages(render.render_fitting_pdf(document, worksheet.COMPACT)) == 1
