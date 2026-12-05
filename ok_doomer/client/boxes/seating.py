"""The office swivel chair, and the lobby's seating: a modular sofa, a
coffee table with magazines, a small fern in a copper bowl.

Part of the box models (ok_doomer/client/boxes/__init__.py says how
they work)."""

import math
from collections.abc import Callable

import numpy as np

from ok_doomer.client.boxes.core import Box, _octagon, _plain_texture, _texture
from ok_doomer.client.boxes.furniture import soil
from ok_doomer.client.palette import (
    BLUE,
    BRICK,
    CREAM,
    GREEN,
    GREY,
    OCHRE,
    ORANGE,
    SAND,
    STEEL,
    WOOD,
)
from ok_doomer.client.pixelart import BoolArray, Canvas

# --- Office swivel chair ---------------------------------------------------------------
# The cheap 1980s kind: a black five-star base on casters, a gas column, a
# charcoal fabric seat and a low backrest on a plastic shell. Four boxes, as
# a pod row has a dozen: the base is one flat box with the star painted on
# its top (the rest see-through), so the arms cost nothing. Model +x is the
# way the sitter faces (at the desk); the back is at -x. Real seat ~46 cm
# wide at ~45 cm, the back to ~95 cm; built a little wide (~1.2x) so it reads.

_CHAIR_SEAT = (-0.085, 0.09, 0.1, (0.15, 0.175))  # x0, x1, half-width, z
_CHAIR_BACK = (-0.11, -0.08, 0.085, (0.2, 0.36))
_CHAIR_BASE = 0.13  # half-span of the star, cells
_CHAIR_COLUMN = 0.018  # half-width


def chair_base_top() -> int:
    """The five-star base from above: five black arms from the hub, each
    ending in a caster; the rest see-through."""
    c = Canvas()
    v, u = c.v + 0.5 - 32.0, c.u + 0.5 - 32.0
    arms = np.zeros((64, 64), dtype=np.bool_)
    for k in range(5):
        a = 2 * math.pi * k / 5
        along = u * math.cos(a) + v * math.sin(a)
        across = -u * math.sin(a) + v * math.cos(a)
        arms |= (along > 0) & (along < 28) & (np.abs(across) < 2.5)
        cu, cv = 32 + 28 * math.cos(a), 32 + 28 * math.sin(a)
        c.paint(c.ellipse(cv, cu, 3.5, 3.5), GREY, 1.0)  # the caster
    c.paint(arms, GREY, 2.0)
    c.paint(c.ellipse(32, 32, 5, 5), GREY, 3.0)  # the hub
    return _texture(c)


def chair_fabric(edge: bool = True) -> int:
    """Charcoal tweed, flat (no noise close up): a piped edge round it."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), STEEL, 4.0)
    if edge:
        c.paint(c.rect(0, 4, 0, 64) | c.rect(60, 64, 0, 64), STEEL, 2.5)
        c.paint(c.rect(0, 64, 0, 4) | c.rect(0, 64, 60, 64), STEEL, 2.5)
    return _texture(c)


def chair_shell() -> int:
    """The black plastic behind the back and under the seat, its edges."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 2.0)
    c.paint(c.rect(0, 6, 0, 64), GREY, 3.5)  # the top edge catches the light
    return _texture(c)


def chair_column() -> int:
    """The gas column: chrome, a black sleeve over its lower half."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 11.0)
    c.paint(c.rect(0, 64, 0, 16), GREY, 13.0)  # a highlight down one side
    c.paint(c.rect(34, 64, 0, 64), GREY, 2.0)
    return _texture(c)


def _chair() -> tuple[Box, ...]:
    clear = _texture(Canvas())
    fabric, plain, shell, column = (
        chair_fabric(),
        chair_fabric(edge=False),
        chair_shell(),
        chair_column(),
    )
    x0, x1, hw, seat_z = _CHAIR_SEAT
    bx0, bx1, bw, back_z = _CHAIR_BACK
    b, k = _CHAIR_BASE, _CHAIR_COLUMN
    return (
        Box((-b, b), (-b, b), (0.0, 0.02), (clear, clear, clear, clear, chair_base_top())),
        Box((-k, k), (-k, k), (0.02, seat_z[0]), (column,) * 5),
        # The seat: fabric on top, the shell's edge round it.
        Box((x0, x1), (-hw, hw), seat_z, (shell, shell, shell, shell, fabric)),
        # The back: fabric towards the sitter (+x), the shell behind.
        Box((bx0, bx1), (-bw, bw), back_z, (fabric, plain, shell, plain, shell)),
    )


# --- Lobby seating: a modular sofa, a coffee table, a fern ------------------------------
# A 1970s-80s modular sofa (as the reference: a lobby's corner group): seat
# units in rust velvet, button-tufted, on a brushed steel plinth with a dark
# wood rim. Each unit is three boxes (plinth, seat cushion, back cushion);
# runs of two and three, and a corner unit with backs on two sides, make an
# L. Model +x is the way the sitter faces, the backs at -x; a run's seats
# side by side along y. Sizes match the footprints in shared/things.py.

SOFA_SEAT_W, SOFA_HALF_D = 0.28, 0.16  # cells: a unit's width, half its depth
_SOFA_PLINTH, _SOFA_SEAT, _SOFA_BACK = 0.055, 0.155, 0.29  # walls: their tops
_SOFA_BACK_D = 0.08  # cells: the back cushion's depth
VELVET = ORANGE


def _tufted(base: float, buttons: tuple[tuple[int, int], ...]) -> int:
    """Rust velvet: piping round the edge, buttons pulling the cushion in."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), VELVET, base)
    c.paint(~c.rect(3, 61, 3, 61), VELVET, base - 2.0)  # piping
    for v, u in buttons:
        c.paint(c.ellipse(v, u, 7, 7), VELVET, base - 1.0)  # the dimple
        c.paint(c.ellipse(v, u, 2.5, 2.5), VELVET, base - 3.0)  # the button
    return _texture(c)


def sofa_plinth() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 11.0)  # brushed steel
    c.paint(c.rect(0, 64, 0, 64) & (c.u % 6 == 0), GREY, 12.0)
    c.paint(c.rect(0, 14, 0, 64), WOOD, 3.0)  # the dark wood rim
    return _texture(c)


_SEAT_TOP = _tufted(11.0, ((32, 20), (32, 44)))
_SEAT_SIDE = _tufted(10.0, ())
_BACK_FRONT = _tufted(11.0, ((22, 20), (22, 44)))
_BACK_TOP = _tufted(12.0, ())
_PLINTH = sofa_plinth()


def _sofa_unit(y: float, backs: tuple[str, ...] = ("-x",)) -> list[Box]:
    """One seat unit centred at y across the run; its back cushions on the
    sides named (-x: behind; -y: to one side, for a corner)."""
    d, w = SOFA_HALF_D, SOFA_SEAT_W / 2
    ys = (y - w, y + w)
    plinth_faces = (_PLINTH, _PLINTH, _PLINTH, _PLINTH, _PLINTH)
    out = [Box((-d, d), ys, (0.0, _SOFA_PLINTH), plinth_faces)]
    seat_x = (-d + _SOFA_BACK_D if "-x" in backs else -d, d)
    seat_y = (ys[0] + _SOFA_BACK_D, ys[1]) if "-y" in backs else ys
    seat = (_SEAT_SIDE, _SEAT_SIDE, _SEAT_SIDE, _SEAT_SIDE, _SEAT_TOP)
    out.append(Box(seat_x, seat_y, (_SOFA_PLINTH, _SOFA_SEAT), seat))
    back = (_BACK_FRONT, _SEAT_SIDE, _SEAT_SIDE, _SEAT_SIDE, _BACK_TOP)
    if "-x" in backs:
        out.append(Box((-d, -d + _SOFA_BACK_D), ys, (_SOFA_PLINTH, _SOFA_BACK), back))
    if "-y" in backs:  # its front (+x face) can't face the sitter: tufts on all sides
        side_back = (_BACK_FRONT,) * 4 + (_BACK_TOP,)
        out.append(
            Box((-d, d), (ys[0], ys[0] + _SOFA_BACK_D), (_SOFA_PLINTH, _SOFA_BACK), side_back)
        )
    return out


def _sofa(seats: int) -> tuple[Box, ...]:
    offset = (seats - 1) / 2
    return tuple(b for k in range(seats) for b in _sofa_unit((k - offset) * SOFA_SEAT_W))


# The coffee table: an amber glass top in a dark frame on four chrome legs,
# a fan of magazines at one end (BOOMER NEWS on top).
TABLE_HALF = (0.25, 0.15)  # cells: half its length (x), half its width (y)
TABLE_TOP = 0.15  # walls
_LEG = 0.012


def _cover(
    c: Canvas,
    left: int,
    top: int,
    width: int,
    height: int,
    paper: tuple[int, float],
    masthead: tuple[int, float],
    picture: Callable[[Canvas, BoolArray, BoolArray], None],
) -> None:
    """A magazine lying on a box top, upright to someone looking from its +y
    side (the coffee table's open side): on a top face, texel rows (v) run
    along the box's x and columns (u) across it from +y, so the cover's top
    is at high u. `left`, `top`: its top-left corner (v, u); `width` along v,
    `height` along u, in texels. A masthead band, a picture, cover lines
    (bars: no lettering). `picture(c, area, ...)` paints in `area`, given
    a mask of its upper half (for skies)."""
    q = c.v - left  # across the cover, left to right
    r = (top - 1) - c.u  # down the cover, top to bottom
    cover = (q >= 0) & (q < width) & (r >= 0) & (r < height)
    c.paint(cover, *paper)
    c.paint(cover & (r < 6), *masthead)
    c.paint(cover & (r >= 2) & (r < 4) & (q >= 2) & (q < width - 3), paper[0], paper[1] + 1.0)
    area = cover & (r >= 8) & (r < height - 8) & (q >= 2) & (q < width - 2)
    picture(c, area, area & (r < (8 + height - 8) // 2))
    for k, length in enumerate((width - 6, width - 9)):  # cover lines
        c.paint(cover & (r == height - 6 + 2 * k) & (q >= 2) & (q < 2 + length), GREY, 3.0)
    c.paint(~cover & (q >= 0) & (q <= width) & (r == height), GREY, 1.0)  # its shadow edge


def _city_picture(c: Canvas, area: BoolArray, sky: BoolArray) -> None:
    c.paint(area, BLUE, 10.0)
    c.paint(area & ~sky, STEEL, 5.0)  # towers
    c.paint(area & ~sky & (c.v % 3 == 0), STEEL, 9.0)


def _portrait_picture(c: Canvas, area: BoolArray, sky: BoolArray) -> None:
    c.paint(area, OCHRE, 12.0)
    c.paint(area & ~sky, GREY, 3.0)  # a suit
    c.paint(area & sky & (c.v % 7 > 1), SAND, 13.0)  # a head, roughly


def _chart_picture(c: Canvas, area: BoolArray, sky: BoolArray) -> None:
    c.paint(area, CREAM, 14.0)
    c.paint(area & (c.v % 4 == 0) & ~sky, GREEN, 8.0)  # rising bars
    c.paint(area & (c.v % 4 == 0) & sky & (c.v % 8 == 0), GREEN, 8.0)


def table_glass() -> int:
    """The coffee table's top: amber glass in a dark frame, and at its -x
    end three magazines, two side by side and one fanned over them, upright
    to someone at its +y side (the fern stands at the other end)."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), ORANGE, 12.0)  # amber glass
    c.paint(c.rect(0, 64, 0, 64) & ((c.u + c.v) % 40 < 2), ORANGE, 13.0)  # faint reflections
    c.paint(~c.rect(2, 62, 2, 62), GREY, 2.0)  # the frame
    # 64 texels span the table's 0.5 along v and 0.3 across u: texels are
    # ~1.7x longer along v, so a magazine is ~15 wide (v) by ~33 tall (u).
    _cover(c, 4, 46, 15, 33, (CREAM, 15.0), (BRICK, 10.0), _city_picture)
    _cover(c, 20, 44, 15, 33, (CREAM, 14.0), (BLUE, 7.0), _chart_picture)
    _cover(c, 12, 56, 15, 33, (CREAM, 15.0), (GREEN, 7.0), _portrait_picture)  # on top
    return _texture(c)


def _coffee_table() -> tuple[Box, ...]:
    hx, hy = TABLE_HALF
    frame = _plain_texture(GREY, 2.0)
    chrome = _plain_texture(GREY, 13.0)
    top = Box((-hx, hx), (-hy, hy), (TABLE_TOP - 0.02, TABLE_TOP), (frame,) * 4 + (table_glass(),))
    legs = tuple(
        Box((x - _LEG, x + _LEG), (y - _LEG, y + _LEG), (0.0, TABLE_TOP - 0.02), (chrome,) * 5)
        for x in (-hx + 0.02, hx - 0.02)
        for y in (-hy + 0.02, hy - 0.02)
    )
    return (top, *legs)


# A small fern (a bird's nest fern) in a copper bowl, for a table or desk:
# fronds arching up and out, drooping at their tips; crossed see-through
# cards, and one flat card seen from above.
_FERN_R, _FERN_Z = 0.12, (0.05, 0.17)


def fronds(seed: int, flat: bool = False) -> int:
    rng = np.random.default_rng(seed)
    c = Canvas()
    count = 9 if flat else 7
    for k in range(count):
        a = (k / count) * 2 * math.pi if flat else math.radians(-75 + 150 * k / (count - 1))
        a += rng.uniform(-0.15, 0.15)
        for t in np.linspace(0.05, 1.0, 40):
            if flat:  # from the middle, out in every direction
                u, v = 32 + math.cos(a) * t * 30, 32 + math.sin(a) * t * 30
            else:  # from the bowl, up and out, the tip drooping
                u = 32 + math.sin(a) * t * 30
                v = 63 - math.cos(a) * t * 50 + (t**2) * 22 * abs(math.sin(a))
            width = 3.0 * (1 - t) + 1.0
            leaf = c.ellipse(v, u, width, width)
            c.paint(leaf, GREEN, 8.0 + 3.0 * (1 - t) + (1.0 if k % 2 else 0.0))
            c.paint(c.ellipse(v, u, 0.6, 0.6), GREEN, 12.5)  # the midrib
    return _texture(c)


def _fern() -> tuple[Box, ...]:
    copper, earth = _plain_texture(ORANGE, 9.0), soil()
    bowl = (
        *_octagon(0.045, (0.0, 0.04), (copper, earth)),
        *_octagon(0.06, (0.04, 0.06), (_plain_texture(ORANGE, 11.0), earth)),
    )
    edge = _texture(Canvas())  # see-through
    r = (-_FERN_R, _FERN_R)
    cards = tuple(
        Box((-0.003, 0.003), r, _FERN_Z, (tex, edge, tex, edge, edge), turn=turn)
        for turn, tex in zip(
            (0.0, math.pi / 3, 2 * math.pi / 3), (fronds(61), fronds(62), fronds(63)), strict=True
        )
    )
    flat = Box(r, r, (0.09, 0.094), (edge,) * 4 + (fronds(64, flat=True),), turn=0.4)
    return (*bowl, *cards, flat)
