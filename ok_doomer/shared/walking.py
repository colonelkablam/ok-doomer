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
from ok_doomer.shared.world import World

SPACING = 0.25  # cells between the positions sampled: a quarter cell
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
        self._known: dict[tuple[Spot, tuple[ThinWall, ...]], _Stance] = {}

    def flood(
        self, panels: Sequence[ThinWall], sx: float, sy: float, jumps: bool = True
    ) -> list[Spot]:
        """The spots it can get to from (sx, sy), on a grid SPACING apart
        anchored there, with the doors' `panels` as they are. `jumps`: it can
        jump (onto a desk, say), as well as walk."""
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
        while queue:
            i, j = queue.popleft()
            x, y, z = sx + i * SPACING, sy + j * SPACING, seen[(i, j)]
            near = self._near(panels, x, y)
            walk, leap = self._at(x, y, z, near), None
            for k, (di, dj) in enumerate(_NEIGHBOURS):
                key = (i + di, j + dj)
                if key in seen:
                    continue
                arrived = walk.step(k)
                if arrived is None and jumps:
                    leap = leap or self._at(x, y, z + move.jump_apex, near)
                    arrived = leap.step(k)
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

    def _at(self, x: float, y: float, feet: float, panels: tuple[ThinWall, ...]) -> "_Stance":
        key = ((x, y, feet), panels)
        known = self._known.get(key)
        if known is None:
            known = self._known[key] = _Stance(self, x, y, feet, panels)
        return known


class _Stance:
    """A walker at a position, feet at a height: what's round it, and where
    each of the eight steps from there ends up, worked out as they're asked."""

    __slots__ = ("arrive", "blocked", "feet", "in_way", "near", "walker", "walls", "x", "y")

    def __init__(
        self, walker: Walker, x: float, y: float, feet: float, panels: tuple[ThinWall, ...]
    ) -> None:
        self.walker, self.x, self.y, self.feet = walker, x, y, feet
        world, radius = walker.world, walker.radius
        game_map, step = world.map, world.config.movement.step_height
        self.arrive: dict[int, float | None] = {}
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
        """Its feet's height after step `k`, or None: something's in the way."""
        if k not in self.arrive:
            self.arrive[k] = self._work_out(*_NEIGHBOURS[k])
        return self.arrive[k]

    def _work_out(self, di: int, dj: int) -> float | None:
        world, radius = self.walker.world, self.walker.radius
        x, y, dx, dy = self.x, self.y, di * SPACING, dj * SPACING
        nx, ny = move_box(world.map, x, y, dx, dy, radius, self.in_way, self.blocked, self.walls)
        if abs(nx - x - dx) >= _EPS or abs(ny - y - dy) >= _EPS:
            return None
        step = world.config.movement.step_height
        return standing_height(world.map, self.near, x + dx, y + dy, radius, self.feet, step)
