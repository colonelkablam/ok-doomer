"""Players drawn holding what they hold: a body and a weapon, baked apart,
drawn together.

Each body pose is baked once per look (with its arms forward, holding:
`people.armed`), each weapon once (`people.HELD_MODELS`), both with a depth
per pixel (models.Baked.depth). Holding one is the weapon's views moved to
where that pose's right hand is (`people.right_hand`, projected as the
baker projects) and drawn into the body's, nearest first: the gun goes
behind the body when the hand's on the far side. No model of each
combination; each picture's made the first time it's wanted, then kept.
"""

import math

import numpy as np
import numpy.typing as npt

from ok_doomer.client.models import ELEVATION, GRID
from ok_doomer.client.palette import U8Array
from ok_doomer.client.people import GRIP_Z
from ok_doomer.client.pixelart import BoolArray
from ok_doomer.client.sprites import HELD_SPRITES, SPRITES, Sprite

Depth = npt.NDArray[np.float32]


def combine(
    body: tuple[U8Array, BoolArray, Depth, int],
    weapon: tuple[U8Array, BoolArray, Depth, int],
    hand: tuple[float, float, float],
    lowest: float = 0.0,
) -> tuple[U8Array, BoolArray, Depth]:
    """The body's views (index, opaque, depth, sink) with the weapon's drawn
    in, its grip at `hand` (model voxels): (index, opaque, depth). `lowest`:
    the weapon's lowest voxel, up its own model: the grip slides up it
    rather than push that below the feet (a mop held crouching)."""
    b_index, b_opaque, b_depth, b_sink = body
    w_index, w_opaque, w_depth, w_sink = weapon
    index, opaque, depth = b_index.copy(), b_opaque.copy(), b_depth.copy()
    hx, hy, hz = hand
    lift = max(hz - GRIP_Z, -lowest)  # the weapon's grip is GRIP_Z up its own model
    sin_e, cos_e = math.sin(ELEVATION), math.cos(ELEVATION)
    views = len(b_index)
    for k in range(views):
        phi = k * math.tau / views
        ahead = hx * math.cos(phi) + hy * math.sin(phi)  # towards this view's viewer
        du = round(hx * math.sin(phi) - hy * math.cos(phi))
        dv = round((w_sink - b_sink) - lift * cos_e + ahead * sin_e)
        near = ahead * cos_e + lift * sin_e
        _draw(index[k], opaque[k], depth[k], w_index[k], w_opaque[k], w_depth[k] + near, du, dv)
    return index, opaque, depth


def _draw(
    index: U8Array,
    opaque: BoolArray,
    depth: Depth,
    w_index: U8Array,
    w_opaque: BoolArray,
    w_depth: Depth,
    du: int,
    dv: int,
) -> None:
    """One view of the weapon into one of the body, moved by (du, dv):
    where it's drawn and nearer than the body (or the body isn't there)."""
    size = GRID
    u0, u1 = max(0, du), min(size, size + du)  # in the body's frame
    v0, v1 = max(0, dv), min(size, size + dv)
    if u0 >= u1 or v0 >= v1:
        return
    src = (slice(u0 - du, u1 - du), slice(v0 - dv, v1 - dv))
    dst = (slice(u0, u1), slice(v0, v1))
    wins = w_opaque[src] & (~opaque[dst] | (w_depth[src] > depth[dst]))
    index[dst][wins] = w_index[src][wins]
    depth[dst][wins] = w_depth[src][wins]
    opaque[dst] |= wins


def holding(name: str, weapon: str) -> str:
    """The sprite of `name` (a pose armed, in a look: sprites.armed_name)
    holding `weapon`, made the first time it's wanted and kept with the
    other sprites; `name` as it is if there's no picture of the weapon, or
    `name` has no hand to hold it in."""
    held = HELD_SPRITES.get(weapon)
    if held is None:
        return name
    key = f"{name}+{weapon}"
    if key in SPRITES:
        return key
    body, gun = SPRITES.get(name), SPRITES.get(held)
    if body is None or gun is None or body.hand is None:
        return name
    if body.depth is None or gun.depth is None:
        return name
    index, opaque, depth = combine(
        (body.index, body.opaque, body.depth, body.sink),
        (gun.index, gun.opaque, gun.depth, gun.sink),
        body.hand,
        gun.lowest,
    )
    hx, hy, _ = body.hand
    reach = max(body.reach, gun.reach + math.hypot(hx, hy) / GRID)
    SPRITES[key] = Sprite(index, opaque, sink=body.sink, reach=reach)
    return key
