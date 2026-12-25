"""Cards to cut out and laminate, from the validated data of an activity (no AI, no project JavaScript).

- «tarjetas» (review cards): two-sided. One A4 page of fronts and then one of backs, with the columns of each row
  mirrored so that the back matches its front when the sheet is printed double-sided (flip on the long edge).
- «emparejar» (matching): every item of every pair is its own card, one side only, for memory or pairing games.

Cards are 3 × 4 per page (about 63 × 66 mm) with dashed cut lines. Images come from the project library only.
"""

import html

from . import assets as asset_service, fonts, materials, templates

SUPPORTED = ("tarjetas", "emparejar")
COLUMNS, ROWS = 3, 4
PER_PAGE = COLUMNS * ROWS

TEXT = {
    "es": {"cut": "Recorta por la línea discontinua.", "duplex": "Imprime a doble cara (volteo por el lado largo).",
           "fronts": "Anversos", "backs": "Reversos"},
    "ca": {"cut": "Retalla per la línia discontínua.", "duplex": "Imprimeix a doble cara (volteig pel costat llarg).",
           "fronts": "Anversos", "backs": "Reversos"},
    "en": {"cut": "Cut along the dashed line.", "duplex": "Print double-sided (flip on the long edge).",
           "fronts": "Fronts", "backs": "Backs"},
}

STYLE = """
@page{size:A4;margin:10mm}
*{box-sizing:border-box}
body{margin:0;font:12pt/1.35 "Atkinson Hyperlegible","Liberation Sans","DejaVu Sans",Arial,sans-serif;color:#15232f}
.page{break-after:page;padding:0}
.page:last-of-type{break-after:auto}
.head{display:flex;justify-content:space-between;gap:6mm;font-size:8.5pt;color:#556;margin:0 0 3mm}
.head strong{color:#126382}
.grid{display:grid;grid-template-columns:repeat(3,1fr);grid-auto-rows:66mm;border-top:1px dashed #889;border-left:1px dashed #889}
.card{border-right:1px dashed #889;border-bottom:1px dashed #889;padding:5mm;display:flex;flex-direction:column;
 align-items:center;justify-content:center;text-align:center;overflow:hidden;gap:2mm}
.card.empty{background:none}
.card .text{font-size:13pt;font-weight:700;overflow-wrap:anywhere}
.card.back .text{font-weight:400;font-size:11.5pt}
.card img{max-width:100%;max-height:34mm;object-fit:contain}
.big .card .text{font-size:16pt}
.contrast .grid,.contrast .card{border-color:#000}
"""


def _card(text: str, image, alt: str, used: list, side: str) -> str:
    out = f'<div class="card {side}">'
    if image is not None:
        used.append(image)
        out += f'<img src="{asset_service.data_uri(image)}" alt="{html.escape(alt or image.alt or "", quote=True)}">'
    return out + f'<div class="text">{html.escape(text)}</div></div>'


def _pages(cards: list[str], title: str, note: str, label: str) -> list[str]:
    pages = []
    for start in range(0, len(cards), PER_PAGE):
        chunk = cards[start:start + PER_PAGE]
        chunk += ['<div class="card empty"></div>'] * (-len(chunk) % COLUMNS)
        pages.append(f'<section class="page"><div class="head"><strong>{title} · {label}</strong><span>{note}</span></div>'
                     f'<div class="grid">{"".join(chunk)}</div></section>')
    return pages


def _mirror(cards: list[str]) -> list[str]:
    """Backs in the same page positions as their fronts, each row reversed for long-edge double-sided printing."""
    out = []
    for start in range(0, len(cards), PER_PAGE):
        chunk = cards[start:start + PER_PAGE]
        chunk += ['<div class="card empty"></div>'] * (-len(chunk) % COLUMNS)
        for row in range(0, len(chunk), COLUMNS):
            out += list(reversed(chunk[row:row + COLUMNS]))
    return out


def page_document(title: str, language: str, classes: str, body: str, font: str, extra_style: str = "") -> str:
    return (f'<!doctype html><html lang="{language}"><head><meta charset="utf-8">'
            f'<meta http-equiv="Content-Security-Policy" content="{materials.EXPORT_CSP.replace("img-src data:;", "img-src data:; font-src data:;")}">'
            f'<title>{title}</title><style>{STYLE}{extra_style}{fonts.css(fonts.choice(font))}</style></head><body class="{classes}">{body}</body></html>')


def document(template_id: str, content: str, assets: list | None = None, font: str = "normal") -> str:
    if template_id not in SUPPORTED:
        raise ValueError("Esta actividad no tiene tarjetas para recortar")
    problems = templates.validate_data(template_id, content)
    if problems:
        raise ValueError("; ".join(problems))
    data = templates.parse_data(content)
    language = {"es": "es", "ca": "ca", "va": "ca-ES-valencia", "en": "en"}.get(data.get("language"), "es")
    t = TEXT[materials.label_language(language)]
    library = {asset.path: asset for asset in assets or []}
    used: list = []
    title = html.escape(data["title"])
    if template_id == "tarjetas":
        fronts = [_card(card["front"], library.get(card.get("image")), card.get("alt", ""), used, "front")
                  for card in data["cards"]]
        backs = [_card(card["back"], None, "", used, "back") for card in data["cards"]]
        pages = []
        for start in range(0, len(fronts), PER_PAGE):  # front page, then its back page, for double-sided printing
            pages += _pages(fronts[start:start + PER_PAGE], title, html.escape(t["cut"]), html.escape(t["fronts"]))
            pages += _pages(_mirror(backs[start:start + PER_PAGE]), title, html.escape(t["duplex"]), html.escape(t["backs"]))
    else:
        cards = []
        for pair in data["pairs"]:
            cards.append(_card(pair["left"], library.get(pair.get("image")), pair.get("alt", ""), used, "front"))
            cards.append(_card(pair["right"], None, "", used, "front"))
        pages = _pages(cards, title, html.escape(t["cut"]), "")
        pages = [page.replace(" · </strong>", "</strong>") for page in pages]
    access = data.get("accessibility") or {}
    classes = " ".join(name for name, on in (("big", access.get("large_text")), ("contrast", access.get("high_contrast"))) if on)
    credits = materials.credits_html(list({asset.path: asset for asset in used}.values()), language)
    return page_document(title, language, classes, "".join(pages) + credits, font)
