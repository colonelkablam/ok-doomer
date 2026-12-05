"""Placed box models as arrays: one per field, a row per box.

The renderer draws a few hundred boxes a frame, of a thousand or more within
reach (every Mac, chair, cubicle and step on the floor). Gathered, culled
and read one box at a time, in Python, that cost ~3 ms a frame before any
was drawn. As rows of arrays it's a handful of numpy operations over all of
them at once.

A frame's rows, in the order they're drawn in (where two boxes tie for a
pixel, the first wins, so the order is kept exactly as it was):

1. moving boxes (doors, switches, cubicle doors), from their state, made
   again each frame (`rows_of`);
2. the map's own (stairs' steps, desk screens, fire plans), made once a map;
3. each thing's model, in the order of the sprites drawn this frame
   (`ThingBoxes`): made the first time that thing is seen, then kept. A
   pickup taken isn't in the next frame's sprites, so its boxes go with it.
   Spinning pickups are kept too, their height and turn put right each
   frame by the same sums `render._placed` does.

Values are copied from the boxes as they are, so the frame drawn from rows
is the one drawn from the boxes (tests/test_golden_frames.py).
"""

import functools
import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

import numpy as np
import numpy.typing as npt

from ok_doomer.client.boxes import BOX_MODELS, SPINNING, Box, PlacedBox

FloatArray = npt.NDArray[np.float64]
BoolArray = npt.NDArray[np.bool_]
IntArray = npt.NDArray[np.intp]

# A thing's boxes are kept from the first frame it's seen; past this many
# things (a map's are a few hundred) the cache starts again, so it can't grow
# for ever.
MAX_THINGS = 5000

_FLOATS = (
    "x", "y", "z", "angle", "turn", "x0", "x1", "y0", "y1", "z0", "z1",
    "riser", "blink", "blink_phase", "reach",
)  # fmt: skip
_BOOLS = ("tiled", "glow", "mains", "indicator", "emergency", "has_off", "culled")
_INTS = ("faces", "off_faces")  # each (rows, 5): a texture id per face
FIELDS = _FLOATS + _BOOLS + _INTS


@dataclass(slots=True)
class Rows:
    """Placed boxes, a row each. Placement: x, y, z (its base), angle (the
    thing's). From its Box: turn, its extent (x0..x1, y0..y1, z0..z1),
    faces, and how it's lit and drawn. `reach`: how far it reaches from its
    origin, any way it's turned. `culled`: a thing's, so not drawn beyond
    render.MAX_BOX_DISTANCE (the map's and moving boxes always are)."""

    x: FloatArray
    y: FloatArray
    z: FloatArray
    angle: FloatArray
    turn: FloatArray
    x0: FloatArray
    x1: FloatArray
    y0: FloatArray
    y1: FloatArray
    z0: FloatArray
    z1: FloatArray
    riser: FloatArray
    blink: FloatArray
    blink_phase: FloatArray
    reach: FloatArray
    tiled: BoolArray
    glow: BoolArray
    mains: BoolArray
    indicator: BoolArray
    emergency: BoolArray
    has_off: BoolArray
    culled: BoolArray
    faces: IntArray
    off_faces: IntArray

    def __len__(self) -> int:
        return len(self.x)

    def take(self, index: IntArray | BoolArray) -> "Rows":
        """These rows (indices, or a mask), in that order: copies."""
        return _rows({name: getattr(self, name)[index] for name in FIELDS})


@functools.cache
def box_reach(box: Box) -> float:
    """How far a box reaches from its model's origin, in any direction."""
    return max(math.hypot(x, y) for x in box.x for y in box.y)


def rows_of(placed: Sequence[PlacedBox], culled: bool = False) -> Rows:
    """Rows for these boxes, in order."""
    floats = np.array(
        [
            (
                p.x,
                p.y,
                p.z,
                p.angle,
                p.box.turn,
                p.box.x[0],
                p.box.x[1],
                p.box.y[0],
                p.box.y[1],
                p.box.z[0],
                p.box.z[1],
                p.box.riser,
                p.box.blink,
                p.box.blink_phase,
                box_reach(p.box),
            )  # fmt: skip
            for p in placed
        ],
        dtype=np.float64,
    ).reshape(len(placed), len(_FLOATS))
    bools = np.array(
        [
            (
                p.box.tiled_sides,
                p.box.glow,
                p.box.mains,
                p.box.indicator,
                p.emergency,
                p.box.off_faces is not None,
                culled,
            )  # fmt: skip
            for p in placed
        ],
        dtype=np.bool_,
    ).reshape(len(placed), len(_BOOLS))
    faces = np.array([p.box.faces for p in placed], dtype=np.intp).reshape(len(placed), 5)
    off = np.array([p.box.off_faces or p.box.faces for p in placed], dtype=np.intp).reshape(
        len(placed), 5
    )
    columns: dict[str, Any] = {name: floats[:, i].copy() for i, name in enumerate(_FLOATS)}
    columns.update({name: bools[:, i].copy() for i, name in enumerate(_BOOLS)})
    return _rows({**columns, "faces": faces, "off_faces": off})


def concat(parts: Iterable[Rows]) -> Rows:
    """The parts' rows, one after another."""
    parts = list(parts)
    return _rows({name: np.concatenate([getattr(p, name) for p in parts]) for name in FIELDS})


def _rows(columns: dict[str, Any]) -> Rows:
    return Rows(**columns)


def powered(rows: Rows, power: bool, now: float) -> Rows:
    """The rows as they are with the floor's `power` at time `now`, as
    render._powered does a box at a time: an unlit indicator lamp isn't
    there; a screen on a dead circuit shows its blank faces, unlit. (Its
    own circuit: the emergency one is always live.)"""
    live = power | rows.emergency
    # boxes.lit_now, for every row at once (the same sums, in the same order).
    with np.errstate(divide="ignore", invalid="ignore"):
        phase = (now / rows.blink + rows.blink_phase + 0.37 * rows.x + 0.61 * rows.y) % 1.0
    lit = ~(rows.mains & ~live) & ((rows.blink <= 0.0) | (phase < 0.5))
    kept = rows.take(np.flatnonzero(~rows.indicator | lit))
    dead_screen = ~(power | kept.emergency) & kept.mains & kept.has_off
    if dead_screen.any():
        kept.faces = np.where(dead_screen[:, None], kept.off_faces, kept.faces)
        kept.glow = kept.glow & ~dead_screen
    return kept


class Sprite(Protocol):
    """What's read of a thing to draw (render.SpriteInstance), and its key."""

    @property
    def name(self) -> str: ...
    @property
    def x(self) -> float: ...
    @property
    def y(self) -> float: ...
    @property
    def z(self) -> float: ...
    @property
    def angle(self) -> float: ...
    @property
    def emergency(self) -> bool: ...
    def __hash__(self) -> int: ...


class ThingBoxes:
    """Each thing's model as rows, kept from the first frame it's drawn (a
    map's things don't move), gathered each frame in the order of the
    sprites given. Spinning things (SPINNING: pickups) are turned and bobbed
    by the clock as they're gathered."""

    def __init__(self) -> None:
        self._seen: dict[Sprite, tuple[IntArray, tuple[float, float] | None]] = {}
        self._parts: list[Rows] = []
        self._table: Rows | None = None
        self._size = 0

    def clear(self) -> None:
        """Forget every thing (a new map)."""
        self._seen.clear()
        self._parts, self._table, self._size = [], None, 0

    def gather(self, sprites: Iterable[Sprite], now: float) -> Rows | None:
        """Rows for every box of every thing in `sprites` that has a model,
        in sprite order; None if none has."""
        if len(self._seen) > MAX_THINGS:
            self.clear()
        index: list[IntArray] = []
        spinning: list[tuple[int, int, Sprite, tuple[float, float]]] = []
        at = 0
        for s in sprites:
            models = BOX_MODELS.get(s.name)
            if not models:
                continue
            entry = self._seen.get(s)
            if entry is None:
                entry = self._add(s, models)
            rows, spin = entry
            if spin is not None:
                spinning.append((at, len(rows), s, spin))
            index.append(rows)
            at += len(rows)
        if not index:
            return None
        if self._table is None:
            self._table = concat(self._parts)
            self._parts = [self._table]
        out = self._table.take(np.concatenate(index))
        for start, count, s, (rate, bob) in spinning:  # as render._placed does
            out.z[start : start + count] = s.z + bob * math.sin(now * rate)
            out.angle[start : start + count] = s.angle + now * rate
        return out

    def _add(
        self, s: Sprite, models: tuple[Box, ...]
    ) -> tuple[IntArray, tuple[float, float] | None]:
        placed = [PlacedBox(s.x, s.y, s.z, s.angle, box, s.emergency) for box in models]
        self._parts.append(rows_of(placed, culled=True))
        self._table = None  # gathered again with these
        entry = (np.arange(self._size, self._size + len(placed)), SPINNING.get(s.name))
        self._size += len(placed)
        self._seen[s] = entry
        return entry
