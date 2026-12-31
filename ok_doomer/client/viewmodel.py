"""The weapon in your hands: pictures over the bottom of the view, as Doom's.

They aren't drawn by hand, or drawn in 3D each frame. They're the weapons'
own box models (client/boxes/pickups.py, the pickups' models at their own size),
held in a pair of hands (boxes too), rendered once at start-up by the
renderer from where your eye is, and cut out: rendered with and without
them in an empty room, the pixels that differ are the weapon (as the
menu's showpiece is made, client/showcase.py). Drawing the model in 3D in
front of the camera instead would poke it through walls you stand close
to, and cost the most of anything in the frame; a picture costs a copy.

Box models only turn about the vertical, so a weapon that tilts (the mop,
swung across you) is rendered once, from the side, and its picture turned
in 2D for each frame of the swing.

In the game each frame is shaded by the light where you stand (darker in
a dark corner) and bobs as you walk. The hands and sleeves are in your own
look's skin and top (a `Dress`): baked for each, and kept.
"""

import functools
import itertools
import math
from collections.abc import Callable
from dataclasses import dataclass, replace

import numpy as np

from ok_doomer.client.bakecache import Arrays, load_or_bake
from ok_doomer.client.boxes import (
    DISK_DRIVE,
    DISK_DRIVE_FIRED,
    KEYBOARD,
    MOP,
    MOP_TOP,
    NAIL_GUN,
    NAIL_GUN_FIRED,
    STAPLE_GUN,
    STAPLE_GUN_PRESSED,
    Box,
    PlacedBox,
    _texture,
    quarter_turned,
)
from ok_doomer.client.boxes.pickups import DRIVE_CASE, NAIL_GRIP
from ok_doomer.client.config import RenderConfig
from ok_doomer.client.palette import (
    COLORMAP,
    GREY,
    OCHRE,
    STEEL,
    U8Array,
    colour_index,
    light_level,
)
from ok_doomer.client.people import SKINS, TOPS
from ok_doomer.client.pixelart import BoolArray, Canvas
from ok_doomer.client.render import Camera, Renderer
from ok_doomer.shared.looks import DEFAULT, parse
from ok_doomer.shared.mapfile import GameMap, parse_map

ROOM = 41  # cells across the empty room the weapons are rendered in
EYE = 0.6  # walls: the camera's height when baking


@dataclass(frozen=True, slots=True)
class HeldFrame:
    """One picture of a weapon in your hands: palette indices and where
    they're drawn ([column][row]), its top-left corner on the frame."""

    index: U8Array
    opaque: BoolArray
    left: int
    top: int
    coins: tuple[tuple[int, int], ...] = ()  # where its upgrades' tokens go (middles, on the frame)
    bands: tuple["HeldFrame", ...] = ()  # or its gold bands, pictures over this one


# --- hands (boxes, as the weapons are) -----------------------------------------------


@dataclass(frozen=True, slots=True)
class Dress:
    """What of your look shows in your hands (shared/looks.py choices):
    your skin, and your top's sleeves."""

    skin: str = DEFAULT.skin
    top: str = DEFAULT.top


@functools.cache
def dress_of(look: str) -> Dress:
    """The dress of a look's code."""
    chosen = parse(look)
    return Dress(chosen.skin, chosen.top)


@dataclass(frozen=True, slots=True)
class _Kit:
    """A dress's face textures. Shades go from the look's own (people.py:
    skin, the face's; top, the shirt's), lit from above: tops lighter,
    sides darker."""

    skin: int
    skin_side: int
    skin_top: int
    back_of_hand: int
    sleeve: int  # with its cuff (the staple gun's hand)
    shirt: int  # plain: the fist's sleeve
    shirt_side: int
    shirt_top: int


def _plain(ramp: int, shade: float) -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), ramp, min(15.0, shade))
    return _texture(c)


def _sleeve(ramp: int, shade: float) -> int:
    """A shirt sleeve, its cuff at the front (u = 63 seen from the right, 0
    from the left: the cuff band is drawn at both ends)."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), ramp, shade)
    c.paint(c.rect(0, 64, 0, 6) | c.rect(0, 64, 58, 64), ramp, min(15.0, shade + 2.0))
    c.paint(c.rect(0, 64, 6, 8) | c.rect(0, 64, 56, 58), STEEL, 9.0)  # the cuff's seam
    c.paint(c.rect(56, 64, 0, 64), ramp, shade - 3.0)  # its underside in shadow
    return _texture(c)


def _back_of_hand(ramp: int, shade: float) -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), ramp, shade)
    c.paint(c.rect(0, 12, 0, 64), ramp, shade + 1.0)  # the knuckles' ridge, at the top
    c.paint(c.rect(0, 64, 0, 4) | c.rect(0, 64, 60, 64), ramp, shade - 2.5)  # its edges
    return _texture(c)


@functools.cache
def _kit(dress: Dress) -> _Kit:
    """Made once a dress (textures are registered for good)."""
    skin, face = SKINS[dress.skin]
    top, shirt = TOPS[dress.top]
    return _Kit(
        skin=_plain(skin, face - 2.0),
        skin_side=_plain(skin, face - 3.0),
        skin_top=_plain(skin, face),
        back_of_hand=_back_of_hand(skin, face - 1.0),
        sleeve=_sleeve(top, shirt),
        shirt=_plain(top, shirt - 1.0),
        shirt_side=_plain(top, shirt - 2.5),
        shirt_top=_plain(top, shirt + 0.5),
    )


def _arm(kit: _Kit, x: tuple[float, float], y: tuple[float, float], z: tuple[float, float]) -> Box:
    return Box(x, y, z, (kit.sleeve,) * 5)


HAND_LENGTH = 0.035  # walls: the hand (the back and the palm's side), down the grip from its top
THUMB_LENGTH = 0.015  # walls: the thumb's side, the same
CUFF = 0.03  # cells: the shirt cuff, out of the back of the hand towards you


def _pitched(boxes: tuple[Box, ...]) -> tuple[Box, ...]:
    """A model turned forward a quarter about its y axis: what faced up now
    faces you (back, -x), its front faces up, its underside faces away. A
    quarter turn keeps a box square to the axes, so this is still a box
    model; the side faces' pictures turn with it."""
    out = []
    for b in boxes:
        front, right, back, left, top = b.faces
        faces = (back, quarter_turned(right, True), top, quarter_turned(left, False), front)
        out.append(replace(b, x=(-b.z[1], -b.z[0]), z=b.x, faces=faces))
    return tuple(out)


# The staple gun held as a gun (as a tacker is held to a wall): its base,
# where the staples come out, pointing away from you; the nose block up; the
# lever's end hanging at the back as the grip, in your right hand. From
# behind you see the back of the hand round the grip and the thumb along
# its left side. Pitched-model units (cells, walls): x forward, z up.
_GRIP = (-0.125, 0.03)  # z: the hand's span up the grip (its top just shows)
_GRIP_BACK = -0.096  # x: the lever's back (its top, before pitching)
_LEVER_HALF = 0.0105  # cells: half the lever's width (boxes._staple_gun's)


def _hand(kit: _Kit) -> tuple[Box, ...]:
    """Only what shows: a block wrapped close round the grip (the lever's
    end), the thumb up its left, the palm up its right, the back of the
    hand joining them behind (towards you), and out of that, towards you,
    a white shirt's cuff (your arm, held out). It stays put as you fire
    (moving with the lever, it rose up the view and hid the gun): only
    the lever moves."""
    back, side = _GRIP_BACK, _LEVER_HALF
    top = _GRIP[1]
    bottom = top - HAND_LENGTH  # the hand's lower edge: the cuff comes up to it
    thick, deep = 0.016, 0.024  # cells: the hand's thickness; how far round the grip it wraps
    x = (back - thick, back + deep)
    # Plain skin on every face: blocks of one colour meet without a seam.
    skin = (kit.skin,) * 5
    web = Box((back - thick, back), (-side, side + thick), (bottom, top), skin)
    # The thumb's side, shorter: as wide, as high, not as far down.
    thumb = Box(x, (-side - thick, -side), (top - THUMB_LENGTH, top), skin)
    fingers = Box(x, (side, side + thick), (bottom, top), skin)
    # Just the white shirt's cuff: out of the back of the hand towards you
    # (your arm, held out), a little narrower and lower than the hand.
    sleeve = _arm(
        kit,
        (back - thick - CUFF, back - thick),
        (-side - thick * 0.6, side + thick * 0.6),
        (bottom - 0.004, top - 0.008),
    )
    return (web, fingers, thumb, sleeve)


_GUN_HELD = _pitched(STAPLE_GUN)
_GUN_HELD_PRESSED = _pitched(STAPLE_GUN_PRESSED)


def staple_gun_in_hand(pressed: bool, dress: Dress = Dress()) -> tuple[Box, ...]:
    """The staple gun held as a gun, in your right hand."""
    return (*(_GUN_HELD_PRESSED if pressed else _GUN_HELD), *_hand(_kit(dress)))


def _gripping(
    kit: _Kit, grip: tuple[tuple[float, float], float, tuple[float, float]], top: float
) -> tuple[Box, ...]:
    """Your right hand round a pistol grip (its x span, half width, z span)
    under a tool, from `top` down: seen from behind and above, the back of
    the hand, the thumb along the left, and your cuff coming out behind."""
    (x0, x1), half, _ = grip
    thick = 0.013
    skin = (kit.skin, kit.skin_side, kit.back_of_hand, kit.skin_side, kit.skin_top)
    low = top - 0.055
    fist = Box((x0 - thick, x1 + thick), (-half - thick, half + thick), (low, top), skin)
    cuff = _arm(
        kit,
        (x0 - thick - 0.07, x0 - thick),
        (-half - thick * 0.7, half + thick * 0.7),
        (low - 0.004, top - 0.01),
    )
    return (fist, cuff)


def nail_gun_in_hand(fired: bool, dress: Dress = Dress()) -> tuple[Box, ...]:
    model = NAIL_GUN_FIRED if fired else NAIL_GUN
    return (*model, *_gripping(_kit(dress), NAIL_GRIP, 0.054))


def disk_drive_held(fired: bool, dress: Dress = Dress()) -> tuple[Box, ...]:
    """The drive alone, no hands (the user, 25 Dec 2026)."""
    return DISK_DRIVE_FIRED if fired else DISK_DRIVE


MOP_HANDS = ((0.355, 0.415), (0.525, 0.585))  # walls up the handle: lower, upper


def mop_in_hands(dress: Dress = Dress()) -> tuple[Box, ...]:
    """The mop, upright, a hand round its handle at each hand's place: the
    back of the hand and its knuckles outward, in your skin."""
    w = (-0.026, 0.026)
    kit = _kit(dress)
    hand = (kit.skin, kit.back_of_hand, kit.skin, kit.back_of_hand, kit.skin)
    lower, upper = (Box(w, w, z, hand) for z in MOP_HANDS)
    return (*MOP, lower, upper)


# The keyboard (22 Dec 2026): held up in front of you by its two lower
# corners, keys towards you, to be brought down on whoever's ahead (an
# overhead smash). Rendered once, upright (`_pitched`: its keys, which
# faced up, now face you), and moved and turned in 2D for each frame, as
# the mop is. Pitched-model units: x forward, y right, z up.
_KEYBOARD_UP = _pitched(KEYBOARD)


def keyboard_in_hands(dress: Dress = Dress()) -> tuple[Box, ...]:
    """The keyboard upright, keys to you, a hand round each of its lower
    corners (thumbs on the keys' side: plain skin), your sleeves running
    down out of the bottom of the picture."""
    kit = _kit(dress)
    case = _KEYBOARD_UP[0]
    (x0, x1), (y0, y1), (z0, _) = case.x, case.y, case.z
    skin = (kit.skin, kit.skin_side, kit.skin, kit.skin_side, kit.skin_top)
    hands, sleeves = [], []
    for ya, yb in ((y0 - 0.012, y0 + 0.035), (y1 - 0.035, y1 + 0.012)):
        hands.append(Box((x0 - 0.012, x1 + 0.012), (ya, yb), (z0 - 0.015, z0 + 0.03), skin))
        mid, half = (ya + yb) / 2, (yb - ya) * 0.4
        sleeves.append(
            _arm(kit, (x0 - 0.01, x1 + 0.005), (mid - half, mid + half), (z0 - 0.9, z0 - 0.015))
        )
    return (case, *hands, *sleeves)


# Fists (12 Dec 2026, after a few tries with the user): a skin cube on
# the end of your shirt sleeve, the sleeve a little smaller across (the
# user: "a cube of skin, on the end of a rectangle of shirt"). From your
# eye: the cube's top lit, its sides in shade; the sleeve running back
# along your arm until it leaves the bottom of the view (NEAR), so you
# see its top widen down the screen, as a forearm does, and never its
# end. The arm angles in from your shoulder (FIST_TURN). Model units
# (cells, walls): x forward (along the arm), y right, z up from its base.
FIST_CUBE = 0.042  # cells and walls: its side
SLEEVE = 0.85  # across, of the cube
NEAR = 0.03  # cells ahead of your eye: the sleeve's end, out of view below
FIST_TURN = math.radians(-12.0)  # in towards the middle


def _fist(forward: float, dress: Dress = Dress()) -> tuple[Box, ...]:
    """Your right fist, `forward` of your eye: a skin cube, and the sleeve
    behind it back to NEAR."""
    kit = _kit(dress)
    h = FIST_CUBE / 2
    s = h * SLEEVE
    # Faces: front, right, back, left, top.
    skin = (kit.skin, kit.skin_side, kit.skin, kit.skin_side, kit.skin_top)
    fist = Box((-h, h), (-h, h), (0.0, FIST_CUBE), skin)
    sleeve = Box(
        (NEAR - forward, -h),
        (-s, s),
        (h - s, h + s),
        (kit.shirt, kit.shirt_side, kit.shirt, kit.shirt_side, kit.shirt_top),
    )
    return (fist, sleeve)


FistAt = tuple[float, float, float]  # forward, right (cells), below the eye (walls)
# One fist, your right (simpler than two taking turns: 11 Dec 2026). At
# rest: low, right of the middle, just up from the bottom of the view, a
# strip of sleeve still showing (lowered a tenth of the view, 12 Dec 2026).
FIST_REST: FistAt = (0.17, 0.065, 0.09)
# A jab: out and in towards the middle, kept low (the user, 12 Dec 2026),
# then back. Its frames: how far along, rest (0) to out (1).
FIST_OUT: FistAt = (0.27, 0.02, 0.104)
JAB = (0.55, 1.0, 0.7, 0.3)


def _toward(a: FistAt, b: FistAt, t: float) -> FistAt:
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def fist_poses() -> list[FistAt]:
    """At rest, then a jab's frames."""
    return [FIST_REST] + [_toward(FIST_REST, FIST_OUT, t) for t in JAB]


# --- baking ---------------------------------------------------------------------------


def _room() -> GameMap:
    wall = "#" * ROOM
    inside = "#" + "." * (ROOM - 2) + "#"
    return parse_map("[walls]\n" + "\n".join([wall, *[inside] * (ROOM - 2), wall]) + "\n")


class _Baker:
    def __init__(self, config: RenderConfig) -> None:
        self.config = config
        self.renderer = Renderer(config)
        self.map = _room()
        self.centre = ROOM / 2
        self.camera = Camera(self.centre, self.centre, 0.0, z=EYE)
        self.empty = self.renderer.render_indices(self.map, self.camera).copy()
        self.empty_depth = self.renderer.zbuffer.copy()

    def shot(
        self, model: tuple[Box, ...], forward: float, right: float, below: float, turn: float
    ) -> tuple[U8Array, BoolArray]:
        """The whole frame with `model` `forward` and `right` of the eye
        (cells), its base `below` it (walls), turned `turn` from facing
        away: (palette indices, where it is)."""
        x, y = self.centre + forward, self.centre + right
        placed = [PlacedBox(x, y, EYE - below, turn, b) for b in model]
        frame = self.renderer.render_indices(self.map, self.camera, (), placed).copy()
        # Where the model is: nearer than the room behind (not "a colour
        # other than the room's": the room's dithered walls share colours
        # with the model, and those pixels came out see-through, a checker;
        # the user saw it on the staple gun, 22 Dec 2026).
        return frame, self.renderer.zbuffer < self.empty_depth - 1e-6

    def banded(
        self, weapon: str, model: tuple[Box, ...], *place: float
    ) -> list[tuple[U8Array, BoolArray]]:
        """The weapon's gold bands, each as `shot` gives it: only where it
        shows, the weapon in the way of the rest."""
        self.shot(model, *place)
        alone = self.renderer.zbuffer.copy()
        shots = []
        for band in bands(weapon):
            frame, _ = self.shot((*model, *band), *place)
            shots.append((frame, self.renderer.zbuffer < alone - 1e-6))
        return shots

    def spot(
        self, at: "Spot", forward: float, right: float, below: float, turn: float
    ) -> tuple[float, float]:
        """Where a point on a model shows (column, row), the model placed as
        for `shot`: the middle of a small cube there."""
        x, y, z = at
        h = 0.012 * forward  # a few pixels across, however far off
        cube = Box((x - h, x + h), (y - h, y + h), (z - h, z + h), (_plain(STEEL, 8.0),) * 5)
        cols, rows = np.nonzero(self.shot((cube,), forward, right, below, turn)[1])
        return float(cols.mean()), float(rows.mean())


def _cropped(index: U8Array, where: BoolArray, dx: int = 0, dy: int = 0) -> HeldFrame:
    cols, rows = np.nonzero(where.any(axis=1))[0], np.nonzero(where.any(axis=0))[0]
    if not len(cols):
        return HeldFrame(index[:1, :1], where[:1, :1] & False, 0, 0)
    c0, c1, r0, r1 = int(cols[0]), int(cols[-1]) + 1, int(rows[0]), int(rows[-1]) + 1
    return HeldFrame(index[c0:c1, r0:r1].copy(), where[c0:c1, r0:r1].copy(), c0 + dx, r0 + dy)


def _turned(
    index: U8Array,
    where: BoolArray,
    degrees: float,
    pivot: tuple[float, float],
    to: tuple[float, float],
    scale: float = 1.0,
) -> tuple[U8Array, BoolArray]:
    """The picture turned `degrees` (anticlockwise on screen) about `pivot`
    (column, row), enlarged `scale` times, the pivot moved to `to`: each
    pixel takes the one it came from (nearest), so it stays pixel art."""
    w, h = index.shape
    a = math.radians(degrees)
    cos_a, sin_a = math.cos(a) / scale, math.sin(a) / scale
    cols, rows = np.meshgrid(np.arange(w), np.arange(h), indexing="ij")
    dx, dy = cols - to[0], rows - to[1]
    # Rows point down the screen: turning a picture anticlockwise by a takes
    # (x, y) to (x cos a + y sin a, -x sin a + y cos a); each pixel looks back.
    src_c = np.round(pivot[0] + dx * cos_a - dy * sin_a).astype(np.intp)
    src_r = np.round(pivot[1] + dx * sin_a + dy * cos_a).astype(np.intp)
    inside = (src_c >= 0) & (src_c < w) & (src_r >= 0) & (src_r < h)
    sc, sr = np.clip(src_c, 0, w - 1), np.clip(src_r, 0, h - 1)
    out_where = inside & where[sc, sr]
    return np.where(out_where, index[sc, sr], 0).astype(np.uint8), out_where


# The staple gun (held as a gun): forward of the eye, to the right, its
# middle below it (cells, walls), turned in a little: low, coming up from
# the bottom of the view, the top of the hand just showing.
GUN_AT = (0.3, 0.1, 0.11, math.radians(-8))
KICK = 0.008  # walls the gun jumps up as it fires (~6 pixels)
GUN_MUZZLE_UP = 0.079  # walls: the staples' way out (the nose's top) above the gun's middle


# The heavy weapons, the same way: (forward, right, below, turn); how far
# each frame of firing jolts them back towards you and up (cells, walls);
# and where the shot leaves, above the model's base.
HEAVY_AT = {
    "nail_gun": (0.3, 0.1, 0.165, math.radians(-12)),
    "disk_drive": (0.27, 0.085, 0.19, math.radians(-7)),
}
HEAVY_KICK = {
    "nail_gun": ((0.012, 0.004), (0.004, 0.001)),
    "disk_drive": ((0.05, 0.022), (0.035, 0.014), (0.018, 0.006), (0.006, 0.002)),
}
HEAVY_MUZZLE_UP = {"nail_gun": 0.1, "disk_drive": 0.085}


def muzzle(weapon: str, pitch: float) -> tuple[float, float, float] | None:
    """Where a weapon's shots come out of it as it's drawn: forward, right
    and up from the eye (cells, walls), looking at `pitch`; None for one that
    fires nothing (the mop). The picture stays put on the screen as you look
    up or down (the view's horizon moves, the gun doesn't), so the point
    behind it moves with the horizon."""
    if weapon in HEAVY_AT:
        (forward, right, below, _), up = HEAVY_AT[weapon], HEAVY_MUZZLE_UP[weapon]
        return forward, right, up - below + math.tan(pitch) * forward
    if weapon != "staple_gun":
        return None
    forward, right, below, _ = GUN_AT
    return forward, right, GUN_MUZZLE_UP - below + math.tan(pitch) * forward


# A weapon past its first level shows it in gold (the user, 31 Dec 2026):
# one mark at II, two at III. The guns wear small tokens: where on each
# model (x, y, z; the staple gun's pitched, as it's held), the first one
# first. Only the places are baked: the tokens are drawn on the picture,
# whole and the same size, as boxes this small would be a smudge.
Spot = tuple[float, float, float]
COIN_SPOTS: dict[str, tuple[Spot, Spot]] = {
    "staple_gun": ((-0.078, -0.007, 0.066), (-0.078, 0.007, 0.066)),  # the back of its nose
    "nail_gun": ((-0.078, -0.009, 0.108), (-0.078, 0.009, 0.108)),  # its end cap
}


# The rest have gold bands round them (tokens looked clunky on them: the
# user, the same day): boxes, a hair bigger than what they're round, so
# they turn and hide as the weapon does. Baked as pictures of their own.
def _band(
    x: tuple[float, float], y: tuple[float, float], z: tuple[float, float], side: float = 10.0
) -> tuple[Box, ...]:
    gold, shaded, lit = (_plain(OCHRE, shade) for shade in (13.0, side, 15.0))
    return (Box(x, y, z, (gold, shaded, gold, shaded, lit)),)


@functools.cache
def bands(weapon: str) -> tuple[tuple[Box, ...], ...]:
    """A weapon's gold bands, on its model: level 2's, then level 3's."""
    if weapon == "mop":  # round the handle, above the clamp
        r = (-0.0145, 0.0145)
        return tuple(_band(r, r, z, side=14.0) for z in ((0.242, 0.262), (0.28, 0.3)))
    if weapon == "keyboard":  # down the bare case left of the number pad
        x, y, z = _KEYBOARD_UP[0].x, _KEYBOARD_UP[0].y, _KEYBOARD_UP[0].z
        gap = y[0] + 0.715 * (y[1] - y[0])
        around = (x[0] - 0.001, x[1] + 0.001), (z[0] - 0.001, z[1] + 0.001)
        return tuple(
            _band(around[0], (gap + at - 0.0045, gap + at + 0.0045), around[1])
            for at in (-0.009, 0.009)
        )
    if weapon == "disk_drive":  # over the lid and down its sides
        _, half, tall = DRIVE_CASE
        return tuple(
            _band(x, (-half - 0.001, half + 0.001), (tall[0], tall[1] + 0.001))
            for x in ((0.024, 0.036), (0.0, 0.012))
        )
    return ()


# A token, as the status bar's: gold, an arrow up in it, a dark edge.
# (A space: not drawn. Any smaller, its arrow looked like a screw's cross.)
_TOKEN = (
    "  ooooo  ",
    " oLLLLLo ",
    "oLLL.LLLo",
    "oLL...LLo",
    "oL.....Lo",
    "ogg...ggo",
    "ogg...ggo",
    " ogggggo ",
    "  ooooo  ",
)
_TOKEN_INK = {
    "o": colour_index(GREY, 1),
    "L": colour_index(OCHRE, 15),
    "g": colour_index(OCHRE, 12),
    ".": colour_index(OCHRE, 4),
}


# The mop: rendered side on, then turned and enlarged on screen. Its pose
# at rest and the swing's frames, right to left: (the way its head points
# from the lower hand, degrees anticlockwise from the right of the screen;
# where that hand is, as fractions of the frame's width and height; its
# length, as a fraction of MOP_SCALE: shorter pointing away from you).
MOP_SCALE = 2.04  # its picture enlarged this much
# At rest: carried low (11 Dec 2026: "too high in view"), the hand off the
# bottom right, the head in the lower left, under the horizon.
MOP_REST = (160.0, (0.86, 1.04), 1.0)
# The swing (the same day, "a different swipe"): a flat swab across at body
# height, as the hit is (a 50 degree arc, feet to chest). Pulled back low to
# the right (the head out past the right edge), across the middle pointing
# away from you (shortened: the head about the horizon), followed through
# out low on the left. Tweened (eased) into MOP_SWING_FRAMES, after
# MOP_WIND_FRAMES from rest to pulled back; then MOP_BACK_FRAMES back to rest.
# Angles past 360 go on round: from rest the head drops under the view
# (270) to be pulled back, rather than swinging up over it.
MOP_WOUND = (380.0, (0.7, 1.02), 0.75)
MOP_ACROSS = (450.0, (0.55, 1.06), 0.6)
MOP_THROUGH = (525.0, (0.18, 1.02), 1.0)
MOP_WIND_FRAMES, MOP_SWING_FRAMES, MOP_BACK_FRAMES = 1, 8, 3
Pose = tuple[float, tuple[float, float], float]


def _between(a: Pose, b: Pose, t: float) -> Pose:
    return (
        a[0] + (b[0] - a[0]) * t,
        (a[1][0] + (b[1][0] - a[1][0]) * t, a[1][1] + (b[1][1] - a[1][1]) * t),
        a[2] + (b[2] - a[2]) * t,
    )


def _eased(t: float) -> float:
    return t * t * (3 - 2 * t)  # smoothstep: slow out, fast through, slow in


def mop_poses() -> list[Pose]:
    """At rest, then every frame of a swing, in order."""
    poses = [MOP_REST]
    poses += [
        _between(MOP_REST, MOP_WOUND, (i + 1) / MOP_WIND_FRAMES) for i in range(MOP_WIND_FRAMES)
    ]
    for i in range(1, MOP_SWING_FRAMES + 1):
        t = _eased(i / MOP_SWING_FRAMES) * 2  # through ACROSS halfway
        a, b = (MOP_WOUND, MOP_ACROSS) if t <= 1 else (MOP_ACROSS, MOP_THROUGH)
        poses.append(_between(a, b, t if t <= 1 else t - 1))
    rest_again = (MOP_REST[0] + 360.0, MOP_REST[1], MOP_REST[2])  # round, not back
    poses += [
        _between(MOP_THROUGH, rest_again, (i + 1) / (MOP_BACK_FRAMES + 1))
        for i in range(MOP_BACK_FRAMES)
    ]
    return poses


# Its poses, as the mop's: (degrees anticlockwise, the keyboard's middle as
# fractions of the frame's width and height, its size times KEYBOARD_SCALE).
KEYBOARD_SCALE = 2.0  # baked from 1.2 cells off: whole, sleeves and all
KEYBOARD_REST: Pose = (4.0, (0.58, 0.86), 1.05)  # low, its top half showing, tipped a touch
KEYBOARD_RAISED: Pose = (-6.0, (0.52, 0.18), 1.3)  # lifted overhead (bigger: nearer)
KEYBOARD_STRUCK: Pose = (2.0, (0.5, 0.66), 0.85)  # brought down into them (smaller: out there)


# Held up as a shield (right-click, its block: 23 Dec 2026): across the
# lower half of the view, near (big), keys to you.
KEYBOARD_GUARD: Pose = (0.0, (0.5, 0.74), 1.5)
# The mop's shove (right-click): its head jabbed straight out at them
# (pointing away: short) from low in the middle, then back to rest.
MOP_DRAWN: Pose = (100.0, (0.66, 1.1), 0.7)
MOP_JABBED: Pose = (92.0, (0.56, 0.9), 0.45)


def mop_shove_poses() -> list[Pose]:
    """At rest, drawn in, jabbed out (held two frames), back to rest."""
    back = [_between(MOP_JABBED, MOP_REST, t) for t in (0.35, 0.7)]
    return [MOP_REST, MOP_DRAWN, MOP_JABBED, MOP_JABBED, *back]


def keyboard_poses() -> list[Pose]:
    """At rest, then a smash: up overhead (two frames), down hard (two),
    a frame held where it struck, back to rest (two)."""
    up = [_between(KEYBOARD_REST, KEYBOARD_RAISED, t) for t in (0.6, 1.0)]
    down = [_between(KEYBOARD_RAISED, KEYBOARD_STRUCK, t) for t in (0.5, 1.0)]
    back = [_between(KEYBOARD_STRUCK, KEYBOARD_REST, t) for t in (0.4, 0.75)]
    return [KEYBOARD_REST, *up, *down, KEYBOARD_STRUCK, *back]


def bake_held(
    config: RenderConfig | None = None, dress: Dress = Dress()
) -> dict[str, tuple[HeldFrame, ...]]:
    """Every weapon's frames, in your hands (`dress`): name -> (at rest,
    then the frames of using it). The staple gun: at rest, firing (the
    lever down, kicked up a little). The mop: at rest, then the swing.
    Fists: at rest, then a jab."""
    config = config or RenderConfig()
    baker = _Baker(config)

    def coined(frame: HeldFrame, name: str, *place: float) -> HeldFrame:
        spots = (baker.spot(at, *place) for at in COIN_SPOTS.get(name, ()))
        return replace(frame, coins=tuple((round(c), round(r)) for c, r in spots))

    forward, right, below, turn = GUN_AT
    rest = _cropped(*baker.shot(staple_gun_in_hand(False, dress), forward, right, below, turn))
    rest = coined(rest, "staple_gun", forward, right, below, turn)
    # Firing, it kicks up: rendered higher (shifting the picture up instead
    # would leave a gap along the bottom of the view).
    pressed = staple_gun_in_hand(True, dress)
    fired = _cropped(*baker.shot(pressed, forward, right, below - KICK, turn))
    fired = coined(fired, "staple_gun", forward, right, below - KICK, turn)
    # The mop: side on (from its left), far enough off to be all in view,
    # its middle at eye height.
    side_on = (1.2, 0.0, 0.3, -math.pi / 2)
    index, where = baker.shot(mop_in_hands(dress), *side_on)
    m_bands = baker.banded("mop", mop_in_hands(dress), *side_on)
    w, h = config.width, config.height
    rows = np.nonzero(where.any(axis=0))[0]
    lowest, highest = float(rows[-1]), float(rows[0])  # the strings' ends, the handle's
    lower_hand = sum(MOP_HANDS[0]) / 2
    hand = (lowest - highest) * lower_hand / MOP_TOP  # the lower hand, up from the ends
    pivot = (w / 2, lowest - hand)

    def mop_pose(head: float, to: tuple[float, float], length: float) -> HeldFrame:
        def turned(index: U8Array, where: BoolArray) -> HeldFrame:
            # Side on, the head points straight down the screen (270 degrees).
            at = (to[0] * w, to[1] * h)
            return _cropped(*_turned(index, where, head - 270.0, pivot, at, MOP_SCALE * length))

        return replace(turned(index, where), bands=tuple(turned(*b) for b in m_bands))

    mop = tuple(mop_pose(*pose) for pose in mop_poses())
    mop_shove = tuple(mop_pose(*pose) for pose in mop_shove_poses())
    # The keyboard: from in front, its middle at eye height, far enough off
    # to be all in view; then placed and turned on screen.
    k_index, k_where = baker.shot(keyboard_in_hands(dress), 1.2, 0.0, 0.0, 0.0)
    k_bands = baker.banded("keyboard", keyboard_in_hands(dress), 1.2, 0.0, 0.0, 0.0)
    _, case_where = baker.shot((_KEYBOARD_UP[0],), 1.2, 0.0, 0.0, 0.0)  # the case alone
    cols, rows = np.nonzero(case_where.any(axis=1))[0], np.nonzero(case_where.any(axis=0))[0]
    k_mid = ((cols[0] + cols[-1]) / 2, (rows[0] + rows[-1]) / 2)

    def keyboard_pose(angle: float, to: tuple[float, float], size: float) -> HeldFrame:
        def turned(index: U8Array, where: BoolArray) -> HeldFrame:
            at = (to[0] * w, to[1] * h)
            return _cropped(*_turned(index, where, angle, k_mid, at, KEYBOARD_SCALE * size))

        return replace(turned(k_index, k_where), bands=tuple(turned(*b) for b in k_bands))

    keyboard = tuple(keyboard_pose(*pose) for pose in keyboard_poses())
    keyboard_guard = (keyboard_pose(*KEYBOARD_GUARD),)
    fists = tuple(
        _cropped(*baker.shot(_fist(forward, dress), forward, right, below, FIST_TURN))
        for forward, right, below in fist_poses()
    )

    def heavy(name: str, model: Callable[[bool, Dress], tuple[Box, ...]]) -> tuple[HeldFrame, ...]:
        """At rest, then jolted back and settling."""
        ahead, right, below, turn = HEAVY_AT[name]
        places = [(ahead, right, below, turn)]
        places += [(ahead - back, right, below - up, turn) for back, up in HEAVY_KICK[name]]
        lit = [False] + [k == 0 or name == "disk_drive" for k in range(len(places) - 1)]
        frames = []
        for fired, place in zip(lit, places, strict=True):
            boxes = model(fired, dress)
            frame = coined(_cropped(*baker.shot(boxes, *place)), name, *place)
            round_it = tuple(_cropped(*b) for b in baker.banded(name, boxes, *place))
            frames.append(replace(frame, bands=round_it))
        return tuple(frames)

    return {
        "nail_gun": heavy("nail_gun", nail_gun_in_hand),
        "disk_drive": heavy("disk_drive", disk_drive_held),
        "staple_gun": (rest, fired),
        "mop": mop,
        "fists": fists,
        "keyboard": keyboard,
        # Right-click's (HeldWeapon: `<weapon>_guard`, held; `<weapon>_shove`).
        "keyboard_guard": keyboard_guard,
        "mop_shove": mop_shove,
    }


def draw_held(
    pixels: U8Array,
    frame: HeldFrame,
    light: float = 1.0,
    bob: tuple[int, int] = (0, 0),
    level: int = 1,
) -> None:
    """Draw a weapon's frame over the view (`pixels`, [column][row]),
    shaded by `light` (0..1, the light where you stand), moved by `bob`,
    with a gold band or token on it for each `level` past its first."""
    w, h = pixels.shape
    left, top = frame.left + bob[0], frame.top + bob[1]
    fw, fh = frame.index.shape
    c0, r0 = max(0, -left), max(0, -top)
    c1, r1 = min(fw, w - left), min(fh, h - top)
    if c0 >= c1 or r0 >= r1:
        return
    level_of_light = int(light_level(np.array(min(1.0, max(0.0, light)))))
    shaded = COLORMAP[level_of_light][frame.index[c0:c1, r0:r1]]
    region = pixels[left + c0 : left + c1, top + r0 : top + r1]
    show = frame.opaque[c0:c1, r0:r1]
    region[show] = shaded[show]
    for band in frame.bands[: level - 1]:
        draw_held(pixels, band, light, bob)
    for column, row in frame.coins[: level - 1]:
        for r, line in enumerate(_TOKEN, row + bob[1] - len(_TOKEN) // 2):
            for c, ink in enumerate(line, column + bob[0] - len(line) // 2):
                if ink in _TOKEN_INK and 0 <= c < w and 0 <= r < h:
                    pixels[c, r] = COLORMAP[level_of_light][_TOKEN_INK[ink]]


# --- in the game ------------------------------------------------------------------------

# How long each frame of using a weapon shows (seconds), after its rest frame.
USE_FRAME_SECONDS = {
    "mop": 0.035,
    "staple_gun": 0.1,
    "nail_gun": 0.04,  # both within its 0.1 s between shots
    "disk_drive": 0.07,
    "fists": 0.05,
    "keyboard": 0.045,
    "mop_shove": 0.05,
}


def frames_to_arrays(held: dict[str, tuple[HeldFrame, ...]]) -> Arrays:
    """Every weapon's frames as named arrays (to keep: bakecache, heldview)."""
    out: Arrays = {}

    def put(key: str, f: HeldFrame) -> None:
        out[f"{key}/index"], out[f"{key}/opaque"] = f.index, f.opaque
        out[f"{key}/at"] = np.array([f.left, f.top])
        out[f"{key}/coins"] = np.array(f.coins, dtype=np.int64).reshape(-1, 2)

    for name, frames in held.items():
        for k, f in enumerate(frames):
            put(f"{name}/{k}", f)
            for b, band in enumerate(f.bands):
                put(f"{name}/{k}/band{b}", band)
    return out


def frames_from_arrays(arrays: Arrays) -> dict[str, tuple[HeldFrame, ...]]:
    def get(key: str) -> HeldFrame:
        left, top = (int(v) for v in arrays[f"{key}/at"])
        coins = tuple((int(c), int(r)) for c, r in arrays[f"{key}/coins"])
        index = arrays[f"{key}/index"].astype(np.uint8)
        opaque = arrays[f"{key}/opaque"].astype(np.bool_)
        found = itertools.takewhile(
            lambda band: f"{band}/index" in arrays, (f"{key}/band{b}" for b in itertools.count())
        )
        return HeldFrame(index, opaque, left, top, coins, tuple(get(band) for band in found))

    held: dict[str, dict[int, HeldFrame]] = {}
    for key in (k for k in arrays if k.endswith("/index") and k.count("/") == 2):
        name, k, _ = key.split("/")
        held.setdefault(name, {})[int(k)] = get(f"{name}/{k}")
    return {name: tuple(fs[k] for k in sorted(fs)) for name, fs in held.items()}


@functools.cache
def _baked(config: RenderConfig, dress: Dress) -> dict[str, tuple[HeldFrame, ...]]:
    """Baked once and kept (client/bakecache.py), for this resolution,
    field of view and dress (a few tenths of a second, the first time)."""
    view = f"{config.width}x{config.height}-{config.fov_degrees:g}"
    name = f"held-{view}-{dress.skin}-{dress.top}"
    bake = lambda: frames_to_arrays(bake_held(config, dress))  # noqa: E731
    return frames_from_arrays(load_or_bake(name, bake))


def _playing(frames: tuple[HeldFrame, ...], elapsed: float, name: str) -> HeldFrame | None:
    """The frame of a use `elapsed` seconds in (infinite: never used), or
    None once it's over (at rest)."""
    uses = len(frames) - 1  # frames of using it
    seconds = USE_FRAME_SECONDS.get(name, 0.1)
    if uses < 1 or not 0.0 <= elapsed < uses * seconds:
        return None
    return frames[1 + min(uses - 1, int(elapsed / seconds))]


class HeldWeapon:
    """The weapon in your hands, frame by frame: at rest (swaying as you
    walk: client/bob.py); when the server says you've used it (your
    `Fired`), its frames of use in turn, then at rest again. In your
    look's skin and top (`look`, its code; `wear` follows a change). Baked
    once (cached for later games)."""

    def __init__(self, config: RenderConfig, look: str = "") -> None:
        self.config = config
        self.dress = dress_of(look)
        self.frames = _baked(config, self.dress)
        self.used_at = -math.inf
        self.shoved_at = -math.inf

    def wear(self, look: str) -> None:
        """In this look's hands from now on (baked if they weren't)."""
        dress = dress_of(look)
        if dress != self.dress:
            self.dress, self.frames = dress, _baked(self.config, dress)

    def fired(self, now: float) -> None:
        self.used_at = now

    def shoved(self, now: float) -> None:
        """Right-click's shove (your `Shoved`): its frames, from now."""
        self.shoved_at = now

    def frame(self, weapon: str, now: float, guarding: bool = False) -> HeldFrame | None:
        """Its frame now: held up, `guarding` (a block); else in a shove's
        frames, or a use's, or at rest."""
        frames = self.frames.get(weapon)
        if not frames:
            return None
        guard = self.frames.get(f"{weapon}_guard")
        if guarding and guard:
            return guard[0]
        shove = self.frames.get(f"{weapon}_shove")
        if shove and (playing := _playing(shove, now - self.shoved_at, f"{weapon}_shove")):
            return playing
        return _playing(frames, now - self.used_at, weapon) or frames[0]

    def draw(
        self,
        pixels: U8Array,
        weapon: str,
        now: float,
        light: float,
        sway: tuple[int, int] = (0, 0),
        guarding: bool = False,
        level: int = 1,
    ) -> None:
        """Draw it at its `level`, moved by `sway` (Bob.sway) at rest: swinging, it doesn't
        sway (the swing's own motion is enough)."""
        frame = self.frame(weapon, now, guarding)
        if frame is not None:
            resting = frame is self.frames[weapon][0]
            draw_held(pixels, frame, light, sway if resting else (0, 0), level)
