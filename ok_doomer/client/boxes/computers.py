"""Computers and the phone on a desk: the Apple Macintosh SE/30 (1989), the
boss's late-80s PC with its green screen, and a 1980s desk phone.

Part of the box models (ok_doomer/client/boxes/__init__.py says how
they work)."""

import numpy as np

from ok_doomer.client.boxes.core import Box, _texture
from ok_doomer.client.palette import (
    BLUE,
    BRICK,
    CREAM,
    GREEN,
    GREY,
    OCHRE,
    ORANGE,
    PURPLE,
    WARM_GREY,
    WOOD,
)
from ok_doomer.client.pixelart import Canvas

# --- Apple Macintosh SE/30 (1989): platinum all-in-one, 9" mono screen --------------
# Real size 24.4 x 27.4 x 34.5 cm (w x d x h); built ~1.6x, as furniture
# widths are exaggerated so it reads at a distance.

PLATINUM = WARM_GREY
_MAC_W, _MAC_D, _MAC_H = 0.145, 0.162, 0.204
_KEYS_W, _KEYS_D, _KEYS_H = 0.2, 0.077, 0.018
_MOUSE_W, _MOUSE_D, _MOUSE_H = 0.033, 0.056, 0.014


def _platinum(shade: float = 12.0) -> Canvas:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), PLATINUM, shade)
    c.paint(c.rect(0, 1, 0, 64), PLATINUM, shade + 1.5)  # top edge catches the light
    c.paint(c.rect(0, 64, 0, 1) | c.rect(0, 64, 63, 64), PLATINUM, shade - 1.5)  # corners
    return c


def _foot(c: Canvas) -> None:
    """The recessed plinth all round the bottom."""
    c.paint(c.rect(57, 64, 0, 64), PLATINUM, 8.0)
    c.paint(c.rect(57, 58, 0, 64), PLATINUM, 6.0)


def mac_front() -> int:
    c = _platinum(13.0)
    c.paint(c.rect(4, 34, 6, 58), PLATINUM, 9.0)  # screen bezel, recessed
    c.paint(c.rect(5, 33, 7, 57), PLATINUM, 7.0)
    # The screen itself is a box of its own (mac_screen), just proud of this:
    # behind it, dark glass.
    c.paint(c.rect(6, 31, 9, 55), GREY, 2.0)
    # Floppy drive slot, right of centre.
    c.paint(c.rect(40, 44, 33, 53), PLATINUM, 10.0)
    c.paint(c.rect(41, 43, 34, 52), GREY, 1.0)
    # Six-colour Apple logo and the model name, bottom left.
    for i, ramp in enumerate((GREEN, OCHRE, ORANGE, BRICK, PURPLE, BLUE)):
        width = (3, 4, 4, 4, 4, 3)[i]
        c.paint(c.rect(46 + i, 47 + i, 9, 9 + width), ramp, 11.0)
    c.paint(c.rect(45, 46, 11, 12), GREEN, 9.0)  # leaf
    c.paint(c.rect(49, 50, 16, 34), PLATINUM, 8.0)  # "Macintosh SE/30"
    _foot(c)
    return _texture(c)


_MAC_SCREEN_UV = (6, 31, 9, 55)  # v0, v1, u0, u1: the screen on the front texture


def mac_screen() -> int:
    """The screen, powered: a System 6 desktop. Grey desktop, white menu bar,
    a window with a striped title bar and lines of text, the hard disk icon."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 9.0)
    c.paint(c.rect(0, 6, 0, 64), GREY, 14.0)  # menu bar
    c.paint(c.rect(6, 8, 0, 64), GREY, 1.0)
    for u0, u1 in ((3, 6), (10, 17), (21, 27), (31, 38)):  # menu titles
        c.paint(c.rect(2, 4, u0, u1), GREY, 2.0)
    c.paint(c.rect(13, 56, 6, 50), GREY, 1.0)  # window frame
    c.paint(c.rect(15, 54, 8, 48), GREY, 14.0)
    c.paint(c.rect(15, 20, 8, 48), GREY, 5.0)  # striped title bar
    for v0, length in ((25, 28), (32, 36), (39, 20), (46, 30)):  # text
        c.paint(c.rect(v0, v0 + 2, 11, 11 + length), GREY, 3.0)
    c.paint(c.rect(12, 22, 53, 61), GREY, 14.0)  # hard disk icon
    c.paint(c.rect(17, 19, 54, 60), GREY, 2.0)
    return _texture(c)


def blank_screen() -> int:
    """A screen with no power: dark glass, a faint reflection across it."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 2.0)
    c.paint(c.rect(0, 64, 0, 64) & (np.abs(c.u - c.v - 10) < 4), GREY, 3.0)
    return _texture(c)


_BLANK_SCREEN = blank_screen()


def mac_side(vents_at_left: bool) -> int:
    """A side panel; the vents are towards the back (left on the right-hand
    side, as seen from outside)."""
    c = _platinum(11.0)
    u0, u1 = (6, 30) if vents_at_left else (34, 58)
    for v0 in range(5, 26, 3):
        c.paint(c.rect(v0, v0 + 1, u0, u1), PLATINUM, 6.0)
    _foot(c)
    return _texture(c)


def mac_back() -> int:
    c = _platinum(11.0)
    for v0 in range(4, 25, 3):  # vents
        c.paint(c.rect(v0, v0 + 1, 8, 56), PLATINUM, 6.0)
    c.paint(c.rect(30, 39, 7, 15), GREY, 2.0)  # power socket
    c.paint(c.rect(31, 36, 18, 21), GREY, 3.0)  # power switch
    for u0, width in ((8, 10), (22, 4), (30, 4), (40, 6), (50, 6)):  # SCSI, ADB, serial
        c.paint(c.rect(44, 49, u0, u0 + width), GREY, 3.0)
    _foot(c)
    return _texture(c)


def mac_top() -> int:
    c = _platinum(13.0)
    c.paint(c.rect(5, 12, 12, 52), PLATINUM, 7.0)  # carry handle recess, at the back
    c.paint(c.rect(11, 12, 12, 52), PLATINUM, 14.0)
    for v0 in range(20, 40, 3):  # vents
        c.paint(c.rect(v0, v0 + 1, 14, 50), PLATINUM, 8.0)
    return _texture(c)


def keyboard_top() -> int:
    """Apple Keyboard (M0116): rows of grey keys in a platinum case. The
    texture is stretched over a shallow box (wide, not deep), so its rows
    are tall in texels."""
    c = _platinum(12.0)
    keys = PLATINUM
    rows = ((6, 15), (16, 25), (26, 35), (36, 45), (46, 56))
    for r, (v0, v1) in enumerate(rows):
        if r == 4:  # bottom row: modifiers and a long space bar
            spans = [(4, 10), (11, 17), (18, 46), (47, 53), (54, 60)]
        else:
            offset = (0, 2, 3, 5)[r]
            spans = [(u, u + 3) for u in range(4 + offset, 59, 4)]
        for u0, u1 in spans:
            c.paint(c.rect(v0, v1, u0, u1), keys, 9.0)
            c.paint(c.rect(v0, v0 + 2, u0, u1), keys, 11.0)  # lit key tops
    return _texture(c)


def mouse_top() -> int:
    """Apple Desktop Bus mouse, seen from above: the button at the far end."""
    c = _platinum(13.0)
    c.paint(c.rect(0, 24, 0, 64), PLATINUM, 11.0)  # the button
    c.paint(c.rect(24, 27, 0, 64), PLATINUM, 6.0)  # its seam
    return _texture(c)


def plain(shade: float) -> int:
    c = _platinum(shade)
    c.paint(c.rect(56, 64, 0, 64), PLATINUM, shade - 3.0)  # underside shadow
    return _texture(c)


def _mac_se30() -> tuple[Box, ...]:
    front, back, top = mac_front(), mac_back(), mac_top()
    mac = Box(
        (-_MAC_D / 2, _MAC_D / 2),
        (-_MAC_W / 2, _MAC_W / 2),
        (0.0, _MAC_H),
        (front, mac_side(vents_at_left=True), back, mac_side(vents_at_left=False), top),
    )
    # The screen: lit (full brightness) with power, blank glass without.
    v0, v1, u0, u1 = _MAC_SCREEN_UV
    half = _MAC_W / 2
    edge = (plain(9.0),) * 4
    screen = Box(
        (_MAC_D / 2, _MAC_D / 2 + 0.002),
        (half - u1 / 64 * _MAC_W, half - u0 / 64 * _MAC_W),
        (_MAC_H * (1 - v1 / 64), _MAC_H * (1 - v0 / 64)),
        (mac_screen(), *edge),
        glow=True,
        mains=True,
        off_faces=(_BLANK_SCREEN, *edge),
    )
    case = plain(11.0)
    gap = 0.02
    k0 = _MAC_D / 2 + gap
    keyboard = Box(
        (k0, k0 + _KEYS_D),
        (-_KEYS_W / 2, _KEYS_W / 2),
        (0.0, _KEYS_H),
        (case, case, case, case, keyboard_top()),
    )
    # The mouse to the right of the keyboard (the sitter's right: -y, as they
    # face the screen, looking along -x).
    m1 = -_KEYS_W / 2 - gap
    mouse = Box(
        (k0, k0 + _MOUSE_D),
        (m1 - _MOUSE_W, m1),
        (0.0, _MOUSE_H),
        (case, case, case, case, mouse_top()),
    )
    return mac, screen, keyboard, mouse


# --- Late-80s business PC (the boss's): green screen on a flat system unit -----------
# Generic (no maker's badge), in the pearly off-white of the time: a wide
# system unit lying flat, a big 14" CRT standing on it (a deep bezel box,
# the tube's housing tapering behind as a smaller box), a green-phosphor
# screen that glows while there's power, and a long heavy keyboard in
# front. Real sizes ~48 x 40 x 13 cm (unit), 36 x 38 x 33 cm (monitor),
# 49 x 21 cm (keyboard); built ~1.9x (the Mac's 1.6x and a bit: the
# boss's desk is huge). Model +x faces the
# user (the screen), +y is the user's left.

PC_BEIGE = CREAM
_PC_UNIT = (0.28, 0.33, 0.085)  # depth (x), width (y), height (walls)
_PC_BEZEL = (0.1, 0.25, 0.22)
_PC_TUBE = (0.14, 0.18, 0.17)
_PC_KEYS = (0.13, 0.33, 0.03)
_PC_SCREEN = (0.19, 0.15)  # the glass: width, height, centred on the bezel


def _beige(shade: float = 11.0) -> Canvas:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), PC_BEIGE, shade)
    c.paint(c.rect(0, 2, 0, 64), PC_BEIGE, shade + 1.5)  # top edge catches the light
    c.paint(c.rect(60, 64, 0, 64), PC_BEIGE, shade - 3.0)  # shadow underneath
    return c


def pc_unit_front() -> int:
    """The system unit's front (wide and low, stretched over 64 x 64): two
    5.25" floppy drives on the right, a hard disk lamp, a big power switch."""
    c = _beige(11.5)
    for u0 in (34, 49):  # the drives, each a slot and a latch
        c.paint(c.rect(14, 46, u0, u0 + 13), PC_BEIGE, 9.0)
        c.paint(c.rect(28, 32, u0 + 1, u0 + 12), GREY, 2.0)
        c.paint(c.rect(20, 26, u0 + 5, u0 + 8), PC_BEIGE, 7.0)
    c.paint(c.rect(18, 24, 6, 9), GREEN, 11.0)  # power lamp
    c.paint(c.rect(18, 24, 12, 15), ORANGE, 9.0)  # disk lamp
    c.paint(c.rect(4, 8, 6, 30), PC_BEIGE, 9.0)  # a moulded line along the top
    for u0 in range(6, 28, 3):  # vents below
        c.paint(c.rect(34, 50, u0, u0 + 1), PC_BEIGE, 7.0)
    return _texture(c)


def pc_side(vents: bool = True) -> int:
    c = _beige(10.0)
    if vents:
        for v0 in range(10, 50, 4):
            c.paint(c.rect(v0, v0 + 2, 40, 58), PC_BEIGE, 7.0)
    return _texture(c)


def pc_top() -> int:
    c = _beige(12.0)
    return _texture(c)


def pc_bezel() -> int:
    """The monitor's front: a deep beige bezel round the dark screen (the
    glowing glass itself is a box of its own, just proud of this), a row of
    knobs under it."""
    c = _beige(11.5)
    c.paint(c.rect(5, 52, 6, 58), PC_BEIGE, 8.0)  # the bezel's inner step
    c.paint(c.rect(6, 51, 7, 57), GREY, 1.0)
    for u0 in (40, 46, 52):
        c.paint(c.rect(55, 59, u0, u0 + 3), PC_BEIGE, 6.0)  # brightness, contrast, power
    return _texture(c)


def pc_screen() -> int:
    """The green screen: a spreadsheet, green on black. It glows while
    there's power (Box.mains); without, it only takes the room's light."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREEN, 0.0)
    rng = np.random.default_rng(77)
    c.paint(c.rect(3, 9, 3, 61), GREEN, 11.0)  # the inverse menu bar
    for u0, u1 in ((5, 13), (16, 22), (25, 35), (38, 44)):
        c.paint(c.rect(5, 7, u0, u1), GREEN, 1.0)
    c.paint(c.rect(13, 14, 3, 61), GREEN, 7.0)  # column header rule
    for row in range(7):  # rows of figures: a label, then numbers right-aligned
        v0 = 17 + row * 6
        c.paint(c.rect(v0, v0 + 3, 3, 3 + int(rng.integers(6, 14))), GREEN, 12.0)
        for right in (34, 47, 60):
            c.paint(c.rect(v0, v0 + 3, right - int(rng.integers(5, 10)), right), GREEN, 13.0)
    c.paint(c.rect(59, 62, 3, 6), GREEN, 15.0)  # the cursor
    return _texture(c)


def pc_keyboard_top() -> int:
    """A long, heavy keyboard: function keys across the top, the main block,
    the cursor keys and number pad to the right (stretched over a wide,
    shallow box, so its rows are tall in texels)."""
    c = _beige(11.0)
    rows = ((6, 14), (17, 25), (27, 35), (37, 45), (47, 55))
    for r, (v0, v1) in enumerate(rows):
        main = (3, 41) if r else (3, 41)
        step = 3
        spans = [(u, u + 2) for u in range(main[0] + (r % 2), main[1], step)]
        if r == 4:
            spans = [(3, 7), (8, 12), (13, 33), (34, 38), (39, 41)]  # the space bar
        spans += [(u, u + 2) for u in range(51, 61, 3)]  # the number pad
        if r >= 3:
            spans += [(44, 46), (47, 49)] if r == 4 else [(45, 48)]  # cursor keys
        for u0, u1 in spans:
            c.paint(c.rect(v0, v1, u0, u1), GREY, 9.0)
            c.paint(c.rect(v0, v0 + 2, u0, u1), GREY, 11.0)
    return _texture(c)


def _glass_edge() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 1.0)
    return _texture(c)


_PC_GLASS_EDGE = _glass_edge()


def _pc() -> tuple[Box, ...]:
    side, plain_side, top = pc_side(), pc_side(vents=False), pc_top()
    ud, uw, uh = _PC_UNIT
    bd, bw, bh = _PC_BEZEL
    td, tw, th = _PC_TUBE
    kd, kw, kh = _PC_KEYS
    x0 = ud / 2  # the unit's front
    bx = (x0 - bd - 0.01, x0 - 0.01)  # the monitor, set back a touch on the unit
    sw, sh = _PC_SCREEN
    s0 = uh + (bh - sh) / 2 + 0.01
    k0 = x0 + 0.03
    return (
        Box((-ud / 2, x0), (-uw / 2, uw / 2), (0.0, uh), (pc_unit_front(), side, side, side, top)),
        Box(
            bx,
            (-bw / 2, bw / 2),
            (uh, uh + bh),
            (pc_bezel(), plain_side, plain_side, plain_side, top),
        ),
        Box(
            (bx[0] - td, bx[0]),
            (-tw / 2, tw / 2),
            (uh + 0.01, uh + th),
            (side, side, side, side, top),
        ),
        Box(
            (bx[1], bx[1] + 0.002),
            (-sw / 2, sw / 2),
            (s0, s0 + sh),
            (pc_screen(), *(_PC_GLASS_EDGE,) * 4),
            glow=True,
            mains=True,
            off_faces=(_BLANK_SCREEN, *(_PC_GLASS_EDGE,) * 4),
        ),
        Box(
            (k0, k0 + kd), (-kw / 2, kw / 2), (0.0, kh), (side, side, side, side, pc_keyboard_top())
        ),
    )


# --- 1980s desk phone ----------------------------------------------------------------
# Brown plastic, low: on the user's left a raised cradle with the handset
# lying on it front to back (an earpiece and a mouthpiece, wider and deeper,
# joined by a narrower grip: its shape painted on one box);
# on the right the keypad and a column of amber line buttons. Three boxes;
# still, only a few in a map (the boss's desk). Real
# size ~22 x 20 cm; built ~1.6x, as the Mac is, so it reads. Model +x faces
# whoever uses it (as the Mac's screen); +y is the phone's right, the user's
# left (they face it, looking along -x).

_PHONE_W, _PHONE_D = 0.065, 0.06  # half-width (y), half-depth (x), cells
_PHONE_LOW, _PHONE_HIGH = 0.028, 0.033  # walls: the keypad's top, the cradle's (just above)
_CRADLE_Y = 0.015  # the cradle runs from here to the phone's +y edge


def phone_keys() -> int:
    """The keypad side from above: v runs back to front (+x), u along it to
    the user's right (-y). A 3 x 4 keypad, the line buttons in a column on
    the right, amber."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), WOOD, 4.0)
    c.paint(c.rect(0, 64, 62, 64) | c.rect(60, 64, 0, 64), WOOD, 3.0)
    for row in range(4):
        for col in range(3):
            v0, u0 = 8 + row * 13, 6 + col * 13
            c.paint(c.rect(v0, v0 + 9, u0, u0 + 9), WOOD, 2.0)  # a key
            c.paint(c.rect(v0, v0 + 2, u0, u0 + 9), GREY, 9.0)  # its pale top edge
    for k in range(5):
        v0 = 6 + k * 11
        c.paint(c.rect(v0, v0 + 7, 48, 58), ORANGE, 13.0)  # the line buttons
    return _texture(c)


def phone_body() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), WOOD, 3.5)
    c.paint(c.rect(0, 8, 0, 64), WOOD, 5.0)  # its top edge catches the light
    return _texture(c)


def handset_side() -> int:
    """The handset's long sides (u along it, v down): an old receiver's
    profile, painted, not cut out: the earpiece and mouthpiece ends full
    height, the grip between them lighter in its upper part with a dark
    shadow under it."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), WOOD, 6.5)
    c.paint(c.rect(0, 6, 0, 64), WOOD, 8.0)  # the light along its back
    c.paint(c.rect(32, 64, 18, 46), WOOD, 2.0)  # the shadow under the grip
    c.paint(c.rect(56, 64, 0, 18) | c.rect(56, 64, 46, 64), WOOD, 4.0)  # the cups' undersides
    return _texture(c)


def handset_end() -> int:
    """An end of the handset (an ear or mouth cup), seen head on."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), WOOD, 5.5)
    c.paint(c.rect(0, 10, 0, 64), WOOD, 7.5)
    return _texture(c)


def handset_top() -> int:
    """The handset from above (v along it, u across): a dog-bone, painted:
    the cups at the ends full width, the grip narrower, darker beside it."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), WOOD, 3.0)  # beside the grip: in shadow
    shape = c.rect(0, 18, 0, 64) | c.rect(46, 64, 0, 64) | c.rect(0, 64, 18, 46)
    c.paint(shape, WOOD, 6.5)
    c.paint(shape & c.rect(0, 64, 26, 38), WOOD, 8.0)  # the light along its back
    return _texture(c)


def cradle_top() -> int:
    """The cradle under the handset: dark, so the handset stands out on it."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), WOOD, 2.0)
    return _texture(c)


def _phone() -> tuple[Box, ...]:
    keys, body, cradle = phone_keys(), phone_body(), cradle_top()
    side, end, top = handset_side(), handset_end(), handset_top()
    w, d, h = _PHONE_W, _PHONE_D, _PHONE_HIGH
    return (
        Box((-d, d), (-w, _CRADLE_Y), (0.0, _PHONE_LOW), (body, body, body, body, keys)),
        Box((-d, d), (_CRADLE_Y, w), (0.0, h), (body, body, body, body, cradle)),
        # The handset, front to back along the cradle, a little beyond it; its
        # shape (cups and grip) painted on one box.
        Box(
            (-d - 0.008, d + 0.008),
            (_CRADLE_Y + 0.002, w + 0.004),
            (h, h + 0.022),
            (end, side, end, side, top),
        ),
    )
