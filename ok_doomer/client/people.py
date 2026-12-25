"""People as voxel models in poses: the office worker (other players, until
the characters are drawn: GAME.md), standing, walking, crouching, jumping.

Each pose is a model baked into its own VIEWS frames (models.py), and a
separate sprite name, so the renderer needs nothing new: the game picks the
pose's name (client/animation.py) and the renderer the view, as for any
baked sprite.

Model axes (models.py): x out of his front, y to his right, z up; one
voxel = 1/64 of a wall (~4 cm). He's ~1.8 m (44 voxels), slim.

Built in three parts so a pose can move them:
- the upper body (belt up: torso, tie, head, hair), drawn upright with the
  hip at HIP_Z, then lowered to the pose's hip height and leaned forward
  about the hip (a true rotation, resampled, for the crouch: a lean by
  shear would keep its height);
- the legs, each a thigh and a shin as straight segments from the hip,
  swung forward (+) or back, the knee bent (+: the shin folds back);
- the arms, from the shoulders (where the upper body's lean put them),
  swung forward or back.
The hip's height is whatever puts the lower foot on the floor, unless a
pose holds it up (jumping: the feet tucked under, off the ground).
"""

import math
from dataclasses import dataclass, replace

import numpy as np
import numpy.typing as npt

from ok_doomer.client.models import GRID, VoxelModel
from ok_doomer.client.palette import (
    BLUE,
    BRICK,
    CREAM,
    GREY,
    MOSS,
    OCHRE,
    ORANGE,
    PINK,
    SAND,
    STEEL,
    WARM_GREY,
    WOOD,
)
from ok_doomer.shared.looks import DEFAULT, Look

HIP_Z = 20  # standing: the hip joint's height (the belt sits on it)
THIGH = 9  # voxels, hip to knee
SHIN = 9  # knee to ankle
SHOE = 2  # ankle to floor
SHOULDER = (0.5, 33.0)  # standing: x, z of the shoulder joints
ARM = 13  # shoulder to wrist (the sleeve)
HAND = 4
LEFT_Y, RIGHT_Y = (-4, -1), (1, 4)  # legs
LEFT_ARM_Y, RIGHT_ARM_Y = (-7, -5), (5, 7)
THICK_ARM_Y = ((-8, -5), (5, 8))  # a boss's arms: a voxel thicker
TROUSERS = (BLUE, 3.5)
SHIRT = (GREY, 13.5)
SKIN = (SAND, 12.0)
Colour = tuple[int, float]  # a ramp and its shade
# A look's choices (shared/looks.py) as colours: (ramp, shade). Skin's shade
# is the face's; the neck, ears and mouth are drawn darker from it.
SKINS: dict[str, Colour] = {
    "light": (SAND, 13.0), "pale": (SAND, 14.0), "tan": (SAND, 11.0),
    "brown": (WOOD, 10.0), "dark": (WOOD, 7.0),
}  # fmt: skip
HAIR_COLOURS: dict[str, Colour] = {
    "dark": (GREY, 2.5), "brown": (WOOD, 5.0), "fair": (OCHRE, 11.0),
    "red": (ORANGE, 7.0), "grey": (GREY, 9.5),
}  # fmt: skip
TOPS: dict[str, Colour] = {
    "white": SHIRT, "blue": (BLUE, 11.0), "pink": (PINK, 12.0),
    "cream": (CREAM, 12.0), "green": (MOSS, 10.0), "grey": (GREY, 8.5),
}  # fmt: skip
LEG_COLOURS: dict[str, Colour] = {
    "navy": TROUSERS, "grey": (GREY, 6.0), "black": (GREY, 2.0), "brown": (WOOD, 4.5),
}  # fmt: skip


def _shade(colour: Colour, by: float) -> Colour:
    return colour[0], max(0.0, min(15.0, colour[1] + by))


_HALF = GRID // 2


@dataclass(frozen=True, slots=True)
class Leg:
    swing: float = 0.0  # degrees: the thigh forward (+) or back from straight down
    knee: float = 0.0  # degrees: the shin folded back from the thigh's line
    out: float = 0.0  # degrees: the whole leg swung out to its side, about the hip


@dataclass(frozen=True, slots=True)
class Stance:
    left: Leg = Leg()
    right: Leg = Leg()
    left_arm: float = 0.0  # degrees forward (+) or back
    right_arm: float = 0.0
    arms_out: float = 0.0  # degrees: both arms raised out to their sides
    lean: float = 0.0  # degrees: the upper body forward about the hip
    hip: float | None = None  # hold the hip at this height (None: feet on the floor)


# A stride: left foot forward, legs passing (the right swinging through,
# its foot lifted), right foot forward, passing again. Arms swing against
# the legs.
WALK = (
    Stance(Leg(25, 5), Leg(-20, 10), left_arm=-20, right_arm=20),
    Stance(Leg(0, 0), Leg(10, 45), left_arm=0, right_arm=0),
    Stance(Leg(-20, 10), Leg(25, 5), left_arm=20, right_arm=-20),
    Stance(Leg(10, 45), Leg(0, 0), left_arm=0, right_arm=0),
)
STAND = Stance()
# Squatting, thighs level, leaning forward: 33 voxels (the game's crouch is 27:
# the head is big, and a lean steep enough to reach 27 looks like falling).
CROUCH = Stance(Leg(90, 120), Leg(85, 115), left_arm=25, right_arm=15, lean=30)
# In the air: knees drawn up and apart (so it reads from the front too),
# feet off the ground, arms forward a little (free for what's held).
JUMP = Stance(Leg(40, 70, out=14), Leg(15, 60, out=14), left_arm=30, right_arm=30, hip=HIP_Z)
# Hit: thrown back, arms flung up and out, a knee giving.
PAIN = Stance(Leg(-8, 5), Leg(12, 25), left_arm=70, right_arm=55, lean=-18)


@dataclass(frozen=True, slots=True)
class Outfit:
    """A figure's colours: a look's choices as colours (`outfit`), or an
    enemy's own (the Drone's green skin is no player's)."""

    skin: Colour
    hair: Colour
    top: Colour
    legs: Colour


def outfit(look: Look) -> Outfit:
    return Outfit(
        SKINS[look.skin], HAIR_COLOURS[look.hair_colour], TOPS[look.top], LEG_COLOURS[look.trousers]
    )


def office_worker(stance: Stance = STAND, look: Look = DEFAULT) -> VoxelModel:
    """An office worker as `look` has them (shared/looks.py: body type,
    hair, skin, top, trousers; brown shoes), in `stance`."""
    colours = outfit(look)
    return _figure(stance, _upper_body(look, colours), look.body, colours)


def _figure(
    stance: Stance, upper: VoxelModel, body: str, colours: Outfit, thick: bool = False
) -> VoxelModel:
    """A figure in `stance`: its upper body (`_upper_body`, perhaps
    changed), placed and leaned; legs and arms in its colours."""
    hip = stance.hip if stance.hip is not None else _hip_height(stance)
    legs = colours.legs
    m = VoxelModel(smooth=2)  # leaned and swung parts are staircases
    _place_upper_body(m, upper, hip, stance.lean)
    m.box((-2, 2), (-4, 4), (round(hip) - 4, round(hip)), *legs)  # the seat
    _leg(m, LEFT_Y, hip, stance.left, legs)
    _leg(m, RIGHT_Y, hip, stance.right, legs)
    shoulder = _rotated(SHOULDER, hip, stance.lean)
    left_y, right_y = (LEFT_ARM_Y, RIGHT_ARM_Y) if body == "1" else ((-6, -4), (4, 6))
    if thick:  # (a boss's) a voxel more each way: 3 across, 4 deep
        left_y, right_y = THICK_ARM_Y
    top, skin = colours.top, colours.skin
    _arm(m, left_y, shoulder, stance.left_arm, top, skin, stance.arms_out, thick)
    _arm(m, right_y, shoulder, stance.right_arm, top, skin, stance.arms_out, thick)
    return m


def lying(look: Look = DEFAULT) -> VoxelModel:
    """Dead: on their back on the floor, head towards -x (as standing, turned
    a quarter about y: up becomes back, front becomes up)."""
    return _laid_down(office_worker(STAND, look))


# Falling dead (the user, 21 Dec 2026: a few frames between standing and
# lying): the knees going, arms flung up, head back; then that, tipped
# back FALL_TILTS degrees a frame, before the corpse (`_laid_down`, 90).
FALLING = Stance(Leg(30, 65), Leg(12, 45), left_arm=75, right_arm=100, lean=-20)
FALL_TILTS = (0.0, 35.0, 65.0)
_BODY_HEIGHT = 46  # voxels, feet to the top of the head: what turns about its middle


def falling(figure: VoxelModel, degrees: float) -> VoxelModel:
    """A figure (in FALLING, say) tipped `degrees` back about the middle of
    its height, then down onto the floor: at 90 it's lying as `_laid_down`
    lays it (head towards -x, front up), so the frames lead into it."""
    if degrees == 0.0:
        return figure
    a = math.radians(degrees)
    c = _BODY_HEIGHT / 2
    xs = np.arange(GRID) - _HALF + 0.5  # target voxel centres, model x
    zs = np.arange(GRID) + 0.5
    tx, tz = np.meshgrid(xs, zs - c, indexing="ij")
    # Back to upright: where each target voxel came from.
    sx = tx * math.cos(a) + tz * math.sin(a)
    sz = -tx * math.sin(a) + tz * math.cos(a) + c
    ix = np.floor(sx + _HALF).astype(np.intp)
    iz = np.floor(sz).astype(np.intp)
    ok = (ix >= 0) & (ix < GRID) & (iz >= 0) & (iz < GRID)
    ix, iz = ix.clip(0, GRID - 1), iz.clip(0, GRID - 1)
    m = VoxelModel(smooth=2)
    for y in range(GRID):
        ramp = figure.ramp[:, y, :][ix, iz]
        take = ok & (ramp >= 0)
        m.ramp[:, y, :][take] = ramp[take]
        m.shade[:, y, :][take] = figure.shade[:, y, :][ix, iz][take]
        m.glow[:, y, :][take] = figure.glow[:, y, :][ix, iz][take]
    filled = np.nonzero((m.ramp >= 0).any(axis=(0, 1)))[0]
    if len(filled) and filled[0] > 0:  # down onto the floor
        drop = int(filled[0])
        m.ramp = np.roll(m.ramp, -drop, axis=2)
        m.shade = np.roll(m.shade, -drop, axis=2)
        m.glow = np.roll(m.glow, -drop, axis=2)
    return m


def _laid_down(standing: VoxelModel) -> VoxelModel:
    """A standing figure on its back on the floor (see `lying`)."""
    m = VoxelModel(smooth=2)
    # Standing's (x, z) -> lying's (x, z) = (HEAD_BACK - z, x + _HALF): the
    # model's front (+x) now faces up.
    height = 46
    for x in range(GRID):
        for z in range(height):
            lx, lz = _HALF + height // 2 - z, x - _HALF + 6
            if 0 <= lx < GRID and 0 <= lz < GRID:
                m.ramp[lx, :, lz] = standing.ramp[x, :, z]
                m.shade[lx, :, lz] = standing.shade[x, :, z]
                m.glow[lx, :, lz] = standing.glow[x, :, z]
    filled = np.nonzero((m.ramp >= 0).any(axis=(0, 1)))[0]
    if len(filled):  # down onto the floor
        drop = int(filled[0])
        m.ramp = np.roll(m.ramp, -drop, axis=2)
        m.shade = np.roll(m.shade, -drop, axis=2)
        m.glow = np.roll(m.glow, -drop, axis=2)
    return m


def _hip_height(stance: Stance) -> float:
    """High enough that the lower foot's sole is on the floor."""
    return SHOE + max(_leg_drop(stance.left), _leg_drop(stance.right))


def _leg_drop(leg: Leg) -> float:
    a, b = math.radians(leg.swing), math.radians(leg.swing - leg.knee)
    return (THIGH * math.cos(a) + SHIN * math.cos(b)) * math.cos(math.radians(leg.out))


def _upper_body(look: Look, colours: Outfit) -> VoxelModel:
    """Belt up, upright, the hip at HIP_Z: `look`'s build and hair style, in
    `colours`."""
    m = VoxelModel()
    hair, skin, top = colours.hair, colours.skin, colours.top
    m.box((-2, 3), (-4, 4), (20, 21), GREY, 2.0)  # belt
    m.box((2, 3), (-1, 1), (20, 21), OCHRE, 10.0)  # buckle
    if look.body == "1":
        m.box((-2, 3), (-5, 5), (21, 33), *_shade(top, 0.5))  # shirt, broad shoulders
        # Red tie down the front, a darker knot; the collar either side.
        m.box((3, 4), (-1, 1), (23, 31), BRICK, 8.0)
        m.box((3, 4), (0, 1), (22, 23), BRICK, 8.0)  # its point
        m.box((3, 4), (-1, 1), (31, 33), BRICK, 6.0)  # knot
        m.box((2, 4), (-3, -1), (32, 33), *_shade(top, 1.5))
        m.box((2, 4), (1, 3), (32, 33), *_shade(top, 1.5))
    else:
        m.box((-2, 3), (-4, 4), (21, 33), *_shade(top, 0.5))  # top, narrower shoulders
        m.box((2, 3), (-1, 1), (29, 33), *_shade(skin, -1.5))  # an open collar: a V of neck
        m.box((2, 3), (-2, -1), (31, 33), *_shade(skin, -1.5))
        m.box((2, 3), (1, 2), (31, 33), *_shade(skin, -1.5))
        m.box((2, 4), (-3, -2), (32, 33), *_shade(top, 1.5))  # the collar's points
        m.box((2, 4), (2, 3), (32, 33), *_shade(top, 1.5))
    # Neck and head.
    m.box((-1, 2), (-2, 2), (33, 35), *_shade(skin, -2.0))
    m.box((-3, 3), (-3, 3), (35, 42), *skin)
    for y in ((-4, -3), (3, 4)):
        m.box((-1, 1), y, (37, 40), *_shade(skin, -1.5))  # ears
    m.box((3, 4), (-1, 1), (37, 39), *_shade(skin, -1.0))  # nose
    m.box((2, 3), (-2, -1), (39, 40), GREY, 1.0)  # eyes
    m.box((2, 3), (1, 2), (39, 40), GREY, 1.0)
    m.box((2, 3), (-3, -1), (40, 41), *hair)  # eyebrows
    m.box((2, 3), (1, 3), (40, 41), *hair)
    m.box((2, 3), (-1, 1), (36, 37), *_shade(skin, -5.0))  # mouth
    _hair(m, look.hair, hair)
    return m


def _hair(m: VoxelModel, style: str, hair: Colour) -> None:
    """The hair, in `style` (shared/looks.py)."""
    sides = ((-4, -3), (3, 4))
    if style == "bald":  # a fringe of it round the back, above the ears
        m.box((-4, -3), (-3, 3), (38, 41), *hair)
        for y in sides:
            m.box((-3, 0), y, (39, 41), *hair)
        return
    m.box((-4, 3), (-3, 3), (42, 44), *hair)  # the top
    if style == "quiff":  # over the front, short at the back and sides
        m.box((0, 4), (-2, 2), (43, 45), *hair)
        m.box((-4, -3), (-3, 3), (36, 42), *hair)
        for y in sides:
            m.box((-3, 1), y, (40, 43), *hair)
    elif style == "short":
        m.box((-4, -3), (-3, 3), (38, 42), *hair)
        for y in sides:
            m.box((-3, 1), y, (40, 43), *hair)
    elif style == "bob":  # to the jaw, a fringe
        m.box((-4, -3), (-3, 3), (36, 43), *hair)
        for y in sides:
            m.box((-4, 2), y, (36, 43), *hair)
        m.box((2, 4), (-3, 3), (41, 43), *hair)
    elif style == "long":  # down past the shoulders at the back, over the ears
        m.box((-5, -3), (-4, 4), (29, 43), *hair)
        for y in sides:
            m.box((-4, 1), y, (33, 43), *hair)
        m.box((2, 4), (-3, 3), (41, 43), *hair)


def _rotated(point: tuple[float, float], hip: float, lean: float) -> tuple[float, float]:
    """Where a point of the upright upper body (x, z) ends up: lowered so
    its hip is at `hip`, leaned `lean` degrees forward about it."""
    x, z = point
    h = z - HIP_Z
    t = math.radians(lean)
    return x * math.cos(t) + h * math.sin(t), hip - x * math.sin(t) + h * math.cos(t)


def _place_upper_body(m: VoxelModel, upper: VoxelModel, hip: float, lean: float) -> None:
    """Copy the upper body into `m`, moved by `_rotated`: each voxel of `m`
    takes the upper body's voxel that lands there (nearest; resampled
    backwards, so no holes)."""
    t = math.radians(lean)
    xs = np.arange(GRID) - _HALF + 0.5  # voxel centres, model x
    zs = np.arange(GRID) + 0.5
    tx, tz = np.meshgrid(xs, zs - hip, indexing="ij")  # target, relative to the hip
    # Undo the lean: source x and height above the hip.
    sx = tx * math.cos(t) - tz * math.sin(t)
    sh = tx * math.sin(t) + tz * math.cos(t)
    ix = np.floor(sx + _HALF).astype(np.intp)
    iz = np.floor(sh + HIP_Z).astype(np.intp)
    ok = (ix >= 0) & (ix < GRID) & (iz >= HIP_Z) & (iz < GRID)
    ix, iz = ix.clip(0, GRID - 1), iz.clip(0, GRID - 1)
    for y in range(GRID):
        ramp = upper.ramp[:, y, :][ix, iz]
        take = ok & (ramp >= 0)
        m.ramp[:, y, :][take] = ramp[take]
        m.shade[:, y, :][take] = upper.shade[:, y, :][ix, iz][take]
        m.glow[:, y, :][take] = upper.glow[:, y, :][ix, iz][take]


def _segment(
    m: VoxelModel,
    y: tuple[int, int],
    start: tuple[float, float],
    end: tuple[float, float],
    width: tuple[float, float],
    colour: tuple[int, float],
    shift: tuple[float, float] = (0.0, 0.0),
) -> None:
    """A limb from `start` to `end` (x, z): a run of slabs, one per half
    voxel along it, each `width` (x from, to: about the line) wide, so a
    steep swing leaves no gaps. `shift`: how far out to the side (y) it is
    at its start and end (a limb swung out), `y` moved along by that."""
    (x0, z0), (x1, z1) = start, end
    s0, s1 = shift
    steps = max(1, math.ceil(2 * math.hypot(x1 - x0, z1 - z0, s1 - s0)))
    for k in range(steps + 1):
        f = k / steps
        x, z, dy = x0 + (x1 - x0) * f, z0 + (z1 - z0) * f, s0 + (s1 - s0) * f
        zi = math.floor(z)
        ys = (round(y[0] + dy), round(y[1] + dy))
        m.box((round(x + width[0]), round(x + width[1])), ys, (zi, zi + 1), *colour)


def _out(y: tuple[int, int], pivot_z: float, z: float, degrees: float) -> tuple[float, float]:
    """A point of a limb hanging from `pivot_z`, now at height `z`, swung
    `degrees` out to its side (the side `y` is on) about the pivot: (its
    sideways shift, its new height)."""
    if not degrees:
        return 0.0, z
    side = -1.0 if y[0] + y[1] < 0 else 1.0
    t, below = math.radians(degrees), pivot_z - z
    return side * below * math.sin(t), pivot_z - below * math.cos(t)


def _leg(
    m: VoxelModel, y: tuple[int, int], hip: float, leg: Leg, colour: Colour = TROUSERS
) -> None:
    a, b = math.radians(leg.swing), math.radians(leg.swing - leg.knee)
    knee = (THIGH * math.sin(a), hip - THIGH * math.cos(a))
    ankle = (knee[0] + SHIN * math.sin(b), knee[1] - SHIN * math.cos(b))
    top = hip - 0.5
    knee_dy, knee_z = _out(y, top, knee[1], leg.out)
    ankle_dy, ankle_z = _out(y, top, ankle[1], leg.out)
    knee, ankle = (knee[0], knee_z), (ankle[0], ankle_z)
    _segment(m, y, (0.0, top), knee, (-2, 2), colour, (0.0, knee_dy))
    _segment(m, y, knee, ankle, (-2, 2), colour, (knee_dy, ankle_dy))
    ax, az = ankle
    sole = math.floor(az) - SHOE
    foot = (round(y[0] + ankle_dy), round(y[1] + ankle_dy))
    m.box((round(ax - 2), round(ax + 4)), foot, (sole, sole + SHOE), WOOD, 4.0)  # shoe
    m.box((round(ax - 2), round(ax + 4)), foot, (sole, sole + 1), WOOD, 2.0)  # its sole


def _arm(
    m: VoxelModel,
    y: tuple[int, int],
    shoulder: tuple[float, float],
    swing: float,
    sleeve: Colour = SHIRT,
    skin: Colour = SKIN,
    out: float = 0.0,
    thick: bool = False,
) -> None:
    a = math.radians(swing)
    across = (-2.0, 2.0) if thick else (-1.5, 1.5)
    sx, sz = shoulder
    top = sz - 0.5
    wrist = (sx + ARM * math.sin(a), sz - ARM * math.cos(a))
    hand = (wrist[0] + HAND * math.sin(a), wrist[1] - HAND * math.cos(a))
    wrist_dy, wrist_z = _out(y, top, wrist[1], out)
    hand_dy, hand_z = _out(y, top, hand[1], out)
    wrist, hand = (wrist[0], wrist_z), (hand[0], hand_z)
    _segment(m, y, (sx, top), wrist, across, sleeve, (0.0, wrist_dy))
    _segment(m, y, wrist, hand, across, _shade(skin, -1.0), (wrist_dy, hand_dy))


# Holding something (client/holding.py): both arms forward, the right hand
# out in front at the waist, the left reaching after it, whatever the legs
# are doing. One armed body for every weapon; the weapon's drawn into its
# views at the right hand.
# -- the Office Drone (shared/enemies.py; GAME.md, Enemies) ---------------
#
# The office worker's figure as a 1980s pen-pusher gone wrong: bald, sickly
# green, in glasses with red eyes glowing through them (glow voxels: drawn
# unshaded, so they show in the dark), a short-sleeved cream shirt, a thin
# dark tie, a pocket protector with pens, grey trousers.
DRONE_OUTFIT = Outfit(skin=(MOSS, 10.0), hair=(GREY, 9.5), top=(CREAM, 13.0), legs=(GREY, 6.0))
DRONE_LOOK = Look(body="1", hair="bald")  # its build and hair style (its colours: above)
DRONE_EYE = (BRICK, 15.0)
# Stood waiting, a little hunched, arms hanging.
DRONE_STAND = Stance(left_arm=5, right_arm=5, lean=6)
# Its gait: a shuffle, not a walk (it's slow: shared/enemies.py). Short
# steps, the feet barely lifted, the arms hardly swinging, hunched over.
SHUFFLE = (
    Stance(Leg(10, 8), Leg(-8, 6), left_arm=2, right_arm=12, lean=10),
    Stance(Leg(0, 4), Leg(4, 16), left_arm=6, right_arm=6, lean=10),
    Stance(Leg(-8, 6), Leg(10, 8), left_arm=12, right_arm=2, lean=10),
    Stance(Leg(4, 16), Leg(0, 4), left_arm=6, right_arm=6, lean=10),
)

# Its swipe (shared/enemies.py, SWIPE): the wind-up, both arms raised over
# its head, rearing back on its heels (the warning: it shows from every
# side); the strike, both brought down in front, leaning into it, a foot
# forward.
DRONE_WIND_UP = Stance(Leg(8, 6), Leg(-10, 8), left_arm=165, right_arm=155, lean=-12)
DRONE_STRIKE = Stance(Leg(22, 14), Leg(-16, 6), left_arm=60, right_arm=70, lean=28)


def drone(stance: Stance = DRONE_STAND) -> VoxelModel:
    """The Office Drone in `stance`."""
    upper = _upper_body(DRONE_LOOK, DRONE_OUTFIT)
    for y in ((-3, -1), (1, 3)):  # the eyes, 2 x 2, where a worker's dark ones are
        upper.box((2, 3), y, (38, 40), *DRONE_EYE, glow=True)
    for y in ((-4, 0), (0, 4)):  # glasses: steel frames, the lenses open
        upper.box((3, 4), y, (38, 41), STEEL, 6.0)
    for y0 in (-3, 1):
        upper.ramp[_HALF + 3, _HALF + y0 : _HALF + y0 + 2, 38:40] = -1
    upper.box((3, 4), (-4, -2), (26, 30), CREAM, 15.0)  # pocket protector
    upper.box((3, 5), (-4, -3), (29, 32), BRICK, 9.0)  # pens: red, blue
    upper.box((3, 5), (-3, -2), (29, 32), STEEL, 4.0)
    upper.ramp[_HALF + 3, _HALF - 1 : _HALF + 1, 23:31] = -1  # the tie, thinner and dark
    upper.box((3, 4), (0, 1), (23, 31), GREY, 2.0)
    m = _figure(stance, upper, DRONE_LOOK.body, DRONE_OUTFIT)
    _short_sleeves(m, stance)
    return m


def drone_lying() -> VoxelModel:
    """The Drone dead on its back (its eyes still lit)."""
    return _laid_down(drone())


def _short_sleeves(m: VoxelModel, stance: Stance) -> None:
    """Bare forearms: the arms' sleeve below the elbow, skin."""
    hip = stance.hip if stance.hip is not None else _hip_height(stance)
    elbow = int(_rotated(SHOULDER, hip, stance.lean)[1]) - 7
    arms = np.zeros(m.ramp.shape, dtype=np.bool_)
    for y0, y1 in (LEFT_ARM_Y, RIGHT_ARM_Y):
        arms[:, _HALF + y0 : _HALF + y1, :elbow] = True
    sleeve = arms & (m.ramp == DRONE_OUTFIT.top[0])
    m.ramp[sleeve], m.shade[sleeve] = DRONE_OUTFIT.skin


# -- the Middle Manager (shared/enemies.py; GAME.md, Enemies) -------------
#
# The office worker's figure as a 1980s manager gone wrong: a navy suit
# with big shoulder pads, white shirt, a red tie, slicked-back black hair,
# the same sickly skin as the Drone's (paler) and its glowing red eyes.
# Upright and brisk where the Drone shuffles hunched.
MANAGER_OUTFIT = Outfit(skin=(MOSS, 12.0), hair=(GREY, 1.5), top=(BLUE, 5.0), legs=(BLUE, 4.0))
MANAGER_LOOK = Look(body="1", hair="short")
MANAGER_STAND = Stance(left_arm=4, right_arm=4)
# Its walk: the players' stride, a little shorter, arms swinging less.
STRIDE = (
    Stance(Leg(20, 5), Leg(-16, 10), left_arm=-14, right_arm=14),
    Stance(Leg(0, 0), Leg(8, 40), left_arm=0, right_arm=0),
    Stance(Leg(-16, 10), Leg(20, 5), left_arm=14, right_arm=-14),
    Stance(Leg(8, 40), Leg(0, 0), left_arm=0, right_arm=0),
)
# Its throw (shared/enemies.py, MEMO): the wind-up, the memo drawn back over
# its shoulder, the other arm pointing at you, leaning back (the warning);
# the throw, the arm come through in front, leaning into it, a foot forward.
MANAGER_WIND_UP = Stance(Leg(10, 4), Leg(-14, 8), left_arm=80, right_arm=205, lean=-10)
MANAGER_THROW = Stance(Leg(24, 10), Leg(-18, 6), left_arm=-10, right_arm=75, lean=18)


def manager(stance: Stance = MANAGER_STAND, memo: bool = False) -> VoxelModel:
    """The Middle Manager in `stance` (`memo`: a screwed-up memo in its
    right hand, ready to throw)."""
    upper = _upper_body(MANAGER_LOOK, MANAGER_OUTFIT)
    # The jacket open: the white shirt down the front, the red tie over it,
    # the lapels either side.
    upper.box((2, 3), (-3, 3), (21, 33), CREAM, 15.0)  # the shirt front
    upper.box((3, 4), (-1, 1), (23, 31), BRICK, 9.0)  # the tie over it
    upper.box((3, 4), (-1, 1), (31, 33), BRICK, 7.0)
    for y in ((-4, -2), (2, 4)):  # the jacket's lapels, either side of the shirt
        upper.box((2, 4), y, (24, 33), *_shade(MANAGER_OUTFIT.top, 1.0))
    upper.box((-2, 3), (-7, -5), (31, 34), *MANAGER_OUTFIT.top)  # shoulder pads
    upper.box((-2, 3), (5, 7), (31, 34), *MANAGER_OUTFIT.top)
    for y in ((-3, -1), (1, 3)):  # the eyes, 2 x 2, glowing
        upper.box((2, 3), y, (38, 40), *DRONE_EYE, glow=True)
    upper.box((-4, 3), (-3, 3), (42, 44), *MANAGER_OUTFIT.hair)  # slicked back, flat
    upper.box((-4, -3), (-3, 3), (38, 43), *MANAGER_OUTFIT.hair)
    m = _figure(stance, upper, MANAGER_LOOK.body, MANAGER_OUTFIT)
    if memo:
        hip = stance.hip if stance.hip is not None else _hip_height(stance)
        sx, sz = _rotated(SHOULDER, hip, stance.lean)
        a = math.radians(stance.right_arm)
        hx = sx + (ARM + HAND) * math.sin(a)
        hz = sz - 0.5 - (ARM + HAND) * math.cos(a)
        x0, z0 = round(hx) - 2, round(hz) - 2
        m.box((x0, x0 + 4), (RIGHT_ARM_Y[0] - 1, RIGHT_ARM_Y[1] + 1), (z0, z0 + 4), CREAM, 15.0)
    return m


def manager_lying() -> VoxelModel:
    """The Manager dead on its back (its eyes still lit)."""
    return _laid_down(manager())


def memo_ball() -> VoxelModel:
    """A memo screwed up into a ball, in flight (sprites.MEMO_SPRITE): a
    lumpy white ball MEMO_RADIUS voxels across its middle, grey creases."""
    m = VoxelModel()
    r = MEMO_RADIUS
    rng = np.random.default_rng(7)
    for x in range(-r, r + 1):
        for y in range(-r, r + 1):
            for z in range(-r, r + 1):
                d = math.sqrt(x * x + y * y + z * z)
                if d <= r + rng.uniform(-0.7, 0.3):
                    crease = rng.random() < 0.18
                    colour = (GREY, 11.0) if crease else (CREAM, 15.0 - rng.uniform(0, 1.5))
                    m.box((x, x + 1), (y, y + 1), (z + r, z + r + 1), *colour)
    return m


MEMO_RADIUS = 4  # voxels


ARMED_ARMS = (40.0, 50.0)  # degrees forward: left, right


def armed(stance: Stance) -> Stance:
    """`stance` holding something: the arms forward (ARMED_ARMS)."""
    left, right = ARMED_ARMS
    return replace(stance, left_arm=left, right_arm=right, arms_out=0.0)


def right_hand(stance: Stance, look: Look = DEFAULT) -> tuple[float, float, float]:
    """Where the right hand grips (x, y, z, model voxels: the middle of the
    hand), as `office_worker(stance, look)` draws it."""
    hip = stance.hip if stance.hip is not None else _hip_height(stance)
    sx, sz = _rotated(SHOULDER, hip, stance.lean)
    a = math.radians(stance.right_arm)
    reach = ARM + HAND / 2
    y = RIGHT_ARM_Y if look.body == "1" else (4, 6)
    return sx + reach * math.sin(a), (y[0] + y[1]) / 2, sz - 0.5 - reach * math.cos(a)


# The weapons as held, at the figure's scale (a voxel ~4 cm), each built
# with the grip at GRIP: the model's middle across, GRIP_Z up, so the
# weapon's drawn wherever the hand is.
GRIP_Z = 32


def held_staple_gun() -> VoxelModel:
    """The red hand tacker held like a gun, as in your own hands (client/
    viewmodel.py): its base (the steel staple track) facing ahead, the
    nose block up top, the black lever down its back, its end the grip in
    the hand."""
    m = VoxelModel()
    z = GRIP_Z
    m.box((-1, 0), (-1, 1), (z - 2, z + 5), GREY, 2.0)  # the lever, down the back: the grip
    m.box((0, 2), (-1, 1), (z, z + 6), BRICK, 9.0)  # the body
    m.box((-1, 3), (-1, 1), (z + 6, z + 8), BRICK, 7.0)  # the nose block, on top
    m.box((2, 3), (-1, 1), (z, z + 6), STEEL, 8.0)  # the base, its staple track: ahead
    return m


MOP_TILT = 20.0  # degrees: the handle leaning forward from upright
MOP_BELOW, MOP_ABOVE = 16, 18  # voxels of handle from the grip to the clamp, the other way


def held_mop() -> VoxelModel:
    """The string mop held head up, as you hold it to swing (the view's
    mop): the head up and a little forward, over the shoulder, the
    handle's end down by the knees. Built head down, then turned over
    about the grip."""
    m = VoxelModel(smooth=1)
    t = math.radians(MOP_TILT)
    ux, uz = -math.sin(t), math.cos(t)  # up the handle: back and up

    def at(along: float) -> tuple[float, float]:
        return along * ux, GRIP_Z + along * uz

    for k in range(-MOP_BELOW * 2, MOP_ABOVE * 2 + 1):  # the handle, half a voxel a step
        x, z = at(k / 2)
        m.box((round(x) - 1, round(x) + 1), (0, 2), (math.floor(z), math.floor(z) + 1), WOOD, 9.5)
    x, z = at(-MOP_BELOW)
    cx, cz = round(x), math.floor(z)
    m.box((cx - 1, cx + 2), (-1, 2), (cz - 2, cz + 1), STEEL, 10.0)  # the clamp
    for dx in range(-3, 4):  # the strings, hanging from it, a bit grubby
        for dy in range(-2, 4):
            if abs(dx) + abs(dy - 0.5) > 4.5:
                continue
            length = 6 - (abs(dx) + abs(dy)) // 2
            ramp, shade = (WARM_GREY, 9.0) if (dx * 3 + dy) % 4 == 0 else (CREAM, 12.0)
            m.box((cx + dx, cx + dx + 1), (dy - 1, dy), (cz - 2 - length, cz - 2), ramp, shade)
    # Head up: mirrored top to bottom about the grip (GRIP_Z is the grid's
    # middle, so that's the grid flipped), the strings now standing up.
    m.ramp, m.shade = m.ramp[:, :, ::-1].copy(), m.shade[:, :, ::-1].copy()
    return m


KEYBOARD_LONG, KEYBOARD_WIDE = 12, 5  # voxels: ~49 x 21 cm


def held_keyboard() -> VoxelModel:
    """The heavy PC keyboard as others see it held: in both hands across
    the front of the waist, on its long edge, keys to the holder (as
    you hold it: client/viewmodel.py), its cable hanging. (Upright by one
    end like a club until 24 Dec 2026: the user, "looks odd".)"""
    return _keyboard_across(GRIP_Z - 1, keys_out=False)


def held_keyboard_guard() -> VoxelModel:
    """Held up as a shield (right-click, its block: 23 Dec 2026): higher,
    over the chest, turned keys out."""
    return _keyboard_across(GRIP_Z + 4, keys_out=True)


def _keyboard_across(z: int, keys_out: bool) -> VoxelModel:
    """The keyboard on its long edge across the body from `z` up, built
    from the right hand (the grip) across to the left, so it's in front of
    the body's middle; its keys facing ahead (`keys_out`) or back."""
    m = VoxelModel()
    middle = (RIGHT_ARM_Y[0] + RIGHT_ARM_Y[1]) // 2  # the hand's way out from the middle
    y = (-middle - KEYBOARD_LONG // 2, -middle + KEYBOARD_LONG // 2 + 1)
    case, keys = ((1, 2), (2, 3)) if keys_out else ((1, 2), (0, 1))
    m.box(case, y, (z, z + KEYBOARD_WIDE + 1), CREAM, 11.0)
    for k in range((KEYBOARD_WIDE + 1) // 2):  # rows of keys along its face
        kz = z + 1 + 2 * k
        m.box(keys, (y[0] + 1, y[1] - 1), (kz, kz + 1), GREY, 8.5)
    if not keys_out:
        for k in range(4):  # the cable, coiling down from its left end
            m.box((1 + k % 2, 2 + k % 2), (y[0] + 1, y[0] + 2), (z - 1 - k, z - k), GREY, 3.0)
    return m


def held_nail_gun() -> VoxelModel:
    """The orange nail gun, held as a pistol: the barrel over the hand, the
    black magazine down its front, joined to the handle's foot."""
    m = VoxelModel()
    z = GRIP_Z
    m.box((-1, 1), (-1, 1), (z - 2, z + 3), ORANGE, 9.0)  # the handle
    m.box((-3, 5), (-1, 2), (z + 3, z + 7), ORANGE, 11.0)  # the body
    m.box((-1, 5), (0, 1), (z - 3, z - 2), ORANGE, 8.0)  # the bar along the foot
    m.box((5, 7), (0, 1), (z - 3, z + 5), GREY, 2.0)  # the magazine
    m.box((5, 8), (0, 1), (z + 5, z + 6), GREY, 3.0)  # the nose
    return m


def held_disk_drive() -> VoxelModel:
    """The cream disk drive, held from under: a flat box pointing ahead,
    its slot dark across the front, vents at the back, a black cable."""
    m = VoxelModel()
    z = GRIP_Z
    m.box((-4, 5), (-2, 3), (z + 1, z + 4), CREAM, 11.5)  # the case
    for y in (-2, 0, 2):
        m.box((-4, -2), (y, y + 1), (z + 3, z + 4), CREAM, 6.0)  # its slats
    m.box((5, 6), (-2, 3), (z + 1, z + 4), CREAM, 10.0)  # its front
    m.box((5, 6), (-1, 2), (z + 2, z + 3), GREY, 1.0)  # the slot
    m.box((-6, -4), (1, 2), (z + 1, z + 2), GREY, 2.0)  # the cable
    return m


HELD_MODELS = {
    "nail_gun": held_nail_gun,
    "disk_drive": held_disk_drive,
    "staple_gun": held_staple_gun,
    "mop": held_mop,
    "keyboard": held_keyboard,
    "keyboard_guard": held_keyboard_guard,  # (blocking: client/network.py)
}


# -- floor bosses (shared/bosses.py; GAME.md, Enemies, "The Boss") -----------
#
# One figure for every boss, a head taller and broader than the Manager
# (BOSS_SCALE: drawn at its type's height): the possessed skin and glowing
# eyes, slicked hair; what makes one boss another is a BossLook (its suit or
# shirtsleeves, its tie, braces, what it carries), and a boss with none of
# its own (a generated one) wears DEFAULT_BOSS_LOOK, a grey suit.


@dataclass(frozen=True, slots=True)
class BossLook:
    outfit: Outfit  # top: the jacket (or, with none, the shirt), legs: trousers
    jacket: bool = True  # a suit jacket, open over the shirt; else shirtsleeves
    shirt: Colour = (CREAM, 15.0)
    tie: Colour = (BRICK, 9.0)
    braces: Colour | None = None  # over the shirt, front and back
    held: str = ""  # in the left hand, standing and walking: "phone" (a brick phone)
    thrown: Colour = (CREAM, 15.0)  # what it throws, drawn in the hand winding up


DEFAULT_BOSS_LOOK = BossLook(
    Outfit(skin=(MOSS, 12.0), hair=(GREY, 2.5), top=(GREY, 7.0), legs=(GREY, 5.0))
)
# Floor 1's: the Sales Manager in shirtsleeves, red braces, a loud yellow
# tie, charcoal trousers, a brick phone always in his hand.
BOSS_LOOKS: dict[str, BossLook] = {
    "sales_manager": BossLook(
        Outfit(skin=(MOSS, 12.5), hair=(GREY, 1.0), top=(CREAM, 14.5), legs=(GREY, 3.5)),
        jacket=False,
        tie=(OCHRE, 15.0),
        braces=(BRICK, 8.0),
        held="phone",
        thrown=(STEEL, 15.0),
    ),
}
# Its size over the figure's: a head taller (0.8 walls to ~0.72), and
# bulkier than that: wider across the shoulders, deeper through the gut
# (the user, 23 Dec 2026: "make bulkier").
BOSS_TALL = 1.12
BOSS_WIDE = 1.4
BOSS_DEEP = 1.35

BOSS_STAND = Stance(Leg(4, 2, out=4), Leg(-4, 2, out=4), left_arm=8, right_arm=8, arms_out=8)
BOSS_STRIDE = (  # heavy, a swagger: arms swinging wide
    Stance(Leg(22, 6), Leg(-18, 12), left_arm=-18, right_arm=18, arms_out=8),
    Stance(Leg(0, 0), Leg(8, 40), left_arm=0, right_arm=0, arms_out=8),
    Stance(Leg(-18, 12), Leg(22, 6), left_arm=18, right_arm=-18, arms_out=8),
    Stance(Leg(8, 40), Leg(0, 0), left_arm=0, right_arm=0, arms_out=8),
)
# Its moves (shared/bosses.py), each a warning then the blow:
# - the charge: crouched low, leaning in, arms back (the warning); then
#   running, bent forward, shoulder first;
# - the volley: the Manager's throw, bigger;
# - the slam: both fists up over its head (the warning); then down on the
#   floor, crouched;
# - dazed: rocked back, arms out, a knee going.
BOSS_CHARGE_WIND_UP = Stance(Leg(40, 60), Leg(-25, 45), left_arm=-35, right_arm=-35, lean=35)
BOSS_CHARGING = Stance(Leg(45, 25), Leg(-35, 50), left_arm=50, right_arm=-45, lean=42)
BOSS_THROW_WIND_UP = Stance(Leg(10, 4), Leg(-14, 8), left_arm=80, right_arm=205, lean=-10)
BOSS_THROW = Stance(Leg(24, 10), Leg(-18, 6), left_arm=-10, right_arm=75, lean=18)
BOSS_SLAM_WIND_UP = Stance(
    Leg(6, 4, out=8), Leg(-6, 4, out=8), left_arm=172, right_arm=172, lean=-8
)
BOSS_SLAM = Stance(Leg(70, 100, out=10), Leg(55, 90, out=10), left_arm=55, right_arm=55, lean=45)
BOSS_DAZED = Stance(Leg(-6, 8), Leg(14, 30), left_arm=60, right_arm=40, arms_out=50, lean=-15)


def boss(
    look: BossLook = DEFAULT_BOSS_LOOK, stance: Stance = BOSS_STAND, hand: str = ""
) -> VoxelModel:
    """A boss in `look`, in `stance`, holding `hand` in the right ("thrown":
    what it throws, about to; its `look.held` in the left whatever)."""
    return scaled(_boss_figure(look, stance, hand), BOSS_DEEP, BOSS_WIDE, BOSS_TALL)


def _boss_figure(look: BossLook, stance: Stance, hand: str = "") -> VoxelModel:
    """The boss at the figure's size (`boss` scales it)."""
    o = look.outfit
    upper = _upper_body(MANAGER_LOOK, replace(o, top=look.shirt if not look.jacket else o.top))
    upper.box((-2, 3), (-6, 6), (21, 33), *_shade(look.shirt if not look.jacket else o.top, 0.5))
    upper.box((2, 3), (-3, 3), (21, 33), *look.shirt)  # the shirt front
    # The gut, pushing the shirt out over the belt, and a thick neck.
    upper.box((3, 5), (-4, 4), (19, 30), *_shade(look.shirt, -0.5))
    upper.box((5, 6), (-3, 3), (21, 28), *_shade(look.shirt, -1.0))
    upper.box((-2, 3), (-3, 3), (33, 36), *_shade(o.skin, -2.0))
    upper.box((6, 7), (-1, 1), (22, 28), *look.tie)  # a wide tie, over the gut
    upper.box((5, 6), (-1, 1), (28, 30), *look.tie)
    upper.box((3, 5), (-1, 1), (30, 31), *look.tie)
    upper.box((3, 4), (-1, 1), (31, 33), *_shade(look.tie, -2.0))
    if look.jacket:
        for y in ((-4, -2), (2, 4)):  # lapels
            upper.box((2, 4), y, (24, 33), *_shade(o.top, 1.0))
        upper.box((-2, 3), (-7, -5), (31, 34), *o.top)  # shoulder pads
        upper.box((-2, 3), (5, 7), (31, 34), *o.top)
    if look.braces is not None:
        for y in ((-4, -3), (3, 4)):  # up the front, over the shoulders, down the back
            upper.box((5, 6), y, (21, 28), *look.braces)  # (over the gut)
            upper.box((4, 5), y, (28, 31), *look.braces)
            upper.box((3, 4), y, (31, 33), *look.braces)
            upper.box((-3, -2), y, (21, 33), *look.braces)
            upper.box((-3, 4), y, (32, 33), *look.braces)
    for y in ((-3, -1), (1, 3)):  # the eyes, glowing
        upper.box((2, 3), y, (38, 40), *DRONE_EYE, glow=True)
    upper.box((-4, 3), (-3, 3), (42, 44), *o.hair)  # slicked back
    upper.box((-4, -3), (-3, 3), (38, 43), *o.hair)
    sleeves = replace(o, top=o.top if look.jacket else look.shirt)
    m = _figure(stance, upper, "1", sleeves, thick=True)
    hip = stance.hip if stance.hip is not None else _hip_height(stance)
    sx, sz = _rotated(SHOULDER, hip, stance.lean)

    def in_hand(arm: float, y: tuple[int, int]) -> tuple[int, int, tuple[int, int]]:
        a = math.radians(arm)
        hx = sx + (ARM + HAND) * math.sin(a)
        hz = sz - 0.5 - (ARM + HAND) * math.cos(a)
        return round(hx), round(hz), (y[0] - 1, y[1] + 1)

    if hand == "thrown":
        x, z, y = in_hand(stance.right_arm, THICK_ARM_Y[1])
        m.box((x - 2, x + 2), y, (z - 3, z + 2), *look.thrown)
    if (
        look.held == "phone"
    ):  # a brick phone: a tall dark block (9: the user, 23 Dec 2026), its aerial up
        x, z, y = in_hand(stance.left_arm, THICK_ARM_Y[0])
        m.box((x - 1, x + 2), y, (z - 4, z + 5), GREY, 3.0)
        m.box((x, x + 1), (y[0] + 1, y[0] + 2), (z + 5, z + 8), GREY, 1.0)
        m.box((x + 2, x + 3), (y[0] + 1, y[1] - 1), (z - 1, z + 3), STEEL, 10.0)  # its keys
    return m


def boss_lying(look: BossLook = DEFAULT_BOSS_LOOK) -> VoxelModel:
    """Beaten, on its back (its eyes still lit): its length is its height."""
    lying = _laid_down(_boss_figure(look, BOSS_STAND))
    return scaled(lying, BOSS_TALL, BOSS_WIDE, BOSS_DEEP)


def boss_falling(look: BossLook, degrees: float) -> VoxelModel:
    figure = falling(_boss_figure(look, FALLING), degrees)
    return scaled(figure, BOSS_DEEP, BOSS_WIDE, BOSS_TALL)


def scaled(
    model: VoxelModel, kx: float, ky: float | None = None, kz: float | None = None
) -> VoxelModel:
    """`model` kx times as deep, ky as wide and kz as tall (each kx if not
    given) about its feet's middle (nearest voxel), clipped to the grid."""
    ky = kx if ky is None else ky
    kz = kx if kz is None else kz
    out = VoxelModel(smooth=model.smooth)
    c = GRID // 2
    idx = np.arange(GRID)

    def across(k: float) -> tuple[npt.NDArray[np.intp], npt.NDArray[np.bool_]]:
        src = c + (idx + 0.5 - c) / k
        return np.clip(np.floor(src).astype(np.intp), 0, GRID - 1), (src >= 0) & (src < GRID)

    xs, in_x = across(kx)
    ys, in_y = across(ky)
    zsrc = (idx + 0.5) / kz
    zs, in_z = np.clip(np.floor(zsrc).astype(np.intp), 0, GRID - 1), zsrc < GRID
    pick = np.ix_(xs, ys, zs)
    out.ramp = np.where(
        in_x[:, None, None] & in_y[None, :, None] & in_z[None, None, :], model.ramp[pick], -1
    ).astype(np.int8)
    out.shade = model.shade[pick].copy()
    out.glow = model.glow[pick] & (out.ramp >= 0)
    return out


def brochure() -> VoxelModel:
    """A glossy sales brochure in flight, folded open: white pages, a red
    cover band and a blue logo block (sprites: what the Sales Manager throws)."""
    m = VoxelModel()
    m.box((-4, 4), (-3, 3), (0, 1), CREAM, 15.0)  # the pages
    m.box((-4, 4), (-3, -1), (1, 2), BRICK, 10.0)  # the cover, half open
    m.box((-1, 2), (1, 3), (1, 2), BLUE, 10.0)  # the logo
    return m


FLOPPY_RADIUS = 3  # voxels: half its side


def floppy() -> VoxelModel:
    """A 3.5-inch disk in flight, flat, spinning (client/standin.py turns
    it): blue, its steel shutter at the front, a white label behind."""
    m = VoxelModel()
    r = FLOPPY_RADIUS
    m.box((-r, r + 1), (-r, r + 1), (0, 1), BLUE, 11.0)
    m.box((r - 1, r + 1), (-1, 2), (0, 1), STEEL, 15.0)
    m.box((-r, -r + 3), (-2, 3), (0, 1), CREAM, 15.0)
    return m


def slam_dust() -> VoxelModel:
    """A puff of carpet dust thrown up by a slam's ring (sprites: drawn
    round the ring)."""
    m = VoxelModel()
    rng = np.random.default_rng(11)
    for x in range(-5, 6):
        for y in range(-5, 6):
            for z in range(0, 9):
                if x * x + y * y + (z - 3) ** 2 <= 25 + rng.uniform(-6, 2):
                    m.box((x, x + 1), (y, y + 1), (z, z + 1), WARM_GREY, 11.0 + rng.uniform(-2, 2))
    return m
