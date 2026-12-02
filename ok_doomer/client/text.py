"""Words in the pixel fonts (pixelart.py), drawn into the 8-bit frame: the
plain parts, needing nothing but numpy, so the loading screen can write
before the rest of the game is imported. The HUD's panels, outlines and
stacks are in hud.py, built on these."""

import numpy as np

from ok_doomer.client.palette import U8Array
from ok_doomer.client.pixelart import BoolArray

Font = dict[str, tuple[str, ...]]  # glyph rows of "#" and "." (pixelart)


def drawable(text: str, font: Font) -> str:
    """Capitals; what the font can't draw, a space; no trailing spaces."""
    return "".join(c if c in font else " " for c in text.upper()).rstrip()


def placed(tw: int, th: int, column: float, bottom: int, centre: bool) -> tuple[int, int]:
    """(left, top) of text `tw` x `th` pixels, centred on `column` or starting
    at it, its last row at `bottom`."""
    return (round(column - tw / 2) if centre else round(column)), bottom + 1 - th


def text_width(text: str, font: Font, scale: int = 1) -> int:
    """Pixels across: each glyph and a column between."""
    glyph = len(next(iter(font.values()))[0])
    return (len(text) * (glyph + 1) - 1) * scale


def text_mask(text: str, font: Font, scale: int = 1) -> BoolArray:
    """[column][row]: where the text's pixels are."""
    sample = next(iter(font.values()))
    glyph, rows = len(sample[0]), len(sample)
    mask = np.zeros((text_width(text, font, scale), rows * scale), dtype=bool)
    for i, ch in enumerate(text):
        for gy, row in enumerate(font[ch]):
            for gx, bit in enumerate(row):
                if bit == "#":
                    u = (i * (glyph + 1) + gx) * scale
                    mask[u : u + scale, gy * scale : gy * scale + scale] = True
    return mask


def blit(pixels: U8Array, mask: BoolArray, left: int, top: int, index: int, w: int, h: int) -> None:
    """Set `index` where `mask` is, placed at (left, top), clipped to the frame."""
    mw, mh = mask.shape
    u0, v0 = max(0, -left), max(0, -top)
    u1, v1 = min(mw, w - left), min(mh, h - top)
    if u0 >= u1 or v0 >= v1:
        return
    region = pixels[left + u0 : left + u1, top + v0 : top + v1]
    region[mask[u0:u1, v0:v1]] = index


def draw_bare(
    pixels: U8Array,
    text: str,
    font: Font,
    column: float,
    bottom: int,
    colour: int,
    scale: int = 1,
    centre: bool = True,
) -> int:
    """`text` in `font`, just the letters (no panel, no outline): centred on
    `column` (or starting at it), its last row at `bottom`. How tall."""
    text = drawable(text, font)
    if not text:
        return 0
    glyphs = text_mask(text, font, scale)
    left, top = placed(glyphs.shape[0], glyphs.shape[1], column, bottom, centre)
    blit(pixels, glyphs, left, top, colour, pixels.shape[0], pixels.shape[1])
    return int(glyphs.shape[1])
