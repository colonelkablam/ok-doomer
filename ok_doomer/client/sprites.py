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
from dataclasses import dataclass

import numpy as np

from ok_doomer.client import people
from ok_doomer.client.bakecache import Arrays, load_or_bake
from ok_doomer.client.models import VoxelModel, bake, view_for
from ok_doomer.client.palette import (
    CREAM,
    GREEN,
    GREY,
    SAND,
    WARM_GREY,
    WOOD,
    U8Array,
)
from ok_doomer.client.pixelart import BoolArray, Canvas, noise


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


def _baked(model: VoxelModel, fullbright: bool = False) -> Sprite:
    baked = bake(model)
    return Sprite(baked.index, baked.opaque, fullbright, sink=baked.sink, reach=baked.reach)


# Other players: the office worker (client/people.py), a sprite per pose;
# client/animation.py picks one each frame.
PLAYER_SPRITE = "office_worker"
PLAYER_WALK = tuple(f"{PLAYER_SPRITE}_walk_{i + 1}" for i in range(len(people.WALK)))
PLAYER_CROUCH = f"{PLAYER_SPRITE}_crouch"
PLAYER_JUMP = f"{PLAYER_SPRITE}_jump"


def player_sprite_name(player_id: int) -> str:
    """The sprite for a player standing (one look for everyone, for now)."""
    return PLAYER_SPRITE


# A staple in flight: a voxel U (steel wire two voxels thick: a wire one
# voxel thick has no surface by the baker's reckoning, its neighbours'
# directions cancelling, and only its ends show; ~8x real size, so it's
# seen), crown first, legs trailing, in STAPLE_POSES tumbling end over end
# about its middle (turned about the axis across its flight: what box
# models can't do), each baked to views all round like the players, so it's
# right from any side. Lit by itself: a glint. Drawn by client/standin.py.
STAPLE_SPRITE = "staple"
STAPLE_POSES = 8
STAPLE_MIDDLE = 6  # voxels: the tumble's centre above the sprite's base
_STAPLE_HALF, _STAPLE_LEGS = 2, 3  # voxels: half the crown's width, the legs' length


def staple_pose(k: int) -> VoxelModel:
    """The staple turned k / STAPLE_POSES of a turn end over end, about its
    middle (so it doesn't bob as it turns)."""
    m = VoxelModel()
    turn = k * math.tau / STAPLE_POSES
    cos_t, sin_t = math.cos(turn), math.sin(turn)
    points = [(0.0, float(y)) for y in range(-_STAPLE_HALF, _STAPLE_HALF + 1)]  # the crown
    for leg in (-_STAPLE_HALF, _STAPLE_HALF):
        points += [(-float(d), float(leg)) for d in range(1, _STAPLE_LEGS + 1)]
    middle = sum(x for x, _ in points) / len(points)
    for x, y in points:
        # About the y axis (across the flight): x forward, z up.
        rx, rz = (x - middle) * cos_t, (x - middle) * sin_t
        vx, vy, vz = round(rx), round(y), STAPLE_MIDDLE + round(rz)
        m.box((vx, vx + 2), (vy, vy + 2), (vz, vz + 2), GREY, 13.0)
    return m


def staple_name(k: int) -> str:
    return f"{STAPLE_SPRITE}_{k % STAPLE_POSES}"


STAPLE_NAMES = frozenset(staple_name(k) for k in range(STAPLE_POSES))  # every pose's


def bake_sprites() -> dict[str, Sprite]:
    """Every sprite, drawn and baked (~1.6 s: the voxel poses)."""
    return {
        "desk": desk(),
        "exit": exit_sign(),
        PLAYER_SPRITE: _baked(people.office_worker(people.STAND)),
        **{
            name: _baked(people.office_worker(st))
            for name, st in zip(PLAYER_WALK, people.WALK, strict=True)
        },
        PLAYER_CROUCH: _baked(people.office_worker(people.CROUCH)),
        PLAYER_JUMP: _baked(people.office_worker(people.JUMP)),
        **{staple_name(k): _baked(staple_pose(k), fullbright=True) for k in range(STAPLE_POSES)},
    }


def _to_arrays(sprites: dict[str, Sprite]) -> Arrays:
    out: Arrays = {}
    for name, sp in sprites.items():
        out[f"{name}/index"], out[f"{name}/opaque"] = sp.index, sp.opaque
        out[f"{name}/meta"] = np.array([sp.fullbright, sp.on_ceiling, sp.sink, sp.reach])
    return out


def _from_arrays(arrays: Arrays) -> dict[str, Sprite]:
    names = sorted({key.rsplit("/", 1)[0] for key in arrays})
    out = {}
    for name in names:
        fullbright, on_ceiling, sink, reach = arrays[f"{name}/meta"].tolist()
        index, opaque = arrays[f"{name}/index"], arrays[f"{name}/opaque"]
        out[name] = Sprite(
            index.astype(np.uint8), opaque.astype(np.bool_), bool(fullbright), bool(on_ceiling),
            int(sink), float(reach),
        )  # fmt: skip
    return out


# Baked once and kept (client/bakecache.py): the same pictures, next run, in
# milliseconds.
SPRITES: dict[str, Sprite] = _from_arrays(
    load_or_bake("sprites", lambda: _to_arrays(bake_sprites()))
)
