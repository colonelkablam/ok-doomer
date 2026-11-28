"""The weapon in your hands: pictures over the bottom of the view, as Doom's.

They aren't drawn by hand, or drawn in 3D each frame. They're the weapons'
own box models (client/boxes.py, the pickups' models at their own size),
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
a dark corner) and bobs as you walk.
"""

import math
from dataclasses import dataclass

import numpy as np

from ok_doomer.client.boxes import (
    MOP,
    MOP_TOP,
    STAPLE_GUN,
    STAPLE_GUN_PRESSED,
    Box,
    PlacedBox,
    _texture,
)
from ok_doomer.client.config import RenderConfig
from ok_doomer.client.palette import COLORMAP, CREAM, SAND, STEEL, U8Array, light_level
from ok_doomer.client.pixelart import BoolArray, Canvas
from ok_doomer.client.render import Camera, Renderer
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


# --- hands (boxes, as the weapons are) -----------------------------------------------


def _knuckles() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), SAND, 11.0)
    for u0 in (4, 19, 34, 49):  # four fingers
        c.paint(c.rect(0, 64, u0, u0 + 12), SAND, 12.5)
        c.paint(c.rect(0, 64, u0 + 12, u0 + 15), SAND, 8.0)
    return _texture(c)


def _skin(shade: float) -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), SAND, shade)
    return _texture(c)


def _sleeve() -> int:
    """A white shirt sleeve, its cuff at the front (u = 63 seen from the
    right, 0 from the left: the cuff band is drawn at both ends)."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), CREAM, 12.0)
    c.paint(c.rect(0, 64, 0, 6) | c.rect(0, 64, 58, 64), CREAM, 14.0)
    c.paint(c.rect(0, 64, 6, 8) | c.rect(0, 64, 56, 58), STEEL, 9.0)  # the cuff's seam
    c.paint(c.rect(56, 64, 0, 64), CREAM, 9.0)  # its underside in shadow
    return _texture(c)


_KNUCKLES, _PALM, _SLEEVE = _knuckles(), _skin(10.0), _sleeve()


def _fist(x: tuple[float, float], y: tuple[float, float], z: tuple[float, float]) -> Box:
    """A fist round something: knuckles on its outer sides, skin elsewhere."""
    return Box(x, y, z, (_PALM, _KNUCKLES, _PALM, _KNUCKLES, _PALM))


def _arm(x: tuple[float, float], y: tuple[float, float], z: tuple[float, float]) -> Box:
    return Box(x, y, z, (_SLEEVE,) * 5)


def _fingers() -> int:
    """Four fingers side by side, running down the face (v), dark creases
    between them, the knuckles' row across near the top."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), SAND, 7.0)
    for u0 in (1, 17, 33, 49):
        c.paint(c.rect(0, 64, u0, u0 + 14), SAND, 11.5)
        c.paint(c.rect(0, 64, u0 + 2, u0 + 6), SAND, 13.0)  # lit along each
        c.paint(c.rect(14, 18, u0, u0 + 14), SAND, 9.0)  # a knuckle's crease
    return _texture(c)


def _back_of_hand() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), SAND, 11.0)
    c.paint(c.rect(0, 64, 0, 10), SAND, 13.0)  # the knuckles' ridge, at the front
    c.paint(c.rect(20, 50, 12, 52) & ((c.u // 10) % 2 == 0), SAND, 10.0)  # tendons
    return _texture(c)


_FINGERS, _BACK_OF_HAND = _fingers(), _back_of_hand()

# The grip (as you'd hold a tacker): the palm over the back of the lever,
# the fingers down the gun's left side and hooked through the grip slot
# round its bottom bar; squeezing brings the palm (and the lever) down.
# Model units (cells, walls), the gun's frame: nose at +x, left at -y.
_SLOT = (-0.056, 0.006, 0.047)  # x from, x to, the slot's top (walls)
_PALM_UP = 0.114  # walls: the palm's underside on the raised lever's back
_SQUEEZE = 0.034  # walls the palm comes down, the lever squeezed


def _hand(pressed: bool) -> tuple[Box, ...]:
    palm = _PALM_UP - (_SQUEEZE if pressed else 0.0)
    x0, x1, slot_top = _SLOT
    fingers = tuple(
        Box(
            (x0 + 0.004 + i * 0.0135, x0 + 0.004 + i * 0.0135 + 0.012),
            (-0.019, 0.004),
            (0.018, slot_top),
            (_FINGERS,) * 4 + (_PALM,),
        )
        for i in range(4)
    )
    # Down the left side from the palm to the slot: the fingers' first joints.
    side = Box((x0, x1), (-0.021, -0.012), (slot_top - 0.004, palm + 0.012), (_FINGERS,) * 5)
    back = Box((-0.095, x1), (-0.021, 0.024), (palm, palm + 0.024), (_PALM,) * 4 + (_BACK_OF_HAND,))
    wrist = Box((-0.14, -0.09), (-0.017, 0.027), (palm - 0.004, palm + 0.022), (_PALM,) * 5)
    sleeve = _arm((-0.45, -0.135), (-0.026, 0.036), (palm - 0.012, palm + 0.03))
    return (*fingers, side, back, wrist, sleeve)


def staple_gun_in_hand(pressed: bool) -> tuple[Box, ...]:
    """The staple gun in your right hand (above), the arm back towards you."""
    return (*(STAPLE_GUN_PRESSED if pressed else STAPLE_GUN), *_hand(pressed))


def mop_in_hands() -> tuple[Box, ...]:
    """The mop, upright, a fist round its handle at each hand's place."""
    lower = _fist((-0.02, 0.02), (-0.02, 0.02), (0.36, 0.41))
    upper = _fist((-0.02, 0.02), (-0.02, 0.02), (0.53, 0.58))
    return (*MOP, lower, upper)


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

    def shot(
        self, model: tuple[Box, ...], forward: float, right: float, below: float, turn: float
    ) -> tuple[U8Array, BoolArray]:
        """The whole frame with `model` `forward` and `right` of the eye
        (cells), its base `below` it (walls), turned `turn` from facing
        away: (palette indices, where it is)."""
        x, y = self.centre + forward, self.centre + right
        placed = [PlacedBox(x, y, EYE - below, turn, b) for b in model]
        frame = self.renderer.render_indices(self.map, self.camera, (), placed).copy()
        return frame, frame != self.empty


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


# The staple gun: forward of the eye, to the right, below (cells, walls),
# turned in towards the middle of the view (three-quarters on: its side
# and the grip slot show).
GUN_AT = (0.34, 0.11, 0.15, math.radians(-68))
# The mop: rendered side on, then turned and enlarged on screen. Its pose
# at rest and the swing's frames, right to left: (the way its head points
# from the lower hand, degrees anticlockwise from the right of the screen;
# where that hand is, as fractions of the frame's width and height).
MOP_SCALE = 1.7
MOP_REST = (128.0, (0.8, 0.94))
MOP_SWING = (
    (70.0, (0.82, 0.92)),
    (100.0, (0.64, 0.94)),
    (135.0, (0.46, 0.94)),
    (165.0, (0.3, 0.96)),
)


def bake_held(config: RenderConfig | None = None) -> dict[str, tuple[HeldFrame, ...]]:
    """Every weapon's frames: name -> (at rest, then the frames of using
    it). The staple gun: at rest, firing (the lever down, kicked up a
    little). The mop: at rest, then the swing."""
    config = config or RenderConfig()
    baker = _Baker(config)
    forward, right, below, turn = GUN_AT
    rest = _cropped(*baker.shot(staple_gun_in_hand(False), forward, right, below, turn))
    fired = _cropped(*baker.shot(staple_gun_in_hand(True), forward, right, below, turn), dy=-6)
    # The mop: side on (from its left), far enough off to be all in view,
    # its middle at eye height.
    index, where = baker.shot(mop_in_hands(), 1.2, 0.0, 0.3, -math.pi / 2)
    w, h = config.width, config.height
    rows = np.nonzero(where.any(axis=0))[0]
    lowest, highest = float(rows[-1]), float(rows[0])  # the strings' ends, the handle's
    hand = (lowest - highest) * 0.385 / MOP_TOP  # the lower fist, up from the ends
    pivot = (w / 2, lowest - hand)

    def mop_pose(head: float, to: tuple[float, float]) -> HeldFrame:
        # Side on, the head points straight down the screen (270 degrees).
        turned, shown = _turned(
            index, where, head - 270.0, pivot, (to[0] * w, to[1] * h), MOP_SCALE
        )
        return _cropped(turned, shown)

    mop = (mop_pose(*MOP_REST), *(mop_pose(*pose) for pose in MOP_SWING))
    return {"staple_gun": (rest, fired), "mop": mop}


def draw_held(
    pixels: U8Array, frame: HeldFrame, light: float = 1.0, bob: tuple[int, int] = (0, 0)
) -> None:
    """Draw a weapon's frame over the view (`pixels`, [column][row]),
    shaded by `light` (0..1, the light where you stand), moved by `bob`."""
    w, h = pixels.shape
    left, top = frame.left + bob[0], frame.top + bob[1]
    fw, fh = frame.index.shape
    c0, r0 = max(0, -left), max(0, -top)
    c1, r1 = min(fw, w - left), min(fh, h - top)
    if c0 >= c1 or r0 >= r1:
        return
    level = int(light_level(np.array(min(1.0, max(0.0, light)))))
    shaded = COLORMAP[level][frame.index[c0:c1, r0:r1]]
    region = pixels[left + c0 : left + c1, top + r0 : top + r1]
    show = frame.opaque[c0:c1, r0:r1]
    region[show] = shaded[show]
