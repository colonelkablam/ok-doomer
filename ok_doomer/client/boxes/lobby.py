"""The lobby's centrepieces: the two-level 1980s reception desk, and
"Welcome to Boomer Industries" in brass letters on the wall over it.

Part of the box models (ok_doomer/client/boxes/__init__.py says how
they work)."""

import numpy as np

from ok_doomer.client.boxes.core import Box, _texture
from ok_doomer.client.palette import BLUE, CREAM, GREY, OCHRE, WARM_GREY, WOOD
from ok_doomer.client.pixelart import FONT_5X7, Canvas, noise

# --- Reception desk (1980s, two levels) -------------------------------------------
# A transaction ledge at the front (~1.15 m) for visitors to lean on and sign
# in at, over a wood-slatted front panel on a recessed plinth with the
# word WELCOME in brass letters; behind it, a work surface at desk height (~0.73 m)
# over a steel drawer pedestal (its phone a `phone` thing on it); returns wrapping
# both ends. Model x points to the visitors' side. Collision and the heights
# things rest at (the ledge, the work surface): RECEPTION_FOOTPRINTS in
# ok_doomer/shared/things.py, which these dimensions match.

_R_LEN = 0.92  # half-length along the desk, cells
_R_FRONT = (0.18, 0.26)  # the front panel, across the desk
_R_LEDGE = (0.14, 0.31)
_R_BACK = -0.30  # the work surface's back edge (the receptionist's side)
_R_PANEL_TOP, _R_LEDGE_TOP, _R_WORK = 0.40, 0.425, 0.27  # walls


def slatted_wood() -> int:
    rng = np.random.default_rng(91)
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), WOOD, 8.5 + (noise(rng, 16) - 0.5) * 1.2)
    c.paint(c.rect(0, 64, 0, 64) & (c.u % 6 == 0), WOOD, 5.5)  # vertical slats
    c.paint(c.rect(0, 4, 0, 64), WOOD, 5.0)  # in the ledge's shadow
    return _texture(c)


def plinth() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), WOOD, 3.0)
    return _texture(c)


def ledge_top() -> int:
    """Cream laminate, faintly mottled, with a chrome strip along the front."""
    rng = np.random.default_rng(92)
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), CREAM, 11.0 + (noise(rng, 16) - 0.5) * 0.8)
    c.paint(c.rect(58, 64, 0, 64), GREY, 13.0)
    return _texture(c)


def ledge_edge() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 12.0)
    c.paint(c.rect(0, 16, 0, 64), GREY, 14.0)  # catches the light
    c.paint(c.rect(56, 64, 0, 64), GREY, 6.0)
    return _texture(c)


def work_top() -> int:
    rng = np.random.default_rng(93)
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), WARM_GREY, 10.0 + (noise(rng, 16) - 0.5) * 0.8)
    return _texture(c)


def work_edge() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), WARM_GREY, 8.0)
    return _texture(c)


def pedestal_front() -> int:
    """Three steel drawers, seen from the receptionist's chair."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 8.0)
    for top in (0, 21, 42):
        c.paint(c.rect(top, top + 1, 0, 64), GREY, 3.0)
        c.paint(c.rect(top + 8, top + 11, 22, 42), GREY, 13.0)  # pull
    return _texture(c)


def book_top() -> int:
    """The visitors' book, open: ruled pages either side of the spine."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), BLUE, 5.0)  # cover
    c.paint(c.rect(4, 60, 4, 60), CREAM, 14.0)
    c.paint(c.rect(4, 60, 31, 33), CREAM, 10.0)  # spine
    c.paint(c.rect(4, 60, 4, 60) & (c.v % 6 == 0), BLUE, 10.0)  # rules
    return _texture(c)


def book_edge() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), BLUE, 5.0)
    return _texture(c)


def _reception_desk() -> tuple[Box, ...]:
    wood, dark, edge = slatted_wood(), plinth(), ledge_edge()
    work, work_side = work_top(), work_edge()
    steel = pedestal_front()
    length = (-_R_LEN, _R_LEN)
    inner = (-_R_LEN + 0.06, _R_LEN - 0.06)  # between the returns
    book_side = book_edge()
    boxes = [
        # The front: slatted panel on a recessed plinth, the ledge above it.
        Box(_R_FRONT, inner, (0.03, _R_PANEL_TOP), (wood, wood, wood, wood, wood)),
        Box((0.17, 0.235), inner, (0.0, 0.03), (dark,) * 5),
        Box(_R_LEDGE, length, (_R_PANEL_TOP, _R_LEDGE_TOP), (edge, edge, edge, edge, ledge_top())),
        # Returns at both ends, from the back of the work surface to the front.
        Box((_R_BACK, _R_FRONT[1]), (-_R_LEN, -_R_LEN + 0.06), (0.0, _R_PANEL_TOP), (wood,) * 5),
        Box((_R_BACK, _R_FRONT[1]), (_R_LEN - 0.06, _R_LEN), (0.0, _R_PANEL_TOP), (wood,) * 5),
        # The work surface, and a drawer pedestal under its right-hand end.
        Box((_R_BACK, _R_FRONT[0]), inner, (_R_WORK - 0.015, _R_WORK), (work_side,) * 4 + (work,)),
        Box(
            (_R_BACK + 0.03, _R_FRONT[0] - 0.03),
            (0.5, _R_LEN - 0.07),
            (0.0, _R_WORK - 0.015),
            (steel, steel, steel, steel, steel),
        ),
        # The visitors' book (the phone is a thing of its own: `phone`).
        Box(
            (0.17, 0.27),
            (0.35, 0.52),
            (_R_LEDGE_TOP, _R_LEDGE_TOP + 0.01),
            (book_side,) * 4 + (book_top(),),
        ),
    ]
    # "WELCOME" in brass letters across the middle of the front; not lit like
    # the wall sign, just polished (they take the room's light).
    boxes += _letters("WELCOME", 0.0, 0.08, 0.09, 0.17, 0.025, face=_R_FRONT[1], glow=False)
    return tuple(boxes)


# --- "Welcome to Boomer Industries": brass letters on the lobby wall ---------------
# Each letter is its own thin box with its own texture, see-through round the
# letter (like real fixed letters), so it isn't smeared: a 64x64 texture
# stretched across a 6 m sign would be. A dark panel behind them. Model x
# points out of the wall; the thing stands at the wall's face.


def brass_letter(ch: str) -> int:
    """One letter filling the texture, polished brass: lighter along the top
    of each stroke, darker along the bottom."""
    c = Canvas()
    rows = FONT_5X7[ch]
    col = (c.u * 5) // 64
    row = (c.v * 7) // 64
    glyph = np.array([[bit == "#" for bit in line] for line in rows])
    on = glyph[row, col]
    within = c.v - (row * 64 + 6) // 7  # texels down from the top of this glyph row
    shade = np.where(within < 2, 14.0, np.where(within > 6, 9.0, 12.0))
    c.paint(on, OCHRE, shade)
    return _texture(c)


def sign_panel() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 2.5)
    c.paint(c.rect(0, 2, 0, 64) | c.rect(62, 64, 0, 64), OCHRE, 9.0)  # brass trim
    return _texture(c)


def _letters(
    text: str,
    centre: float,
    width: float,
    height: float,
    base: float,
    gap: float,
    face: float = 0.012,
    glow: bool = True,
) -> list[Box]:
    """A line of letters standing out from a surface at model x = `face`,
    reading left to right as you face it: towards the model's -y (your
    right, as you look back along -x)."""
    clear = _texture(Canvas())
    total = len(text) * width + (len(text) - 1) * gap
    out = []
    for i, ch in enumerate(text):
        if ch == " ":
            continue
        y1 = centre + total / 2 - i * (width + gap)
        if ch not in _LETTERS:  # one texture per letter, shared by every use
            _LETTERS[ch] = brass_letter(ch)
        tex = _LETTERS[ch]
        out.append(
            Box(
                (face, face + 0.008),
                (y1 - width, y1),
                (base, base + height),
                (tex, clear, tex, clear, clear),
                glow=glow,
                mains=glow,
            )
        )
    return out


_LETTERS: dict[str, int] = {}


def _welcome_sign() -> tuple[Box, ...]:
    """ "Boomer Industries" in lit brass letters (they glow, as if spotlit) on
    a dark panel, high on the wall: legible from the entrance, ~8 cells away."""
    panel, dark = sign_panel(), plinth()
    letters = _letters("BOOMER INDUSTRIES", 0.0, 0.19, 0.21, 1.165, 0.045)
    half = (17 * 0.19 + 16 * 0.045) / 2 + 0.12
    backing = Box((0.0, 0.012), (-half, half), (1.085, 1.455), (panel, dark, dark, dark, dark))
    return (backing, *letters)
