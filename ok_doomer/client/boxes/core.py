"""What every box model is made of: Box, PlacedBox, the face order, the
registry of face textures (each a 64x64 picture with see-through texels),
indicator lamps, and a few helpers the families share.

Part of the box models (ok_doomer/client/boxes/__init__.py says how
they work)."""

import math
from dataclasses import dataclass
from typing import NamedTuple

import numpy as np

from ok_doomer.client.palette import U8Array
from ok_doomer.client.pixelart import BoolArray, Canvas

FRONT, RIGHT, BACK, LEFT, TOP = range(5)  # face order in Box.faces


@dataclass(frozen=True, slots=True)
class Box:
    x: tuple[float, float]  # cells, along the thing's facing
    y: tuple[float, float]  # cells, to its right
    z: tuple[float, float]  # walls, above its base
    faces: tuple[int, int, int, int, int]  # texture ids: front, right, back, left, top
    # Left and right faces textured in world units (tiling 64 texels per cell
    # and per storey, like walls) instead of stretched once over the face, so
    # a row of boxes (a staircase's steps) reads as one continuous side.
    tiled_sides: bool = False
    # Front and back faces only this tall, at the top (0 = the whole face), with
    # their texture over that height: a step's riser. Below it the step in
    # front hides the face, so it isn't drawn at all.
    riser: float = 0.0
    # Turned this far (radians) about the model's origin, on top of the
    # thing's angle (for an octagon's diagonal faces, see _octagon).
    turn: float = 0.0
    # Lights itself (a lit sign): drawn at full brightness, ignoring the light
    # map and the distance fade, as the ceiling panels and exit signs are.
    glow: bool = False
    # Glows only while the floor has power (a lit sign; the breaker's own lamp
    # runs off a battery, so it doesn't need this). Without power it's lit
    # like anything else.
    mains: bool = False
    # A lamp on a panel: drawn only while it's lit, the dark socket painted
    # behind it showing otherwise. Unlit when it's on the mains (`mains`)
    # and there's no power, or in the off half of its blink.
    indicator: bool = False
    # Its faces when its circuit is dead (a screen: blank glass); drawn then
    # without its glow. None: the same either way.
    off_faces: tuple[int, int, int, int, int] | None = None
    # Blinking (an indicator): seconds per on-off cycle (0: steady), and
    # where in the cycle it starts (0..1); things of a model are offset by
    # where they stand, so a row of them doesn't blink in step.
    blink: float = 0.0
    blink_phase: float = 0.0


def lit_now(box: Box, x: float, y: float, now: float, power: bool) -> bool:
    """Whether an indicator lamp (a box at (x, y)) is lit at time `now`."""
    if box.mains and not power:
        return False
    if box.blink <= 0.0:
        return True
    return (now / box.blink + box.blink_phase + 0.37 * x + 0.61 * y) % 1.0 < 0.5


class PlacedBox(NamedTuple):
    """A box in the world: at (x, y), its base at height z (walls), turned
    to `angle` (radians, as map angles)."""

    x: float
    y: float
    z: float
    angle: float
    box: Box
    emergency: bool = False  # on the emergency circuit: powered in a power cut


_TEXTURES: list[U8Array] = []
_OPAQUE: list[BoolArray] = []


def _texture(canvas: Canvas) -> int:
    """Register a face texture; returns its id. Texels the canvas didn't
    paint are see-through (leaves)."""
    _TEXTURES.append(np.ascontiguousarray(canvas.index.T))
    _OPAQUE.append(np.ascontiguousarray(canvas.opaque.T))
    return len(_TEXTURES) - 1


def _centred(c: Canvas, text: str, v0: int, ramp: int, shade: float, scale: int = 1) -> None:
    su = scale if c.text_width(text, scale) <= 58 else max(1, scale - 1)
    c.text(text, v0, (64 - c.text_width(text, su)) // 2, ramp, shade, scale=scale, scale_u=su)


def _plain_texture(ramp: int, shade: float) -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), ramp, shade)
    return _texture(c)


def _octagon(radius: float, z: tuple[float, float], faces: tuple[int, ...]) -> tuple[Box, ...]:
    """An octagonal prism of inradius `radius` centred on the model origin, as
    a union of boxes. (Two squares, one turned 45 degrees, would make an
    eight-pointed star: a union keeps the corners.) Instead, four strips, each
    from one face to the opposite one and one face wide (2 r tan 22.5): each
    lies inside the octagon, together they cover it, and their ends are its
    eight faces."""
    half = radius * math.tan(math.pi / 8)
    r, w = (-radius, radius), (-half, half)
    sides = (faces[0], faces[0], faces[0], faces[0], faces[1])
    return tuple(
        Box(x, y, z, sides, turn=turn) for turn in (0.0, math.pi / 4) for x, y in ((r, w), (w, r))
    )


def quarter_turned(texture: int, clockwise: bool) -> int:
    """A face texture turned a quarter (as seen), registered as a new one: for
    a model turned on its side, whose side faces' pictures turn with it."""
    k = -1 if clockwise else 1
    # Textures are [u][v] (across, down): np.rot90 on that turns the picture
    # the other way to how it turns the array as printed.
    _TEXTURES.append(np.ascontiguousarray(np.rot90(_TEXTURES[texture], -k)))
    _OPAQUE.append(np.ascontiguousarray(np.rot90(_OPAQUE[texture], -k)))
    return len(_TEXTURES) - 1
