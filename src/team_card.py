"""
team_card.py

A picture of a team to post (Discord, Reddit, a group chat): the six in a 3 x 2 grid with sprite, item,
types and moves, a title, and the app's address at the bottom. 1200 x 675 PNG, drawn with Pillow (which
comes with Streamlit) in the app's own Barlow font and stage colours (ui/theme.STAGE).

Sprites come from Pokemon Showdown; when one can't be fetched, its cell shows a badge in its type colour
with the Pokemon's initial, so the card always renders.
"""

from __future__ import annotations

import functools
import io
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from src.dex import Dex
from src.team import PokemonSet

W, H = 1200, 675
BG, CELL, LINE, INK, MUTED, ACCENT = "#18213a", "#202b4a", "#2e3b5f", "#eef1f8", "#a9b3c9", "#7b96ff"
FONT_DIR = Path(__file__).resolve().parent.parent / "static" / "fonts"
APP_URL = "champions-team-builder.streamlit.app"
DEFAULT_TYPE = "#9fa19f"


@functools.lru_cache(maxsize=16)
def _font(weight: int, size: int) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(str(FONT_DIR / f"barlow-latin-{weight}-normal.woff2"), size)
    except OSError:
        return ImageFont.load_default(size)


@functools.lru_cache(maxsize=256)
def _sprite(url: str) -> Image.Image | None:
    try:
        import requests
        r = requests.get(url, timeout=4)
        r.raise_for_status()
        return Image.open(io.BytesIO(r.content)).convert("RGBA")
    except Exception:   # offline, blocked or missing: the cell draws a badge instead
        return None


def _fit(draw: ImageDraw.ImageDraw, text: str, font, width: int) -> str:
    """Cut text with an ellipsis to fit width pixels."""
    if draw.textlength(text, font=font) <= width:
        return text
    while text and draw.textlength(text + "…", font=font) > width:
        text = text[:-1]
    return text + "…"


def team_card(team: list[PokemonSet], dex: Dex, title: str = "My team", subtitle: str = "",
              type_colors: dict[str, str] | None = None, fetch: bool = True) -> bytes:
    """PNG bytes of the team card. fetch=False skips sprites (tests, offline)."""
    colors = type_colors or {}
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.text((48, 30), _fit(d, title, _font(700, 44), 760), font=_font(700, 44), fill=INK)
    if subtitle:
        d.text((W - 48, 46), _fit(d, subtitle, _font(500, 26), 360), font=_font(500, 26), fill=MUTED, anchor="ra")

    cw, ch, gap, top = 360, 240, 24, 104
    left = (W - 3 * cw - 2 * gap) // 2
    for i, p in enumerate(team[:6]):
        x, y = left + (i % 3) * (cw + gap), top + (i // 3) * (ch + gap)
        d.rounded_rectangle((x, y, x + cw, y + ch), radius=18, fill=CELL, outline=LINE, width=2)
        form = p.battle_form(dex, mega=False) or p.battle_form(dex)
        types = list(form.types) if form else []
        # sprite (or a type-coloured badge), top left
        spr = _sprite(form.sprite_url) if (fetch and form is not None) else None
        if spr is not None:
            spr = spr.resize((spr.width * 116 // max(spr.height, 1), 116), Image.NEAREST)
            img.paste(spr, (x + 10, y + 8), spr)
        else:
            c = colors.get(types[0], DEFAULT_TYPE) if types else DEFAULT_TYPE
            d.ellipse((x + 26, y + 22, x + 106, y + 102), fill=c)
            d.text((x + 66, y + 62), p.species[:1], font=_font(700, 44), fill="white", anchor="mm")
        tx = x + 136
        d.text((tx, y + 20), _fit(d, p.species, _font(700, 30), cw - 150), font=_font(700, 30), fill=INK)
        d.text((tx, y + 58), _fit(d, f"@ {p.item or 'no item'}", _font(500, 22), cw - 150), font=_font(500, 22),
               fill=MUTED)
        bx = tx
        for t in types:
            w = int(d.textlength(t, font=_font(600, 18))) + 20
            d.rounded_rectangle((bx, y + 92, bx + w, y + 118), radius=12, fill=colors.get(t, DEFAULT_TYPE))
            d.text((bx + w // 2, y + 105), t, font=_font(600, 18), fill="white", anchor="mm")
            bx += w + 8
        d.line((x + 20, y + 136, x + cw - 20, y + 136), fill=LINE, width=2)
        for j, mv in enumerate(p.moves[:4]):
            mx, my = x + 24 + (j % 2) * (cw // 2 - 10), y + 154 + (j // 2) * 42
            d.text((mx, my), _fit(d, mv, _font(500, 22), cw // 2 - 34), font=_font(500, 22), fill=INK)
    d.text((W // 2, H - 26), f"Built with {APP_URL}", font=_font(600, 22), fill=ACCENT, anchor="mm")
    out = io.BytesIO()
    img.save(out, "PNG", optimize=True)
    return out.getvalue()


__all__ = ["team_card", "APP_URL"]
