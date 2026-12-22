"""Posters and pictures on the walls, one thin box each (`poster`, `kind=`),
and the fire plan, drawn from the map it hangs in.

Part of the box models (ok_doomer/client/boxes/__init__.py says how
they work)."""

import math
from collections.abc import Callable

import numpy as np

from ok_doomer.client.boxes.core import Box, PlacedBox, _centred, _texture
from ok_doomer.client.faces import CAST, draw_portrait
from ok_doomer.client.palette import (
    BLUE,
    BRICK,
    CREAM,
    GREEN,
    GREY,
    OCHRE,
    ORANGE,
    PURPLE,
    SAND,
    STEEL,
    WOOD,
)
from ok_doomer.client.pixelart import FONT_5X7, BoolArray, Canvas
from ok_doomer.shared.mapfile import GameMap
from ok_doomer.shared.things import POSTER_KINDS

# --- Posters and pictures ---------------------------------------------------------------
# Flat things on walls: one thin box each (the thing at the wall's face,
# model +x out of it), its picture on the front. `poster` things pick one
# by `kind=`; the fire plan (kind=plan) is drawn from the map itself, with
# a red dot where it hangs (see poster_plans). Text in the 3x5 font, big
# enough to read from a cell or two.

_POSTER_DEPTH = 0.012  # cells out from the wall


def _motivational(word: str, caption: str, picture: Callable[[Canvas], None]) -> int:
    """The classic: a black border, a moody photo, one big word, a caption."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 1.0)
    c.paint(c.rect(3, 41, 5, 59), GREY, 12.0)  # a fine keyline round the photo
    picture(c)
    _centred(c, word, 45, CREAM, 15.0, scale=2)
    _centred(c, caption, 57, CREAM, 10.0)
    return _texture(c)


def _photo(c: Canvas) -> BoolArray:
    return c.rect(4, 40, 6, 58)


def _sunset_eagle(c: Canvas) -> None:
    photo = _photo(c)
    for v0, ramp, shade in (
        (4, PURPLE, 4.0),
        (12, ORANGE, 7.0),
        (20, ORANGE, 10.0),
        (26, OCHRE, 13.0),
    ):
        c.paint(photo & (c.v >= v0), ramp, shade)
    c.paint(photo & c.ellipse(31, 32, 7, 8) & (c.v < 31), OCHRE, 15.0)  # the sun, setting
    c.paint(photo & (c.v >= 31), BLUE, 3.0)  # the sea
    c.paint(photo & (c.v >= 31) & (c.v % 3 == 0) & (np.abs(c.u - 32) < 8), OCHRE, 11.0)
    for k in range(11):  # an eagle, wings up
        lift = k // 3
        c.paint(
            c.rect(13 - lift, 15 - lift, 31 - k, 32 - k)
            | c.rect(13 - lift, 15 - lift, 32 + k, 33 + k),
            GREY,
            0.0,
        )
    c.paint(c.rect(13, 17, 31, 33), GREY, 0.0)


def _rowing_crew(c: Canvas) -> None:
    photo = _photo(c)
    c.paint(photo, STEEL, 11.0)  # a pale dawn sky
    c.paint(photo & (c.v >= 22), BLUE, 6.0)
    c.paint(photo & (c.v >= 22) & (c.v % 4 == 0), BLUE, 8.0)  # ripples
    c.paint(c.rect(28, 30, 12, 52), GREY, 1.0)  # the hull
    for u0 in (18, 26, 34, 42):  # four rowers, oars in the water
        c.paint(c.rect(23, 28, u0, u0 + 2), GREY, 1.0)
        for k in range(6):
            c.paint(c.rect(28 + k, 29 + k, u0 - k, u0 - k + 1), GREY, 2.0)


def _mountain(c: Canvas) -> None:
    photo = _photo(c)
    c.paint(photo, BLUE, 10.0)
    c.paint(photo & (c.v >= 26), BLUE, 11.0)
    behind = photo & (c.v >= 18 + np.abs(c.u - 18) * 0.9)
    c.paint(behind, GREY, 4.0)
    peak = photo & (c.v >= 9 + np.abs(c.u - 34) * 0.9)
    c.paint(peak, GREY, 6.0)
    c.paint(peak & (c.v < 17), CREAM, 15.0)  # snow
    c.paint(peak & (c.u > 34) & (c.v >= 17), GREY, 5.0)  # its shadowed side


def employee_of_the_month(month: str) -> int:
    """A framed photo (the same chap every month: CAST["gary"]) over a brass
    plate with the month on it."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), WOOD, 5.0)  # the frame
    c.paint(c.rect(3, 61, 3, 61), CREAM, 13.0)  # the mount
    c.paint(c.rect(6, 46, 8, 56), BLUE, 8.0)  # studio backdrop
    draw_portrait(c, 6, 12, 40, CAST["gary"], None)
    c.paint(c.rect(47, 60, 7, 57), OCHRE, 11.0)  # the brass plate
    _centred(c, "EMPLOYEE", 48, WOOD, 2.0)
    _centred(c, month, 54, WOOD, 2.0)
    return _texture(c)


def founder_portrait() -> int:
    """Oils in a gilt frame: the founder (CAST["founder"]), on a dark,
    varnished background, a brass plaque on the frame."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), OCHRE, 10.0)  # gilt
    c.paint(c.rect(0, 1, 0, 64) | c.rect(0, 64, 0, 1), OCHRE, 13.0)
    c.paint(c.rect(4, 60, 4, 60), OCHRE, 7.0)
    c.paint(c.rect(6, 58, 6, 58), WOOD, 2.0)
    draw_portrait(c, 8, 12, 40, CAST["founder"], None)
    c.paint(c.rect(50, 57, 14, 50), OCHRE, 13.0)  # the plaque
    _centred(c, "FOUNDER", 51, GREY, 2.0)
    return _texture(c)


def accident_board() -> int:
    """The plant room's safety board: days since the last accident: 0."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREEN, 7.0)
    c.paint(c.rect(3, 61, 3, 61), CREAM, 15.0)
    _centred(c, "DAYS SINCE", 6, GREEN, 5.0)
    _centred(c, "LAST ACCIDENT", 13, GREEN, 5.0)
    c.paint(c.rect(21, 49, 22, 42), GREY, 1.0)  # the flip card
    c.paint(c.rect(34, 35, 22, 42), GREY, 4.0)  # its fold
    c.text("0", 25, 26, BRICK, 13.0, scale=4)
    _centred(c, "THINK SAFE", 53, GREEN, 5.0)
    return _texture(c)


def high_voltage_sign() -> int:
    """A yellow warning triangle with a lightning bolt, DANGER HIGH VOLTAGE."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 1.0)
    c.paint(c.rect(1, 63, 1, 63), CREAM, 15.0)
    outer = (c.v >= 4 + np.abs(c.u - 32) * 1.1) & (c.v < 31)
    inner = (c.v >= 9 + np.abs(c.u - 32) * 1.1) & (c.v < 28)
    c.paint(outer, GREY, 1.0)
    c.paint(inner, OCHRE, 13.0)
    for v0, u0 in ((12, 33), (15, 31), (18, 29), (20, 31), (23, 29)):  # the bolt
        c.paint(c.rect(v0, v0 + 3, u0, u0 + 3), GREY, 1.0)
    _centred(c, "DANGER", 35, BRICK, 11.0, scale=2)
    _centred(c, "HIGH VOLTAGE", 50, GREY, 1.0)
    return _texture(c)


# kind: (texture, half-width (cells), z (walls))


def washroom_plate(ladies: bool) -> int:
    """A door plate: the standard pictogram, black on a white plate in an
    aluminium edge (drawn after the user's reference sign, 10 Dec 2026).
    The figures are laid out in the reference's own pixels (a figure ~785
    tall: the head a circle, square shoulders; the woman's dress flaring to
    an A, her arms angled out from it, the man's arms straight down beside
    his body, thin white gaps between), each texel's middle mapped back into
    them. No words: the figure says it."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 15.0)  # white
    c.paint(~c.rect(2, 62, 2, 62), STEEL, 11.0)
    c.paint(c.rect(2, 3, 2, 62) | c.rect(2, 62, 2, 3), STEEL, 7.0)  # the edge's inner shadow
    k = 52 / 785  # texels a reference pixel: the figure from v = 7 to 59
    mid = 215.0 if ladies else 740.0  # the figure's middle, in the reference
    x = mid + (c.u + 0.5 - 32) / k
    y = 90 + (c.v + 0.5 - 7) / k

    def rounded(x0: float, x1: float, y0: float, y1: float, r: float) -> BoolArray:
        """A rectangle, its top corners rounded (radius r)."""
        box = (x >= x0) & (x <= x1) & (y >= y0) & (y <= y1)
        corner = (y < y0 + r) & ((x < x0 + r) | (x > x1 - r))
        cx = np.where(x < (x0 + x1) / 2, x0 + r, x1 - r)
        return box & (~corner | ((x - cx) ** 2 + (y - y0 - r) ** 2 <= r * r))

    def capsule(x0: float, x1: float, y0: float, y1: float) -> BoolArray:
        """An upright bar with a rounded bottom (a limb)."""
        r = (x1 - x0) / 2
        bar = (x >= x0) & (x <= x1) & (y >= y0) & (y <= y1 - r)
        return bar | ((x - (x0 + x1) / 2) ** 2 + (y - (y1 - r)) ** 2 <= r * r)

    figure = (x - mid) ** 2 + (y - 152) ** 2 <= 64**2  # the head
    if ladies:
        figure |= rounded(92, 338, 237, 330, 55)  # shoulders
        t = (y - 327) / (622 - 327)  # down the dress
        left, right = 150 - 82 * t, 280 + 85 * t
        figure |= (y >= 327) & (y <= 622) & (x >= left) & (x <= right)  # the dress
        for side in (-1, 1):  # arms: bands along the dress's edges, a gap between
            edge = left if side < 0 else right
            near, far = edge + side * 18, edge + side * 70
            lo, hi = np.minimum(near, far), np.maximum(near, far)
            figure |= (y >= 300) & (y <= 505) & (x >= lo) & (x <= hi)
        figure |= capsule(148, 207, 600, 875) | capsule(225, 285, 600, 875)  # legs
    else:
        figure |= rounded(592, 888, 237, 345, 60)  # shoulders
        # (Gaps a little wider than the reference's: under a texel, they'd close.)
        figure |= (x >= 668) & (x <= 812) & (y >= 330) & (y <= 560)  # the body
        figure |= capsule(592, 644, 330, 545) | capsule(836, 888, 330, 545)  # arms
        figure |= capsule(668, 728, 540, 875) | capsule(752, 812, 540, 875)  # legs
    c.paint(figure & c.rect(3, 61, 3, 61), GREY, 0.0)  # black
    return _texture(c)


def wash_hands_notice() -> int:
    """WASH HANDS, a printed card: big blue capitals over a tap with water
    falling from it into a pair of cupped hands."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), CREAM, 14.5)
    c.paint(~c.rect(3, 61, 3, 61), BLUE, 6.0)
    for word, v0 in (("WASH", 6), ("HANDS", 18)):
        c.text(word, v0, (64 - c.text_width(word, 2)) // 2, BLUE, 4.0, scale=2)
    c.paint(c.rect(31, 35, 14, 36), STEEL, 9.0)  # the tap's spout, from the wall (left)
    c.paint(c.rect(31, 32, 14, 36), STEEL, 12.0)  # lit along its top
    c.paint(c.rect(35, 38, 31, 36), STEEL, 8.0)  # its nozzle
    c.paint(c.rect(39, 47, 32, 35), BLUE, 10.0)  # water falling
    c.paint(c.ellipse(52, 26, 6, 10) | c.ellipse(52, 40, 6, 10), SAND, 11.0)  # cupped hands
    c.paint((c.ellipse(52, 26, 6, 10) | c.ellipse(52, 40, 6, 10)) & (c.v >= 55), SAND, 8.5)
    c.paint(c.rect(48, 57, 33, 34), SAND, 7.0)  # where they meet
    return _texture(c)


def stationery_plate() -> int:
    """A door plate, wider than it's tall: STATIONERY over PRINT ROOM,
    black on white in an aluminium edge, as the washrooms' (the user, 20 Dec
    2026). Drawn tall (scale 3 down, 1 across): the plate's a third of a
    cell wide and a tenth of a wall tall, so the face squashes it back."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 15.0)  # white
    c.paint(~c.rect(3, 61, 2, 62), STEEL, 11.0)
    c.paint(c.rect(3, 5, 2, 62) | c.rect(3, 61, 2, 3), STEEL, 7.0)  # the edge's inner shadow
    c.text("STATIONERY", 10, (64 - c.text_width("STATIONERY")) // 2, GREY, 1.0, scale=3, scale_u=1)
    c.paint(c.rect(30, 32, 10, 54), GREY, 6.0)  # a rule between
    c.text("PRINT ROOM", 38, (64 - c.text_width("PRINT ROOM")) // 2, GREY, 1.0, scale=3, scale_u=1)
    return _texture(c)


def store_plate() -> int:
    """The store cupboard's door plate (22 Dec 2026; was STATIONERY): STORE
    over STAFF ONLY, as the stationery plate was drawn."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 15.0)  # white
    c.paint(~c.rect(3, 61, 2, 62), STEEL, 11.0)
    c.paint(c.rect(3, 5, 2, 62) | c.rect(3, 61, 2, 3), STEEL, 7.0)
    c.text("STORE", 10, (64 - c.text_width("STORE", 2)) // 2, GREY, 1.0, scale=3, scale_u=2)
    c.paint(c.rect(30, 32, 10, 54), GREY, 6.0)
    c.text("STAFF ONLY", 38, (64 - c.text_width("STAFF ONLY")) // 2, BRICK, 6.0, scale=3, scale_u=1)
    return _texture(c)


def exhibit_label(name: str) -> int:
    """A label over one of the store cupboard's exhibits (the mop, the
    keyboard), as over a museum's: gold capitals on a black board in a brass
    edge. Wide and low (a wall cell's width, a seventh of a wall), so drawn
    tall (7 texels down to 1 across): the letters fill the board, to
    read from the doorway."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), OCHRE, 9.0)  # the brass edge
    c.paint(c.rect(0, 2, 0, 64), OCHRE, 12.0)  # its top catching the light
    c.paint(c.rect(4, 60, 2, 62), GREY, 1.5)  # the board
    # The 5x7 font (the HUD's: the tiny one's letters break up at this
    # size), each of its pixels a texel across and 7 down.
    left = (64 - (6 * len(name) - 1)) // 2
    for i, ch in enumerate(name):
        for gy, row in enumerate(FONT_5X7[ch]):
            for gx, bit in enumerate(row):
                if bit == "#":
                    u0, v0 = left + 6 * i + gx, 8 + 7 * gy
                    c.paint(c.rect(v0, v0 + 7, u0, u0 + 1), OCHRE, 13.5)
    return _texture(c)


EXHIBIT_LABEL_Z = (0.83, 0.98)  # walls: over the mop's head, under the ceiling

_POSTER_KINDS: dict[str, tuple[int, float, tuple[float, float]]] = {
    "synergy": (_motivational("SYNERGY", "1 + 1 = 3", _sunset_eagle), 0.15, (0.33, 0.73)),
    "teamwork": (_motivational("TEAMWORK", "ROW AS ONE", _rowing_crew), 0.15, (0.33, 0.73)),
    "excellence": (_motivational("EXCELLENCE", "AIM HIGHER", _mountain), 0.15, (0.33, 0.73)),
    "employee_mar": (employee_of_the_month("MAR 1987"), 0.12, (0.4, 0.72)),
    "employee_apr": (employee_of_the_month("APR 1987"), 0.12, (0.4, 0.72)),
    "employee_may": (employee_of_the_month("MAY 1987"), 0.12, (0.4, 0.72)),
    "founder": (founder_portrait(), 0.25, (0.38, 1.0)),
    "accident": (accident_board(), 0.15, (0.45, 0.75)),
    "high_voltage": (high_voltage_sign(), 0.1, (0.45, 0.73)),
    "gents": (washroom_plate(ladies=False), 0.1, (0.46, 0.68)),
    "ladies": (washroom_plate(ladies=True), 0.1, (0.46, 0.68)),
    "wash_hands": (wash_hands_notice(), 0.15, (0.4, 0.7)),
    "stationery": (stationery_plate(), 0.15, (0.56, 0.66)),
    "store": (store_plate(), 0.15, (0.56, 0.66)),
    "caretaker": (exhibit_label("CARETAKER"), 0.4, EXHIBIT_LABEL_Z),
    "it_guy": (exhibit_label("IT GUY"), 0.4, EXHIBIT_LABEL_Z),
}
assert set(_POSTER_KINDS) | {"plan"} == set(POSTER_KINDS), "posters: shared/things.py"


def poster_half(kind: str) -> float:
    """Half a poster's width (cells): within its slot (POSTER_SLOT_WIDTH),
    or its wall cell for a wide one."""
    return _PLAN_HALF if kind == "plan" else _POSTER_KINDS[kind][1]


def _poster(texture: int, half: float, z: tuple[float, float]) -> tuple[Box, ...]:
    edge = (_POSTER_EDGE,) * 4
    return (Box((0.0, _POSTER_DEPTH), (-half, half), z, (texture, *edge)),)


def _poster_edge() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 3.0)
    return _texture(c)


_POSTER_EDGE = _poster_edge()
_PLAN_HALF, _PLAN_Z = 0.15, (0.42, 0.72)  # a slot wide (shared/things.py, POSTER_SLOTS)
_PLANS: dict[tuple[str, float, float], int] = {}


def plan_texture(game_map: GameMap, x: float, y: float, angle: float) -> int:
    """A fire evacuation plan of `game_map`: walls dark, floor pale, desks
    and counters grey, exits green (exit signs and lifts), a red dot where
    the plan hangs (a little out from its wall at (x, y), facing `angle`).
    Cells drawn about square on the (wider than tall) plan."""
    key = (game_map.name, round(x, 3), round(y, 3))
    if key in _PLANS:
        return _PLANS[key]
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), CREAM, 15.0)
    c.paint(c.rect(0, 9, 0, 64), BRICK, 9.0)
    _centred(c, "FIRE PLAN", 2, CREAM, 15.0)
    w, h = game_map.width, game_map.height
    aspect = (2 * _PLAN_HALF) / (_PLAN_Z[1] - _PLAN_Z[0])  # texel height / width, in the world
    cw = max(1, min(60 // w, int(52 / (h * aspect))))
    ch = max(1, round(cw * aspect))
    u0, v0 = (64 - cw * w) // 2, 10 + (54 - ch * h) // 2

    def cell(cx: float, cy: float) -> BoolArray:
        u, v = u0 + math.floor(cx) * cw, v0 + math.floor(cy) * ch
        return c.rect(v, v + ch, u, u + cw)

    for cy in range(h):
        for cx in range(w):
            if game_map.is_full_wall(cx, cy):
                c.paint(cell(cx, cy), GREY, 3.0)
            elif game_map.is_solid(cx, cy):
                c.paint(cell(cx, cy), GREY, 10.0)
    for t in game_map.things:
        if t.type in ("exit_sign", "door_lift"):
            ex, ey = (
                (t.x, t.y)
                if t.type == "door_lift"
                else (t.x - 0.5 * math.cos(t.angle), t.y - 0.5 * math.sin(t.angle))
            )
            c.paint(cell(ex, ey), GREEN, 9.0)
    here = cell(x + 0.3 * math.cos(angle), y + 0.3 * math.sin(angle))
    c.paint(here, BRICK, 13.0)
    _PLANS[key] = _texture(c)
    return _PLANS[key]


def poster_plans(game_map: GameMap) -> list[PlacedBox]:
    """The map's fire plans (posters, kind=plan): each its own texture."""
    out = []
    for t in game_map.things:
        if t.type == "poster" and t.prop("kind") == "plan":
            tex = plan_texture(game_map, t.x, t.y, t.angle)
            for box in _poster(tex, _PLAN_HALF, _PLAN_Z):
                out.append(PlacedBox(t.x, t.y, 0.0, t.angle, box))
    return out
