"""Sprite art: things drawn as flat pictures that always face the camera.

A sprite image is 64x64 and spans one cell wide and one wall tall, standing on
the floor. So texels are the same size as on walls, and something meant to
hang from the ceiling (a light) is simply drawn at the top of the image.

Sprites are keyed by thing type name (ok_doomer/shared/things.py). Things with no
sprite (spawn points) are invisible.

Most sprites are one picture, the same from every side. A sprite can instead
have VIEWS frames round the thing (Doom's had 8), baked
from a voxel model (ok_doomer/client/models.py); the renderer picks the frame
for the direction the thing is seen from, using its map angle.
"""

import math
from dataclasses import dataclass, replace

import numpy as np
import numpy.typing as npt

from ok_doomer.client import people
from ok_doomer.client.bakecache import Arrays, load_or_bake
from ok_doomer.client.models import VIEWS, VoxelModel, bake, view_for
from ok_doomer.client.palette import (
    BLUE,
    CREAM,
    GREEN,
    GREY,
    OCHRE,
    SAND,
    STEEL,
    WARM_GREY,
    WOOD,
    U8Array,
)
from ok_doomer.client.pixelart import ART_SIZE, BoolArray, Canvas, noise
from ok_doomer.shared.bosses import BOSS_TYPES
from ok_doomer.shared.looks import DEFAULT as DEFAULT_LOOK
from ok_doomer.shared.looks import Look


@dataclass(frozen=True, slots=True)
class Sprite:
    index: U8Array  # [frame][u][v] palette indices; 1 frame, or one per view
    opaque: BoolArray  # [frame][u][v] True where the sprite is drawn
    fullbright: bool = False  # emits light: not darkened by distance
    on_ceiling: bool = False  # hangs from the ceiling, so ignores desks below it
    # Baked views (models.py) are seen from above: `sink` image rows hang below
    # the base line, and the model reaches `reach` cells towards you, so it's
    # depth-tested from its near side, not its centre (or the desk top in front
    # of the centre would hide the keyboard).
    sink: int = 0
    reach: float = 0.0
    # For drawing one into another (client/holding.py): a body's or a held
    # weapon's depth per pixel (models.Baked.depth), a body's right hand
    # (people.right_hand, model voxels), a weapon's lowest voxel.
    depth: npt.NDArray[np.float32] | None = None
    hand: tuple[float, float, float] | None = None
    lowest: float = 0.0
    # [frame][u][v]: lit by itself, never shaded (a Drone's eyes); None: no
    # such pixel (`fullbright` is the whole sprite).
    glow: BoolArray | None = None

    def frame(self, viewer_angle: float, facing: float) -> int:
        """The frame to show to a viewer in direction `viewer_angle` from the
        thing (radians, as map angles), for a thing facing `facing`."""
        if len(self.index) == 1:
            return 0
        return view_for((viewer_angle - facing) % math.tau)


def _finish(canvas: Canvas, fullbright: bool = False, on_ceiling: bool = False) -> Sprite:
    return Sprite(
        np.ascontiguousarray(canvas.index.T[None]),
        np.ascontiguousarray(canvas.opaque.T[None]),
        fullbright,
        on_ceiling,
    )


# Scale: the image spans floor to ceiling, and an office ceiling is ~2.7 m, so
# one pixel is ~4 cm of height. Heights are real-world; widths are exaggerated
# ~1.3x (as Doom did) so small things stay readable. Collision footprints in
# ok_doomer/shared/things.py match these widths.


def desk() -> Sprite:
    """Desk 0.75 m high, beige PC on top reaching ~1.4 m."""
    c = Canvas()
    rng = np.random.default_rng(11)
    grain = 7 + noise(rng, 16) * 1.5
    c.paint(c.rect(47, 64, 12, 52), WOOD, grain)  # front panel
    c.paint(c.rect(47, 64, 12, 14) | c.rect(47, 64, 50, 52), WOOD, 5.0)  # edges
    c.paint(c.rect(52, 53, 34, 50) | c.rect(58, 59, 34, 50), WOOD, 4.0)  # drawer lines
    c.paint(c.rect(55, 56, 40, 44) | c.rect(61, 62, 40, 44), GREY, 12.0)  # handles
    c.paint(c.rect(45, 47, 10, 54), WOOD, 10.0)  # desktop
    # Beige PC: CRT monitor on a system unit, keyboard in front.
    c.paint(c.rect(41, 45, 19, 45), SAND, 10.0)  # system unit
    c.paint(c.rect(42, 43, 36, 42), GREY, 3.0)  # floppy slot
    c.paint(c.rect(29, 41, 22, 42), SAND, 11.0)  # monitor case
    c.paint(c.rect(29, 41, 40, 42), SAND, 8.0)  # side shading
    c.paint(c.rect(31, 39, 24, 38), GREEN, 1.0)  # screen
    for row, length in ((32, 9), (34, 12), (36, 6)):
        c.paint(c.rect(row, row + 1, 25, 25 + length), GREEN, 13.0)  # green text
    c.paint(c.rect(44, 45, 22, 40), WARM_GREY, 11.0)  # keyboard
    return _finish(c)


def exit_sign() -> Sprite:
    c = Canvas()
    c.paint(c.rect(0, 8, 31, 33), GREY, 6.0)  # hanging rod
    c.paint(c.rect(8, 24, 13, 51), GREEN, 9.0)  # sign
    c.paint(c.rect(8, 9, 13, 51) | c.rect(23, 24, 13, 51), GREEN, 6.0)  # edges
    c.text("EXIT", 11, 17, CREAM, 15.0, scale=2)
    return _finish(c, fullbright=True, on_ceiling=True)


# Tags over a class's charge sources (GAME.md, "Specials"): a small icon
# floating over each one with charge left for you, drawn as it is (lit
# by nothing: it reads in the dark), at its foot (the sprite's bottom is
# the height the client sets: client/session.py, charge_tags).
TAG_SPRITES = {"it_guy": "tag_it_guy", "caretaker": "tag_caretaker"}
# ~10-13 pixels, ~25-30 cm, spinning, as a coin on edge does, one of
# TAG_POSES poses a turn (client/session.py picks one by the clock).
TAG_SCALE = 1.0
TAG_POSES = 12


def tag_name(role: str, k: int) -> str:
    return f"{TAG_SPRITES[role]}_{k % TAG_POSES}"


def _spun(icon: Sprite, k: int) -> Sprite:
    """An icon (drawn at its foot, middle column 32) shrunk by TAG_SCALE
    and turned k / TAG_POSES of a turn about its upright middle: squashed
    across by the turn's cosine (its back, mirrored)."""
    turn = math.cos(k * math.tau / TAG_POSES)
    across = max(abs(turn), 0.12) * TAG_SCALE * (1 if turn >= 0 else -1)
    u = np.arange(ART_SIZE)
    src_u = np.round(ART_SIZE / 2 - 0.5 + (u - ART_SIZE / 2 + 0.5) / across).astype(np.intp)
    src_v = np.round(ART_SIZE - 1 - (ART_SIZE - 1 - u) / TAG_SCALE).astype(np.intp)
    inside_u, inside_v = (src_u >= 0) & (src_u < ART_SIZE), src_v >= 0
    su, sv = src_u.clip(0, ART_SIZE - 1), src_v.clip(0, ART_SIZE - 1)
    # Sprite arrays are [view][column][row]
    index = icon.index[0][su[:, None], sv[None, :]]
    opaque = icon.opaque[0][su[:, None], sv[None, :]] & inside_u[:, None] & inside_v[None, :]
    return Sprite(index[None].copy(), opaque[None].copy(), fullbright=True)


def _pixels(rows: tuple[str, ...], colours: dict[str, tuple[int, float]]) -> Sprite:
    """An icon drawn pixel by pixel at its foot, in the middle: a row of
    letters each, a letter a colour (ramp, shade); "." clear."""
    c = Canvas()
    top, left = ART_SIZE - len(rows), (ART_SIZE - len(rows[0])) // 2
    for v, row in enumerate(rows):
        for u, letter in enumerate(row):
            if letter in colours:
                c.paint(c.rect(top + v, top + v + 1, left + u, left + u + 1), *colours[letter])
    return _finish(c, fullbright=True)


# The tags drawn at the size they show (the user found the glove, drawn
# bigger and shrunk, a mess, 22 Dec 2026), each with a black edge so it
# reads against anything.
FLOPPY_TAG = (  # after a real 3.5-inch disk (the user's picture, 22 Dec 2026)
    "kkkkkkkkkkkk",
    "kbbssssswsbk",
    "kbbssssswsbk",
    "kbbssssswsbk",
    "kbbsssssssbk",
    "kbbbbbbbbbbk",
    "kbWWWWWWWWbk",
    "kbWllllllWbk",
    "kbWWWWWWWWbk",
    "kbWllllllWbk",
    "kkWWWWWWWWbk",
    "kkkkkkkkkkkk",
)
# A warning triangle with a bold "!" (the user's pick, 22 Dec 2026: the
# biohazard mark itself only reads at ~30 pixels across; it's on the
# clinical bin, big)
HAZARD_TAG = (
    ".......kk.......",
    "......kkkk......",
    "......kyyk......",
    ".....kyyyyk.....",
    ".....kyKKyk.....",
    "....kyyKKyyk....",
    "....kyyKKyyk....",
    "...kyyyKKyyyk...",
    "...kyyyKKyyyk...",
    "..kyyyyyyyyyyk..",
    "..kyyyyKKyyyyk..",
    ".kyyyyyKKyyyyyk.",
    ".kyyyyyyyyyyyyk.",
    "kkkkkkkkkkkkkkkk",
)


def floppy_tag() -> Sprite:
    """A 3.5-inch floppy: the IT Guy's. Blue, a silver shutter at the top
    with its slot to the right, a white label ruled with lines, the
    write-protect notch bottom left."""
    return _pixels(
        FLOPPY_TAG,
        {"k": (GREY, 0.0), "b": (BLUE, 9.0), "s": (STEEL, 14.0), "w": (GREY, 2.0),
         "W": (CREAM, 15.0), "l": (GREY, 6.0)},
    )  # fmt: skip


def hazard_tag() -> Sprite:
    """A yellow warning triangle, a black "!" on it: the Caretaker's."""
    return _pixels(HAZARD_TAG, {"k": (GREY, 0.0), "y": (OCHRE, 15.0), "K": (GREY, 0.0)})


def _baked(
    model: VoxelModel,
    fullbright: bool = False,
    hand: tuple[float, float, float] | None = None,
    depth: bool = False,
    lowest: float = 0.0,
) -> Sprite:
    """A model baked into its views; with its depth kept, for drawing into
    or with another (`depth`: a weapon; a `hand`: a body that holds one)."""
    baked = bake(model)
    keep = baked.depth if depth or hand is not None else None
    glow = baked.glow if baked.glow.any() else None
    return Sprite(
        baked.index, baked.opaque, fullbright, sink=baked.sink, reach=baked.reach,
        depth=keep, hand=hand, lowest=lowest, glow=glow,
    )  # fmt: skip


# Other players: the office worker (client/people.py), a sprite per pose;
# client/animation.py picks one each frame.
PLAYER_SPRITE = "office_worker"
PLAYER_WALK = tuple(f"{PLAYER_SPRITE}_walk_{i + 1}" for i in range(len(people.WALK)))
PLAYER_CROUCH = f"{PLAYER_SPRITE}_crouch"
PLAYER_JUMP = f"{PLAYER_SPRITE}_jump"
PLAYER_PAIN = f"{PLAYER_SPRITE}_pain"  # just hit
PLAYER_DEAD = f"{PLAYER_SPRITE}_dead"  # lying on the floor
# Falling to it, in turn (people.FALL_TILTS), just after dying.
PLAYER_FALL = tuple(f"{PLAYER_SPRITE}_fall_{i + 1}" for i in range(len(people.FALL_TILTS)))


# Each pose holding something (`people.armed`: the arms forward): the
# sprite's name with ARMED after it. What's held is drawn in at the hand
# (client/holding.py), one weapon sprite each (HELD_SPRITES).
ARMED = "_armed"
ARMED_STANCES: dict[str, people.Stance] = {
    PLAYER_SPRITE: people.STAND,
    **dict(zip(PLAYER_WALK, people.WALK, strict=True)),
    PLAYER_CROUCH: people.CROUCH,
    PLAYER_JUMP: people.JUMP,
    PLAYER_PAIN: people.PAIN,
}
HELD_SPRITES = {weapon: f"held_{weapon}" for weapon in people.HELD_MODELS}


def armed_name(pose: str) -> str:
    """A pose's sprite holding something (as it is, if there's none)."""
    return pose + ARMED if pose in ARMED_STANCES else pose


def player_sprites(look: Look = DEFAULT_LOOK) -> dict[str, Sprite]:
    """Every pose, and every pose armed (with its hand, and depth), baked,
    by sprite name in the default look (`look_name` for another)."""
    out = {name: _baked(model) for name, model in player_poses(look).items()}
    for name, stance in ARMED_STANCES.items():
        holding = people.armed(stance)
        model = people.office_worker(holding, look)
        out[armed_name(name)] = _baked(model, hand=people.right_hand(holding, look))
    return out


def held_sprites() -> dict[str, Sprite]:
    """Each weapon as held, baked with its depth (and how low it reaches)."""
    out = {}
    for weapon, build in people.HELD_MODELS.items():
        model = build()
        lowest = float(np.nonzero((model.ramp >= 0).any(axis=(0, 1)))[0][0])
        out[HELD_SPRITES[weapon]] = _baked(model, depth=True, lowest=lowest)
    return out


def player_poses(look: Look = DEFAULT_LOOK) -> dict[str, VoxelModel]:
    """Every pose of the player figure in `look`, by its sprite name (for
    the default look; another look's names are these with "@" and its code
    after: `look_name`)."""
    return {
        PLAYER_SPRITE: people.office_worker(people.STAND, look),
        **{
            name: people.office_worker(st, look)
            for name, st in zip(PLAYER_WALK, people.WALK, strict=True)
        },
        PLAYER_CROUCH: people.office_worker(people.CROUCH, look),
        PLAYER_JUMP: people.office_worker(people.JUMP, look),
        PLAYER_PAIN: people.office_worker(people.PAIN, look),
        **{
            name: people.falling(people.office_worker(people.FALLING, look), tilt)
            for name, tilt in zip(PLAYER_FALL, people.FALL_TILTS, strict=True)
        },
        PLAYER_DEAD: people.lying(look),
    }


def look_name(pose: str, code: str) -> str:
    """A pose's sprite name in the look with this code ("": the default)."""
    return pose if not code or code == DEFAULT_LOOK.code else f"{pose}@{code}"


def player_sprite_name(player_id: int) -> str:
    """The sprite for a player standing (one look for everyone, for now)."""
    return PLAYER_SPRITE


# Enemies (shared/enemies.py): a sprite per pose, named for the type. None
# is named the type itself: that's the map thing's name, and a thing with a
# sprite of its name is drawn where the map puts it (render.
# sprites_from_things), standing still, alive or dead. The client draws
# enemies from the world instead (client/animation.py picks the pose).
@dataclass(frozen=True, slots=True)
class EnemyArt:
    stand: str
    move: tuple[str, ...]  # its gait's frames, in order
    pain: str  # just hit
    dead: str  # lying where it fell
    wind_up: str  # its swing (EnemyAttack), the warning
    strike: str  # its swing landing
    fall: tuple[str, ...]  # falling dead, in turn, before it lies `dead`
    # A boss's (shared/bosses.py): each move kind's wind-up and blow (a
    # charge's blow is its rush, held through it), and dazed.
    moves: tuple[tuple[str, str, str], ...] = ()  # (kind, wind-up, blow)
    dazed: str = ""

    def poses(self, kind: str) -> tuple[str, str]:
        """An attack kind's wind-up and blow: its own, or the usual pair."""
        for k, wind_up, blow in self.moves:
            if k == kind:
                return wind_up, blow
        return self.wind_up, self.strike

    @classmethod
    def named(cls, enemy: str, moves: int) -> "EnemyArt":
        move = tuple(f"{enemy}_move_{i + 1}" for i in range(moves))
        fall = tuple(f"{enemy}_fall_{i + 1}" for i in range(len(people.FALL_TILTS)))
        return cls(
            f"{enemy}_stand",
            move,
            f"{enemy}_pain",
            f"{enemy}_dead",
            f"{enemy}_wind_up",
            f"{enemy}_strike",
            fall,
        )


BOSS_MOVES = ("charge", "throw", "slam")  # shared/bosses.py's kinds, each its poses


def boss_art(name: str) -> EnemyArt:
    """A boss's sprite names: the usual, and its moves' and dazed."""
    plain = EnemyArt.named(name, len(people.BOSS_STRIDE))
    moves = tuple((k, f"{name}_{k}_wind_up", f"{name}_{k}") for k in BOSS_MOVES)
    return replace(plain, moves=moves, dazed=f"{name}_dazed")


ENEMY_ART = {
    "drone": EnemyArt.named("drone", len(people.SHUFFLE)),
    "manager": EnemyArt.named("manager", len(people.STRIDE)),
    **{name: boss_art(name) for name in BOSS_TYPES},
}


def enemy_sprites() -> dict[str, Sprite]:
    """Every enemy's poses, baked."""
    drone, manager = ENEMY_ART["drone"], ENEMY_ART["manager"]
    return {
        drone.stand: _baked(people.drone()),
        **{n: _baked(people.drone(st)) for n, st in zip(drone.move, people.SHUFFLE, strict=True)},
        drone.pain: _baked(people.drone(people.PAIN)),
        drone.dead: _baked(people.drone_lying()),
        drone.wind_up: _baked(people.drone(people.DRONE_WIND_UP)),
        drone.strike: _baked(people.drone(people.DRONE_STRIKE)),
        manager.stand: _baked(people.manager()),
        **{
            n: _baked(people.manager(st)) for n, st in zip(manager.move, people.STRIDE, strict=True)
        },
        manager.pain: _baked(people.manager(people.PAIN)),
        manager.dead: _baked(people.manager_lying()),
        manager.wind_up: _baked(people.manager(people.MANAGER_WIND_UP, memo=True)),
        manager.strike: _baked(people.manager(people.MANAGER_THROW)),
        **{
            name: _baked(people.falling(figure(people.FALLING), tilt))
            for art, figure in ((drone, people.drone), (manager, people.manager))
            for name, tilt in zip(art.fall, people.FALL_TILTS, strict=True)
        },
        **{n: sprite for boss in BOSS_TYPES for n, sprite in boss_sprites(boss).items()},
    }


def boss_sprites(name: str) -> dict[str, Sprite]:
    """A boss's poses, baked, in its look (people.BOSS_LOOKS; a boss with
    none of its own, a generated one, people.DEFAULT_BOSS_LOOK)."""
    look = people.BOSS_LOOKS.get(name, people.DEFAULT_BOSS_LOOK)
    art = ENEMY_ART[name]
    poses = {
        "charge": (people.BOSS_CHARGE_WIND_UP, people.BOSS_CHARGING, ""),
        "throw": (people.BOSS_THROW_WIND_UP, people.BOSS_THROW, "thrown"),
        "slam": (people.BOSS_SLAM_WIND_UP, people.BOSS_SLAM, ""),
    }
    out = {
        art.stand: _baked(people.boss(look)),
        **{
            n: _baked(people.boss(look, st))
            for n, st in zip(art.move, people.BOSS_STRIDE, strict=True)
        },
        art.pain: _baked(people.boss(look, people.PAIN)),
        art.dead: _baked(people.boss_lying(look)),
        art.wind_up: _baked(people.boss(look, people.BOSS_THROW_WIND_UP, "thrown")),
        art.strike: _baked(people.boss(look, people.BOSS_THROW)),
        art.dazed: _baked(people.boss(look, people.BOSS_DAZED)),
        **{
            n: _baked(people.boss_falling(look, tilt))
            for n, tilt in zip(art.fall, people.FALL_TILTS, strict=True)
        },
    }
    for kind, wind_up, blow in art.moves:
        before, after, hand = poses[kind]
        out[wind_up] = _baked(people.boss(look, before, hand))
        out[blow] = _baked(people.boss(look, after))
    return out


# A memo in flight (an enemy's throw: shared/enemies.py, MEMO): a screwed-up
# ball of paper, baked from voxels (people.memo_ball); round, so no tumble.
# Drawn centred on its flight (client/network.py).
MEMO_SPRITE = "memo"
MEMO_MIDDLE = people.MEMO_RADIUS  # texels: its centre above the sprite's base
# What else enemies throw, by projectile kind (its attack's name): the
# sprite and its middle above its base, in texels. A thrown thing without
# its own (a generated boss's) is drawn as a memo.
THROWN: dict[str, tuple[str, int]] = {
    MEMO_SPRITE: (MEMO_SPRITE, MEMO_MIDDLE),
    "brochure": ("brochure", 1),
}
# A boss's slam ring: puffs of dust round it (client/network.py), ~DUST_GAP apart.
SLAM_DUST = "slam_dust"
DUST_GAP = 0.45  # cells


# A staple in flight, drawn as pixel lines, not rendered: at its size (a
# few texels) a rendered U comes out as blobs. For each of STAPLE_POSES
# tumbling end over end (about the axis across its flight) and each view
# round it (models.VIEWS, picked by the renderer as players' are), the U's
# centre line is turned and laid flat as you'd see it, then drawn one pixel
# wide: from behind or in front, the U, flipping; going round to the side
# it narrows; side on, a line turning over. Lit by itself: a glint. Drawn
# by client/standin.py.
STAPLE_SPRITE = "staple"
STAPLE_POSES = 8
STAPLE_MIDDLE = 6  # texels: the tumble's centre above the sprite's base
_STAPLE_HALF, _STAPLE_LEGS = 3.0, 3.5  # texels: half the crown's width, the legs' length


def staple_frames(k: int) -> Sprite:
    """Pose k (k / STAPLE_POSES of a turn end over end), every view."""
    h, legs = _STAPLE_HALF, _STAPLE_LEGS
    middle = -legs * legs / (2 * h + 2 * legs)  # along x: the wire's middle
    turn = k * math.tau / STAPLE_POSES
    cos_t, sin_t = math.cos(turn), math.sin(turn)

    def placed(x: float, y: float) -> tuple[float, float, float]:
        x -= middle  # turned about the y axis (across the flight): x forward, z up
        return x * cos_t, y, x * sin_t

    crown = (placed(0.0, -h), placed(0.0, h))
    lines = [crown, (crown[0], placed(-legs, -h)), (crown[1], placed(-legs, h))]
    index = np.zeros((VIEWS, ART_SIZE, ART_SIZE), np.uint8)
    opaque = np.zeros((VIEWS, ART_SIZE, ART_SIZE), np.bool_)
    for view in range(VIEWS):
        # Seen from `view` steps round from its front, towards its right (+y):
        # across the picture is the viewer's right, (sin, -cos) in x and y.
        a = view * math.tau / VIEWS
        right = (math.sin(a), -math.cos(a))
        c = Canvas()
        for (p, q), shade in zip(lines, (15.0, 12.0, 12.0), strict=True):
            for t in np.linspace(0.0, 1.0, 24):
                x, y, z = (p[i] + (q[i] - p[i]) * t for i in range(3))
                u = round(ART_SIZE / 2 - 0.5 + x * right[0] + y * right[1])
                v = round(ART_SIZE - 1 - STAPLE_MIDDLE - z)
                c.paint(c.rect(v, v + 1, u, u + 1), GREY, shade)
        index[view], opaque[view] = c.index.T, c.opaque.T
    return Sprite(index, opaque, fullbright=True)


def staple_name(k: int) -> str:
    return f"{STAPLE_SPRITE}_{k % STAPLE_POSES}"


STAPLE_NAMES = frozenset(staple_name(k) for k in range(STAPLE_POSES))  # every pose's


# A nail in flight, drawn as the staple is: along its flight, so end on
# (your own, going away from you) a bright dot, and from the side a line.
NAIL_SPRITE = "nail"
NAIL_MIDDLE = 4  # texels: its middle above the sprite's base
_NAIL_HALF = 3.0  # texels: half its length


def nail_frames() -> Sprite:
    index = np.zeros((VIEWS, ART_SIZE, ART_SIZE), np.uint8)
    opaque = np.zeros((VIEWS, ART_SIZE, ART_SIZE), np.bool_)
    v = ART_SIZE - 1 - NAIL_MIDDLE
    for view in range(VIEWS):
        side = math.sin(view * math.tau / VIEWS)  # how much of its length shows, and which way
        c = Canvas()
        for t in np.linspace(-1.0, 1.0, 13):
            u = round(ART_SIZE / 2 - 0.5 + t * _NAIL_HALF * side)
            c.paint(c.rect(v, v + 1, u, u + 1), STEEL, 15.0 if t > 0 else 12.0)
        head = round(ART_SIZE / 2 - 0.5 - _NAIL_HALF * side)
        c.paint(c.rect(v - 1, v + 2, head, head + 1), STEEL, 14.0)
        index[view], opaque[view] = c.index.T, c.opaque.T
    return Sprite(index, opaque, fullbright=True)


# A floppy in flight, spinning flat (voxels: people.floppy).
FLOPPY_SPRITE = "floppy"
# Its burst (client/session.py, blasts): BLAST_FRAMES pictures of data
# spilling out, lit by itself, the same from every side: a white-green
# flash, then square green pixels flying apart, thinning, going out.
BLAST_FRAMES = 7
BLAST_MIDDLE = 31  # texels: its centre above the sprite's base


def blast_name(k: int) -> str:
    return f"blast_{k}"


def blast_frame(k: int) -> Sprite:
    rng = np.random.default_rng(77)  # the same pixels in every frame: they fly, not flicker
    t = k / (BLAST_FRAMES - 1)
    c = Canvas()
    mid = ART_SIZE / 2 - 0.5
    spread = 1.0 - (1.0 - t) ** 2.4  # quick out, then slowing
    cell = 3  # texels to a "pixel"
    for _ in range(330):
        way, speed = rng.uniform(0, math.tau), math.sqrt(rng.uniform(0.02, 1.0))
        out = 29.0 * speed * (0.3 + 0.7 * spread)
        life, bright = rng.uniform(0.35, 1.15), rng.uniform(-2.5, 2.5)
        big = 2 if rng.random() < 0.12 else 1
        if t > life:
            continue
        # On a grid, as a screen's are: whole pixels, never between two.
        u = round((mid + out * math.cos(way)) / cell) * cell
        v = round((mid + out * math.sin(way)) / cell) * cell
        shade = float(np.clip(14.5 - 7.5 * t - 2.5 * speed + bright, 3.0, 15.0))
        size = cell * big - (1 if t > 0.3 else 0)  # drawing apart: gaps between them
        c.paint(c.rect(v, v + size, u, u + size), GREEN, shade)
    if k < 2:  # the flash
        core = np.hypot(c.u // 3 * 3 - mid, c.v // 3 * 3 - mid) < 15.0 - 7.0 * k
        c.paint(core, CREAM, 15.0)
    return _finish(c, fullbright=True)


# Over the head of an enemy that can't be frozen again yet: a few green
# pixels crackling (its green eyes alone are lost on its green face, further
# off). Its base is the top of the head.
SPARK_FRAMES = 4


def spark_name(k: int) -> str:
    return f"crash_spark_{k % SPARK_FRAMES}"


def crash_spark(k: int) -> Sprite:
    rng = np.random.default_rng(500 + k)
    c = Canvas()
    for n in range(5):
        u = 24 + 3 * n + int(rng.integers(-1, 2))  # spread across the head's width
        v = 62 - 2 * int(rng.integers(0, 4))
        c.paint(c.rect(v, v + 2, u, u + 2), GREEN, 15.0 if n % 2 == k % 2 else 12.0)
    return _finish(c, fullbright=True)


def bake_sprites() -> dict[str, Sprite]:
    """Every sprite, drawn and baked (~1.6 s: the voxel poses)."""
    return {
        "desk": desk(),
        "exit": exit_sign(),
        **player_sprites(),
        **held_sprites(),
        **enemy_sprites(),
        **{staple_name(k): staple_frames(k) for k in range(STAPLE_POSES)},
        MEMO_SPRITE: _baked(people.memo_ball()),
        "brochure": _baked(people.brochure()),
        SLAM_DUST: _baked(people.slam_dust()),
        NAIL_SPRITE: nail_frames(),
        FLOPPY_SPRITE: _baked(people.floppy()),
        **{blast_name(k): blast_frame(k) for k in range(BLAST_FRAMES)},
        **{spark_name(k): crash_spark(k) for k in range(SPARK_FRAMES)},
        **{
            tag_name(role, k): _spun(icon, k)
            for role, icon in (("it_guy", floppy_tag()), ("caretaker", hazard_tag()))
            for k in range(TAG_POSES)
        },
    }


def _to_arrays(sprites: dict[str, Sprite]) -> Arrays:
    out: Arrays = {}
    for name, sp in sprites.items():
        out[f"{name}/index"], out[f"{name}/opaque"] = sp.index, sp.opaque
        hand = sp.hand if sp.hand is not None else (math.nan,) * 3
        out[f"{name}/meta"] = np.array(
            [sp.fullbright, sp.on_ceiling, sp.sink, sp.reach, *hand, sp.lowest]
        )
        if sp.depth is not None:
            out[f"{name}/depth"] = sp.depth.astype(np.float16)  # half the size; voxels apart
        if sp.glow is not None:
            out[f"{name}/glow"] = sp.glow
    return out


def _from_arrays(arrays: Arrays) -> dict[str, Sprite]:
    names = sorted({key.rsplit("/", 1)[0] for key in arrays})
    out = {}
    for name in names:
        fullbright, on_ceiling, sink, reach, hx, hy, hz, lowest = arrays[f"{name}/meta"].tolist()
        index, opaque = arrays[f"{name}/index"], arrays[f"{name}/opaque"]
        depth, glow = arrays.get(f"{name}/depth"), arrays.get(f"{name}/glow")
        out[name] = Sprite(
            index.astype(np.uint8), opaque.astype(np.bool_), bool(fullbright), bool(on_ceiling),
            int(sink), float(reach),
            None if depth is None else depth.astype(np.float32),
            None if math.isnan(hx) else (hx, hy, hz), float(lowest),
            None if glow is None else glow.astype(np.bool_),
        )  # fmt: skip
    return out


# Baked once and kept (client/bakecache.py): the same pictures, next run, in
# milliseconds.
SPRITES: dict[str, Sprite] = _from_arrays(
    load_or_bake("sprites", lambda: _to_arrays(bake_sprites()))
)


def bake_look(look: Look) -> dict[str, Sprite]:
    """Every pose's sprite in `look`, by its sprite name (`look_name`); kept
    in the bake cache (a look met before is there at once)."""
    code = look.code

    def bake_all() -> Arrays:
        return _to_arrays({look_name(n, code): sp for n, sp in player_sprites(look).items()})

    return _from_arrays(load_or_bake(f"look-{code}", bake_all))
