import json
import re
from types import SimpleNamespace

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
