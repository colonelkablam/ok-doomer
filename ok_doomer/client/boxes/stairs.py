"""Stairs as steps: each stair cell drawn as 8 step boxes, built once a map.

Part of the box models (ok_doomer/client/boxes/__init__.py says how
they work)."""

import math

import numpy as np
import numpy.typing as npt

from ok_doomer.client.areas import AREA_LOOKS
from ok_doomer.client.boxes.core import _OPAQUE, _TEXTURES, Box, PlacedBox, _texture
from ok_doomer.client.palette import BLUE, GREY
from ok_doomer.client.pixelart import Canvas, noise
from ok_doomer.shared.mapfile import STAIR_RISE, STAIRS_WALL_TYPE, WALL_UNITS, GameMap

# --- Stairs ----------------------------------------------------------------------
# Stair cells (wall type 'h') slope smoothly for movement (ok_doomer/shared), but
# are drawn as real steps: one box per riser. A cell rises STAIR_RISE units
# (half a storey) in 8 steps of 1/16 storey (~17 cm) with 1/8-cell (34 cm)
# treads. Each step's top is level with the slope at the step's back edge, so
# feet on the slope are at most one riser below the tread they're over.

STEPS_PER_STOREY = 16


def stair_tread() -> int:
    """A tread from above: blue carpet, a metal nosing strip along the front
    edge (the downhill side: the top of the image is a box's -x side).

    A box's top is stretched once over it, and a tread is a cell wide but an
    eighth deep: v is squashed 8:1. So the carpet's speckle (as
    areas.blue_carpet, the balcony's) varies per texel across the step but
    only in 8-texel bands front to back, which comes out square."""
    rng = np.random.default_rng(31)
    c = Canvas()
    speckle = rng.random((8, 64))[c.v // 8, c.u]
    shade = (
        6.0
        + (noise(rng, 8)[:1, :] - 0.5) * 0.6
        + np.where(speckle < 0.1, -1.0, 0.0)
        + np.where(speckle > 0.93, 1.0, 0.0)
    )
    c.paint(c.rect(0, 64, 0, 64), BLUE, shade)
    c.paint(c.rect(0, 6, 0, 64), GREY, 10.0)
    c.paint(c.rect(0, 1, 0, 64), GREY, 13.0)
    return _texture(c)


def stair_riser() -> int:
    """A riser: carpet, darker than the tread, under the nosing's lip."""
    rng = np.random.default_rng(32)
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), BLUE, 4.5 + (noise(rng, 16) - 0.5) * 1.2)
    c.paint(c.rect(0, 10, 0, 64), GREY, 7.0)
    return _texture(c)


_TREAD, _RISER = stair_tread(), stair_riser()


def _texture_of(texture: npt.NDArray[np.uint8]) -> int:
    """Register an opaque (v, u) wall texture as a box face texture."""
    _TEXTURES.append(np.ascontiguousarray(texture.T))
    _OPAQUE.append(np.ones((64, 64), dtype=np.bool_))
    return len(_TEXTURES) - 1


# A staircase's sides look like the walls of the area it stands in (the
# lobby's stone), as its balcony's front does.
_AREA_SIDES = {area: _texture_of(look.wall()) for area, look in AREA_LOOKS.items()}


def stair_boxes(game_map: GameMap) -> list[PlacedBox]:
    """The steps of every stair cell in the map. Box x points uphill (the
    cell's facing), so each step's riser is its -x (back) face."""
    out = []
    for cy, row in enumerate(game_map.walls):
        for cx, wall in enumerate(row):
            if wall != STAIRS_WALL_TYPE or not game_map.is_low_block(cx, cy):
                continue
            top = game_map.floor[cy][cx] / WALL_UNITS
            low = max(0, game_map.floor[cy][cx] - STAIR_RISE) / WALL_UNITS
            steps = max(1, round((top - low) * STEPS_PER_STOREY))
            angle = (game_map.facing_at(cx, cy) - 1) * math.pi / 2  # NORTH = 0 -> -y
            side = _AREA_SIDES[game_map.area_at(cx, cy)]
            for i in range(steps):
                box = Box(
                    (-0.5 + i / steps, -0.5 + (i + 1) / steps),
                    (-0.5, 0.5),
                    (0.0, low + (top - low) * (i + 1) / steps),
                    (side, side, _RISER, side, _TREAD),
                    tiled_sides=True,
                    riser=(top - low) / steps,
                )
                out.append(PlacedBox(cx + 0.5, cy + 0.5, 0.0, angle, box))
    return out
