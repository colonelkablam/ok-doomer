"""Where a body can walk to: a flood over quarter-cell positions, each step
tested with the simulation's own collision and height rules. The map checker
(shared/validate.py) and a run's floors' checks (shared/run_checks.py) ask.

Quick enough to check a generated floor while a game's on (DESIGN.md, "The
map checker"): a step's tested against the furniture near it, not all of
it, and its answer's kept, so flooding again after a door opens costs only
the steps by that door. Standard library only.
"""

from collections import deque
from collections.abc import Sequence
from itertools import count

from ok_doomer.shared.collision import ThinWall, move_box, obstacles_in_the_way
from ok_doomer.shared.player import PlayerState
from ok_doomer.shared.screens import SCREEN_HALF, screens_at_height
from ok_doomer.shared.sim import (
    cell_blocks,
    drops_away,
    furniture_near,
    on_railed_floor,
    standing_height,
)
from ok_doomer.shared.slices import Work, finish
from ok_doomer.shared.world import World

SPACING = 0.25  # cells between the positions sampled: a quarter cell
SLICE = 12  # positions flooded at a go (shared/slices.py)
Spot = tuple[float, float, float]  # x, y, feet z
_NEIGHBOURS = [(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if (dx, dy) != (0, 0)]
_EPS = 1e-6


class Walker:
    """A body walking `world`'s floor: a player, unless given another's
    `radius` and `height`. `falls`: it may step off a drop (enemies won't)."""

    def __init__(
        self,
        world: World,
        radius: float | None = None,
        height: float | None = None,
        falls: bool = True,
    ) -> None:
        move = world.config.movement
        self.world = world
        self.radius = move.radius if radius is None else radius
        self.height = move.height if height is None else height
        self.falls = falls
        # By position, feet's height and the door panels near it: all a step's
        # answer can depend on (the map doesn't change).
        # Plain numbers only: Python's garbage collector goes over every
        # object kept, and tens of thousands of them stop a game for 0.2 s.
        self._known: dict[tuple[object, ...], float | None] = {}

    def flood(
        self, panels: Sequence[ThinWall], sx: float, sy: float, jumps: bool = True
    ) -> list[Spot]:
        """The spots it can get to from (sx, sy), on a grid SPACING apart
        anchored there, with the doors' `panels` as they are. `jumps`: it can
        jump (onto a desk, say), as well as walk."""
        return finish(self.flooding(panels, sx, sy, jumps))

    def flooding(
        self, panels: Sequence[ThinWall], sx: float, sy: float, jumps: bool = True
    ) -> Work[list[Spot]]:
        """`flood`, in slices."""
        move = self.world.config.movement
        start = standing_height(
            self.world.map,
            furniture_near(self.world, sx, sy, self.radius),
            sx,
            sy,
            self.radius,
            0.0,
            move.step_height,
        )
        seen = {(0, 0): start}
        queue = deque([(0, 0)])
        for n in count(1):
            if not queue:
                break
            if n % SLICE == 0:
                yield
            i, j = queue.popleft()
            x, y, z = sx + i * SPACING, sy + j * SPACING, seen[(i, j)]
            near = self._near(panels, x, y)
            walk, leap = _Steps(self, x, y, z, near), None
            for k, (di, dj) in enumerate(_NEIGHBOURS):
                key = (i + di, j + dj)
                if key in seen:
                    continue
                arrived = walk.to(k)
                if arrived is None and jumps:
                    leap = leap or _Steps(self, x, y, z + move.jump_apex, near)
                    arrived = leap.to(k)
                if arrived is not None:
                    seen[key] = arrived
                    queue.append(key)
        return [(sx + i * SPACING, sy + j * SPACING, z) for (i, j), z in seen.items()]

    def _near(self, panels: Sequence[ThinWall], x: float, y: float) -> tuple[ThinWall, ...]:
        """The panels a step from (x, y) could touch."""
        reach = self.radius + SPACING + _EPS
        out = []
        for w in panels:
            across, along = (x, y) if w.axis == 0 else (y, x)
            if abs(across - w.at) <= reach + w.half and w.lo - reach <= along <= w.hi + reach:
                out.append(w)
        return tuple(out)


class _Steps:
    """The eight steps from a position, each worked out once (Walker._known)."""

    __slots__ = ("known", "make", "stance", "where")

    def __init__(
        self, walker: Walker, x: float, y: float, feet: float, panels: tuple[ThinWall, ...]
    ) -> None:
        self.known = walker._known
        # (A wall as its numbers: ThinWall's fields.)
        self.where = (x, y, feet, *(n for w in panels for n in w))
        self.make = (walker, x, y, feet, panels)
        self.stance: _Stance | None = None

    def to(self, k: int) -> float | None:
        """Its feet's height after step `k`, or None: something's in the way."""
        key = (*self.where, k)
        if key in self.known:
            return self.known[key]
        if self.stance is None:
            self.stance = _Stance(*self.make)
        arrived = self.known[key] = self.stance.step(k)
        return arrived


class _Stance:
    """A walker at a position, feet at a height: what's round it."""

    __slots__ = ("blocked", "feet", "in_way", "near", "walker", "walls", "x", "y")

    def __init__(
        self, walker: Walker, x: float, y: float, feet: float, panels: tuple[ThinWall, ...]
    ) -> None:
        self.walker, self.x, self.y, self.feet = walker, x, y, feet
        world, radius = walker.world, walker.radius
        game_map, step = world.map, world.config.movement.step_height
        self.near = furniture_near(world, x, y, radius + SPACING + _EPS)
        self.in_way = obstacles_in_the_way(self.near, feet, step)
        self.walls = [
            *panels,
            *(
                ThinWall(sc.axis, sc.at, sc.lo, sc.hi, SCREEN_HALF)
                for sc in screens_at_height(world.screens, feet)
            ),
        ]
        body = PlayerState(0, "", x, y, 0.0, z=feet)
        held = not walker.falls or on_railed_floor(game_map, body, radius)
        stops: dict[tuple[int, int], bool] = {}

        def blocked(cx: int, cy: int) -> bool:
            stop = stops.get((cx, cy))
            if stop is None:
                stop = stops[(cx, cy)] = cell_blocks(
                    game_map, cx, cy, feet, walker.height, step, x, y
                ) or (held and drops_away(game_map, cx, cy, body, step))
            return stop

        self.blocked = blocked

    def step(self, k: int) -> float | None:
        """Where step `k` from here ends up (`_Steps.to`)."""
        di, dj = _NEIGHBOURS[k]
        world, radius = self.walker.world, self.walker.radius
        x, y, dx, dy = self.x, self.y, di * SPACING, dj * SPACING
        nx, ny = move_box(world.map, x, y, dx, dy, radius, self.in_way, self.blocked, self.walls)
        if abs(nx - x - dx) >= _EPS or abs(ny - y - dy) >= _EPS:
            return None
        step = world.config.movement.step_height
        return standing_height(world.map, self.near, x + dx, y + dy, radius, self.feet, step)
