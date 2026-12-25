import re

import pytest
from fastapi.testclient import TestClient

from educrea_api.services import cards_print, templates
from test_auth_projects import register


def sample(template_id: str, language: str = "va", **changes) -> str:
    data = templates.parse_data(templates.initial_files(template_id, {"title": "Prova", "language": language})[templates.DATA_PATH])
    data.update(changes)
    return templates.data_js(data)


def cells(page: str) -> list[str]:
    return re.findall(r'<div class="card[^"]*">(?:<img[^>]*>)?(?:<div class="text">([^<]*)</div>)?</div>', page)


def test_review_cards_have_mirrored_backs_for_double_sided_printing():
    cards = [{"front": f"F{i}", "back": f"B{i}"} for i in range(5)]
    out = cards_print.document("tarjetas", sample("tarjetas", cards=cards))
    pages = out.split('<section class="page">')[1:]
    assert len(pages) == 2 and "Anversos" in pages[0] and "Reversos" in pages[1]
    assert cells(pages[0]) == ["F0", "F1", "F2", "F3", "F4", ""]
    assert cells(pages[1]) == ["B2", "B1", "B0", "", "B4", "B3"]  # each row reversed: backs land behind fronts


def test_more_than_one_page_alternates_fronts_and_backs():
    cards = [{"front": f"F{i}", "back": f"B{i}"} for i in range(13)]
    pages = cards_print.document("tarjetas", sample("tarjetas", cards=cards)).split('<section class="page">')[1:]
    assert ["Anversos" in page for page in pages] == [True, False, True, False]


def test_text_is_escaped():
    out = cards_print.document("tarjetas", sample("tarjetas", cards=[{"front": "<b>gat</b>", "back": "cat"}, {"front": "gos", "back": "dog"}]))
    assert "<b>gat" not in out and cells(out)[:2] == ["&lt;b&gt;gat&lt;/b&gt;", "gos"]
    assert "default-src 'none'" in out and "<script" not in out


def test_other_templates_and_bad_data_are_refused():
    for template_id in ("cuestionario", "emparejar"):  # the pairs are printed as a memory game: paper_games.py
        with pytest.raises(ValueError):
            cards_print.document(template_id, sample(template_id))
    with pytest.raises(ValueError):
        cards_print.document("tarjetas", "window.EDUCREA_DATA = {};")


def test_export_route_checks_template_and_owner(client: TestClient):
    headers = {"X-CSRF-Token": register(client, "cards@example.org")}
    base = f"/api/projects/{client.post('/api/projects', headers=headers, json={'title': 'T'}).json()['id']}"
    client.post(f"{base}/template", headers=headers, json={"template": "tarjetas", "brief": {"title": "T", "language": "va"}})
    response = client.get(f"{base}/export.cards.html")
    assert response.status_code == 200 and "attachment" in response.headers["content-disposition"]
    assert "Reversos" in response.text
    assert client.get(f"{base}/export.cards.docx").status_code == 404
    quiz = f"/api/projects/{client.post('/api/projects', headers=headers, json={'title': 'Q'}).json()['id']}"
    client.post(f"{quiz}/template", headers=headers, json={"template": "emparejar", "brief": {"title": "Q"}})
    assert client.get(f"{quiz}/export.cards.html").status_code == 422
    register(client, "cards-other@example.org")
    assert client.get(f"{base}/export.cards.html").status_code == 404
