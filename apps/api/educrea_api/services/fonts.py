"""Printable typefaces for worksheets and cards: school joined handwriting and a dyslexia-friendly font.

Both are SIL OFL 1.1 and ship unmodified in data/fonts (OpenDyslexic has a Reserved Font Name, so it is never subset or
converted). They are embedded as data: URIs, because exports and the PDF renderer have no network access.
"""

import base64
from functools import lru_cache
from pathlib import Path

FONT_DIR = Path(__file__).resolve().parent.parent / "data" / "fonts"
CHOICES = ("normal", "cursive", "dyslexia")

# family, [(file, format, weight)], extra CSS for the body (these faces need more room than the default one)
FACES = {
    "cursive": ("Playwrite ES", [("PlaywriteES.ttf", "truetype", "100 400")],
                "font-size:12pt;line-height:2"),
    "dyslexia": ("OpenDyslexic", [("OpenDyslexic-Regular.otf", "opentype", "400"),
                                  ("OpenDyslexic-Bold.otf", "opentype", "700")],
                 "font-size:10.5pt;line-height:1.7"),
}


def choice(value) -> str:
    return value if value in CHOICES else "normal"


def from_brief(brief: dict | None) -> str:
    access = (brief or {}).get("accessibility")
    return choice(access.get("font") if isinstance(access, dict) else None)


@lru_cache(maxsize=8)
def _data(name: str) -> str:
    return base64.b64encode((FONT_DIR / name).read_bytes()).decode("ascii")


@lru_cache(maxsize=4)
def css(font: str, selector: str = "body") -> str:
    """@font-face rules plus the rule that applies the face to `selector`; empty for the default font."""
    if choice(font) == "normal":
        return ""
    family, files, extra = FACES[font]
    mime = {"truetype": "font/ttf", "opentype": "font/otf"}
    faces = "".join(f'@font-face{{font-family:"{family}";src:url(data:{mime[kind]};base64,{_data(name)}) format("{kind}");'
                    f"font-weight:{weight};font-style:normal;font-display:block}}" for name, kind, weight in files)
    # Headings, tables and form labels inherit; monospace grids (word searches) keep their own font.
    return f'{faces}{selector}{{font-family:"{family}",sans-serif;{extra}}}h1,h2,h3,th,td,li,p{{font-family:inherit}}'
