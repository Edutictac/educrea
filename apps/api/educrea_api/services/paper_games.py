"""Paper games from a list of pairs: memory, dominoes and bingo cards (no AI, no project JavaScript).

The pairs are those of a matching activity («emparejar») or of the review cards («tarjetas»: front and back). The deal
depends only on the pairs, the game and the seed, so the same number prints the same game again. Every game ends with a
page for the teacher: how to play and the pairs.

- memory: every side of every pair is a card, the ones of cards_print.py, shuffled.
- domino: each tile holds the answer of one pair and the clue of the next, so that all of them make a closed chain.
- bingo: cards with answers, no two with the same set; the teacher reads the clues in the order of the last page.
"""

import html
import random
from itertools import combinations
from math import comb

from . import cards_print, fonts, materials, templates

SUPPORTED = ("tarjetas", "emparejar")
GAMES = ("memory", "domino", "bingo")
MIN_PAIRS = {"memory": 4, "domino": 6, "bingo": 6}
MAX_TEXT = {"memory": 120, "domino": 90, "bingo": 60}  # what still fits with the widest font
MIN_CARDS, MAX_CARDS, DEFAULT_CARDS = 2, 40, 24
TILES_PER_PAGE, BINGO_PER_PAGE = 12, 4
BOARDS = ((3, 3, 11), (2, 3, 8), (2, 2, 6))  # rows, columns and different answers needed, best first

TEXT = {
    "es": {"memory": "Memory", "domino": "Dominó", "bingo": "Bingo", "deal": "Mezcla {n}", "card": "Cartón {n}",
           "teacher": "Para el docente", "play": "Cómo se juega", "number": "N.º", "clue": "Pista", "answer": "Pareja", "called": "Leída",
           "list_memory": "Parejas", "list_domino": "La cadena completa, en orden", "list_bingo": "Pistas, en el orden de lectura",
           "repeated": "Hay textos que aparecen en más de una pareja: la cadena puede cerrarse antes de colocar todas las fichas. "
                       "Si ocurre, cambiad de sitio alguna.",
           "rules_memory": "Mezclad las tarjetas y ponedlas boca abajo. Por turnos, cada persona gira dos: si son pareja, se las "
                           "queda y vuelve a jugar; si no, las deja otra vez boca abajo. Gana quien reúne más parejas.",
           "rules_domino": "Repartid las fichas. Quien empieza pone una en la mesa. Por turnos, se añade a un extremo de la cadena "
                           "una ficha cuya mitad haga pareja con él; quien no tiene ninguna, pasa. Con todas las fichas en la "
                           "mesa, la cadena se cierra.",
           "rules_bingo": "Repartid un cartón por persona. Lee cada pista en voz alta, sin decir la respuesta; quien la tiene en su "
                          "cartón la marca. Gana quien completa primero una fila o, si así se acuerda, todo el cartón."},
    "va": {"memory": "Memory", "domino": "Dòmino", "bingo": "Bingo", "deal": "Mescla {n}", "card": "Cartó {n}",
           "teacher": "Per al docent", "play": "Com es juga", "number": "Núm.", "clue": "Pista", "answer": "Parella", "called": "Llegida",
           "list_memory": "Parelles", "list_domino": "La cadena completa, en orde", "list_bingo": "Pistes, en l’orde de lectura",
           "repeated": "Hi ha textos que apareixen en més d’una parella: la cadena pot tancar-se abans de col·locar totes les "
                       "fitxes. Si passa, canvieu-ne alguna de lloc.",
           "rules_memory": "Mescleu les targetes i poseu-les cap per avall. Per torns, cada persona en gira dues: si són parella, se "
                           "les queda i torna a jugar; si no, les deixa una altra vegada cap per avall. Guanya qui té més parelles.",
           "rules_domino": "Repartiu les fitxes. Qui comença en posa una en la taula. Per torns, s’afig a un extrem de la cadena una "
                           "fitxa amb una mitat que hi faça parella; qui no en té cap, passa. Amb totes les fitxes en la taula, la "
                           "cadena es tanca.",
           "rules_bingo": "Repartiu un cartó per persona. Llig cada pista en veu alta, sense dir la resposta; qui la té en el seu "
                          "cartó la marca. Guanya qui completa primer una fila o, si així s’acorda, tot el cartó."},
    "en": {"memory": "Memory", "domino": "Dominoes", "bingo": "Bingo", "deal": "Deal {n}", "card": "Card {n}",
           "teacher": "For the teacher", "play": "How to play", "number": "No.", "clue": "Clue", "answer": "Pair", "called": "Read",
           "list_memory": "Pairs", "list_domino": "The whole chain, in order", "list_bingo": "Clues, in reading order",
           "repeated": "Some texts appear in more than one pair: the chain may close before all the tiles are placed. If so, "
                       "move some of them.",
           "rules_memory": "Shuffle the cards and place them face down. Take turns to turn over two: if they are a pair, keep them "
                           "and play again; if not, turn them face down again. The player with the most pairs wins.",
           "rules_domino": "Deal out the tiles. The first player puts one on the table. Take turns to add, at either end of the "
                           "chain, a tile with a half that makes a pair with it; if you have none, pass. With every tile on the "
                           "table, the chain closes.",
           "rules_bingo": "Give out one card per person. Read each clue aloud without saying the answer; players who have it on "
                          "their card mark it. The first to complete a row wins or, if you prefer, the first full card."},
}
TEXT["ca"] = templates.catalanise(TEXT["va"])
for _word, _catalan in (("mitat", "meitat"), ("s’afig", "s’afegeix"), ("orde", "ordre")):  # not in the shared table
    TEXT["ca"] = {key: text.replace(f" {_word}", f" {_catalan}").replace(f"’{_word}", f"’{_catalan}") for key, text in TEXT["ca"].items()}

STYLE = """
.page h1{margin:0;font-size:9pt;color:#126382}
.tiles{display:grid;grid-template-columns:1fr 1fr;grid-auto-rows:44mm;border-top:1px dashed #667;border-left:1px dashed #667}
.tile{display:flex;border-right:1px dashed #667;border-bottom:1px dashed #667;padding:2mm 0;break-inside:avoid}
.half{flex:1 1 0;min-width:0;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;gap:1mm;
 padding:0 2.5mm;font-weight:700;font-size:13pt;line-height:1.25;overflow-wrap:anywhere}
.half+.half{border-left:1.5px solid #15232f}.half img{max-width:100%;max-height:19mm;object-fit:contain}
.half img,.card img{flex:0 1 auto;min-height:6mm}.half div,.card .text{flex:none;max-width:100%}  /* the picture gives way to the text */
.half.medium{font-size:11pt}.half.long{font-size:9pt;line-height:1.2}
.card.long .text{font-size:10pt;line-height:1.3}
.boards{display:grid;grid-template-columns:1fr 1fr;grid-auto-rows:132mm;border-top:1px dashed #667;border-left:1px dashed #667}
.board{border-right:1px dashed #667;border-bottom:1px dashed #667;padding:4mm;break-inside:avoid}
.board table{width:100%;height:114mm;border-collapse:collapse;table-layout:fixed}
.board caption{font-size:10pt;font-weight:700;color:#126382;text-align:left;padding:0 0 1.5mm}
.board td{border:1.4px solid #15232f;padding:1mm;text-align:center;vertical-align:middle;font-weight:700;font-size:12pt;line-height:1.2;overflow-wrap:anywhere}
.board td.medium{font-size:10.5pt}.board td.long{font-size:8.5pt}
.teacher h2{font-size:13pt;margin:5mm 0 1.5mm;color:#126382}.teacher p{margin:0 0 2mm}
.teacher table{width:100%;border-collapse:collapse;font-size:11pt}.teacher tr{break-inside:avoid}
.teacher th{background:#e6f1f5;color:#126382;text-align:left}.teacher th,.teacher td{border:1px solid #9aa9b3;padding:1.4mm 2.5mm;vertical-align:top}
.teacher .narrow{width:16mm;text-align:center}
.big .half:not(.long){font-size:15pt}.big .half.medium{font-size:12pt}
.big .board td{font-size:14pt}.big .board td.medium{font-size:11.5pt}.big .board td.long{font-size:9pt}.big .card.long .text{font-size:10.5pt}
.contrast .tiles,.contrast .tile,.contrast .boards,.contrast .board,.contrast .teacher td,.contrast .teacher th{border-color:#000}
"""

WIDE_FONT = ".half.long{font-size:8pt}.card.long .text,.big .card.long .text{font-size:9pt}"  # OpenDyslexic looks two sizes larger


class NotPossible(ValueError):
    """The list of pairs does not give for this game; the message is shown to the teacher."""


def _key(text: str) -> str:
    return " ".join(text.split()).casefold()


def pairs_of(template_id: str, data: dict) -> list[dict]:
    """Different pairs: {left, right, image, alt}, in the order of the activity."""
    left, right, items = ("front", "back", data["cards"]) if template_id == "tarjetas" else ("left", "right", data["pairs"])
    found = {(_key(item[left]), _key(item[right])): {"left": item[left].strip(), "right": item[right].strip(),
                                                     "image": item.get("image", ""), "alt": item.get("alt", "")}
             for item in reversed(items)}
    return list(reversed(found.values()))


def _check(pairs: list[dict], game: str) -> None:
    found = len({_key(pair["right"]) for pair in pairs}) if game == "bingo" else len(pairs)
    if found < MIN_PAIRS[game]:
        raise NotPossible(f"Para este juego hacen falta al menos {MIN_PAIRS[game]} parejas distintas y hay {found}. Añade más parejas.")
    for pair in pairs:
        for side in ("right",) if game == "bingo" else ("left", "right"):  # the clues of the bingo are only read aloud
            if len(pair[side]) > MAX_TEXT[game]:
                raise NotPossible(f"Hay un texto demasiado largo para este juego (máximo {MAX_TEXT[game]} caracteres): «{pair[side][:40]}…»")


def domino_chain(pairs: list[dict], rng: random.Random) -> list[dict]:
    """The pairs in chain order: tile i holds the answer of pair i − 1 and the clue of pair i."""
    def clashes(order: list[dict]) -> int:  # a tile whose own halves are a pair: only possible with repeated answers
        return sum(_key(a["right"]) == _key(b["right"]) or _key(a["left"]) == _key(b["left"]) for a, b in zip(order[-1:] + order, order))

    tries = [rng.sample(pairs, len(pairs)) for _ in range(50)]
    return min(tries, key=clashes)


def bingo_boards(answers: list[str], count: int, rng: random.Random) -> tuple[int, int, list[list[str]]]:
    """(rows, columns, cards): no two cards have the same set of answers, so two people do not win at once by design."""
    sizes = [(rows, columns) for rows, columns, needed in BOARDS if len(answers) >= needed]
    chosen = next(((rows, columns) for rows, columns in sizes if comb(len(answers), rows * columns) >= count), None)
    if chosen is None:
        most = max(comb(len(answers), rows * columns) for rows, columns in sizes)
        raise NotPossible(f"Con {len(answers)} respuestas distintas solo salen {most} cartones diferentes. Pide menos cartones o añade parejas.")
    rows, columns = chosen
    total = comb(len(answers), rows * columns)
    if total <= 5000:
        sets = rng.sample(list(combinations(answers, rows * columns)), count)
    else:
        sets, seen = [], set()
        while len(sets) < count:
            picked = rng.sample(answers, rows * columns)
            if frozenset(picked) not in seen:
                seen.add(frozenset(picked))
                sets.append(picked)
    return rows, columns, [rng.sample(list(picked), len(picked)) for picked in sets]


def _size(text: str, medium: int, long: int, word: int) -> str:
    widest = max(len(part) for part in text.split() or [""])
    return "long" if len(text) > long or widest > word * 1.4 else "medium" if len(text) > medium or widest > word else ""


def document(template_id: str, content: str, game: str, seed: int = 1, count: int = DEFAULT_CARDS,
             assets: list | None = None, font: str = "normal") -> str:
    if template_id not in SUPPORTED or game not in GAMES:
        raise ValueError("Esta actividad no tiene juegos de papel")
    problems = templates.validate_data(template_id, content)
    if problems:
        raise ValueError("; ".join(problems))
    data = templates.parse_data(content)
    code = data.get("language") if data.get("language") in TEXT else "es"
    language = "ca-ES-valencia" if code == "va" else code
    t = TEXT[code]
    cut = html.escape(cards_print.TEXT[materials.label_language(language)]["cut"])
    pairs = pairs_of(template_id, data)
    _check(pairs, game)
    rng = random.Random(f"{game}|{seed}|" + "|".join(f"{pair['left']}={pair['right']}" for pair in pairs))
    library = {asset.path: asset for asset in assets or []}
    used: list = []
    title = html.escape(data["title"])
    label = f"{html.escape(t[game])} · {html.escape(t['deal'].format(n=seed))}"

    def page(body: str, kind: str, note: str = cut) -> str:
        return f'<section class="page{kind}"><div class="head"><h1>{title} · {label}</h1><span>{note}</span></div>{body}</section>'

    def pages(items: list[str], size: int, wrapper: str) -> list[str]:
        return [page(f'<div class="{wrapper}">{"".join(items[start:start + size])}</div>', "") for start in range(0, len(items), size)]

    note = ""
    if game == "memory":
        order = rng.sample(pairs, len(pairs))
        cards = [cards_print._card(pair["left"], library.get(pair["image"]), pair["alt"], used, f"front {_size(pair['left'], 60, 60, 18)}")
                 for pair in pairs] + [cards_print._card(pair["right"], None, "", used, f"front {_size(pair['right'], 60, 60, 18)}")
                                       for pair in pairs]
        body = pages(rng.sample(cards, len(cards)), cards_print.PER_PAGE, "grid")
    elif game == "domino":
        order = domino_chain(pairs, rng)

        def half(text: str, picture: str = "") -> str:
            return f'<div class="half {_size(text, 24, 60, 13)}">{picture}<div>{html.escape(text)}</div></div>'

        tiles = []
        for before, pair in zip(order[-1:] + order, order):
            image, picture = library.get(pair["image"]), ""
            if image is not None:
                used.append(image)
                picture = (f'<img src="{cards_print.asset_service.data_uri(image)}" '
                           f'alt="{html.escape(pair["alt"] or image.alt or "", quote=True)}">')
            tiles.append(f'<div class="tile">{half(before["right"])}{half(pair["left"], picture)}</div>')
        body = pages(rng.sample(tiles, len(tiles)), TILES_PER_PAGE, "tiles")
        if len({_key(p["left"]) for p in pairs}) < len(pairs) or len({_key(p["right"]) for p in pairs}) < len(pairs):
            note = f"<p>{html.escape(t['repeated'])}</p>"
    else:
        order = rng.sample(pairs, len(pairs))
        answers = list({_key(pair["right"]): pair["right"] for pair in reversed(pairs)}.values())
        rows, columns, boards = bingo_boards(answers, count, rng)
        printed = []
        for number, board in enumerate(boards, 1):
            squares = [f'<td class="{_size(text, 14, 28, 10 if columns == 3 else 14)}">{html.escape(text)}</td>' for text in board]
            lines = "".join(f"<tr>{''.join(squares[row * columns:(row + 1) * columns])}</tr>" for row in range(rows))
            printed.append(f'<div class="board"><table><caption>{title} · {html.escape(t["card"].format(n=number))}</caption>{lines}</table></div>')
        body = pages(printed, BINGO_PER_PAGE, "boards")

    called = game == "bingo"
    head = (f'<tr><th scope="col" class="narrow">{html.escape(t["number"])}</th><th scope="col">{html.escape(t["clue"])}</th>'
            f'<th scope="col">{html.escape(t["answer"])}</th>'
            + (f'<th scope="col" class="narrow">{html.escape(t["called"])}</th>' if called else "") + "</tr>")
    listed = "".join(f'<tr><td class="narrow">{number}</td><td>{html.escape(pair["left"])}</td><td>{html.escape(pair["right"])}</td>'
                     + ('<td class="narrow">☐</td>' if called else "") + "</tr>" for number, pair in enumerate(order, 1))
    body.append(page(f'<h2>{html.escape(t["play"])}</h2><p>{html.escape(t[f"rules_{game}"])}</p>{note}'
                     f'<h2>{html.escape(t[f"list_{game}"])}</h2><table><thead>{head}</thead><tbody>{listed}</tbody></table>',
                     " teacher", html.escape(t["teacher"])))
    access = data.get("accessibility") or {}
    classes = " ".join(name for name, on in (("big", access.get("large_text")), ("contrast", access.get("high_contrast"))) if on)
    credits = materials.credits_html(list({asset.path: asset for asset in used}.values()), language)
    return cards_print.page_document(title, language, classes, "".join(body) + credits, font, STYLE + (WIDE_FONT if font == "dyslexia" else ""))
