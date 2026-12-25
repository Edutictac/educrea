"""Memory, dominoes and bingo cards from the pairs of an activity."""

import re

import pytest
from fastapi.testclient import TestClient

from educrea_api.services import paper_games, templates
from test_auth_projects import register

CAPITALS = [("França", "París"), ("Itàlia", "Roma"), ("Portugal", "Lisboa"), ("Grècia", "Atenes"), ("Irlanda", "Dublín"),
            ("Àustria", "Viena"), ("Polònia", "Varsòvia"), ("Suècia", "Estocolm"), ("Noruega", "Oslo"), ("Hongria", "Budapest"),
            ("Alemanya", "Berlín"), ("Finlàndia", "Hèlsinki")]


def activity(pairs, language="va", template_id="emparejar", **changes) -> str:
    data = templates.parse_data(templates.initial_files(template_id, {"title": "Capitals", "language": language})["datos.js"])
    if template_id == "emparejar":
        data["pairs"] = [{"left": left, "right": right} for left, right in pairs]
    else:
        data["cards"] = [{"front": left, "back": right} for left, right in pairs]
    return templates.data_js({**data, **changes})


def tiles(page: str) -> list[tuple[str, str]]:
    return [tuple(re.findall(r"<div>([^<]*)</div>", tile)) for tile in page.split('<div class="tile">')[1:]]


def boards(page: str) -> list[list[str]]:
    return [re.findall(r'<td class="[^"]*">([^<]*)</td>', board.split("</table>")[0]) for board in page.split('<div class="board">')[1:]]


@pytest.mark.parametrize("count", [6, 7, 12])
def test_dominoes_make_one_closed_chain_with_every_tile(count):
    pairs = CAPITALS[:count]
    answer = dict(pairs)
    for seed in range(1, 15):
        left = tiles(paper_games.document("emparejar", activity(pairs), "domino", seed))
        assert len(left) == count
        first = current = left.pop()
        while left:  # there is always exactly one tile that continues
            following = [tile for tile in left if tile[0] == answer[current[1]]]
            assert len(following) == 1
            current = following[0]
            left.remove(current)
        assert answer[current[1]] == first[0]


def test_dominoes_with_repeated_answers_warn_the_teacher_and_avoid_tiles_that_match_themselves():
    pairs = [("Flauta", "Vent"), ("Trompeta", "Vent"), ("Violí", "Corda"), ("Arpa", "Corda"), ("Timbal", "Percussió"), ("Triangle", "Percussió")]
    page = paper_games.document("emparejar", activity(pairs), "domino", 1)
    assert "la cadena pot tancar-se abans" in page
    assert all(dict(pairs)[clue] != answer for answer, clue in tiles(page))
    assert "la cadena pot tancar-se abans" not in paper_games.document("emparejar", activity(CAPITALS), "domino", 1)


@pytest.mark.parametrize("count,cells", [(6, 4), (8, 6), (12, 9)])
def test_bingo_cards_are_all_different_and_every_answer_can_be_called(count, cells):
    cards = 15 if count == 6 else 24
    page = paper_games.document("emparejar", activity(CAPITALS[:count]), "bingo", 2, cards)
    found = boards(page)
    assert len(found) == cards and all(len(set(board)) == cells for board in found)
    assert len({frozenset(board) for board in found}) == cards
    called = page.split('class="page teacher"')[1]
    assert all(f"<td>{left}</td><td>{right}</td>" in called for left, right in CAPITALS[:count])


def test_memory_has_two_cards_per_pair_and_works_with_review_cards():
    page = paper_games.document("tarjetas", activity(CAPITALS, template_id="tarjetas"), "memory", 1)
    cards = re.findall(r'<div class="text">([^<]*)</div>', page)
    assert sorted(cards) == sorted(text for pair in CAPITALS for text in pair)
    assert cards[:2] != list(CAPITALS[0]) and "Com es juga" in page


@pytest.mark.parametrize("game", paper_games.GAMES)
def test_the_seed_repeats_the_game_and_another_one_changes_it(game):
    data = activity(CAPITALS)
    assert paper_games.document("emparejar", data, game, 5) == paper_games.document("emparejar", data, game, 5)
    assert paper_games.document("emparejar", data, game, 5) != paper_games.document("emparejar", data, game, 6)


def test_too_few_pairs_too_many_cards_and_long_texts_are_explained():
    repeated = activity([*CAPITALS[:5], ("frança ", "PARÍS")])
    with pytest.raises(paper_games.NotPossible, match="al menos 6 parejas distintas y hay 5"):
        paper_games.document("emparejar", repeated, "domino")
    with pytest.raises(paper_games.NotPossible, match="al menos 4 parejas distintas y hay 3"):
        paper_games.document("emparejar", activity(CAPITALS[:3]), "memory")
    with pytest.raises(paper_games.NotPossible, match="solo salen 15 cartones"):
        paper_games.document("emparejar", activity(CAPITALS[:6]), "bingo", 1, 16)
    with pytest.raises(paper_games.NotPossible, match="demasiado largo"):
        paper_games.document("emparejar", activity([*CAPITALS, ("x" * 91, "y")]), "domino")


def test_text_is_escaped_and_every_language_has_its_own_labels():
    page = paper_games.document("emparejar", activity([*CAPITALS, ("<b>x</b>", "y")]), "domino")
    assert "<b>x" not in page and "default-src 'none'" in page and "<script" not in page
    for language, tag, rules in (("es", "es", "Cómo se juega"), ("ca", "ca", "s’afegeix"), ("va", "ca-ES-valencia", "s’afig"),
                                 ("en", "en", "How to play")):
        page = paper_games.document("emparejar", activity(CAPITALS, language), "domino")
        assert f'<html lang="{tag}">' in page and rules in page
    assert {key for text in paper_games.TEXT.values() for key in text} == set(paper_games.TEXT["ca"])
    assert "meitat" in paper_games.TEXT["ca"]["rules_domino"] and "en ordre" in paper_games.TEXT["ca"]["list_domino"]


def test_export_route_checks_the_activity_the_options_and_the_owner(client: TestClient):
    headers = {"X-CSRF-Token": register(client, "games@example.org")}
    base = f"/api/projects/{client.post('/api/projects', headers=headers, json={'title': 'Capitals'}).json()['id']}"
    client.post(f"{base}/template", headers=headers, json={"template": "emparejar", "brief": {"title": "C", "language": "va"}})
    few = client.get(f"{base}/export.game.html?game=domino")
    assert few.status_code == 422 and "hay 3" in few.json()["detail"]
    file = next(item for item in client.get(f"{base}/files").json() if item["path"] == "datos.js")
    saved = client.put(f"{base}/files/{file['id']}", headers=headers, json={"content": activity(CAPITALS), "expected_version": file["version"]})
    assert saved.status_code == 200, saved.text
    response = client.get(f"{base}/export.game.html?game=bingo&seed=4&cards=10")
    assert response.status_code == 200 and len(boards(response.text)) == 10
    assert 'filename="capitals-bingo-4.html"' in response.headers["content-disposition"]
    for query in ("game=trimino", "game=bingo&cards=41", "game=bingo&cards=1", "game=memory&seed=0"):
        assert client.get(f"{base}/export.game.html?{query}").status_code == 422
    assert client.get(f"{base}/export.game.docx?game=memory").status_code == 404
    quiz = f"/api/projects/{client.post('/api/projects', headers=headers, json={'title': 'Q'}).json()['id']}"
    client.post(f"{quiz}/template", headers=headers, json={"template": "cuestionario", "brief": {"title": "Q"}})
    assert client.get(f"{quiz}/export.game.html?game=memory").status_code == 422
    register(client, "games-other@example.org")
    assert client.get(f"{base}/export.game.html?game=memory").status_code == 404
