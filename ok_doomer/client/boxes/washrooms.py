"""Washroom fittings: runs of toilet cubicles with doors that open,
urinals, vanity units with basins, hand dryers, a wet floor sign.

Part of the box models (ok_doomer/client/boxes/__init__.py says how
they work)."""

import math
from collections.abc import Iterable

import numpy as np

from ok_doomer.client.boxes.core import Box, PlacedBox, _centred, _plain_texture, _texture
from ok_doomer.client.palette import BLUE, BRICK, GREEN, GREY, OCHRE, SAND, STEEL, WOOD
from ok_doomer.client.pixelart import Canvas, noise
from ok_doomer.shared.cubicles import OPEN_ANGLE, CubicleDoor
from ok_doomer.shared.things import (
    BASIN_DEPTH,
    BASIN_PITCH,
    BASIN_TOP,
    CISTERN_HALF,
    CISTERN_TOP,
    CISTERN_X,
    CUBICLE_DEPTH,
    CUBICLE_TOP,
    CUBICLE_WIDTH,
    PAN_HALF,
    PAN_TOP,
    PAN_X,
    PARTITION_HALF,
    RETURN_DEPTH,
    RETURN_WIDTH,
    URINAL_DEPTH,
    URINAL_PITCH,
)

# --- Washroom fittings ---------------------------------------------------------------
# Sizes from ok_doomer/shared/things.py. Each stands against a wall, model +x
# out of it. White porcelain, chrome, beige laminate (with the avocado
# tiles, the 1980s washroom).

_PORCELAIN = (GREY, 14.0)
_CHROME = (STEEL, 12.0)
# Partitions and doors raised off the floor: a gap under them to see feet.
_PARTITION_Z = (0.11, CUBICLE_TOP)
# The doors higher still (the user, 21 Dec 2026), so the feet under the
# ENGAGED one show from across the room, not only close up.
_DOOR_Z = (0.2, CUBICLE_TOP - 0.04)  # under the headrail
_LEAF = 0.008  # a door's thickness


def _laminate(shade: float = 10.0) -> Canvas:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), SAND, shade)
    c.paint(c.rect(0, 2, 0, 64), STEEL, 12.0)  # an aluminium capping along the top
    return c


def cubicle_door(state: str) -> int:
    """A cubicle door. From outside ("vacant", "engaged"): plain laminate,
    and by the latch (the free edge: on your right, the hinge on your left)
    a small indicator slot, green or red, over a small chrome knob. From
    inside ("inside"): the latch on your left, a chrome thumb-turn."""
    c = _laminate(10.5)
    c.paint(c.rect(0, 64, 0, 2) | c.rect(0, 64, 62, 64), SAND, 8.0)  # its edges
    if state == "inside":
        c.paint(c.rect(29, 35, 5, 11), STEEL, 12.0)
        c.paint(c.rect(31, 33, 6, 10), STEEL, 7.0)  # the turn's bar
    else:
        c.paint(c.rect(28, 32, 51, 59), BRICK if state == "engaged" else GREEN, 11.0)
        c.paint(c.rect(35, 38, 53, 57), STEEL, 13.0)
    return _texture(c)


_DOOR_FACES = {state: cubicle_door(state) for state in ("vacant", "engaged", "inside")}
_DOOR_EDGE = _plain_texture(*_CHROME)


def pan_side() -> int:
    """A WC pan, front or side: one solid block of white porcelain, the rim
    lit along the top, a shadow line under it, the foot darker."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), *_PORCELAIN)
    c.paint(c.rect(0, 4, 0, 64), GREY, 15.0)  # the rim, catching the light
    c.paint(c.rect(10, 12, 0, 64), GREY, 11.5)  # shadow under the rim
    c.paint(c.rect(12, 64, 0, 3) | c.rect(12, 64, 61, 64), GREY, 12.5)  # rounded corners
    c.paint(c.rect(58, 64, 0, 64), GREY, 11.0)  # the foot, in shadow
    return _texture(c)


def pan_top() -> int:
    """The pan from above (its front at the bottom): the white rim round a
    black lid, down, rounded at the front, two chrome hinges at the back."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), *_PORCELAIN)
    lid = c.ellipse(22, 32, 38, 27) & (c.v >= 6)
    c.paint(lid, GREY, 2.0)
    c.paint(lid & c.ellipse(24, 25, 12, 9), GREY, 4.0)  # a sheen
    c.paint(c.rect(1, 6, 14, 22) | c.rect(1, 6, 42, 50), STEEL, 12.0)  # hinges
    return _texture(c)


def cistern_front() -> int:
    """A low-level cistern: white, a chrome lever at its top left."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), *_PORCELAIN)
    c.paint(c.rect(0, 6, 0, 64), GREY, 15.0)  # its lid
    c.paint(c.rect(6, 8, 0, 64), GREY, 11.0)
    c.paint(c.rect(14, 19, 6, 24), STEEL, 13.0)  # the lever
    c.paint(c.rect(12, 21, 4, 9), STEEL, 10.0)  # its boss
    c.paint(c.rect(58, 64, 0, 64), GREY, 11.5)
    return _texture(c)


def roll_end() -> int:
    """A toilet roll end on: white paper round a cardboard core."""
    c = Canvas()
    c.paint(c.ellipse(32, 32, 32, 32), GREY, 14.5)
    c.paint(c.ellipse(32, 32, 32, 32) & ~c.ellipse(32, 32, 28, 28), GREY, 12.5)
    c.paint(c.ellipse(32, 32, 11, 11), WOOD, 9.0)  # the core
    c.paint(c.ellipse(32, 32, 7, 7), GREY, 3.0)
    return _texture(c)


_PAN_SIDE = pan_side()
_PAN = (_PAN_SIDE, _PAN_SIDE, _PAN_SIDE, _PAN_SIDE, pan_top())
_CISTERN = cistern_front()
_PANEL = _texture(_laminate())
_RETURN = _texture(_laminate(12.0))  # a shade lighter than the doors, so they read apart
_PORCELAIN_PLAIN = _plain_texture(*_PORCELAIN)
_ROLL_END = roll_end()
_ROLL_SIDE = _plain_texture(GREY, 14.0)
# Whoever's in the ENGAGED cubicle (_feet), seen under the door.


def _shoe_face(ramp: int, shade: float, sole: int = 50) -> int:
    """A shoe's side or front: polished, a sheen along the top, the sole
    dark along the bottom."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), ramp, shade)
    c.paint(c.rect(4, 16, 0, 64), ramp, shade + 3.0)  # the sheen
    c.paint(c.rect(sole, 64, 0, 64), GREY, 1.0)  # the sole (texels from the top)
    return _texture(c)


def _shoe_top(ramp: int, shade: float, laces: bool) -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), ramp, shade)
    c.paint(c.rect(0, 64, 20, 44), ramp, shade + 2.5)  # light catching the toe's crown
    if laces:
        for v in range(8, 40, 8):
            c.paint(c.rect(v, v + 3, 22, 42), GREY, 5.0)
    return _texture(c)


def _skin(ramp: int, shade: float, seed: int) -> int:
    """A shin, bare or in tights: a little uneven, the knee at the top a
    shade lighter (a face here is a few pixels across: no more detail)."""
    c = Canvas()
    rng = np.random.default_rng(seed)
    c.paint(c.rect(0, 64, 0, 64), ramp, shade - 0.8 * noise(rng, 3))
    c.paint(c.rect(0, 10, 0, 64), ramp, shade + 0.7)
    return _texture(c)


def _crumpled(ramp: int, shade: float) -> int:
    """Trousers down round the ankles: folds, light and dark, every way."""
    c = Canvas()
    rng = np.random.default_rng(31)
    folds = np.sin(c.v / 5.0 + 3.0 * noise(rng, 4)) * 1.5 + 2.0 * noise(rng, 8)
    c.paint(c.rect(0, 64, 0, 64), ramp, shade - 1.0 + folds)
    return _texture(c)


def _handbag_front() -> int:
    """A brown leather handbag: the flap darker over the top half, a gold
    clasp at its point."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), WOOD, 7.0)
    c.paint(c.rect(0, 30, 0, 64), WOOD, 5.5)  # the flap
    c.paint(c.rect(28, 31, 0, 64), WOOD, 3.5)  # its edge
    c.paint(c.rect(24, 36, 27, 37), OCHRE, 12.0)  # the clasp
    c.paint(c.rect(60, 64, 0, 64), WOOD, 4.0)  # the base
    return _texture(c)


def _five(face: int, top: int | None = None) -> tuple[int, int, int, int, int]:
    return (face, face, face, face, face if top is None else top)


_BLACK_SHOE = _five(_shoe_face(GREY, 1.5), _shoe_top(GREY, 1.5, laces=True))
_RED_SHOE = _five(_shoe_face(BRICK, 7.0, sole=60), _shoe_top(BRICK, 7.0, laces=False))
_SOCK = _five(_plain_texture(BLUE, 3.0))  # navy
_SHIN = _five(_skin(SAND, 12.0, seed=5))
_TIGHTS = _five(_skin(SAND, 10.0, seed=6))
_TROUSERS = _five(_crumpled(GREY, 9.0))  # mid grey: apart from the shoes
_BELT = _five(_plain_texture(GREY, 2.0))
_BUCKLE = _five(_plain_texture(OCHRE, 12.0))
_BAG = (_handbag_front(), *(_plain_texture(WOOD, 6.0),) * 3, _plain_texture(WOOD, 5.0))
_STRAP = _five(_plain_texture(WOOD, 4.5))


def _toilet(cy: float, wall_y: float) -> list[Box]:
    """A close-coupled WC: the pan, one solid block with its lid down on top
    (you can stand on it), the cistern behind on the wall; and a loo roll
    on a chrome arm on the partition at `wall_y` (the cubicle's -y side),
    in front of the pan. Four boxes; sizes from shared/things.py."""
    plain = _PORCELAIN_PLAIN
    x0 = PAN_X[1] + 0.06  # the roll's back, clear of the pan
    return [
        Box(PAN_X, (cy - PAN_HALF, cy + PAN_HALF), (0.0, PAN_TOP), _PAN),
        Box(
            CISTERN_X,
            (cy - CISTERN_HALF, cy + CISTERN_HALF),
            (0.2, CISTERN_TOP),
            (_CISTERN, plain, plain, plain, plain),
        ),
        Box(
            (x0, x0 + 0.07),
            (wall_y, wall_y + 0.06),
            (0.25, 0.32),
            (_ROLL_END, _ROLL_SIDE) * 2 + (_ROLL_SIDE,),
        ),
        Box((x0 + 0.025, x0 + 0.045), (wall_y, wall_y + 0.07), (0.32, 0.33), (_DOOR_EDGE,) * 5),
    ]


def _feet(kind: str, cy: float) -> list[Box]:
    """Whoever's in the ENGAGED cubicle, sitting on the toilet, as seen under
    the door: shins straight down in front of the pan to feet pointing at
    the door. Gents: bare shins, black socks, black lace-ups, grey trousers
    round the ankles, the belt still in them, its buckle in front. Ladies:
    knees together in tan tights, red court shoes (a toe, the heel cup, a
    stiletto), a brown handbag on the floor beside them."""
    out = []
    x0 = PAN_X[1] + 0.01  # the pan's front: the backs of their legs
    if kind == "ladies":
        for dy in (-0.03, 0.03):  # knees together, feet a little apart
            y = (cy + dy - 0.018, cy + dy + 0.018)
            out.append(Box((x0, x0 + 0.035), y, (0.05, 0.22), _TIGHTS))  # the shin
            out.append(Box((x0 + 0.03, x0 + 0.1), y, (0.02, 0.045), _TIGHTS))  # the instep
            out.append(Box((x0 - 0.005, x0 + 0.035), y, (0.035, 0.06), _RED_SHOE))  # heel cup
            out.append(
                Box((x0 + 0.005, x0 + 0.015), (y[0] + 0.01, y[1] - 0.01), (0.0, 0.035), _RED_SHOE)
            )  # stiletto
            out.append(Box((x0 + 0.08, x0 + 0.15), y, (0.0, 0.028), _RED_SHOE))  # the toe
            out.append(Box((x0 + 0.035, x0 + 0.08), y, (0.012, 0.03), _RED_SHOE))  # the sole's arch
        bag = (cy + 0.1, cy + 0.2)
        out.append(Box((x0 + 0.04, x0 + 0.11), bag, (0.0, 0.09), _BAG))
        for post in (bag[0] + 0.015, bag[1] - 0.025):  # the handle
            out.append(Box((x0 + 0.07, x0 + 0.08), (post, post + 0.01), (0.09, 0.13), _STRAP))
        out.append(
            Box((x0 + 0.07, x0 + 0.08), (bag[0] + 0.015, bag[1] - 0.015), (0.12, 0.13), _STRAP)
        )
    else:
        for dy in (-0.055, 0.055):  # knees apart
            y = (cy + dy - 0.022, cy + dy + 0.022)
            out.append(Box((x0, x0 + 0.042), y, (0.06, 0.22), _SHIN))
            out.append(
                Box((x0 - 0.002, x0 + 0.044), (y[0] - 0.002, y[1] + 0.002), (0.035, 0.07), _SOCK)
            )
            out.append(
                Box((x0 - 0.01, x0 + 0.15), (y[0] - 0.003, y[1] + 0.003), (0.0, 0.04), _BLACK_SHOE)
            )
        # The trousers in a heap round the ankles, over the backs of the shoes.
        out.append(Box((x0 - 0.03, x0 + 0.06), (cy - 0.1, cy + 0.1), (0.0, 0.062), _TROUSERS))
        out.append(Box((x0 + 0.06, x0 + 0.08), (cy - 0.03, cy + 0.03), (0.0, 0.02), _TROUSERS))
        # The belt still through its loops, round the top of the heap, the
        # buckle on the front.
        belt = (0.046, 0.052)
        out.append(Box((x0 - 0.032, x0 + 0.062), (cy - 0.102, cy + 0.102), belt, _BELT))
        buckle = (x0 + 0.062, x0 + 0.068)
        out.append(Box(buckle, (cy - 0.016, cy + 0.016), (0.041, 0.057), _BUCKLE))
    return out


def _cubicles(n: int, kind: str) -> tuple[Box, ...]:
    """A run of n cubicles without their doors (cubicle_door_boxes draws
    those, open or shut): partitions between and at the ends, each with a
    return across the front either side, a chrome headrail over the fronts,
    a toilet and a loo roll in each, and feet under the second (ENGAGED:
    shared/cubicles.py)."""
    w, d = CUBICLE_WIDTH, CUBICLE_DEPTH
    half = n * w / 2
    boxes: list[Box] = []
    for k in range(n + 1):  # partitions, +y (your left) first
        y = half - k * w
        y0, y1 = max(y - PARTITION_HALF, -half), min(y + PARTITION_HALF, half)
        faces = (_DOOR_EDGE, _PANEL, _DOOR_EDGE, _PANEL, _DOOR_EDGE)
        boxes.append(Box((0.0, d), (y0, y1), _PARTITION_Z, faces))
        # Its returns: a strip of the front either side, the door between.
        reach = PARTITION_HALF + RETURN_WIDTH
        r0, r1 = max(y - reach, -half), min(y + reach, half)
        faces = (_RETURN, _DOOR_EDGE, _RETURN, _DOOR_EDGE, _DOOR_EDGE)
        boxes.append(Box((d - RETURN_DEPTH, d), (r0, r1), _PARTITION_Z, faces))
    rail = (CUBICLE_TOP - 0.04, CUBICLE_TOP)
    boxes.append(Box((d - 0.01, d + 0.01), (-half, half), rail, (_DOOR_EDGE,) * 5))
    for k in range(n):
        cy = half - (k + 0.5) * w
        boxes += _toilet(cy, half - (k + 1) * w + PARTITION_HALF)
        if k == 1:
            boxes += _feet(kind, cy)
    return tuple(boxes)


def _hinged(
    x: float, hinge_y: float, width: float, swing: float, faces: tuple[int, int, int, int, int]
) -> Box:
    """A door hinged at (x, hinge_y), running from it towards -y when shut,
    swung by `swing` radians (positive: out, +x). A box turns only about the
    model's origin, so this is the door's rectangle turned back by the swing,
    `turn` taking it round to where it stands."""
    c, s = math.cos(swing), math.sin(swing)
    hx, hy = x * c + hinge_y * s, -x * s + hinge_y * c
    return Box((hx - _LEAF, hx), (hy - width, hy), _DOOR_Z, faces, turn=swing)


def cubicle_door_boxes(doors: Iterable[CubicleDoor]) -> list[PlacedBox]:
    """Each cubicle's door as it stands: shut, or swung out into the room
    (hinged on the cubicle's +y side, shared/cubicles.py)."""
    out = []
    for door in doors:
        front = _DOOR_FACES["engaged" if door.locked else "vacant"]
        faces = (front, _DOOR_EDGE, _DOOR_FACES["inside"], _DOOR_EDGE, _DOOR_EDGE)
        box = _hinged(CUBICLE_DEPTH, door.hinge_y, door.width, door.open * OPEN_ANGLE, faces)
        out.append(PlacedBox(door.run_x, door.run_y, 0.0, door.run_angle, box))
    return out


def urinal_front() -> int:
    """A squarish wall-hung urinal from the front: a white slab with a wide
    flat lip, the bowl's hollow shaded inside it, the drain, and a blue
    deodorising block. The bottom corners rounded off (see-through)."""
    c = Canvas()
    body = ~((c.v >= 52) & ((c.u < 6 - (64 - c.v) // 2) | (c.u >= 58 + (64 - c.v) // 2)))
    body &= ~(((c.u + 0.5 - 32) / 32) ** 2 + ((c.v + 0.5 - 44) / 21) ** 2 > 1) | (c.v < 44)
    c.paint(body, *_PORCELAIN)
    c.paint(body & (c.v < 4), GREY, 15.0)  # the lip, catching the light
    hollow = c.rect(8, 56, 8, 56) & (
        ((c.u + 0.5 - 32) / 24) ** 2 + ((c.v + 0.5 - 40) / 18) ** 2 <= 1
    ) | c.rect(8, 40, 8, 56)
    c.paint(hollow, GREY, 11.0)
    c.paint(hollow & (c.v < 14), GREY, 9.5)  # shadowed under the lip
    c.paint(c.ellipse(50, 32, 3, 6), STEEL, 5.0)  # the drain
    c.paint(c.rect(45, 49, 26, 38), BLUE, 9.0)  # the deodorising block
    return _texture(c)


def urinal_side() -> int:
    """From the side: square at the wall, the lower front corner rounded."""
    c = Canvas()
    body = ~(
        (c.v >= 44) & (((c.u + 0.5) / 30) ** 2 + ((c.v + 0.5 - 44) / 20) ** 2 > 1) & (c.u < 30)
    )
    c.paint(body, *_PORCELAIN)
    c.paint(body & (c.v >= 56), GREY, 11.0)
    return _texture(c)


def urinal_top() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), *_PORCELAIN)
    c.paint(c.rect(10, 54, 8, 56), GREY, 10.0)  # looking down into the bowl
    return _texture(c)


def _urinals(n: int) -> tuple[Box, ...]:
    """A run of urinals: squarish bowls low on the wall, a chrome flush valve
    and pipe up from each, laminate screens between and at the ends."""
    half = n * URINAL_PITCH / 2
    front, side, top = urinal_front(), urinal_side(), urinal_top()
    chrome = _plain_texture(*_CHROME)
    screen = _texture(_laminate(9.5))
    boxes: list[Box] = []
    for k in range(n):
        cy = half - (k + 0.5) * URINAL_PITCH
        boxes.append(
            Box((0.0, 0.17), (cy - 0.13, cy + 0.13), (0.1, 0.42), (front, side, side, side, top))
        )
        boxes.append(Box((0.0, 0.05), (cy - 0.025, cy + 0.025), (0.42, 0.47), (chrome,) * 5))
        boxes.append(Box((0.0, 0.02), (cy - 0.01, cy + 0.01), (0.47, 0.7), (chrome,) * 5))
    for k in range(n + 1):  # screens between, and at the ends (runs can meet)
        y = half - k * URINAL_PITCH
        boxes.append(
            Box(
                (0.0, URINAL_DEPTH),
                (max(y - 0.006, -half), min(y + 0.006, half)),
                (0.14, 0.6),
                (chrome, screen, chrome, screen, chrome),
            )
        )
    return tuple(boxes)


def vanity_front(n: int) -> int:
    """The vanity unit's front: a brown wood-grain door under each basin,
    a white counter edge over them."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), WOOD, 6.5)
    c.paint(c.rect(0, 8, 0, 64), GREY, 13.5)  # the counter's edge
    c.paint(c.rect(8, 9, 0, 64), WOOD, 3.0)
    pitch = 64 / n
    for k in range(n):
        u0 = round(k * pitch)
        c.paint(c.rect(9, 64, u0, u0 + 1), WOOD, 3.5)  # the doors' joints
        mid = round((k + 0.5) * pitch)
        c.paint(c.rect(18, 26, mid - 1, mid + 1), STEEL, 12.0)  # a chrome knob
    c.paint(c.rect(58, 64, 0, 64), WOOD, 2.5)  # the plinth, in shadow
    return _texture(c)


def vanity_top(n: int) -> int:
    """The counter from above (front at the bottom): dark marbled laminate,
    n white basins let into it, each bowl shaded, a plughole in each."""
    rng = np.random.default_rng(48)
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), WOOD, 4.5 + (noise(rng, 16) - 0.5) * 1.2)
    pitch = 64 / n
    for k in range(n):
        cu = pitch * (k + 0.5)
        c.paint(c.ellipse(36, cu, 22, pitch * 0.42), GREY, 15.0)  # the rim
        c.paint(c.ellipse(37, cu, 17, pitch * 0.33), GREY, 12.0)  # the bowl
        c.paint(c.ellipse(41, cu, 11, pitch * 0.22), GREY, 10.5)
        c.paint(c.ellipse(41, cu, 3, 2.5), STEEL, 5.0)  # plughole
    return _texture(c)


def mirror_glass() -> int:
    """A mirror: it can't reflect (there's nothing behind a wall to show),
    so a cool grey sheen with two diagonal highlights, in a chrome edge."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), STEEL, 7.0)
    for offset in (14, 22):
        c.paint(np.abs(c.u + c.v - 2 * offset - 20) < 3 + (offset == 14) * 2, STEEL, 10.0)
    c.paint(~c.rect(2, 62, 2, 62), STEEL, 13.0)
    return _texture(c)


def _basins(n: int) -> tuple[Box, ...]:
    """A vanity unit with n basins let into its counter, a chrome pillar tap
    with its spout over each, a mirror the unit's width over it."""
    half = n * BASIN_PITCH / 2
    side = _plain_texture(WOOD, 5.5)
    chrome = _plain_texture(*_CHROME)
    unit = Box(
        (0.0, BASIN_DEPTH),
        (-half, half),
        (0.0, BASIN_TOP),
        (vanity_front(n), side, side, side, vanity_top(n)),
    )
    mirror = Box(
        (0.0, 0.006), (-half, half), (0.42, 0.74), (mirror_glass(), chrome, chrome, chrome, chrome)
    )
    taps: list[Box] = []
    for k in range(n):
        cy = half - (k + 0.5) * BASIN_PITCH
        taps.append(
            Box(
                (0.02, 0.05), (cy - 0.015, cy + 0.015), (BASIN_TOP, BASIN_TOP + 0.07), (chrome,) * 5
            )
        )
        taps.append(
            Box(
                (0.05, 0.11),
                (cy - 0.01, cy + 0.01),
                (BASIN_TOP + 0.05, BASIN_TOP + 0.07),
                (chrome,) * 5,
            )
        )
    return (unit, mirror, *taps)


def hand_dryer_front() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 13.5)
    c.paint(c.rect(56, 64, 0, 64), GREY, 11.0)
    c.paint(c.ellipse(26, 32, 9, 12), STEEL, 12.0)  # the big chrome button
    c.paint(c.ellipse(26, 32, 6, 9), STEEL, 9.0)
    c.text("PRESS", 42, 22, GREY, 5.0)
    return _texture(c)


def _hand_dryer() -> tuple[Box, ...]:
    white = _plain_texture(GREY, 13.0)
    chrome = _plain_texture(*_CHROME)
    body = Box(
        (0.0, 0.07), (-0.055, 0.055), (0.36, 0.46), (hand_dryer_front(), white, white, white, white)
    )
    nozzle = Box((0.02, 0.06), (-0.015, 0.015), (0.33, 0.36), (chrome,) * 5)
    return (body, nozzle)


def wet_floor_canvas() -> Canvas:
    """CAUTION WET FLOOR: black on yellow, a figure slipping."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), OCHRE, 12.5)
    c.paint(c.rect(0, 64, 0, 3) | c.rect(0, 64, 61, 64), OCHRE, 9.0)
    _centred(c, "CAUTION", 6, GREY, 1.0)
    # The slipping figure: head, a body tipping back, legs flying.
    c.paint(c.ellipse(20, 30, 3, 3), GREY, 1.0)
    for k in range(9):
        c.paint(c.rect(23 + k, 25 + k, 28 - k // 3, 31 - k // 3), GREY, 1.0)
    c.paint(c.rect(32, 34, 26, 40), GREY, 1.0)
    c.paint(c.rect(36, 37, 14, 50), GREY, 1.0)  # the floor
    _centred(c, "WET", 42, GREY, 1.0)
    _centred(c, "FLOOR", 50, GREY, 1.0)
    return c


def _band(c: Canvas, k: int, n: int) -> int:
    """Rows k/n to (k+1)/n of `c` (from its top), stretched to a whole face."""
    rows = len(c.index) // n
    band = Canvas()
    band.index[:] = np.repeat(c.index[k * rows : (k + 1) * rows], n, axis=0)
    band.opaque[:] = np.repeat(c.opaque[k * rows : (k + 1) * rows], n, axis=0)
    return _texture(band)


SIGN_STEPS = 8  # boxes stacked, each set back: the A's slope
SIGN_HEIGHT = 0.26  # walls (~70 cm)
SIGN_FOOT, SIGN_RIDGE = 0.075, 0.012  # cells: half the A's depth at the floor, at the top
SIGN_HALF_WIDTH = 0.08


def _wet_floor_sign() -> tuple[Box, ...]:
    """The A-frame, solid (the user, 20 Dec 2026: it was a flat card):
    SIGN_STEPS boxes, each a slice of the sign's face, narrowing up to the
    ridge, so from the side it's an A; a handle on top; darker feet."""
    face = wet_floor_canvas()
    side = _plain_texture(OCHRE, 10.0)
    top = _plain_texture(OCHRE, 11.5)
    feet = _plain_texture(GREY, 2.0)
    boxes = []
    h, n = SIGN_HEIGHT / SIGN_STEPS, SIGN_STEPS
    for i in range(n):  # from the bottom up
        d = SIGN_FOOT - (SIGN_FOOT - SIGN_RIDGE) * (i + 0.5) / n
        slice_ = _band(face, n - 1 - i, n)
        y = (-SIGN_HALF_WIDTH, SIGN_HALF_WIDTH)
        boxes.append(Box((-d, d), y, (i * h, (i + 1) * h), (slice_, side, slice_, side, top)))
    for x in (SIGN_FOOT - 0.01, -SIGN_FOOT):  # the rubber feet along each leg's bottom
        boxes.append(
            Box((x, x + 0.01), (-SIGN_HALF_WIDTH, SIGN_HALF_WIDTH), (0.0, 0.012), (feet,) * 5)
        )
    handle = _plain_texture(OCHRE, 8.0)
    for post in (-0.045, 0.035):  # the carrying handle's two posts and its grip
        boxes.append(
            Box(
                (-0.008, 0.008),
                (post, post + 0.01),
                (SIGN_HEIGHT, SIGN_HEIGHT + 0.03),
                (handle,) * 5,
            )
        )
    boxes.append(
        Box(
            (-0.008, 0.008),
            (-0.045, 0.045),
            (SIGN_HEIGHT + 0.03, SIGN_HEIGHT + 0.04),
            (handle,) * 5,
        )
    )
    return tuple(boxes)


def _mop_bucket() -> tuple[Box, ...]:
    """A yellow mop bucket on castors, grey water in it, the wringer on its
    back edge, the wringer's lever standing up."""
    yellow = _plain_texture(OCHRE, 12.0)
    dark_yellow = _plain_texture(OCHRE, 9.5)
    water = Canvas()
    water.paint(water.rect(0, 64, 0, 64), OCHRE, 11.0)  # the rim
    water.paint(water.rect(6, 58, 6, 58), STEEL, 5.0)  # murky water
    water.paint(water.rect(20, 24, 14, 30) | water.rect(38, 41, 30, 44), STEEL, 7.0)  # glints
    front = Canvas()
    front.paint(front.rect(0, 64, 0, 64), OCHRE, 12.0)
    front.paint(front.rect(0, 6, 0, 64), OCHRE, 13.5)  # the lip
    front.paint(front.rect(26, 30, 0, 64), OCHRE, 9.5)  # a moulded rib
    _centred(front, "CAUTION", 40, GREY, 2.0)
    front_t = _texture(front)
    black = _plain_texture(GREY, 1.5)
    grey = _plain_texture(GREY, 8.0)
    chrome = _plain_texture(*_CHROME)
    body = Box(
        (-0.11, 0.11),
        (-0.09, 0.09),
        (0.018, 0.14),
        (front_t, yellow, front_t, yellow, _texture(water)),
    )
    castors = tuple(
        Box((x - 0.012, x + 0.012), (y - 0.012, y + 0.012), (0.0, 0.018), (black,) * 5)
        for x in (-0.09, 0.09)
        for y in (-0.07, 0.07)
    )
    wringer = Box((0.04, 0.11), (-0.08, 0.08), (0.14, 0.2), (grey, grey, grey, grey, dark_yellow))
    lever = Box((0.095, 0.108), (-0.008, 0.008), (0.2, 0.36), (chrome,) * 5)
    grip = Box((0.09, 0.112), (-0.012, 0.012), (0.36, 0.38), (black,) * 5)
    return (body, *castors, wringer, lever, grip)
