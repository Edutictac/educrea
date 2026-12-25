"""Emojis as pictures for the PDF: XeLaTeX cannot print colour fonts and would leave a gap where the drawing goes.

In Infantil the emoji IS the content (the pupil cannot read), so a missing one makes the handout useless.
"""
import io
import logging
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

logger = logging.getLogger(__name__)
FONT = Path("/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf")  # Debian package fonts-noto-color-emoji
SIZE = 109  # the only size of the bitmaps in that font
MAX_DIFFERENT = 200
_BASE = "[\U0001F000-\U0001FAFF\u231A\u231B\u23E9-\u23FA\u25B6\u25C0\u2600-\u27BF\u2934\u2935\u2B00-\u2BFF\u3030]"
_MODIFIERS = "[\uFE0F\U0001F3FB-\U0001F3FF\U000E0020-\U000E007F]*"
EMOJI = re.compile(f"[\U0001F1E6-\U0001F1FF]{{2}}|[0-9#*]\uFE0F?\u20E3|{_BASE}{_MODIFIERS}(?:\u200D{_BASE}{_MODIFIERS})*")


def pictures(text: str) -> dict[str, bytes]:
    """PNG of every different emoji of a text that the font can draw. Characters it lacks (✓, ☐…) stay as text."""
    found = list(dict.fromkeys(EMOJI.findall(text)))[:MAX_DIFFERENT]
    if not found:
        return {}
    try:
        font = ImageFont.truetype(str(FONT), SIZE)
    except OSError:
        logger.warning("emoji_font_missing path=%s", FONT)
        return {}
    result = {}
    for emoji in found:
        left, top, right, bottom = font.getbbox(emoji)
        if right <= left or bottom <= top:
            continue
        image = Image.new("RGBA", (right - left, bottom - top))
        ImageDraw.Draw(image).text((-left, -top), emoji, font=font, embedded_color=True)
        if image.getbbox() is None:
            continue
        output = io.BytesIO()
        image.save(output, "PNG")
        result[emoji] = output.getvalue()
    return result
