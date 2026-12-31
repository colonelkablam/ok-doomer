"""A floor's plan: corridors, the rooms along them, what each room's for,
and the doors between. No map cells yet (`build`), no furniture.

Each shape of corridor (SHAPES) is laid out one way round, the lift lobby
bottom left and the boss's room on the right: far apart whatever the shape.
Then the whole plan is mirrored, and perhaps turned on its side, at random.
The shapes leave blocks of space beside their corridors, each cut into rooms
along the corridor it touches (`_slice`), so every room opens off one.

A plan that comes out short of something (no space for the washrooms, say)
is a `Misfit`: try again with other numbers.
"""

import random
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import NamedTuple

Cell = tuple[int, int]

# What a room's for.
LOBBY, BOSS, WORK, BREAK, GENTS, LADIES, SUPPLY, OFFICE, MEETING = (
    "lobby",
    "boss",
    "work",
    "break",
    "gents",
    "ladies",
    "supply",
    "office",
    "meeting",
)
NEEDED = (LOBBY, BOSS, WORK, BREAK, GENTS, LADIES, SUPPLY, OFFICE)

# Directions (dx, dy): which side of a room its corridor is on, which way a
# door opens. y increases down, so north is -1.
NORTH, EAST, SOUTH, WEST = (0, -1), (1, 0), (0, 1), (-1, 0)
CORRIDOR = 2  # cells wide
WIDTHS, HEIGHTS = (36, 40), (24, 28)  # the plate, outer walls and all
BOSS_WIDTH = (11, 13)
# A room is this wide along its corridor, at least and (if it's one that
# stretches to fill what's left) at most.
ALONG = {
    LOBBY: (7, 9),
    BREAK: (6, 10),
    GENTS: (3, 3),
    LADIES: (3, 3),
    SUPPLY: (4, 5),
    OFFICE: (5, 8),
    MEETING: (6, 10),
}
LONG = 11  # cells: a room side this long on a corridor gets a second door
DOORS_APART = 5  # cells between two doors in one wall
TWO_DOORS = (WORK, LOBBY, MEETING, BREAK)  # rooms a fight can go round through
LIFTS = 3
BOSS_PASS = "red"  # what the boss's room is locked with


class Misfit(Exception):
    """These random numbers make no floor: try others."""


class Rect(NamedTuple):
    """Cells x0 to x1 and y0 to y1, x1 and y1 not in it."""

    x0: int
    y0: int
    x1: int
    y1: int

    @property
    def width(self) -> int:
        return self.x1 - self.x0

    @property
    def height(self) -> int:
        return self.y1 - self.y0

    @property
    def area(self) -> int:
        return self.width * self.height

    def cells(self) -> list[Cell]:
        return [(x, y) for y in range(self.y0, self.y1) for x in range(self.x0, self.x1)]

    def holds(self, cell: Cell) -> bool:
        return self.x0 <= cell[0] < self.x1 and self.y0 <= cell[1] < self.y1


@dataclass(frozen=True, slots=True)
class Doorway:
    """A one-cell gap in the wall between a room and its corridor. `door`:
    the door's thing type in it, or "" (an open doorway)."""

    cell: Cell
    out: Cell  # the way out of the room: a direction
    door: str = ""
    lock: str = ""


@dataclass(slots=True)
class Room:
    use: str
    rect: Rect
    doorways: list[Doorway] = field(default_factory=list)


@dataclass(slots=True)
class Plan:
    shape: str
    width: int
    height: int
    corridors: list[Rect]
    rooms: list[Room]
    # The lift cars, a cell each, off the lobby, and the way out of them.
    lifts: list[Cell]
    lift_out: Cell

    def room(self, use: str) -> Room:
        """The (first) room for `use`."""
        return next(r for r in self.rooms if r.use == use)


@dataclass(slots=True)
class _Draft:
    """A plan being laid out, one way round."""

    rng: random.Random
    width: int
    height: int
    corridors: list[Rect] = field(default_factory=list)
    rooms: list[Room] = field(default_factory=list)
    wanted: list[str] = field(default_factory=lambda: [GENTS, BREAK, SUPPLY, OFFICE])

    def add(self, use: str, rect: Rect) -> None:
        self.rooms.append(Room(use, rect))


def make_plan(rng: random.Random) -> Plan:
    """A plan, or `Misfit`."""
    shape = rng.choice(sorted(SHAPES))
    draft = _Draft(rng, rng.randint(*WIDTHS), rng.randint(*HEIGHTS))
    SHAPES[shape](draft)
    missing = set(NEEDED) - {r.use for r in draft.rooms}
    if missing:
        raise Misfit(f"no space for: {', '.join(sorted(missing))}")
    plan = Plan(shape, draft.width, draft.height, draft.corridors, draft.rooms, [], SOUTH)
    for room in plan.rooms:
        room.doorways = _doorways(rng, plan, room)
    lobby = plan.room(LOBBY).rect
    middle = (lobby.x0 + lobby.x1 - 1) // 2
    plan.lifts = [(middle + 2 * k, lobby.y1) for k in (-1, 0, 1)]
    plan.lift_out = NORTH
    return _turned(plan, rng.random() < 0.5, rng.random() < 0.5, rng.random() < 0.5)


# The shapes. Each lays its corridors and fills the blocks beside them.
# `band`: the depth of the row of rooms along the bottom, the lobby's.


def _bottom_band(d: _Draft, band: int, right: int) -> int:
    """The row of rooms along the bottom, from the lobby at its left end to
    column `right`; the row of the corridor's top over it."""
    top = d.height - 1 - band
    _slice(d, Rect(1, top, right, d.height - 1), across=True, first=LOBBY)
    lobby = next(r for r in d.rooms if r.use == LOBBY)
    x0, y0, x1, y1 = lobby.rect
    lobby.rect = Rect(x0, y0, x1, y1 - 1)  # its last row: the lift cars
    return top - 1 - CORRIDOR


def _spine(d: _Draft) -> None:
    """One corridor from end to end."""
    band = d.rng.randint(6, min(8, d.height - 17))
    cy = _bottom_band(d, band, d.width - 1)
    d.corridors.append(Rect(1, cy, d.width - 1, cy + CORRIDOR))
    boss, middle = d.rng.randint(*BOSS_WIDTH), d.rng.randint(6, 8)
    x = d.width - 1 - boss
    d.add(BOSS, Rect(x, 1, d.width - 1, cy - 1))
    d.add(MEETING, Rect(x - 1 - middle, 1, x - 1, cy - 1))
    d.add(WORK, Rect(1, 1, x - 2 - middle, cy - 1))


def _tee(d: _Draft) -> None:
    """The same, with a branch off it up to the far wall, small rooms down
    the side of it."""
    band = d.rng.randint(6, min(8, d.height - 17))
    cy = _bottom_band(d, band, d.width - 1)
    d.corridors.append(Rect(1, cy, d.width - 1, cy + CORRIDOR))
    boss, small = d.rng.randint(*BOSS_WIDTH), d.rng.randint(5, 6)
    x = d.width - 1 - boss
    d.add(BOSS, Rect(x, 1, d.width - 1, cy - 1))
    _slice(d, Rect(x - 1 - small, 1, x - 1, cy - 1), across=False)
    branch = x - 2 - small - CORRIDOR
    d.corridors.append(Rect(branch, 1, branch + CORRIDOR, cy))
    d.add(WORK, Rect(1, 1, branch - 1, cy - 1))


def _ell(d: _Draft) -> None:
    """Along the bottom rooms, then up beside the boss's."""
    boss, small = d.rng.randint(*BOSS_WIDTH), d.rng.randint(5, 6)
    right = d.width - 1 - boss
    band = d.rng.randint(6, min(8, d.height - 17))
    cy = _bottom_band(d, band, right - 1)
    turn = right - 1 - CORRIDOR
    d.corridors += [Rect(1, cy, turn, cy + CORRIDOR), Rect(turn, 1, right - 1, cy + CORRIDOR)]
    _right_column(d, right, cy)
    _slice(d, Rect(turn - 1 - small, 1, turn - 1, cy - 1), across=False)
    d.add(WORK, Rect(1, 1, turn - 2 - small, cy - 1))


def _ring(d: _Draft) -> None:
    """Round the work area, rooms on three sides of it."""
    d.height = max(d.height, 26)
    boss, top = d.rng.randint(*BOSS_WIDTH), d.rng.randint(4, 5)
    right = d.width - 1 - boss
    cy = _bottom_band(d, 6, right - 1)
    upper, turn = top + 2, right - 1 - CORRIDOR
    d.corridors += [
        Rect(1, cy, right - 1, cy + CORRIDOR),
        Rect(1, upper, right - 1, upper + CORRIDOR),
        Rect(1, upper, 1 + CORRIDOR, cy + CORRIDOR),
        Rect(turn, upper, right - 1, cy + CORRIDOR),
    ]
    _right_column(d, right, cy)
    _slice(d, Rect(1, 1, right - 1, 1 + top), across=True)
    d.add(WORK, Rect(2 + CORRIDOR, upper + CORRIDOR + 1, turn - 1, cy - 1))


def _right_column(d: _Draft, right: int, cy: int) -> None:
    """The boss's room in the far corner from the lobby, and the big room
    left under it, reached from the end of the lobby's corridor."""
    deep = d.rng.randint(12, min(14, cy - 1))
    d.add(BOSS, Rect(right, 1, d.width - 1, 1 + deep))
    d.add(MEETING, Rect(right, 2 + deep, d.width - 1, d.height - 1))


SHAPES: dict[str, Callable[[_Draft], None]] = {
    "spine": _spine,
    "tee": _tee,
    "ell": _ell,
    "ring": _ring,
}


def _slice(d: _Draft, block: Rect, across: bool, first: str = "") -> None:
    """Cut `block` into rooms side by side (`across`: along x, else y), a
    wall between each: `first`, what's still wanted that fits, then offices;
    the space over is shared out."""
    length = block.width if across else block.height
    uses: list[list[str]] = [[first]] if first else []
    left = length - (ALONG[first][0] + 1 if first else 0)
    for use in list(d.wanted):
        group = [GENTS, LADIES] if use == GENTS else [use]  # side by side
        if use == GENTS and not across:
            continue  # (3 cells wide: down a stack they'd be 3 deep)
        need = sum(ALONG[u][0] + 1 for u in group)
        if need <= left + 1:
            uses.append(group)
            d.wanted.remove(use)
            left -= need
    while ALONG[OFFICE][0] <= left:
        uses.append([OFFICE])
        left -= ALONG[OFFICE][0] + 1
    rest = uses[1:] if first else uses
    d.rng.shuffle(rest)
    order = [u for group in ([[first]] if first else []) + rest for u in group]
    if not order:
        raise Misfit("a block too small for any room")
    size = [ALONG[u][0] for u in order]
    over = length - sum(size) - (len(size) - 1)
    while over > 0:
        room = [i for i, u in enumerate(order) if size[i] < ALONG[u][1]]
        if not room:  # all as big as they're meant to be: stretch the biggest
            room = [i for i, u in enumerate(order) if u not in (GENTS, LADIES)] or [0]
        size[d.rng.choice(room)] += 1
        over -= 1
    at = block.x0 if across else block.y0
    for use, n in zip(order, size, strict=True):
        if across:
            d.add(use, Rect(at, block.y0, at + n, block.y1))
        else:
            d.add(use, Rect(block.x0, at, block.x1, at + n))
        at += n + 1


# Doors.

KINDS = {  # by use: the doors its doorways have
    LOBBY: "door_sliding",
    BOSS: "door_double",
    WORK: "",
    BREAK: "",
    MEETING: "door_double",
}


def _doorways(rng: random.Random, plan: Plan, room: Room) -> list[Doorway]:
    """A door on to each corridor the room's beside, for the rooms a fight
    goes through (two on a long wall); one for the rest."""
    r = room.rect
    walls = {  # by the way out: the wall cells a corridor's just beyond
        NORTH: [(x, r.y0 - 1) for x in range(r.x0, r.x1)],
        SOUTH: [(x, r.y1) for x in range(r.x0, r.x1)],
        WEST: [(r.x0 - 1, y) for y in range(r.y0, r.y1)],
        EAST: [(r.x1, y) for y in range(r.y0, r.y1)],
    }
    out: list[Doorway] = []
    for way, cells in walls.items():
        inner = cells[1:-1]  # not in a corner: furniture stands there
        beside = [c for c in inner if _in(plan.corridors, (c[0] + way[0], c[1] + way[1]))]
        if not beside:
            continue
        two = room.use in TWO_DOORS and (len(beside) >= LONG - 2 or room.use == LOBBY)
        for cell in _spread(rng, beside, 2 if two else 1):
            kind = KINDS.get(room.use, "door_hinged")
            out.append(Doorway(cell, way, kind, BOSS_PASS if room.use == BOSS else ""))
    if not out:
        raise Misfit(f"no way in to the {room.use}")
    if room.use not in TWO_DOORS:  # one's enough: the boss's furthest from the lift
        out = [max(out, key=lambda d: (d.cell[0] - d.cell[1]) if room.use == BOSS else 0)]
    return out


def _spread(rng: random.Random, cells: list[Cell], n: int) -> list[Cell]:
    """`n` of a row of cells, DOORS_APART or more (one, if they won't go)."""
    if n == 1 or len(cells) <= DOORS_APART:
        return [rng.choice(cells)]
    slack = len(cells) - 1 - DOORS_APART
    i = rng.randint(0, slack // 2)
    j = rng.randint(i + DOORS_APART, len(cells) - 1)
    return [cells[i], cells[j]]


def _in(rects: list[Rect], cell: Cell) -> bool:
    return any(r.holds(cell) for r in rects)


# Turning the plan round.


def _turned(plan: Plan, flip_x: bool, flip_y: bool, on_side: bool) -> Plan:
    """The plan mirrored left to right, top to bottom, and with x and y
    swapped."""

    def way(d: Cell) -> Cell:
        dx, dy = (-d[0] if flip_x else d[0]), (-d[1] if flip_y else d[1])
        return (dy, dx) if on_side else (dx, dy)

    def cell(c: Cell) -> Cell:
        x = plan.width - 1 - c[0] if flip_x else c[0]
        y = plan.height - 1 - c[1] if flip_y else c[1]
        return (y, x) if on_side else (x, y)

    def rect(r: Rect) -> Rect:
        (ax, ay), (bx, by) = cell((r.x0, r.y0)), cell((r.x1 - 1, r.y1 - 1))
        return Rect(min(ax, bx), min(ay, by), max(ax, bx) + 1, max(ay, by) + 1)

    size = (plan.height, plan.width) if on_side else (plan.width, plan.height)
    rooms = [
        Room(
            r.use,
            rect(r.rect),
            [Doorway(cell(d.cell), way(d.out), d.door, d.lock) for d in r.doorways],
        )
        for r in plan.rooms
    ]
    corridors = [rect(c) for c in plan.corridors]
    lifts = [cell(c) for c in plan.lifts]
    return Plan(plan.shape, *size, corridors, rooms, lifts, way(plan.lift_out))
