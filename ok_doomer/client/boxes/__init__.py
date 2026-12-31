"""Box models: small things built from textured boxes, drawn in true 3D.

A sprite is a flat picture, so it can only fake a solid object, and swaps
pictures as you walk round it. Small box-shaped furniture (a computer, its
keyboard, a mouse) can instead be real geometry: a few axis-aligned boxes in
the thing's own frame, turned to its map angle, textured on each face. The
renderer intersects each column's ray with each box (the slab test) and
draws the face it enters by and the top it sees, so it's right from any
angle and any height. Cost is per box per column, so keep models to a few
boxes and use them for small things; big furniture is a map cell.

Model axes (as for voxel models): x out of the thing's front, y to its right,
z up from its base (the floor or desk top it stands on). x and y are in
cells, z in walls (one storey), all relative to the thing's position.

Each face has a 64x64 texture (palette indices, [u][v]) stretched over it.
Texture orientation: sides as seen from outside, upright; the top as seen
from above with the front at the bottom of the image (v = 63).

The models are in a file per family, each building its things' boxes and
painting their textures: core (Box, PlacedBox, the texture registry, shared
helpers), computers, posters, seating, pickups (coffee, passes, weapons),
stairs, screens, furniture, doors (and lifts), lobby, executive, signs,
plant_room and washrooms. This file gathers them into BOX_MODELS, keyed by
thing type, and stacks every texture for the renderer (box_textures). A new
model: its boxes and textures in its family's file (or a new one), and a
line in BOX_MODELS here.
"""

import numpy as np

from ok_doomer.client.boxes.computers import _mac_se30, _pc, _phone
from ok_doomer.client.boxes.core import (
    _OPAQUE,
    _TEXTURES,
    FRONT,
    TOP,
    Box,
    PlacedBox,
    _texture,
    lit_now,
    quarter_turned,
)
from ok_doomer.client.boxes.doors import door_boxes
from ok_doomer.client.boxes.executive import _executive_desk
from ok_doomer.client.boxes.furniture import (
    _bin,
    _bin_clinical,
    _coffee_machine,
    _ficus,
    _filing_cabinet,
    _vending_machine,
    _water_cooler,
)
from ok_doomer.client.boxes.lobby import _reception_desk, _welcome_sign
from ok_doomer.client.boxes.pickups import (
    CONTRACT_MODEL,
    DISK_DRIVE,
    DISK_DRIVE_FIRED,
    KEYBOARD,
    MOP,
    MOP_TOP,
    NAIL_GUN,
    NAIL_GUN_FIRED,
    PASS_MODELS,
    SPINNING,
    STAPLE_GUN,
    STAPLE_GUN_PRESSED,
    WEAPON_MODELS,
    _coffee_cup,
)
from ok_doomer.client.boxes.plant_room import SERVER_MODELS, switch_boxes
from ok_doomer.client.boxes.posters import _POSTER_KINDS, _poster, plan_texture, poster_plans
from ok_doomer.client.boxes.screens import desk_screens
from ok_doomer.client.boxes.seating import _chair, _coffee_table, _fern, _sofa, _sofa_unit
from ok_doomer.client.boxes.signs import _exit_sign, _spotlight
from ok_doomer.client.boxes.stairs import stair_boxes
from ok_doomer.client.boxes.washrooms import (
    _basins,
    _cubicles,
    _hand_dryer,
    _mop_bucket,
    _urinals,
    _wet_floor_sign,
    cubicle_door_boxes,
)
from ok_doomer.client.palette import U8Array
from ok_doomer.client.pixelart import BoolArray
from ok_doomer.shared.things import BIN_KINDS, BIN_SIZES, CUBICLE_RUNS, EXIT_SIGN_HEIGHTS

# What the rest of the game uses: the registry, the boxes, their textures,
# and the moving things built from their state each frame.
__all__ = [
    "BOX_MODELS",
    "BOX_OPAQUE",
    "BOX_TEXTURES",
    "Box",
    "FRONT",
    "KEYBOARD",
    "MOP",
    "MOP_TOP",
    "PlacedBox",
    "SPINNING",
    "DISK_DRIVE",
    "DISK_DRIVE_FIRED",
    "NAIL_GUN",
    "NAIL_GUN_FIRED",
    "STAPLE_GUN",
    "STAPLE_GUN_PRESSED",
    "TOP",
    "_texture",
    "box_textures",
    "cubicle_door_boxes",
    "desk_screens",
    "door_boxes",
    "lit_now",
    "plan_texture",
    "poster_plans",
    "quarter_turned",
    "stair_boxes",
    "switch_boxes",
]

# Keyed by thing type name, like SPRITES.
BOX_MODELS: dict[str, tuple[Box, ...]] = {
    "mac": _mac_se30(),
    "phone": _phone(),
    "pc": _pc(),
    "chair": _chair(),
    "sofa_two": _sofa(2),
    "sofa_three": _sofa(3),
    "sofa_corner": tuple(_sofa_unit(0.0, backs=("-x", "-y"))),
    "coffee_table": _coffee_table(),
    "fern": _fern(),
    "coffee_cup": _coffee_cup(),
    "vending_machine": _vending_machine(),
    "coffee_machine": _coffee_machine(),
    **SERVER_MODELS,
    "contract": CONTRACT_MODEL,
    **PASS_MODELS,
    **WEAPON_MODELS,
    **{f"poster:{k}": _poster(*v) for k, v in _POSTER_KINDS.items()},
    "filing_cabinet": _filing_cabinet(),
    "water_cooler": _water_cooler(),
    "ficus": _ficus(),
    "reception_desk": _reception_desk(),
    "welcome_sign": _welcome_sign(),
    "exit_sign": _exit_sign(EXIT_SIGN_HEIGHTS["door"]),
    **{f"exit_sign:{k}": _exit_sign(z) for k, z in EXIT_SIGN_HEIGHTS.items()},
    "spotlight": _spotlight(1.0),  # under a storey's ceiling (the only kind placed)
    "executive_desk": _executive_desk(),
    **{
        f"{name}{suffix}": _cubicles(n, kind)
        for name, n in CUBICLE_RUNS.items()
        for kind, suffix in (("gents", ""), ("gents", ":gents"), ("ladies", ":ladies"))
    },
    **{f"urinals_{w}": _urinals(n) for n, w in ((2, "two"), (3, "three"), (4, "four"))},
    **{f"basins_{w}": _basins(n) for n, w in ((2, "two"), (3, "three"), (4, "four"))},
    "hand_dryer": _hand_dryer(),
    **{size: _bin("steel", size) for size in BIN_SIZES},
    "bin_clinical": _bin_clinical(),
    **{f"{size}:{kind}": _bin(kind, size) for size in BIN_SIZES for kind in BIN_KINDS},
    "wet_floor_sign": _wet_floor_sign(),
    "mop_bucket": _mop_bucket(),
}
BOX_TEXTURES: U8Array = np.stack(_TEXTURES)  # [texture][u][v]
BOX_OPAQUE: BoolArray = np.stack(_OPAQUE)  # [texture][u][v]: False = see-through
_STACKED: list[tuple[U8Array, BoolArray]] = [(BOX_TEXTURES, BOX_OPAQUE)]


def box_textures() -> tuple[U8Array, BoolArray]:
    """(BOX_TEXTURES, BOX_OPAQUE), with any textures made since (a map's fire
    plans): restacked only when there are new ones."""
    if len(_STACKED[0][0]) != len(_TEXTURES):
        _STACKED[0] = (np.stack(_TEXTURES), np.stack(_OPAQUE))
    return _STACKED[0]
