"""The status bar: a panel across the bottom of the frame, under the 3D view
(Doom's layout; RenderConfig.status_bar rows). Left to right: your vitals
(health, coffee, the special's charge), your face in the middle (drawn from
your own look: client/faces.py), then what you carry (ammo for the weapon
in hand, the team's passes).

Drawn into the frame before it's scaled up, in palette indices: recessed
black windows in a warm-grey panel, green digits (red when health is low),
small cream labels. The special is a placeholder until classes (milestone
3c): an empty gauge, greyed.
"""

from collections.abc import Collection

import numpy as np

from ok_doomer.client.boxes.core import _OPAQUE, _TEXTURES
from ok_doomer.client.boxes.pickups import PASS_MODELS
from ok_doomer.client.faces import GRID, draw_portrait, look_parts
from ok_doomer.client.palette import (
    BRICK,
    COLORMAP,
    CREAM,
    GREEN,
    GREY,
    LIGHT_LEVELS,
    OCHRE,
    ORANGE,
    U8Array,
    colour_index,
)
from ok_doomer.client.pixelart import FONT_3X5, FONT_5X7, BoolArray, Canvas
from ok_doomer.client.text import blit, text_mask
from ok_doomer.shared.looks import parse
from ok_doomer.shared.pickups import MAX_CHARGE
from ok_doomer.shared.player import PlayerState
from ok_doomer.shared.roles import ROLES
from ok_doomer.shared.specials import BOOST_MIN
from ok_doomer.shared.things import PASS_COLOURS
from ok_doomer.shared.weapons import WEAPONS, numeral

PANEL = colour_index(GREY, 5)
PANEL_LIGHT = colour_index(GREY, 8)  # bevels: lit from the top left
PANEL_DARK = colour_index(GREY, 2)
WELL = colour_index(GREY, 0)  # the recessed windows
DIGITS = colour_index(GREEN, 15)  # as the HUD's text (hud.NAME_COLOUR)
LOW = colour_index(BRICK, 13)  # health this low or under: red digits
LOW_HEALTH = 25
LABEL = colour_index(CREAM, 12)
GREYED = colour_index(GREY, 4)  # what's not there (the Newb's special)
# The special's gauge: eight cells, each a share of MAX_CHARGE; lit amber
# under BOOST_MIN (not enough to go), green over it, orange berserk. A
# cell part full is dimmer.
GAUGE_CELLS = 8
CHARGING = colour_index(OCHRE, 13)
READY = colour_index(GREEN, 15)
BERSERK = colour_index(ORANGE, 15)
PASS_ORDER = PASS_COLOURS  # in the order they come on the ground floor

# Windows: (left, right) columns, at a 320-wide frame. The face's in the
# middle; vitals to its left, what you carry to its right.
HEALTH = (2, 56)
COFFEE = (58, 110)
SPECIAL = (112, 146)
FACE = (147, 173)
AMMO = (174, 228)
PASSES = (230, 318)
CARD = (10, 15)  # a pass, across and down: the card's own proportions
CARD_STEP = 20


def _bevel(px: U8Array, x0: int, y0: int, x1: int, y1: int, raised: bool) -> None:
    """The edges of [x0, x1) x [y0, y1): light top left and dark bottom
    right if `raised`, the other way round if sunk."""
    a, b = (PANEL_LIGHT, PANEL_DARK) if raised else (PANEL_DARK, PANEL_LIGHT)
    px[x0:x1, y0] = a
    px[x0, y0:y1] = a
    px[x0:x1, y1 - 1] = b
    px[x1 - 1, y0:y1] = b


def _well(px: U8Array, x0: int, x1: int) -> None:
    h = px.shape[1]
    px[x0:x1, 2 : h - 2] = WELL
    _bevel(px, x0, 2, x1, h - 2, raised=False)


def _text(px: U8Array, text: str, middle: float, top: int, small: bool, colour: int) -> None:
    mask = text_mask(text, FONT_3X5 if small else FONT_5X7, 1 if small else 2)
    blit(px, mask, round(middle - mask.shape[0] / 2), top, colour, *px.shape)


def _number(
    px: U8Array, x: tuple[int, int], value: str, label: str, colour: int, shift: int = 0
) -> None:
    _well(px, *x)
    middle = (x[0] + x[1]) / 2
    _text(px, value, middle - shift, 6, small=False, colour=colour)
    _text(px, label, middle, px.shape[1] - 10, small=True, colour=LABEL)


def gauge(charge: int, boosting: bool) -> list[int]:
    """The special's cells, left to right: each a palette index, or -1
    (unlit: greyed)."""
    per = MAX_CHARGE / GAUGE_CELLS
    lit = BERSERK if boosting else READY if charge >= BOOST_MIN else CHARGING
    dim = COLORMAP[LIGHT_LEVELS // 3][lit]
    return [
        lit if charge >= (i + 1) * per else dim if charge > i * per else -1
        for i in range(GAUGE_CELLS)
    ]


def _special(px: U8Array, you: PlayerState) -> None:
    """The class's special, named (TURBO, OVERTIME): its charge as a
    gauge. The Newb has none: greyed, SPECIAL."""
    h = px.shape[1]
    _well(px, *SPECIAL)
    role = ROLES.get(you.role)
    cells = gauge(you.charge, you.boosting) if role else [-1] * GAUGE_CELLS
    for i, colour in enumerate(cells):
        x = SPECIAL[0] + 4 + i * 3
        px[x : x + 2, 8:20] = GREYED if colour < 0 else colour
    name, colour = (role.special, LABEL) if role else ("SPECIAL", GREYED)
    _text(px, name, sum(SPECIAL) / 2, h - 10, small=True, colour=colour)


def _lives(px: U8Array, lives: int) -> None:
    """In the bottom right corner of your face's window: X3 (red, the last)."""
    mask = text_mask(f"X{lives}", FONT_3X5, 1)
    left, top = FACE[1] - 2 - mask.shape[0], px.shape[1] - 4 - mask.shape[1]
    px[left - 1 : FACE[1] - 1, top - 1 : px.shape[1] - 3] = WELL
    blit(px, mask, left, top, LOW if lives <= 1 else DIGITS, *px.shape)


# An upgrade token: a round gold coin, darker at its foot, an arrow up in it.
# (Room for the arrow's shaft: at 5 x 6 it was a blob, the user, 31 Dec 2026.)
_COIN = (
    "   LLLLL   ",
    " LLLLLLLLL ",
    " LLLL#LLLL ",
    "LLLL###LLLL",
    "LLL#####LLL",
    "LL#######LL",
    "LLLL###LLLL",
    "gLLL###LLLg",
    " ggg###ggg ",
    " ggggggggg ",
    "   ggggg   ",
)
_COIN_INK = {
    "L": colour_index(OCHRE, 14),
    "g": colour_index(OCHRE, 11),
    "#": colour_index(OCHRE, 3),
}
COIN_ROOM = 6  # columns the ammo's number moves left, tokens in hand


def _tokens(px: U8Array, tokens: int) -> None:
    """Upgrade tokens to spend, at the right of the window of what they'd
    be spent on: a gold coin, and how many under it."""
    left = AMMO[1] - 3 - len(_COIN[0])
    for row, line in enumerate(_COIN, 4):
        for column, ink in enumerate(line, left):
            if ink in _COIN_INK:
                px[column, row] = _COIN_INK[ink]
    _text(px, f"{tokens}", left + len(_COIN[0]) / 2, 16, small=True, colour=CHARGING)


def portrait(look_code: str) -> U8Array:
    """Your face, [column][row], GRID pixels square, on the windows' black."""
    c = Canvas()
    draw_portrait(c, 0, 0, GRID, look_parts(parse(look_code)), (GREY, 0.0))
    return np.ascontiguousarray(c.index[:GRID, :GRID].T)


def card(colour: str) -> tuple[U8Array, BoolArray]:
    """A pass as the bar shows it: its front (the card's own art, as in
    the world and on the floor), sampled down to CARD pixels; and where
    it's opaque (its rounded corners aren't)."""
    front = PASS_MODELS[f"pass_{colour}"][0].faces[0]
    u = (np.arange(CARD[0]) + 0.5) * 64 / CARD[0]
    v = (np.arange(CARD[1]) + 0.5) * 64 / CARD[1]
    uu, vv = np.meshgrid(u.astype(np.intp), v.astype(np.intp), indexing="ij")
    return _TEXTURES[front][uu, vv], _OPAQUE[front][uu, vv]


def card_left(i: int) -> int:
    """The column of the left edge of the i-th pass's slot (PASS_ORDER)."""
    spread = (len(PASS_ORDER) - 1) * CARD_STEP + CARD[0]
    return PASSES[0] + (PASSES[1] - PASSES[0] - spread) // 2 + i * CARD_STEP


class StatusBar:
    def __init__(self) -> None:
        self._faces: dict[str, U8Array] = {}  # by look code: drawn once each
        self._cards = {colour: card(colour) for colour in PASS_ORDER}

    def face(self, look_code: str) -> U8Array:
        if look_code not in self._faces:
            self._faces[look_code] = portrait(look_code)
        return self._faces[look_code]

    def draw(
        self,
        px: U8Array,
        you: PlayerState | None,
        passes: Collection[str],
        lives: int | None = None,
    ) -> None:
        """Into `px`, the bar's rows of the frame ([column][row]). `lives`:
        the team's left, by your face (None: not counted, not shown)."""
        w, h = px.shape
        px[:] = PANEL
        _bevel(px, 0, 0, w, h, raised=True)
        if you is None:
            return
        health = DIGITS if you.health > LOW_HEALTH else LOW
        _number(px, HEALTH, f"{you.health}", "HEALTH", health)
        _number(px, COFFEE, f"{you.coffee}", "COFFEE", DIGITS)
        _special(px, you)
        # Your face; greyed out, dead.
        _well(px, *FACE)
        face = self.face(you.look)
        if you.dead:
            face = COLORMAP[LIGHT_LEVELS // 4][face]
        top = (h - GRID) // 2
        px[FACE[0] + 3 : FACE[0] + 3 + GRID, top : top + GRID] = face
        if lives is not None:
            _lives(px, lives)
        weapon = WEAPONS.get(you.weapon)
        shift = COIN_ROOM if you.tokens else 0
        level = numeral(you.levels.get(you.weapon, 1))  # STAPLES II
        if weapon is not None and weapon.ammo:
            ammo = you.ammo.get(weapon.ammo, 0)
            _number(px, AMMO, f"{ammo}", weapon.ammo.upper() + level, DIGITS, shift)
        else:  # nothing in hand, or it takes none (the mop, fists)
            _number(px, AMMO, "--", you.weapon.upper() + level if level else "AMMO", GREYED, shift)
        if you.tokens:
            _tokens(px, you.tokens)
        _well(px, *PASSES)
        for i, colour in enumerate(PASS_ORDER):
            x = card_left(i)
            if colour in passes:
                art, opaque = self._cards[colour]
                region = px[x : x + CARD[0], 5 : 5 + CARD[1]]
                region[opaque] = art[opaque]
            else:  # an empty slot: its outline
                _bevel(px, x, 5, x + CARD[0], 5 + CARD[1], raised=False)
        _text(px, "PASSES", sum(PASSES) / 2, h - 10, small=True, colour=LABEL)
