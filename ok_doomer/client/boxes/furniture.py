"""Office furniture against the walls and in the rooms: the five-drawer
filing cabinet, the water cooler, the potted ficus, the vending machine
(a health dispenser) and the office bins.

Part of the box models (ok_doomer/client/boxes/__init__.py says how
they work)."""

import math

import numpy as np

from ok_doomer.client.boxes.core import Box, _centred, _octagon, _plain_texture, _texture
from ok_doomer.client.boxes.plant_room import _y_of_u, _z_of_v
from ok_doomer.client.palette import (
    BLUE,
    BRICK,
    CREAM,
    GREEN,
    GREY,
    MOSS,
    OCHRE,
    ORANGE,
    PURPLE,
    STEEL,
    WOOD,
)
from ok_doomer.client.pixelart import Canvas, noise
from ok_doomer.shared.things import (
    BIN_CLINICAL_HALF_X,
    BIN_CLINICAL_HALF_Y,
    BIN_CLINICAL_TOP,
    BIN_SIZES,
    CABINET_TOP,
)

# --- Five-drawer steel filing cabinet --------------------------------------------
# ~1.5 m tall; footprint 0.32 x 0.3 cells to match its collision square
# (ok_doomer/shared/things.py, half-width 0.16). Front = its map angle.

_CAB_H = CABINET_TOP  # walls: things rest on it (shared/things.py)
_CAB_DRAWERS = 5


def cabinet_front() -> int:
    """Five drawers, each with a pull and a cream label card; kick plate."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 8.0)
    c.paint(c.rect(0, 64, 0, 2) | c.rect(0, 64, 62, 64), GREY, 6.0)  # frame edges
    pitch = 60 // _CAB_DRAWERS  # rows per drawer; the bottom 4 rows are the plinth
    for i in range(_CAB_DRAWERS):
        top = i * pitch
        c.paint(c.rect(top, top + 1, 0, 64), GREY, 3.0)  # gap above the drawer
        c.paint(c.rect(top + 1, top + 2, 2, 62), GREY, 10.0)  # lit top edge
        c.paint(c.rect(top + 4, top + 6, 14, 50), CREAM, 10.0)  # label card
        c.paint(c.rect(top + 4, top + 6, 13, 14) | c.rect(top + 4, top + 6, 50, 51), GREY, 11.0)
        c.paint(c.rect(top + 7, top + 9, 22, 42), GREY, 13.0)  # pull
        c.paint(c.rect(top + 9, top + 10, 22, 42), GREY, 4.0)  # its shadow
    c.paint(c.rect(60, 64, 0, 64), GREY, 4.0)  # recessed kick plate
    return _texture(c)


def cabinet_side() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 7.5)
    c.paint(c.rect(0, 64, 0, 1) | c.rect(0, 64, 63, 64), GREY, 6.0)
    c.paint(c.rect(60, 64, 0, 64), GREY, 4.0)
    return _texture(c)


def cabinet_top() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 9.0)
    c.paint(c.rect(0, 2, 0, 64) | c.rect(62, 64, 0, 64), GREY, 7.0)
    return _texture(c)


def _filing_cabinet() -> tuple[Box, ...]:
    side = cabinet_side()
    return (
        Box(
            (-0.15, 0.15),
            (-0.16, 0.16),
            (0.0, _CAB_H),
            (cabinet_front(), side, side, side, cabinet_top()),
        ),
    )


# --- Water cooler ----------------------------------------------------------------
# A cream cabinet with hot and cold taps, under an upturned blue bottle; ~1.3 m
# to the top. Footprint 0.24 cells, matching its collision (half-width 0.12).
# The bottle is round, so it's an octagonal prism (`_octagon`, using `turn`).
# Each face is lit by which way it faces, so the eight shade round like a
# cylinder.


def cooler_front() -> int:
    """The cabinet's front: a recess with the two taps' drip tray."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), CREAM, 9.0)
    c.paint(c.rect(0, 2, 0, 64), CREAM, 11.0)
    c.paint(c.rect(8, 30, 10, 54), CREAM, 6.0)  # recess for the taps
    c.paint(c.rect(26, 30, 12, 52), GREY, 5.0)  # drip tray grille
    for u0 in range(14, 52, 4):
        c.paint(c.rect(26, 30, u0, u0 + 1), GREY, 9.0)
    c.paint(c.rect(60, 64, 0, 64), CREAM, 5.0)  # plinth
    return _texture(c)


def cooler_side() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), CREAM, 8.0)
    c.paint(c.rect(0, 2, 0, 64), CREAM, 10.0)
    for v0 in range(36, 56, 4):  # vents for the chiller
        c.paint(c.rect(v0, v0 + 2, 16, 48), CREAM, 5.0)
    c.paint(c.rect(60, 64, 0, 64), CREAM, 5.0)
    return _texture(c)


def cooler_top() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), CREAM, 10.0)
    return _texture(c)


def bottle() -> int:
    """Water, moulded ribs, and the air gap at the top. (The bottle stands
    upside down with its neck in the cabinet, so the air is at the top.)"""
    rng = np.random.default_rng(51)
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), BLUE, 10.0 + (noise(rng, 8) - 0.5))
    c.paint(c.rect(0, 10, 0, 64), BLUE, 13.0)  # air above the water line
    c.paint(c.rect(10, 12, 0, 64), BLUE, 14.0)  # meniscus glint
    for v0 in (28, 46):
        c.paint(c.rect(v0, v0 + 3, 0, 64), BLUE, 12.0)  # moulded ribs
    return _texture(c)


def tap(ramp: int) -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), ramp, 10.0)
    c.paint(c.rect(0, 20, 0, 64), ramp, 12.0)
    return _texture(c)


def _water_cooler() -> tuple[Box, ...]:
    side = cooler_side()
    water, cap = bottle(), cooler_top()
    cabinet = Box(
        (-0.12, 0.12), (-0.12, 0.12), (0.0, 0.29), (cooler_front(), side, side, side, cap)
    )
    cold, hot = tap(BLUE), tap(BRICK)
    taps = (
        Box((0.12, 0.15), (0.02, 0.05), (0.2, 0.22), (cold, cold, cold, cold, cold)),
        Box((0.12, 0.15), (-0.05, -0.02), (0.2, 0.22), (hot, hot, hot, hot, hot)),
    )
    return (
        cabinet,
        *taps,
        # The bottle stands upside down: neck down in the cabinet's collar,
        # shoulder, then the body up to its flat base at the top (~1.45 m).
        # A 19-litre bottle is nearly as wide as the cabinet.
        *_octagon(0.035, (0.29, 0.30), (water, water)),  # neck
        *_octagon(0.075, (0.30, 0.33), (water, water)),  # shoulder
        *_octagon(0.105, (0.33, 0.54), (water, water)),  # body
    )


# --- Potted ficus ---------------------------------------------------------------
# ~1.95 m: a terracotta pot (octagonal, flaring to a rim), a single trunk,
# and a crown of crossed leaf cards: thin panels with see-through leaf
# textures, four upright at 45 degrees to each other through the crown's
# axis and a flat one across it, so it reads as a bush from any side and
# from above. (Solid boxes would look like a topiary cube.) Pot footprint
# matches its collision (half-width 0.16); the crown spreads wider, at head
# height, as a real one does.

_CROWN = (0.30, 0.72)  # walls
_CROWN_R = 0.23  # cells


def leaves(seed: int, flat: bool = False) -> int:
    """A crown of individual leaves (a weeping fig's: small, pointed, glossy),
    see-through between them. Each is a pointed oval at its own angle,
    drooping a little on upright cards, lit on one half with a darker edge,
    the crown's top catching more light. They're scattered inside a ragged
    outline, not a circle, so the crown has no hard round edge. Flat cards
    are sparser: seen nearly edge-on, a dense one squashes into a stripe.
    Exaggerated (~12 cm leaves) so single leaves read at this resolution."""
    rng = np.random.default_rng(seed)
    c = Canvas()
    v, u = c.v.astype(np.float64), c.u.astype(np.float64)
    cv, cu = (32.0, 32.0) if flat else (34.0, 32.0)
    angle = np.arctan2(v - cv, u - cu)
    a, b = rng.uniform(0, 2 * math.pi, 2)
    reach = 30.0 * (1.0 + 0.12 * np.sin(3 * angle + a) + 0.08 * np.sin(5 * angle + b))
    inside = np.hypot(v - cv, u - cu) < reach
    count = 90 if flat else 230
    placed = 0
    while placed < count:
        lv, lu = rng.uniform(0, 64, 2)
        if not inside[int(lv), int(lu)]:
            continue
        placed += 1
        # Pointing anywhere on a flat card; mostly downwards (drooping) on an
        # upright one (v grows downwards).
        theta = rng.uniform(0, 2 * math.pi) if flat else math.pi / 2 + rng.normal(0, 0.9)
        along = (v - lv) * math.sin(theta) + (u - lu) * math.cos(theta)
        across = (v - lv) * math.cos(theta) - (u - lu) * math.sin(theta)
        length, width = rng.uniform(2.8, 3.8), rng.uniform(1.3, 1.8)
        taper = 1.0 - 0.35 * np.clip(along / length, 0.0, 1.0)  # pointed at its tip
        leaf = (along / length) ** 2 + (across / (width * taper)) ** 2 <= 1.0
        edge = leaf & ((along / length) ** 2 + (across / (width * taper)) ** 2 > 0.55)
        top = 0.0 if flat else (64.0 - lv) / 64.0 * 2.0  # the crown's top catches the light
        base = 4.5 + top + rng.uniform(-0.8, 0.8)
        young = rng.random() < 0.15  # a few paler new leaves
        ramp = MOSS if young else GREEN
        shade = np.where(across > 0, base + 1.5, base)  # one half catches the light
        c.paint(leaf, ramp, np.where(edge, base - 1.5, shade))
    return _texture(c)


def pot_side() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), ORANGE, 7.5)
    c.paint(c.rect(0, 64, 0, 2) | c.rect(0, 64, 62, 64), ORANGE, 6.0)
    return _texture(c)


def soil() -> int:
    rng = np.random.default_rng(61)
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), WOOD, 2.5 + noise(rng, 16) * 1.5)
    return _texture(c)


def bark() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), WOOD, 5.0)
    c.paint(c.rect(0, 64, 0, 16), WOOD, 6.5)
    return _texture(c)


def _ficus() -> tuple[Box, ...]:
    side, earth, stem = pot_side(), soil(), bark()
    pot = (
        *_octagon(0.10, (0.0, 0.12), (side, earth)),
        *_octagon(0.12, (0.12, 0.2), (side, earth)),  # flaring
        *_octagon(0.13, (0.2, 0.22), (side, earth)),  # rim; its top is the soil
    )
    trunk = Box((-0.016, 0.016), (-0.016, 0.016), (0.22, 0.5), (stem,) * 5)
    r = (-_CROWN_R, _CROWN_R)
    card = (-0.003, 0.003)
    # A card shows leaves on its two broad faces only. Its edges are a few mm
    # wide but would still get the whole texture squeezed across them, solid
    # middle columns included: thin green lines through (and past) the crown.
    edge = _texture(Canvas())  # nothing painted: fully see-through
    upright = tuple(
        Box(card, r, _CROWN, (tex, edge, tex, edge, edge), turn=turn)
        for turn, tex in zip(
            (0.0, math.pi / 4, math.pi / 2, 3 * math.pi / 4),
            (leaves(71), leaves(72), leaves(73), leaves(74)),
            strict=True,
        )
    )
    flat = tuple(
        Box(
            (-_CROWN_R * k, _CROWN_R * k),
            (-_CROWN_R * k, _CROWN_R * k),
            (z, z + 0.004),
            (edge, edge, edge, edge, tex),  # leaves on top (and underneath)
            turn=turn,
        )
        for z, k, turn, tex in (
            # Below standing eye level (0.6), where a flat card is edge-on. (A
            # second, near the crown's top, stuck out as a flat slab: gone.)
            (0.47, 0.9, 0.3, leaves(75, flat=True)),
        )
    )
    return (*pot, trunk, *upright, *flat)


# --- Vending machine (a health dispenser: ok_doomer/shared/dispensers.py) -------------
# A snack machine against a wall, as they were: a dark charcoal cabinet with
# chrome trim; a big window onto a dark interior, a light strip along its
# top, rows of silver spiral coils holding bright packets (a few slots sold
# out); a narrow panel to the right (a red LED display, a keypad, the coin
# slot); a pale PUSH flap under the window; a louvred kick plate. The window
# is a box of its own, lit from inside while the floor has power (it's on
# the main circuit). Model x out of the wall, the thing at the wall's face;
# sizes match its footprint (shared/things.py).

VEND_DEPTH, VEND_HALF_WIDTH, VEND_TOP = 0.3, 0.18, 0.7
_VEND_WINDOW = (4, 45, 3, 44)  # v0, v1, u0, u1 on the front


def vending_front() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 3.5)  # the charcoal cabinet
    c.paint(c.rect(0, 64, 0, 1) | c.rect(0, 1, 0, 64) | c.rect(0, 64, 63, 64), GREY, 10.0)  # trim
    v0, v1, u0, u1 = _VEND_WINDOW
    c.paint(c.rect(v0 - 1, v1 + 1, u0 - 1, u1 + 1), GREY, 9.0)  # the window's chrome frame
    # The panel to the right: display, keypad, coin slot.
    c.paint(c.rect(v0 + 2, v0 + 5, 48, 60), GREY, 0.5)
    c.paint(c.rect(v0 + 3, v0 + 4, 49, 57), BRICK, 13.0)  # red LED digits
    for row in range(5):
        for col in range(3):
            vk, uk = v0 + 9 + row * 4, 49 + col * 4
            c.paint(c.rect(vk, vk + 2, uk, uk + 3), GREY, 11.0)
    c.paint(c.rect(v0 + 31, v0 + 36, 51, 57), GREY, 8.0)  # the coin slot plate
    c.paint(c.rect(v0 + 32, v0 + 35, 53, 55), GREY, 0.0)
    c.paint(c.rect(47, 53, u0, u1), GREY, 12.0)  # the PUSH flap
    c.paint(c.rect(47, 48, u0, u1), GREY, 14.0)
    _centred(c, "PUSH", 48, GREY, 4.0)
    for v in range(55, 63, 2):  # the kick plate's louvres
        c.paint(c.rect(v, v + 1, 3, 61), GREY, 1.0)
        c.paint(c.rect(v + 1, v + 2, 3, 61), GREY, 6.0)
    return _texture(c)


def vending_window() -> int:
    """Behind the glass: a dark interior, a light strip along the top, six
    rows of spiral coils, most holding a bright packet."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 1.0)  # dark inside
    c.paint(c.rect(0, 2, 0, 64), CREAM, 15.0)  # the light strip
    colours = (BRICK, OCHRE, BLUE, GREEN, ORANGE, PURPLE)
    sold_out = {(1, 3), (3, 0), (4, 2)}
    for row in range(6):
        top = 4 + row * 10
        for slot in range(4):
            u0 = 2 + slot * 15
            coil = c.rect(top + 6, top + 8, u0, u0 + 12) & (c.u % 3 != 0)
            c.paint(coil, GREY, 11.0)  # the spiral, its loops catching the light
            if (row, slot) in sold_out:
                continue
            ramp = colours[(row * 4 + slot * 3) % len(colours)]
            c.paint(c.rect(top, top + 6, u0 + 1, u0 + 11), ramp, 11.0)  # a packet
            c.paint(c.rect(top, top + 1, u0 + 1, u0 + 11), ramp, 14.0)  # its crimped top
            c.paint(c.rect(top + 2, top + 4, u0 + 3, u0 + 9), CREAM, 14.0)  # its label
        c.paint(c.rect(top + 8, top + 9, 0, 64), GREY, 5.0)  # the shelf
    c.paint(c.rect(0, 64, 0, 64) & ((c.u - c.v) % 47 == 0), GREY, 8.0)  # a glint on the glass
    return _texture(c)


def _vending_machine() -> tuple[Box, ...]:
    side = _plain_texture(GREY, 3.0)
    cabinet = Box(
        (0.0, VEND_DEPTH),
        (-VEND_HALF_WIDTH, VEND_HALF_WIDTH),
        (0.0, VEND_TOP),
        (vending_front(), side, side, side, _plain_texture(GREY, 4.0)),
    )
    # The window: lit from inside while there's power; unlit (the room's
    # light on the same shelves) without.
    v0, v1, u0, u1 = _VEND_WINDOW
    edge = (_plain_texture(GREY, 2.0),) * 4
    window = Box(
        (VEND_DEPTH, VEND_DEPTH + 0.003),
        (_y_of_u(u1 - 0.5, VEND_HALF_WIDTH), _y_of_u(u0 - 0.5, VEND_HALF_WIDTH)),
        (_z_of_v(v1, 0.0, VEND_TOP), _z_of_v(v0, 0.0, VEND_TOP)),
        (vending_window(), *edge),
        glow=True,
        mains=True,
    )
    return (cabinet, window)


# --- Coffee machine (a coffee dispenser) -------------------------------------------
# A hot drinks machine, the snack machine's twin in size and rules: a brown
# wood-effect cabinet in a cream frame; its top half a lit picture of a
# steaming cup on orange and brown stripes; under it a column of buttons and
# the coin slot, and the bay where the cup drops, one waiting under the spout.

_COFFEE_PANEL = (3, 32, 3, 61)  # v0, v1, u0, u1 on the front


def coffee_front() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), WOOD, 4.5)
    c.paint(c.rect(0, 64, 0, 64) & (c.u % 9 == 4), WOOD, 3.5)  # the wood effect's grain
    c.paint(c.rect(0, 64, 0, 2) | c.rect(0, 64, 62, 64) | c.rect(0, 1, 0, 64), CREAM, 9.0)
    v0, v1, u0, u1 = _COFFEE_PANEL
    c.paint(c.rect(v0 - 1, v1 + 1, u0 - 1, u1 + 1), GREY, 2.0)
    c.paint(c.rect(35, 57, 6, 38), GREY, 9.0)  # the bay: a steel rim, dark inside
    c.paint(c.rect(36, 56, 8, 36), GREY, 1.0)
    c.paint(c.rect(36, 40, 18, 26), GREY, 10.0)  # the spout
    c.paint(c.rect(40, 42, 20, 24), GREY, 6.0)
    c.paint(c.rect(46, 54, 16, 28), CREAM, 13.0)  # the cup, a brown band round it
    c.paint(c.rect(49, 51, 16, 28), ORANGE, 9.0)
    c.paint(c.rect(46, 47, 17, 27), WOOD, 2.0)
    c.paint(c.rect(54, 56, 8, 36), GREY, 6.0)  # the drip tray
    for row in range(5):  # what you can have: a button and its label
        top = 35 + row * 3
        c.paint(c.rect(top, top + 2, 42, 53), CREAM, 12.0)
        c.paint(c.rect(top, top + 2, 55, 59), BRICK if row == 0 else ORANGE, 11.0)
    c.paint(c.rect(51, 56, 46, 55), GREY, 9.0)  # the coin slot
    c.paint(c.rect(52, 55, 50, 51), GREY, 0.0)
    c.paint(c.rect(59, 64, 2, 62), GREY, 2.0)  # the kick plate
    return _texture(c)


def coffee_panel() -> int:
    """The lit picture: COFFEE over a steaming cup."""
    c = Canvas()
    for v0, ramp, shade in (
        (0, CREAM, 14.0),
        (22, ORANGE, 13.0),
        (36, ORANGE, 9.0),
        (50, WOOD, 6.0),
    ):
        c.paint(c.rect(v0, 64, 0, 64), ramp, shade)
    _centred(c, "COFFEE", 5, WOOD, 3.0, 2)
    for u in (25, 32, 39):  # steam
        c.paint(c.rect(20, 32, u, u + 2) & ((c.v // 4 + u) % 2 == 0), CREAM, 15.0)
        c.paint(c.rect(20, 32, u + 1, u + 3) & ((c.v // 4 + u) % 2 == 1), CREAM, 15.0)
    c.paint(c.rect(34, 54, 20, 44), CREAM, 15.0)
    c.paint(c.rect(50, 54, 20, 22) | c.rect(50, 54, 42, 44), WOOD, 6.0)  # its rounded foot
    c.paint(c.rect(34, 38, 22, 42), WOOD, 3.0)  # the coffee in it
    c.paint(c.rect(38, 50, 44, 50), CREAM, 13.0)  # the handle
    c.paint(c.rect(41, 47, 44, 48), ORANGE, 9.0)
    c.paint(c.rect(56, 59, 12, 52), CREAM, 14.0)  # the saucer
    return _texture(c)


def _coffee_machine() -> tuple[Box, ...]:
    side = _plain_texture(WOOD, 4.0)
    cabinet = Box(
        (0.0, VEND_DEPTH),
        (-VEND_HALF_WIDTH, VEND_HALF_WIDTH),
        (0.0, VEND_TOP),
        (coffee_front(), side, side, side, _plain_texture(WOOD, 5.0)),
    )
    v0, v1, u0, u1 = _COFFEE_PANEL
    edge = (_plain_texture(GREY, 2.0),) * 4
    panel = Box(  # lit while there's power, as the snack machine's window
        (VEND_DEPTH, VEND_DEPTH + 0.003),
        (_y_of_u(u1 - 0.5, VEND_HALF_WIDTH), _y_of_u(u0 - 0.5, VEND_HALF_WIDTH)),
        (_z_of_v(v1, 0.0, VEND_TOP), _z_of_v(v0, 0.0, VEND_TOP)),
        (coffee_panel(), *edge),
        glow=True,
        mains=True,
    )
    return (cabinet, panel)


# --- Office bins ------------------------------------------------------------------
# A rectangular box, its front (+x) and back with RUBBISH on, an open top
# (a black hole in a rim). Styles by `kind=` (shared/things.py BIN_KINDS):
# (body ramp, body shade, lettering ramp, lettering shade, flap top).
_BIN_STYLES: dict[str, tuple[int, float, int, float, bool]] = {
    "steel": (GREY, 5.0, CREAM, 15.0, False),  # charcoal stove enamel, white stencil
    "wood": (WOOD, 6.0, CREAM, 13.0, False),  # brown wood-effect, cream letters
    "orange": (ORANGE, 10.0, CREAM, 15.0, False),  # moulded 1970s-80s plastic
    "chrome": (STEEL, 11.0, GREY, 2.0, True),  # brushed steel, a swing flap: washrooms
}


def bin_side(kind: str, lettered: bool) -> int:
    ramp, shade, text_ramp, text_shade, _ = _BIN_STYLES[kind]
    rng = np.random.default_rng(49)
    c = Canvas()
    if kind == "wood":
        grain = np.sin(c.u * 0.9 + noise(rng, 4) * 2) * 0.35  # faint vertical streaks
        c.paint(c.rect(0, 64, 0, 64), ramp, shade + grain)
    elif kind == "chrome":
        c.paint(c.rect(0, 64, 0, 64), ramp, shade + (noise(rng, 64)[:1, :] - 0.5) * 1.5)
    else:
        c.paint(c.rect(0, 64, 0, 64), ramp, shade)
    c.paint(c.rect(0, 4, 0, 64), ramp, shade + 2.0)  # the rim, catching the light
    c.paint(c.rect(4, 5, 0, 64), ramp, shade - 1.5)
    c.paint(c.rect(0, 64, 0, 2) | c.rect(0, 64, 62, 64), ramp, shade - 1.0)  # its corners
    c.paint(c.rect(59, 64, 0, 64), ramp, shade - 2.0)  # the foot, in shadow
    if lettered:
        word = "RUBBISH"
        c.text(word, 24, (64 - c.text_width(word, 2)) // 2, text_ramp, text_shade, scale=2)
    return _texture(c)


def bin_top(kind: str) -> int:
    """From above: the rim round a black hole, a screwed-up sheet of paper in
    it; or, for a flap bin, a lid with a black slot across its swing flap."""
    ramp, shade, _, _, flap = _BIN_STYLES[kind]
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), ramp, shade + 1.5)
    if flap:
        c.paint(c.rect(18, 46, 8, 56), ramp, shade - 1.0)  # the flap
        c.paint(c.rect(18, 22, 8, 56), GREY, 0.0)  # the slot as it swings
        c.paint(c.rect(46, 47, 8, 56), ramp, shade + 3.0)
    else:
        c.paint(c.rect(6, 58, 6, 58), GREY, 0.0)  # the hole
        c.paint(c.ellipse(38, 24, 7, 9), GREY, 13.0)  # screwed-up paper
        c.paint(c.ellipse(36, 22, 3, 4), GREY, 10.0)
    return _texture(c)


def _bin(kind: str, size: str = "bin") -> tuple[Box, ...]:
    hx, hy, top = BIN_SIZES[size]
    word, plain = bin_side(kind, True), bin_side(kind, False)
    return (Box((-hx, hx), (-hy, hy), (0.0, top), (word, plain, word, plain, bin_top(kind))),)


# --- The clinical waste bin (the Caretaker's charge: shared/dispensers.py) ------
# Bright yellow plastic, a pedal lid; on its front and back a biohazard
# sign (a black trefoil on a paler yellow square) over CLINICAL WASTE.
CLINICAL_LID = 0.025  # the lid's thickness, over the body's top
CLINICAL_LIP = 0.01  # how far the lid stands out over the body


def biohazard(c: Canvas, cv: float, cu: float, r: float, ramp: int, shade: float) -> None:
    """The biohazard trefoil, `r` texels from its middle to a lobe's tip:
    three crescents round a ring, a gap where each meets the middle."""
    sign = np.zeros(c.index.shape, np.bool_)
    for a in (-math.pi / 2, math.pi / 6, 5 * math.pi / 6):  # up, then round
        dv, du = math.sin(a), math.cos(a)
        lobe = c.ellipse(cv + dv * r * 0.45, cu + du * r * 0.45, r * 0.55, r * 0.55)
        bite = c.ellipse(cv + dv * r * 0.62, cu + du * r * 0.62, r * 0.4, r * 0.4)
        sign |= lobe & ~bite
    ring = c.ellipse(cv, cu, r * 0.42, r * 0.42) & ~c.ellipse(cv, cu, r * 0.3, r * 0.3)
    sign |= ring
    sign &= ~c.ellipse(cv, cu, r * 0.16, r * 0.16)  # the hole in the middle
    for a in (math.pi / 2, -math.pi / 6, 7 * math.pi / 6):  # the gaps, between lobes
        dv, du = math.sin(a), math.cos(a)
        gap = c.ellipse(cv + dv * r * 0.3, cu + du * r * 0.3, r * 0.09, r * 0.09)
        sign &= ~gap
    c.paint(sign, ramp, shade)


def clinical_bin_side(signed: bool) -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), OCHRE, 14.0)
    c.paint(c.rect(0, 64, 0, 2) | c.rect(0, 64, 62, 64), OCHRE, 12.5)  # its corners
    c.paint(c.rect(58, 64, 0, 64), OCHRE, 11.0)  # the foot, in shadow
    if signed:  # the label: a black-edged square, the trefoil big on it
        c.paint(c.rect(4, 40, 12, 52), GREY, 0.0)
        c.paint(c.rect(6, 38, 14, 50), OCHRE, 15.0)
        biohazard(c, 22.0, 32.0, 14.0, GREY, 0.0)
        word = "CLINICAL"
        c.text(word, 44, (64 - c.text_width(word, 1)) // 2, GREY, 0.0, scale=1)
        word = "WASTE"
        c.text(word, 51, (64 - c.text_width(word, 1)) // 2, GREY, 0.0, scale=1)
    return _texture(c)


def _bin_clinical() -> tuple[Box, ...]:
    hx, hy, top = BIN_CLINICAL_HALF_X, BIN_CLINICAL_HALF_Y, BIN_CLINICAL_TOP
    signed, plain = clinical_bin_side(True), clinical_bin_side(False)
    body = Box(
        (-hx, hx), (-hy, hy), (0.0, top - CLINICAL_LID), (signed, plain, signed, plain, plain)
    )
    lid_side, lid_top = _plain_texture(OCHRE, 12.5), _plain_texture(OCHRE, 14.5)
    lip = CLINICAL_LIP
    lid = Box(
        (-hx - lip, hx + lip), (-hy - lip, hy + lip), (top - CLINICAL_LID, top),
        (lid_side,) * 4 + (lid_top,),
    )  # fmt: skip
    pedal = Box(
        (hx, hx + 0.03), (-hy * 0.5, hy * 0.5), (0.01, 0.025),
        (_plain_texture(GREY, 3.0),) * 5,
    )  # fmt: skip
    return (body, lid, pedal)
