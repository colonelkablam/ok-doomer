"""Doors drawn from their state (shared/doors.py has it and their
collision): hinged, double, sliding glass and lift doors, the card readers
by locked ones, and each lift's fittings (call button, floor indicator,
car panel).

Part of the box models (ok_doomer/client/boxes/__init__.py says how
they work)."""

import math
from collections.abc import Collection, Iterable

import numpy as np

from ok_doomer.client.boxes.core import Box, PlacedBox, _texture
from ok_doomer.client.palette import BLUE, BRICK, CREAM, GREEN, GREY, OCHRE, SAND, WOOD
from ok_doomer.client.pixelart import Canvas, noise
from ok_doomer.shared.building import FLOOR_LABELS, floor_label
from ok_doomer.shared.doors import (
    DOOR_HALF,
    DOOR_HEIGHT,
    DOUBLE,
    DOUBLE_JAMB,
    DOUBLE_LEAF,
    HINGED,
    HINGED_LEAF,
    JAMB,
    LIFT,
    SLIDE,
    SWING,
    Door,
)

# --- Doors (ok_doomer/shared/doors.py has their state and collision) -------------------
# Drawn from the simulation's door states each frame. A hinged door is two
# fixed jambs and a leaf whose model origin is the hinge, turned by how far
# open it is (so it really swings). Sliding doors are two glass leaves that
# part into the walls either side (which hide them).


def door_leaf(handle_on_right: bool) -> int:
    """One face of a hinged door: flush wood veneer (even, a few faint grain
    lines: noise here quantised into dark streaks), a steel kick plate, and
    the handle at the free end (right or left as you look at this face)."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), WOOD, 8.0)
    c.paint(c.rect(4, 52, 0, 64) & (c.u % 9 == 4), WOOD, 7.0)  # grain
    c.paint(c.rect(0, 1, 0, 64) | c.rect(0, 64, 0, 1) | c.rect(0, 64, 63, 64), WOOD, 6.0)
    c.paint(c.rect(54, 63, 3, 61), GREY, 10.0)  # kick plate
    c.paint(c.rect(54, 55, 3, 61), GREY, 13.0)
    u0 = 50 if handle_on_right else 6
    c.paint(c.rect(29, 34, u0, u0 + 8), GREY, 12.0)  # lever handle
    c.paint(c.rect(33, 34, u0, u0 + 8), GREY, 6.0)
    c.paint(
        c.rect(27, 36, u0 + (6 if handle_on_right else 0), u0 + (8 if handle_on_right else 2)),
        GREY,
        9.0,
    )  # rose
    return _texture(c)


def door_edge() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), WOOD, 6.5)
    return _texture(c)


def jamb() -> int:
    """The fixed panel beside a door: flat painted plaster with a wooden
    architrave along both long edges, a lit edge on each."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), SAND, 9.0)
    c.paint(c.rect(0, 64, 0, 5) | c.rect(0, 64, 59, 64), WOOD, 6.0)
    c.paint(c.rect(0, 64, 0, 1) | c.rect(0, 64, 59, 60), WOOD, 8.0)
    c.paint(c.rect(60, 64, 0, 64), WOOD, 4.5)  # skirting
    return _texture(c)


def glass_leaf() -> int:
    """A sliding glass door: an aluminium frame, a push bar, a frosted band
    at eye height, and glass as a dither (every other texel), the old way to
    draw see-through glass with a palette."""
    c = Canvas()
    frame = (
        c.rect(0, 3, 0, 64) | c.rect(61, 64, 0, 64) | c.rect(0, 64, 0, 3) | c.rect(0, 64, 61, 64)
    )
    glass = ~frame & ((c.u + c.v) % 2 == 0)
    c.paint(glass, BLUE, 12.0)
    c.paint(~frame & c.rect(18, 22, 0, 64), CREAM, 11.0)  # frosted band
    c.paint(frame, GREY, 10.0)
    c.paint(c.rect(0, 1, 0, 64) | c.rect(0, 64, 0, 1), GREY, 13.0)
    c.paint(c.rect(34, 36, 6, 58), GREY, 13.0)  # push bar
    return _texture(c)


def glass_edge() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 10.0)
    return _texture(c)


def card_reader(ramp: int, unlocked: bool) -> int:
    """A card reader by a locked door: dark plastic, a stripe in the colour of
    the pass it wants, a lamp (red until the team has that pass, then green),
    and the card slot."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 4.0)
    c.paint(c.rect(0, 12, 0, 64), ramp, 11.0)
    c.paint(c.rect(18, 28, 22, 42), GREEN if unlocked else BRICK, 15.0)
    c.paint(c.rect(38, 42, 10, 54), GREY, 1.0)  # slot
    c.paint(c.rect(37, 38, 10, 54), GREY, 7.0)
    return _texture(c)


_PASS_RAMPS = {"blue": BLUE, "green": GREEN, "red": BRICK, "gold": OCHRE}
_READERS = {
    (colour, unlocked): card_reader(ramp, unlocked)
    for colour, ramp in _PASS_RAMPS.items()
    for unlocked in (False, True)
}
READER_HEIGHT = (0.38, 0.47)  # walls (~1.0-1.25 m): at hand height
READER_ALONG = 0.65  # from the doorway's centre: on the wall just beside it


_LEAF_RIGHT, _LEAF_LEFT, _LEAF_EDGE = door_leaf(True), door_leaf(False), door_edge()
_JAMB, _GLASS, _GLASS_EDGE = jamb(), glass_leaf(), glass_edge()
_JAMB_HALF = 0.03  # jambs a little thicker than the leaf: a frame


def door_boxes(doors: Iterable[Door], passes: Collection[str] = ()) -> list[PlacedBox]:
    """Boxes for doors in their current state; by each locked door, a card
    reader on the wall either side, lit green once the team (`passes`) can
    open it; and by each lift, its call button, floor indicator and car
    panel, on the floor's power (the renderer lights them while it's on)."""
    out = []
    h = (0.0, DOOR_HEIGHT)
    t = (-DOOR_HALF, DOOR_HALF)
    for door in doors:
        f = door.facing
        along = (-math.sin(f), math.cos(f))  # the doorway's direction (model +y at angle f)
        if door.lock is not None:
            tex = _READERS[(door.lock, door.lock in passes)]
            rx, ry = door.x + along[0] * READER_ALONG, door.y + along[1] * READER_ALONG
            # On the wall faces either side of the doorway (0.5 out across it).
            for across in ((0.5, 0.52), (-0.52, -0.5)):
                reader = Box(across, (-0.035, 0.035), READER_HEIGHT, (tex,) * 5)
                out.append(PlacedBox(rx, ry, 0.0, f, reader))
        if door.kind == HINGED:
            # Jambs: model x across the doorway (thickness), y along it.
            jt = (-_JAMB_HALF, _JAMB_HALF)
            sides = (_JAMB, _JAMB, _JAMB, _JAMB, _JAMB)
            for y in ((-0.5, -0.5 + JAMB), (0.5 - JAMB, 0.5)):
                out.append(PlacedBox(*door.centre, 0.0, f, Box(jt, y, h, sides)))
            # The leaf: model x along it from the hinge, closed along the
            # doorway; opening swings its free end towards the facing.
            hinge_x = door.centre[0] + along[0] * (-0.5 + JAMB)
            hinge_y = door.centre[1] + along[1] * (-0.5 + JAMB)
            angle = f + math.pi / 2 - door.open * SWING
            faces = (_LEAF_EDGE, _LEAF_RIGHT, _LEAF_EDGE, _LEAF_LEFT, _LEAF_EDGE)
            out.append(
                PlacedBox(hinge_x, hinge_y, 0.0, angle, Box((0.0, HINGED_LEAF), t, h, faces))
            )
        elif door.kind == DOUBLE:
            jt = (-_JAMB_HALF, _JAMB_HALF)
            sides = (_JAMB, _JAMB, _JAMB, _JAMB, _JAMB)
            for y in ((-0.5, -0.5 + DOUBLE_JAMB), (0.5 - DOUBLE_JAMB, 0.5)):
                out.append(PlacedBox(*door.centre, 0.0, f, Box(jt, y, h, sides)))
            faces = (_LEAF_EDGE, _LEAF_RIGHT, _LEAF_EDGE, _LEAF_LEFT, _LEAF_EDGE)
            leaf = Box((0.0, DOUBLE_LEAF), t, h, faces)
            # Each leaf's model x runs from its hinge towards the middle; both
            # free ends swing towards the facing.
            for side, closed, turn in ((-1, f + math.pi / 2, -1), (1, f - math.pi / 2, 1)):
                offset = side * (0.5 - DOUBLE_JAMB)
                hx, hy = door.centre[0] + along[0] * offset, door.centre[1] + along[1] * offset
                angle = closed + turn * door.open * SWING
                out.append(PlacedBox(hx, hy, 0.0, angle, leaf))
        else:
            slide = SLIDE[door.kind] * door.open  # each leaf slides towards the wall beside it
            if door.kind == LIFT:
                faces = (_STEEL_LEAF, _STEEL_EDGE, _STEEL_LEAF, _STEEL_EDGE, _STEEL_EDGE)
                out += _lift_fittings(door)
            else:
                faces = (_GLASS, _GLASS_EDGE, _GLASS, _GLASS_EDGE, _GLASS_EDGE)
            for y in ((-0.5 - slide, -slide), (slide, 0.5 + slide)):
                out.append(PlacedBox(*door.centre, 0.0, f, Box(t, y, h, faces)))
    return out


def steel_leaf() -> int:
    """A lift door leaf: hairline-brushed stainless (the brushing runs up, so
    it varies across, never down: a highlight band read as drips once
    quantised to 16 shades), a darker meeting edge where the leaves close."""
    rng = np.random.default_rng(101)
    c = Canvas()
    streaks = (noise(rng, 64)[:1, :] - 0.5) * 0.5 + ((c.u[:1, :] * 5) % 3 == 0) * 0.3
    c.paint(c.rect(0, 64, 0, 64), GREY, 10.0 + np.broadcast_to(streaks, (64, 64)))
    c.paint(c.rect(0, 64, 0, 2) | c.rect(0, 64, 62, 64), GREY, 5.0)  # its edges
    c.paint(c.rect(0, 2, 0, 64), GREY, 6.0)
    return _texture(c)


def steel_edge() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 7.0)
    return _texture(c)


def polished_steel() -> int:
    """The doorway's lining and architrave: polished stainless, flat (a
    gradient banded into steps), a lit edge and a shadowed one."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 11.0)
    c.paint(c.rect(0, 64, 0, 4), GREY, 13.0)
    c.paint(c.rect(0, 64, 60, 64), GREY, 8.0)
    return _texture(c)


def sill() -> int:
    """The doors' threshold: aluminium, grooved across for the door guides."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 11.0)
    c.paint(c.rect(0, 64, 0, 64) & (c.v % 8 < 2), GREY, 5.0)
    return _texture(c)


def call_plate() -> int:
    """A lift's call plate: plain steel, a darker border."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 11.0)
    c.paint(c.rect(0, 64, 0, 64) & ~c.rect(4, 60, 6, 58), GREY, 8.0)
    return _texture(c)


def call_button(lit: bool) -> int:
    """The call button: a plain round button, amber once the lift's coming."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 11.0)
    c.paint(c.ellipse(32, 32, 28, 28), OCHRE if lit else GREY, 15.0 if lit else 7.0)
    return _texture(c)


def floor_indicator(label: str | None, arrow: int = 0) -> int:
    """Above a lift: a black strip, the floor the car's at (`label`) in
    amber, and while it's moving an arrow the way it's going (+1 up, -1
    down); None: dark (no power)."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 1.0)
    c.paint(c.rect(0, 64, 0, 64) & ~c.rect(3, 61, 2, 62), GREY, 10.0)  # thin steel frame
    if label is not None:
        # Drawn tall: the strip is three times wider than high, so the
        # texture's squashed upright and the digits come out square.
        su = 4 if len(label) == 1 else 3
        u0 = 34 - c.text_width(label, su) // 2
        c.text(label, 12, u0, OCHRE, 15.0, scale=8, scale_u=su)
        if arrow:  # a triangle at the left; tall, as the strip squashes it
            for k in range(8):
                v = 16 + 4 * (k if arrow > 0 else 7 - k)
                c.paint(c.rect(v, v + 4, 11 - k, 12 + k), OCHRE, 15.0)
    return _texture(c)


def car_panel(label: str | None, going: bool = False) -> int:
    """Inside the car by the door: steel, a small amber display of the floor
    the car's at (`label`), and a column of round buttons under it, the top
    one lit while it's going up (`going`). None: dark (no power)."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 11.0)
    c.paint(c.rect(0, 64, 0, 64) & ~c.rect(3, 61, 4, 60), GREY, 8.0)
    c.paint(c.rect(6, 20, 14, 50), GREY, 1.0)  # the display
    if label is not None:
        c.text(label, 9, 32 - c.text_width(label, 2) // 2, OCHRE, 15.0, scale=2)
    for k in range(3):
        lit = label is not None and going and k == 0
        c.paint(c.ellipse(30 + k * 12, 32, 5, 9), OCHRE if lit else GREY, 15.0 if lit else 7.0)
    return _texture(c)


_STEEL_LEAF, _STEEL_EDGE = steel_leaf(), steel_edge()
_POLISHED, _SILL, _CALL_PLATE = polished_steel(), sill(), call_plate()
_CALL = {lit: call_button(lit) for lit in (False, True)}
_INDICATOR = {
    (label, arrow): floor_indicator(label, arrow) for label in FLOOR_LABELS for arrow in (-1, 0, 1)
}
_INDICATOR_DARK = floor_indicator(None)
_CAR_PANEL = {
    (label, going): car_panel(label, going) for label in FLOOR_LABELS for going in (False, True)
}
_CAR_PANEL_DARK = car_panel(None)


def _lift_fittings(door: Door) -> list[PlacedBox]:
    """Everything round a lift door but its leaves, in the door's model
    space (x across the doorway, + towards the lobby; y along it). The lift
    is one cell, its car the doorway cell itself, its doors at the lobby
    end: a steel architrave on the lobby wall round them, the sill under
    them, the floor indicator over them (the floor the car's at, counting
    as it moves) and the call plate beside them; and inside the car, on its
    side wall by the door, its button panel with a floor display. The
    indicator, the call button and the car's panel are on the main circuit:
    lit while the floor has power, dark (their off faces) without."""
    f = door.facing
    along = (-math.sin(f), math.cos(f))
    steel = (_POLISHED,) * 5
    out = []

    def at(box: Box, x: float = door.x, y: float = door.y) -> None:
        out.append(PlacedBox(x, y, 0.0, f, box))

    top = DOOR_HEIGHT
    for side in (-1, 1):
        lo, hi = sorted((side * 0.5, side * 0.56))
        at(Box((0.5, 0.515), (lo, hi), (0.0, top + 0.04), steel))  # architrave
    at(Box((0.5, 0.515), (-0.56, 0.56), (top, top + 0.04), steel))  # its head
    sill = (door.set_back - 0.05, door.set_back + 0.05)
    at(Box(sill, (-0.5, 0.5), (0.0, 0.006), (_SILL,) * 5))  # under the doors
    # Only the fronts carry the display and buttons; their thin sides are steel.
    sides = (_POLISHED,) * 4
    label = floor_label(door.car_floor)
    moving = not door.car_here
    arrow = 0 if not moving else (1 if door.car_floor < door.here or not door.called else -1)
    indicator = Box(
        (0.5, 0.52),
        (-0.12, 0.12),
        (top + 0.07, top + 0.15),
        (_INDICATOR[(label, arrow)], *sides),
        glow=True,
        mains=True,
        off_faces=(_INDICATOR_DARK, *sides),
    )
    at(indicator)
    # The call plate, on the wall beside the doors, and its one button.
    bx, by = door.x + along[0] * 0.66, door.y + along[1] * 0.66
    at(Box((0.5, 0.51), (-0.035, 0.035), (0.36, 0.44), (_CALL_PLATE, *(_POLISHED,) * 4)), bx, by)
    button = Box(
        (0.5, 0.516),
        (-0.018, 0.018),
        (0.39, 0.41),
        (_CALL[door.called], *sides),
        glow=door.called,  # once called (and only with power)
        mains=True,
        off_faces=(_CALL[False], *sides),
    )
    at(button, bx, by)
    # The car's panel, on its side wall (y = 0.5) just inside the doors.
    # Its buttons on the face into the car: -y, the box's left face.
    going = moving and not door.called  # riding up, not coming to be called
    lit_panel = (_POLISHED, _POLISHED, _POLISHED, _CAR_PANEL[(label, going)], _POLISHED)
    dark_panel = (_POLISHED, _POLISHED, _POLISHED, _CAR_PANEL_DARK, _POLISHED)
    at(Box((0.05, 0.22), (0.485, 0.5), (0.3, 0.52), lit_panel, mains=True, off_faces=dark_panel))
    return out
