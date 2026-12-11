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
a dark corner) and bobs as you walk.
"""

import functools
import math
from dataclasses import dataclass, replace

import numpy as np

from ok_doomer.client.bakecache import Arrays, load_or_bake
from ok_doomer.client.boxes import (
    MOP,
    MOP_TOP,
    STAPLE_GUN,
    STAPLE_GUN_PRESSED,
    Box,
    PlacedBox,
    _texture,
    quarter_turned,
)
from ok_doomer.client.config import RenderConfig
from ok_doomer.client.palette import COLORMAP, CREAM, SAND, STEEL, U8Array, light_level
from ok_doomer.client.people import SKIN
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


_PALM, _SLEEVE = _skin(10.0), _sleeve()


def _arm(x: tuple[float, float], y: tuple[float, float], z: tuple[float, float]) -> Box:
    return Box(x, y, z, (_SLEEVE,) * 5)


def _back_of_hand() -> int:
    """In the player figure's skin (people.SKIN), as its hands are."""
    ramp, shade = SKIN
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), ramp, shade)
    c.paint(c.rect(0, 12, 0, 64), ramp, shade + 1.0)  # the knuckles' ridge, at the top
    c.paint(c.rect(0, 64, 0, 4) | c.rect(0, 64, 60, 64), ramp, shade - 2.5)  # its edges
    return _texture(c)


_BACK_OF_HAND, _SKIN = _back_of_hand(), _skin(SKIN[1] - 1.0)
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


def _hand() -> tuple[Box, ...]:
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
    skin = (_SKIN,) * 5
    web = Box((back - thick, back), (-side, side + thick), (bottom, top), skin)
    # The thumb's side, shorter: as wide, as high, not as far down.
    thumb = Box(x, (-side - thick, -side), (top - THUMB_LENGTH, top), skin)
    fingers = Box(x, (side, side + thick), (bottom, top), skin)
    # Just the white shirt's cuff: out of the back of the hand towards you
    # (your arm, held out), a little narrower and lower than the hand.
    sleeve = _arm(
        (back - thick - CUFF, back - thick),
        (-side - thick * 0.6, side + thick * 0.6),
        (bottom - 0.004, top - 0.008),
    )
    return (web, fingers, thumb, sleeve)


_GUN_HELD = _pitched(STAPLE_GUN)
_GUN_HELD_PRESSED = _pitched(STAPLE_GUN_PRESSED)


def staple_gun_in_hand(pressed: bool) -> tuple[Box, ...]:
    """The staple gun held as a gun, in your right hand."""
    return (*(_GUN_HELD_PRESSED if pressed else _GUN_HELD), *_hand())


MOP_HANDS = ((0.355, 0.415), (0.525, 0.585))  # walls up the handle: lower, upper


def mop_in_hands() -> tuple[Box, ...]:
    """The mop, upright, a hand round its handle at each hand's place: the
    back of the hand and its knuckles outward, in the player's skin."""
    w = (-0.026, 0.026)
    hand = (_SKIN, _BACK_OF_HAND, _SKIN, _BACK_OF_HAND, _SKIN)
    lower, upper = (Box(w, w, z, hand) for z in MOP_HANDS)
    return (*MOP, lower, upper)


# Fists (11 Dec 2026): a fist from behind, the back of the hand towards you
# with the knuckles raised along its front top, your shirt cuff under it
# (the forearm, going down out of the view). Model units (cells, walls):
# x forward, y right, z up from its base.
FIST = (0.022, 0.021, 0.04)  # half its depth, half its width; its height
FIST_CUFF = 0.05  # cells: the cuff, back towards you from the fist
KNUCKLES = 0.006  # walls: the ridge they make, up from the back of the hand


def _fingers() -> int:
    """The knuckles from behind: four fingers, grooves between them."""
    ramp, shade = SKIN
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), ramp, shade + 0.5)
    for u in (15, 31, 47):
        c.paint(c.rect(0, 64, u, u + 3), ramp, shade - 3.0)
    return _texture(c)


_FINGERS = _fingers()


def _fist(thumb_right: bool) -> tuple[Box, ...]:
    """A fist, its thumb on the inside (the left fist's on its right)."""
    hx, hy, h = FIST
    hand = (_SKIN, _SKIN, _BACK_OF_HAND, _SKIN, _BACK_OF_HAND)  # front, right, back, left, top
    fist = Box((-hx, hx), (-hy, hy), (0.0, h), hand)
    ridge = Box(
        (hx * 0.2, hx), (-hy, hy), (h, h + KNUCKLES), (_SKIN, _SKIN, _FINGERS, _SKIN, _FINGERS)
    )
    side = (hy, hy + 0.007) if thumb_right else (-hy - 0.007, -hy)
    thumb = Box((-hx * 0.4, hx), side, (h * 0.15, h * 0.6), (_SKIN,) * 5)
    # Under the back of the hand, so the hand shows above it.
    cuff = _arm((-hx - FIST_CUFF, -hx * 0.5), (-hy * 0.85, hy * 0.85), (-h * 0.6, h * 0.35))
    return (fist, ridge, thumb, cuff)


def _moved(boxes: tuple[Box, ...], dx: float, dy: float, dz: float) -> tuple[Box, ...]:
    return tuple(
        replace(
            b,
            x=(b.x[0] + dx, b.x[1] + dx),
            y=(b.y[0] + dy, b.y[1] + dy),
            z=(b.z[0] + dz, b.z[1] + dz),
        )
        for b in boxes
    )


FistAt = tuple[float, float, float]  # forward, right (cells), below the eye (walls)
# At rest: both fists low, either side, up from the bottom of the view.
FIST_REST: FistAt = (0.16, 0.085, 0.085)
# A jab (the right's; the left's mirrors it): out, up and in towards the
# middle, then back. Its frames: how far along, rest (0) to out (1).
FIST_OUT: FistAt = (0.27, 0.03, 0.065)
JAB = (0.55, 1.0, 0.7, 0.3)
FIST_DROP = 0.012  # walls: the other fist dips a little as one jabs


def _toward(a: FistAt, b: FistAt, t: float) -> FistAt:
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def fists_at(right: FistAt, left: FistAt) -> tuple[Box, ...]:
    """Both fists, each where it's put (the left's `right` is to the left:
    negative), as one model placed at the eye."""
    out: list[Box] = []
    for (forward, side, below), thumb_right in ((right, False), (left, True)):
        out += _moved(_fist(thumb_right), forward, side, -below)
    return tuple(out)


def fist_poses() -> list[tuple[FistAt, FistAt]]:
    """(right fist, left fist): at rest, then a right jab's frames, then a
    left's (they take turns: HeldWeapon)."""
    rest_r = FIST_REST
    rest_l = (FIST_REST[0], -FIST_REST[1], FIST_REST[2])
    out_l = (FIST_OUT[0], -FIST_OUT[1], FIST_OUT[2])
    poses = [(rest_r, rest_l)]
    dropped_l = (rest_l[0], rest_l[1], rest_l[2] + FIST_DROP)
    dropped_r = (rest_r[0], rest_r[1], rest_r[2] + FIST_DROP)
    poses += [(_toward(rest_r, FIST_OUT, t), dropped_l) for t in JAB]
    poses += [(dropped_r, _toward(rest_l, out_l, t)) for t in JAB]
    return poses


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


# The staple gun (held as a gun): forward of the eye, to the right, its
# middle below it (cells, walls), turned in a little: low, coming up from
# the bottom of the view, the top of the hand just showing.
GUN_AT = (0.3, 0.1, 0.11, math.radians(-8))
KICK = 0.008  # walls the gun jumps up as it fires (~6 pixels)
GUN_MUZZLE_UP = 0.079  # walls: the staples' way out (the nose's top) above the gun's middle


def muzzle(weapon: str, pitch: float) -> tuple[float, float, float] | None:
    """Where a weapon's shots come out of it as it's drawn: forward, right
    and up from the eye (cells, walls), looking at `pitch`; None for one that
    fires nothing (the mop). The picture stays put on the screen as you look
    up or down (the view's horizon moves, the gun doesn't), so the point
    behind it moves with the horizon."""
    if weapon != "staple_gun":
        return None
    forward, right, below, _ = GUN_AT
    return forward, right, GUN_MUZZLE_UP - below + math.tan(pitch) * forward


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


def bake_held(config: RenderConfig | None = None) -> dict[str, tuple[HeldFrame, ...]]:
    """Every weapon's frames: name -> (at rest, then the frames of using
    it). The staple gun: at rest, firing (the lever down, kicked up a
    little). The mop: at rest, then the swing. Fists: at rest, then a right
    jab, then a left (USES: one or the other each time)."""
    config = config or RenderConfig()
    baker = _Baker(config)
    forward, right, below, turn = GUN_AT
    rest = _cropped(*baker.shot(staple_gun_in_hand(False), forward, right, below, turn))
    # Firing, it kicks up: rendered higher (shifting the picture up instead
    # would leave a gap along the bottom of the view).
    fired = _cropped(*baker.shot(staple_gun_in_hand(True), forward, right, below - KICK, turn))
    # The mop: side on (from its left), far enough off to be all in view,
    # its middle at eye height.
    index, where = baker.shot(mop_in_hands(), 1.2, 0.0, 0.3, -math.pi / 2)
    w, h = config.width, config.height
    rows = np.nonzero(where.any(axis=0))[0]
    lowest, highest = float(rows[-1]), float(rows[0])  # the strings' ends, the handle's
    lower_hand = sum(MOP_HANDS[0]) / 2
    hand = (lowest - highest) * lower_hand / MOP_TOP  # the lower hand, up from the ends
    pivot = (w / 2, lowest - hand)

    def mop_pose(head: float, to: tuple[float, float], length: float) -> HeldFrame:
        # Side on, the head points straight down the screen (270 degrees).
        turned, shown = _turned(
            index, where, head - 270.0, pivot, (to[0] * w, to[1] * h), MOP_SCALE * length
        )
        return _cropped(turned, shown)

    mop = tuple(mop_pose(*pose) for pose in mop_poses())
    fists = tuple(
        _cropped(*baker.shot(fists_at(right, left), 0.0, 0.0, 0.0, 0.0))
        for right, left in fist_poses()
    )
    return {"staple_gun": (rest, fired), "mop": mop, "fists": fists}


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


# --- in the game ------------------------------------------------------------------------

# How long each frame of using a weapon shows (seconds), after its rest frame.
USE_FRAME_SECONDS = {"mop": 0.035, "staple_gun": 0.1, "fists": 0.05}
# A weapon whose frames of use are several turns, taken in turn: fists
# (a right jab, then a left).
USES = {"fists": 2}


def frames_to_arrays(held: dict[str, tuple[HeldFrame, ...]]) -> Arrays:
    """Every weapon's frames as named arrays (to keep: bakecache, heldview)."""
    out: Arrays = {}
    for name, frames in held.items():
        for k, f in enumerate(frames):
            out[f"{name}/{k}/index"], out[f"{name}/{k}/opaque"] = f.index, f.opaque
            out[f"{name}/{k}/at"] = np.array([f.left, f.top])
    return out


def frames_from_arrays(arrays: Arrays) -> dict[str, tuple[HeldFrame, ...]]:
    held: dict[str, dict[int, HeldFrame]] = {}
    for key in (k for k in arrays if k.endswith("/index")):
        name, k, _ = key.split("/")
        left, top = (int(v) for v in arrays[f"{name}/{k}/at"])
        index = arrays[key].astype(np.uint8)
        opaque = arrays[f"{name}/{k}/opaque"].astype(np.bool_)
        held.setdefault(name, {})[int(k)] = HeldFrame(index, opaque, left, top)
    return {name: tuple(fs[k] for k in sorted(fs)) for name, fs in held.items()}


@functools.cache
def _baked(config: RenderConfig) -> dict[str, tuple[HeldFrame, ...]]:
    """Baked once and kept (client/bakecache.py), for this resolution and
    field of view."""
    name = f"held-{config.width}x{config.height}-{config.fov_degrees:g}"
    return frames_from_arrays(load_or_bake(name, lambda: frames_to_arrays(bake_held(config))))


class HeldWeapon:
    """The weapon in your hands, frame by frame: at rest (swaying as you
    walk: client/bob.py); when the server says you've used it (your
    `Fired`), its frames of use in turn, then at rest again. Baked once
    (cached for later games)."""

    def __init__(self, config: RenderConfig) -> None:
        self.frames = _baked(config)
        self.used_at = -math.inf
        self.used = 0  # uses so far: which turn (a fist) this one is

    def fired(self, now: float) -> None:
        self.used_at = now
        self.used += 1

    def frame(self, weapon: str, now: float) -> HeldFrame | None:
        frames = self.frames.get(weapon)
        if not frames:
            return None
        elapsed = now - self.used_at  # infinite before the first use
        turns = USES.get(weapon, 1)
        uses = (len(frames) - 1) // turns  # frames in one use
        first = 1 + uses * ((self.used - 1) % turns)
        seconds = USE_FRAME_SECONDS.get(weapon, 0.1)
        if not 0.0 <= elapsed < uses * seconds:
            return frames[0]
        return frames[first + min(uses - 1, int(elapsed / seconds))]

    def draw(
        self,
        pixels: U8Array,
        weapon: str,
        now: float,
        light: float,
        sway: tuple[int, int] = (0, 0),
    ) -> None:
        """Draw it, moved by `sway` (Bob.sway) at rest: swinging, it doesn't
        sway (the swing's own motion is enough)."""
        frame = self.frame(weapon, now)
        if frame is not None:
            draw_held(pixels, frame, light, sway if frame is self.frames[weapon][0] else (0, 0))
