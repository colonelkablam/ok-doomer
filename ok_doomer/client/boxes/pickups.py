"""Things picked up: a cup of coffee, the ID passes (spinning cards), and
the weapons (the staple gun, the mop, a box of staples), bigger as
pickups than in your hands, and spinning (SPINNING).

Part of the box models (ok_doomer/client/boxes/__init__.py says how
they work)."""

import math
from dataclasses import replace

import numpy as np

from ok_doomer.client.boxes.computers import PC_KEYS, pc_keyboard_top, pc_side
from ok_doomer.client.boxes.core import (
    Box,
    _centred,
    _octagon,
    _plain_texture,
    _texture,
)
from ok_doomer.client.boxes.doors import _PASS_RAMPS
from ok_doomer.client.faces import CAST, draw_portrait
from ok_doomer.client.palette import (
    BLUE,
    BRICK,
    CREAM,
    GREY,
    OCHRE,
    ORANGE,
    STEEL,
    WARM_GREY,
    WOOD,
)
from ok_doomer.client.pixelart import BoolArray, Canvas

# --- A coffee cup (a pickup: +5 coffee) ---------------------------------------------
# A chunky office mug, white with a blue band, full of coffee, its handle out
# to one side, a loop you see through. About 1.9x real size (16 cm across):
# the desk things are ~1.6x, and a pickup should catch the eye.
MUG_SCALE = 1.2  # on the desk things' 1.6x
_MUG_R, _MUG_H = 0.024 * MUG_SCALE, 0.055 * MUG_SCALE  # cells (its inradius), walls


def mug_side() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), CREAM, 14.0)
    c.paint(c.rect(22, 36, 0, 64), BLUE, 8.0)  # the band
    c.paint(c.rect(0, 6, 0, 64), CREAM, 15.0)  # its lit rim
    c.paint(c.rect(56, 64, 0, 64), CREAM, 11.0)  # shadowed foot
    return _texture(c)


def mug_handle_loop(cup_at_right: bool) -> int:
    """The handle seen side on (the faces across it): white, a dark square
    flush against the cup for the gap the fingers go through: a square
    loop, the handle's bar round its other three sides."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), CREAM, 13.0)
    gap = c.rect(18, 46, 28, 64) if cup_at_right else c.rect(18, 46, 0, 36)
    c.paint(gap, GREY, 2.0)
    c.paint(c.rect(0, 5, 0, 64), CREAM, 15.0)  # its lit top
    return _texture(c)


def coffee_top() -> int:
    """Coffee, plain brown (a highlight drawn in it would show four times:
    the octagon's top is four overlapping strips)."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), WOOD, 4.0)
    return _texture(c)


def _coffee_cup() -> tuple[Box, ...]:
    side = mug_side()
    # The rim is the mug's own top (white); the coffee a thin, slightly
    # smaller octagon on it (a rim drawn in one texture came out striped:
    # an octagon's top is four overlapping strips).
    rim = _plain_texture(CREAM, 14.0)
    body = _octagon(_MUG_R, (0.0, _MUG_H), (side, rim))
    coffee = _octagon(_MUG_R * 0.78, (_MUG_H, _MUG_H + 0.0008), (coffee_top(), coffee_top()))
    white = _plain_texture(CREAM, 13.0)
    # The handle: a loop out to one side, a box whose faces across it (front
    # and back) are a square loop (a dark square for the gap).
    k = MUG_SCALE
    handle = Box(
        (-0.006 * k, 0.006 * k),
        (_MUG_R, _MUG_R + 0.018 * k),
        (0.012 * k, _MUG_H - 0.01 * k),
        # Seen from its front the cup's to the right (-y); from the back, left.
        (mug_handle_loop(True), white, mug_handle_loop(False), white, white),
    )
    return (*body, *coffee, handle)


# --- ID passes: a spinning card (pickups) ----------------------------------------------
# A Boomer Industries ID card, ~4.5x real size (as Doom's keys were big)
# and full-bright, hovering over whatever it lies on and slowly turning
# (Renderer turns SPINNING models by the clock): motion says "pick me up".
# Mostly the pass's colour, so it reads across a room; its name on it too.

PASS_HALF_WIDTH, PASS_HEIGHT, PASS_HALF_THICK = 0.045, 0.125, 0.004
PASS_HOVER = 0.04  # walls: its foot above the surface it lies on
PASS_SPIN = 1.8  # radians a second
PASS_BOB = 0.008  # walls: up and down as it turns


def _card(c: Canvas, ramp: int) -> BoolArray:
    """The card's shape: rounded corners (see-through), the clip slot."""
    corners = (
        c.rect(0, 2, 0, 2) | c.rect(0, 2, 62, 64) | c.rect(62, 64, 0, 2) | c.rect(62, 64, 62, 64)
    )
    card = ~corners
    c.paint(card, ramp, 9.0)
    c.paint(card & (c.rect(0, 2, 0, 64) | c.rect(0, 64, 0, 2)), ramp, 11.0)  # lit edges
    return card


def pass_front(colour: str, ramp: int) -> int:
    """BOOMER on a white strip, a big photo (CAST["pass_<colour>"], 40
    texels: two to each of its pixels), name lines and a barcode beside it,
    the colour's name on a dark band at the foot."""
    c = Canvas()
    _card(c, ramp)
    c.paint(c.rect(1, 3, 26, 38), GREY, 2.0)  # the clip slot
    c.paint(c.rect(4, 11, 3, 61), CREAM, 15.0)
    _centred(c, "BOOMER", 5, GREY, 2.0)
    c.paint(c.rect(13, 55, 2, 44), GREY, 2.0)  # the photo's border
    draw_portrait(c, 14, 3, 40, CAST[f"pass_{colour}"], (STEEL, 12.0))
    for v0 in (15, 20, 25):  # name, department, number
        c.paint(c.rect(v0, v0 + 2, 47, 61), CREAM, 15.0)
    c.paint(c.rect(30, 55, 47, 61), CREAM, 15.0)
    c.paint(c.rect(31, 54, 48, 60) & np.isin(c.v % 5, (0, 2, 3)), GREY, 1.0)  # a barcode
    c.paint(c.rect(56, 63, 2, 62), ramp, 4.0)
    _centred(c, colour.upper(), 57, CREAM, 15.0)
    return _texture(c)


def pass_back(ramp: int) -> int:
    """The magnetic stripe, a line of small print."""
    c = Canvas()
    _card(c, ramp)
    c.paint(c.rect(10, 20, 0, 64), GREY, 1.0)
    for v0 in (30, 34, 38):
        c.paint(c.rect(v0, v0 + 1, 8, 56), ramp, 6.0)
    return _texture(c)


def pass_edge(ramp: int) -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), ramp, 6.0)
    return _texture(c)


def _pass(colour: str, ramp: int) -> tuple[Box, ...]:
    edge = pass_edge(ramp)
    faces = (pass_front(colour, ramp), edge, pass_back(ramp), edge, edge)
    t, w = PASS_HALF_THICK, PASS_HALF_WIDTH
    return (Box((-t, t), (-w, w), (PASS_HOVER, PASS_HOVER + PASS_HEIGHT), faces, glow=True),)


# Box models the renderer turns by the clock: name -> (radians a second, bob).
SPINNING: dict[str, tuple[float, float]] = {
    f"pass_{colour}": (PASS_SPIN, PASS_BOB) for colour in _PASS_RAMPS
}
PASS_MODELS = {f"pass_{colour}": _pass(colour, ramp) for colour, ramp in _PASS_RAMPS.items()}


# --- A temp's contract: lives for the team ----------------------------------------------
# A sheet on a clipboard, upright and spinning like the passes, bigger:
# TEMP in red across the top, small print, a signature and a stamp.


def contract_front() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), WOOD, 7.0)  # the board
    c.paint(c.rect(6, 61, 4, 60), CREAM, 15.0)
    c.paint(c.rect(2, 9, 22, 42), STEEL, 11.0)  # the clip
    c.text("TEMP", 13, 17, BRICK, 10.0, scale=2, scale_u=2)
    for v0 in (30, 35, 40):
        c.paint(c.rect(v0, v0 + 2, 9, 55), GREY, 7.0)
    c.paint(c.rect(53, 55, 9, 32), BLUE, 6.0)  # signed
    c.paint(c.ellipse(51, 46, 7, 9), BRICK, 9.0)  # and stamped
    return _texture(c)


def _contract() -> tuple[Box, ...]:
    edge = _plain_texture(WOOD, 6.0)
    front = contract_front()
    faces = (front, edge, front, edge, edge)  # both sides: it's never a plain board
    return (Box((-0.005, 0.005), (-0.065, 0.065), (PASS_HOVER, 0.2), faces, glow=True),)


CONTRACT_MODEL = _contract()
SPINNING["contract"] = (PASS_SPIN, PASS_BOB)


# --- Weapons: the staple gun, the mop, a box of staples (pickups) ------------------
# Pickups spin (SPINNING) like the passes: motion says "pick me up". The
# same models, drawn once from behind at start-up, are the weapon in your
# hands (client/viewmodel.py). Built ~2x real size so they read across a
# room, as the desk things are.


def _chrome(c: Canvas, where: BoolArray, base: float = 9.0) -> None:
    """Polished chrome: what it reflects, as bands across it (a bright sky
    above, a dark horizon line, the lighter floor below) and a diagonal
    glint. High contrast is what reads as chrome in a few shades."""
    t = c.v / 63.0
    shade = (
        base
        + 5.0 * np.exp(-(((t - 0.18) / 0.1) ** 2))
        - 5.0 * np.exp(-(((t - 0.45) / 0.07) ** 2))
        + 2.5 * np.exp(-(((t - 0.75) / 0.1) ** 2))
    )
    shade = shade + np.where(np.abs(c.u - 0.7 * c.v - 14) < 3, 3.0, 0.0)
    c.paint(where, GREY, np.clip(shade, 1.0, 15.0))


def _rivet(c: Canvas, v: float, u: float) -> None:
    c.paint(c.ellipse(v, u, 3.2, 3.2), GREY, 4.0)
    c.paint(c.ellipse(v - 0.8, u - 0.8, 1.6, 1.6), GREY, 12.0)


# The staple gun: a hand tacker (as the Arrow T-50, the Swingline 101), in
# chrome, no maker's name. Real ~20 x 13 x 3.5 cm (lever up), built ~2.2x.
# A flat body: a tall nose block at the front (the staples come out of
# its foot), the frame behind it with a grip slot through it, a steel
# track along the bottom (the staples' magazine), and the lever pivoting
# at the nose and sloping up to the back: boxes are square to the model,
# so the slope is steps. Pressed (firing), the lever's down on the frame.
GUN_LENGTH = 0.165  # cells, along x; the nose at +x
GUN_HALF = 0.014  # cells: half its thickness (y)
_GUN_BACK, _GUN_NOSE = -GUN_LENGTH / 2, GUN_LENGTH / 2
_GUN_TRACK = 0.012  # walls: the track's height
_GUN_BLOCK = (0.028, 0.078)  # x from, z top: the nose block
_GUN_FRAME_TOP = 0.068  # walls
# The lever: one straight bar lying along the top, from its pivot on the
# nose block back past the frame's end, a black rubber grip; pressed
# (firing), it's squeezed down onto the frame. (x from, x to), (z bottom,
# z top), up and pressed.
_LEVER_X = (-0.097, 0.06)
_LEVER_UP = (0.08, 0.096)
_LEVER_DOWN = (0.072, 0.088)


def _red(c: Canvas, where: BoolArray, base: float = 9.0) -> None:
    """Red enamel, moulded: a lit top edge, shadowed lower down."""
    t = c.v / 63.0
    shade = base + 2.5 * np.exp(-(((t - 0.08) / 0.08) ** 2)) - 1.5 * t
    c.paint(where, BRICK, np.clip(shade, 1.0, 15.0))


def gun_block_side(nose_at_right: bool) -> int:
    """The nose block's side: red, a moulded panel, the lever's pivot near
    the top."""
    c = Canvas()
    _red(c, c.rect(0, 64, 0, 64))
    c.paint(c.rect(10, 56, 10, 54) & ~c.rect(12, 54, 12, 52), BRICK, 6.0)  # the panel's edge
    nose = 63 if nose_at_right else 0
    _rivet(c, 8, abs(nose - 44))
    c.paint(c.rect(0, 64, 0, 2) | c.rect(0, 64, 62, 64), BRICK, 4.0)  # its corners
    return _texture(c)


def gun_frame_side(nose_at_right: bool, filled: bool = False) -> int:
    """The frame's side: red, the grip slot through it (see-through), its
    moulded lip in shadow. `filled`: the slot dark, not a hole (held: seen
    from your eye almost edge-on, a hole sampled to a see-through checker
    of red and what's behind; the user, 22 Dec 2026)."""
    c = Canvas()
    slot = c.rect(24, 46, 14, 50) | c.ellipse(35, 14, 11, 8) | c.ellipse(35, 50, 11, 8)
    if nose_at_right:
        slot = slot[:, ::-1]
    _red(c, ~slot)
    if filled:
        c.paint(slot, BRICK, 2.0)  # the slot's inside, in shadow
    rim = ~slot & (np.roll(slot, 2, axis=0) | np.roll(slot, -2, axis=0))
    c.paint(rim, BRICK, 5.0)  # the slot's lip, in shadow
    return _texture(c)


def gun_front() -> int:
    """The nose: red, the slot the staples come out of at its foot."""
    c = Canvas()
    _red(c, c.rect(0, 64, 0, 64))
    c.paint(c.rect(56, 62, 10, 54), GREY, 1.0)
    return _texture(c)


def gun_lever_top() -> int:
    """The tops of the red body: red, lit."""
    c = Canvas()
    _red(c, c.rect(0, 64, 0, 64), 11.0)
    return _texture(c)


def gun_grip(across: bool) -> int:
    """The lever's black rubber grip: ribs across it (`across`: on its
    top and ends) or along it (its sides)."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 2.5)
    ribs = (c.v % 8 < 3) if across else (c.u % 8 < 3)
    c.paint(ribs & c.rect(6, 58, 6, 58), GREY, 4.5)
    c.paint(c.rect(0, 3, 0, 64), GREY, 5.0)  # a lit edge
    return _texture(c)


def _staple_gun(pressed: bool = False, held: bool = False) -> tuple[Box, ...]:
    """`held`: in your hands (client/viewmodel.py), its grip slot filled in
    (gun_frame_side)."""
    chrome = gun_front()  # (red now: the front and back of the body)
    lever_top, track = gun_lever_top(), _plain_texture(STEEL, 8.0)
    block_x, block_top = _GUN_BLOCK
    w = (-GUN_HALF, GUN_HALF)
    block = Box(
        (block_x, _GUN_NOSE),
        w,
        (_GUN_TRACK, block_top),
        (chrome, gun_block_side(True), chrome, gun_block_side(False), lever_top),
    )
    frame = Box(
        (_GUN_BACK + 0.008, block_x),
        (-GUN_HALF * 0.85, GUN_HALF * 0.85),
        (_GUN_TRACK, _GUN_FRAME_TOP),
        (chrome, gun_frame_side(True, held), chrome, gun_frame_side(False, held), lever_top),
    )
    base = Box(
        (_GUN_BACK, _GUN_NOSE), (-GUN_HALF * 0.9, GUN_HALF * 0.9), (0.0, _GUN_TRACK), (track,) * 5
    )
    lw = (-GUN_HALF * 0.75, GUN_HALF * 0.75)
    side, top = gun_grip(False), gun_grip(True)
    lever = Box(_LEVER_X, lw, _LEVER_DOWN if pressed else _LEVER_UP, (top, side, top, side, top))
    return (base, frame, block, lever)


# The mop: a caretaker's string mop, upright: a varnished wooden handle, a
# steel clamp, a head of off-white cotton strings, a bit grubby, hanging
# (three see-through cards of strands, crossed, as the fern's fronds).
# Real ~1.4 m; built ~1.1x long, its head and handle ~2x thick.
MOP_HEAD = (0.0, 0.2)  # walls: the strings' ends, their tops (under the clamp)
MOP_CLAMP = (0.19, 0.23)
MOP_TOP = 0.62  # walls: the handle's end
_MOP_HANDLE_HALF = 0.011  # cells
_MOP_HEAD_HALF = 0.08


def mop_strands(seed: int) -> int:
    """Strings hanging from the clamp, fanning out a little, ends ragged;
    off-white, greyer towards the ends (the dirty end), gaps between."""
    rng = np.random.default_rng(seed)
    c = Canvas()
    for k in range(26):
        top_u = 18 + k * 26 / 25 + rng.uniform(-0.5, 0.5)
        end_u = 2 + k * 58 / 25 + rng.uniform(-1.5, 1.5)
        end_v = 52 + rng.uniform(0, 12)
        shade = rng.uniform(10.0, 13.5)
        for v in range(int(end_v)):
            u = top_u + (end_u - top_u) * (v / 63) ** 1.4 + 0.8 * math.sin(v * 0.3 + k)
            dirt = v > 40 and rng.uniform() < (v - 40) / 30
            ramp, sh = (WARM_GREY, shade - 3.0) if dirt else (CREAM, shade - v * 0.04)
            c.paint(c.rect(v, v + 1, int(u), int(u) + 3), ramp, sh)
    c.paint(c.rect(0, 6, 16, 48), CREAM, 9.0)  # bound under the clamp
    return _texture(c)


def mop_handle() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), WOOD, 9.0)
    c.paint(c.rect(0, 64, 20, 30), WOOD, 11.5)  # varnish catching the light
    c.paint(c.rect(0, 64, 48, 64), WOOD, 7.0)
    return _texture(c)


def mop_clamp() -> int:
    c = Canvas()
    _chrome(c, c.rect(0, 64, 0, 64), 7.0)
    _rivet(c, 32, 32)  # the wing nut that tightens it
    return _texture(c)


def _mop() -> tuple[Box, ...]:
    edge = _texture(Canvas())  # see-through
    r = (-_MOP_HEAD_HALF, _MOP_HEAD_HALF)
    strands = tuple(
        Box((-0.003, 0.003), r, MOP_HEAD, (tex, edge, tex, edge, edge), turn=turn)
        for turn, tex in zip(
            (0.0, math.pi / 4, math.pi / 2, 3 * math.pi / 4),
            (mop_strands(71), mop_strands(72), mop_strands(73), mop_strands(74)),
            strict=True,
        )
    )
    clamp_tex = mop_clamp()
    clamp = Box((-0.028, 0.028), (-0.028, 0.028), MOP_CLAMP, (clamp_tex,) * 5)
    h = (-_MOP_HANDLE_HALF, _MOP_HANDLE_HALF)
    wood = mop_handle()
    handle = Box(h, h, (MOP_CLAMP[1], MOP_TOP), (wood,) * 4 + (_plain_texture(WOOD, 6.0),))
    return (*strands, clamp, handle)


# The IT Guy's keyboard: the boss's PC's long, heavy keyboard (its key
# top, its case), pulled off a desk, a stub of its coiled cable trailing
# from the back. Lying flat, keys up; model +x is the typist's side. As a
# pickup it stands on its edge, keys out, to be seen (KEYBOARD_ON_SHOW).
def _keyboard() -> tuple[Box, ...]:
    kd, kw, kh = PC_KEYS
    side = pc_side(vents=False)
    case = Box((-kd / 2, kd / 2), (-kw / 2, kw / 2), (0.0, kh), (side,) * 4 + (pc_keyboard_top(),))
    cable = Box(
        (-kd / 2 - 0.07, -kd / 2), (-0.005, 0.005), (0.008, 0.018), (_plain_texture(GREY, 3.0),) * 5
    )
    return (case, cable)


def _keyboard_on_show() -> tuple[Box, ...]:
    """Upright on its long edge, keys facing +x, as an exhibit stands: the
    key top on its front face, the case's sides round it."""
    kd, kw, kh = PC_KEYS
    side = pc_side(vents=False)
    return (
        Box((-kh / 2, kh / 2), (-kw / 2, kw / 2), (0.0, kd), (pc_keyboard_top(),) + (side,) * 4),
    )


# A box of staples (ammo): a maroon card box, a yellow oval with a staple
# drawn in it, STAPLES across the top; no maker's name. ~3x real size,
# lying flat; it doesn't spin (it's not a weapon).
STAPLES_BOX = (0.045, 0.055, 0.03)  # half depth (x), half width (y), height (walls)
MAROON = (BRICK, 4.0)


def staples_top() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), *MAROON)
    c.text("STAPLES", 6, 4, OCHRE, 13.0, scale=2, scale_u=2)
    oval = c.ellipse(41, 32, 16, 26)
    c.paint(oval, OCHRE, 12.0)
    staple = c.rect(32, 35, 20, 44) | c.rect(32, 52, 20, 23) | c.rect(32, 52, 41, 44)
    c.paint(staple, GREY, 4.0)
    c.paint(c.rect(0, 64, 0, 2) | c.rect(0, 64, 62, 64), BRICK, 2.5)  # its edges
    return _texture(c)


def staples_side() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), *MAROON)
    c.paint(c.rect(22, 34, 0, 64), OCHRE, 12.0)  # a yellow band
    c.paint(c.rect(0, 3, 0, 64), BRICK, 6.0)  # the lid's edge
    return _texture(c)


def _staples() -> tuple[Box, ...]:
    hx, hy, top = STAPLES_BOX
    side = staples_side()
    return (Box((-hx, hx), (-hy, hy), (0.0, top), (side, side, side, side, staples_top())),)


# The nail gun: the Caretaker's, after the user's picture (25 Dec 2026) of
# a cordless orange one, no maker's name: a fat barrel over a lower housing,
# a collar round its back end, a black label on each; an orange handle
# leaning back from under it, a black trigger; at the front a tall black
# magazine with a steel strip, its foot joined to the handle's by a bar.
# Model +x is the way it fires. Real ~30 cm long, built ~1.8x. `fired`: a
# flash off its nose, big enough to see over the barrel in your hands.
NAIL_GRIP = ((-0.026, 0.004), 0.013, (0.015, 0.058))  # x, half width, z: where it's held


def _orange(c: Canvas, base: float = 11.5) -> None:
    """Moulded orange plastic: lit along its top, darker below."""
    c.paint(c.rect(0, 64, 0, 64), ORANGE, np.clip(base + 1.5 - 4.0 * c.v / 63.0, 1.0, 15.0))


def nail_label(lines: tuple[int, ...]) -> int:
    """The body's side: orange, a black label on it, rows of small print."""
    c = Canvas()
    _orange(c)
    c.paint(c.rect(16, 50, 14, 50), GREY, 1.5)
    for k, v in enumerate(lines):
        c.paint(c.rect(v, v + 4, 18, 46 - 5 * (k % 2)), CREAM, 12.0)
    return _texture(c)


def nail_back() -> int:
    """What you see from behind: the end cap, moulded, a screw a corner."""
    c = Canvas()
    _orange(c, 10.0)
    c.paint(c.rect(10, 54, 10, 54) & ~c.rect(13, 51, 13, 51), ORANGE, 5.0)
    for v in (6, 57):
        for u in (6, 57):
            c.paint(c.ellipse(v, u, 3.5, 3.5), GREY, 2.5)
    return _texture(c)


def nail_magazine_side() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 2.0)
    c.paint(c.rect(0, 64, 28, 34), GREY, 5.0)  # the slot the nails run up
    for v in (46, 56):
        _rivet(c, v, 14)
    return _texture(c)


def _nail_gun(fired: bool = False) -> tuple[Box, ...]:
    back, plain = nail_back(), _plain_texture(ORANGE, 9.5)
    lit, steel, black = (_plain_texture(*c) for c in ((ORANGE, 13.0), (STEEL, 11.0), (GREY, 2.0)))
    barrel, housing = nail_label((28,)), nail_label((21, 30, 39))
    handle = (plain, plain, _plain_texture(ORANGE, 8.0), plain, lit)
    magazine = nail_magazine_side()

    def part(x: tuple[float, float], half: float, z: tuple[float, float], *faces: int) -> Box:
        f = faces if len(faces) == 5 else faces * 5
        return Box(x, (-half, half), z, (f[0], f[1], f[2], f[3], f[4]))

    hot, core = _plain_texture(OCHRE, 15.0), _plain_texture(CREAM, 15.0)
    flash = (
        (
            part((0.1, 0.12), 0.03, (0.095, 0.14), hot),
            part((0.1, 0.13), 0.013, (0.08, 0.162), core),
        )
        if fired
        else ()
    )
    return (
        part((-0.06, 0.055), 0.021, (0.088, 0.13), plain, barrel, back, barrel, lit),
        part((-0.078, -0.06), 0.024, (0.082, 0.133), plain, plain, back, plain, lit),  # collar
        part((-0.066, 0.055), 0.016, (0.056, 0.088), plain, housing, back, housing, lit),
        part((-0.024, 0.004), 0.012, (0.015, 0.056), *handle),  # the handle, leaning back
        part((-0.034, -0.006), 0.012, (-0.028, 0.015), *handle),
        part((-0.042, 0.088), 0.012, (-0.046, -0.028), *handle),  # the bar along its foot
        part((0.004, 0.011), 0.005, (0.036, 0.056), black),  # the trigger
        part((0.055, 0.061), 0.008, (-0.028, 0.09), steel),
        part((0.061, 0.088), 0.009, (-0.028, 0.096), black, magazine, black, magazine, black),
        part((0.055, 0.1), 0.008, (0.096, 0.108), black),  # the nose
        *flash,
    )


# The disk drive: the IT Guy's, after the user's picture (25 Dec 2026) of
# an external 3.5-inch drive of the time, no maker's name: a plain cream
# box, deeper than it's wide, its lid bare but for a comb of vent slats
# across the back; a seam, then the front (model +x): a slot with a notch
# in its middle to pinch the disk by, an eject button low on the right.
# No cable (27 Dec 2026), no grip and no hands on it (the user).
# `fired`: the next disk's edge showing in the slot. Real ~19 cm deep,
# built ~1.8x.
DRIVE_CASE = ((-0.095, 0.095), 0.05, (0.06, 0.106))  # x, half width, z


def drive_front(loaded: bool) -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), CREAM, 11.5)
    c.paint(c.rect(12, 20, 7, 57), CREAM, 8.5)  # the bezel, stepping in to the slot
    c.paint(c.rect(18, 26, 7, 57) | c.rect(12, 38, 24, 40), GREY, 1.0)
    if loaded:
        c.paint(c.rect(20, 25, 9, 55), BLUE, 9.0)
    c.paint(c.rect(42, 52, 42, 54), CREAM, 14.0)  # the eject button
    c.paint(c.rect(52, 54, 42, 54), CREAM, 5.0)
    c.paint(c.rect(56, 58, 0, 64), CREAM, 7.0)  # where lid and base meet
    return _texture(c)


def drive_top() -> int:
    """v from its back (0) to its front."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), CREAM, 12.5)
    c.paint(c.rect(0, 13, 0, 64) & (c.u % 4 < 2), CREAM, 5.0)  # the slats
    c.paint(c.rect(13, 14, 0, 64), CREAM, 14.0)
    c.paint(c.rect(49, 52, 0, 64), CREAM, 8.0)  # the front's seam
    return _texture(c)


def drive_side(front_at_right: bool) -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), CREAM, np.clip(10.5 - 2.0 * c.v / 63.0, 1.0, 15.0))
    seam = 50 if front_at_right else 13
    c.paint(c.rect(0, 64, seam - 1, seam + 2), CREAM, 6.5)
    c.paint(c.rect(52, 54, 0, 64), CREAM, 5.5)
    return _texture(c)


def drive_back() -> int:
    """What you see from behind: the slats coming over the edge, the socket."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), CREAM, 9.5)
    c.paint(c.rect(0, 26, 0, 64) & (c.u % 4 < 2), CREAM, 4.0)
    c.paint(c.rect(38, 54, 36, 52), GREY, 2.5)
    c.paint(c.rect(56, 58, 0, 64), CREAM, 6.0)
    return _texture(c)


def _disk_drive(fired: bool = False) -> tuple[Box, ...]:
    x, half, z = DRIVE_CASE
    faces = (drive_front(fired), drive_side(True), drive_back(), drive_side(False), drive_top())
    return (Box(x, (-half, half), z, faces),)


# Their ammo, as the staples': card boxes ~3x real size, lying flat.
NAILS_BOX = (0.05, 0.05, 0.045)
FLOPPIES_BOX = (0.035, 0.055, 0.06)


def nails_top() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), ORANGE, 11.0)
    c.text("NAILS", 6, 12, GREY, 1.0, scale=2, scale_u=2)
    for u in (14, 26, 38, 50):  # nails drawn on it: a head, a shank, a point
        c.paint(c.rect(26, 30, u - 4, u + 5), GREY, 2.0)
        c.paint(c.rect(30, 52, u - 1, u + 2), GREY, 2.0)
        c.paint(c.rect(52, 56, u, u + 1), GREY, 2.0)
    c.paint(c.rect(0, 64, 0, 2) | c.rect(0, 64, 62, 64), ORANGE, 6.0)
    return _texture(c)


def nails_side() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), ORANGE, 9.0)
    c.paint(c.rect(24, 44, 0, 64), GREY, 2.5)  # a black band
    c.paint(c.rect(0, 3, 0, 64), ORANGE, 13.0)  # the lid's edge
    return _texture(c)


def floppies_front() -> int:
    """A box of ten disks on end: blue, DISKS, a disk drawn under it."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), BLUE, 8.0)
    c.text("DISKS", 5, 12, CREAM, 15.0, scale=2, scale_u=2)
    c.paint(c.rect(22, 58, 14, 50), GREY, 1.5)
    c.paint(c.rect(22, 34, 22, 42), STEEL, 13.0)  # its shutter
    c.paint(c.rect(24, 32, 35, 39), GREY, 2.0)
    c.paint(c.rect(40, 58, 19, 45), CREAM, 14.0)  # its label
    return _texture(c)


def _ammo_box(size: tuple[float, float, float], front: int, side: int, top: int) -> tuple[Box, ...]:
    hx, hy, tall = size
    return (Box((-hx, hx), (-hy, hy), (0.0, tall), (front, side, front, side, top)),)


WEAPON_HOVER = 0.05  # walls: a weapon pickup's foot above the floor
WEAPON_SPIN = 1.6  # radians a second
WEAPON_BOB = 0.01  # walls


def _pickup(boxes: tuple[Box, ...], scale: float, hover: float = WEAPON_HOVER) -> tuple[Box, ...]:
    """A pickup's model: bigger than in your hands, so it reads across a
    room (as Doom's were), lifted `hover` off what it lies on."""

    def grown(span: tuple[float, float], lift: float = 0.0) -> tuple[float, float]:
        return span[0] * scale + lift, span[1] * scale + lift

    return tuple(replace(b, x=grown(b.x), y=grown(b.y), z=grown(b.z, hover)) for b in boxes)


# In your hands, as they are; lying about to be picked up, bigger, hovering.
STAPLE_GUN = _staple_gun(held=True)
MOP = _mop()
KEYBOARD = _keyboard()
NAIL_GUN = _nail_gun()
DISK_DRIVE = _disk_drive()
WEAPON_MODELS: dict[str, tuple[Box, ...]] = {
    "staple_gun": _pickup(_staple_gun(), 1.7),  # its grip slot a hole
    "mop": _pickup(MOP, 1.3),
    "keyboard": _pickup(_keyboard_on_show(), 1.3, hover=0.22),
    "staples": _pickup(_staples(), 1.6, hover=0.0),
    "nail_gun": _pickup(NAIL_GUN, 1.6, hover=0.09),
    "nails": _pickup(_ammo_box(NAILS_BOX, nails_side(), nails_side(), nails_top()), 1.5, 0.0),
    "disk_drive": _pickup(DISK_DRIVE, 1.6, hover=0.11),
    "floppies": _pickup(
        _ammo_box(
            FLOPPIES_BOX, floppies_front(), _plain_texture(BLUE, 7.0), _plain_texture(CREAM, 12.0)
        ),
        1.5,
        0.0,
    ),
}
# In your hands (client/viewmodel.py): the staple gun firing, lever down.
STAPLE_GUN_PRESSED = _staple_gun(pressed=True, held=True)
NAIL_GUN_FIRED = _nail_gun(fired=True)
DISK_DRIVE_FIRED = _disk_drive(fired=True)
SPINNING.update(
    {
        name: (WEAPON_SPIN, WEAPON_BOB)
        for name in ("staple_gun", "mop", "keyboard", "nail_gun", "disk_drive")
    }
)
