"""Routes: which way to go, cell by cell, for a bot whose goal isn't in a
straight line (in another room, round a counter).

The map's cells as a graph: a cell you can stand in joins each of its four
neighbours you could walk, step or jump to (floors within CLIMB of each
other; stairs join what they climb to). A doorway is a cell like any
other: a shut door is opened on the way (bots use doors in front of them).
For each goal cell, a breadth-first search out from it gives every cell's
distance to it, kept, so a goal's worked out once (a few hundred cells: a
millisecond or so). Furniture isn't in it: a bot walks round that, or
jumps, as it always has.

`toward` gives the point to walk to: the furthest cell along the route
that's in a straight line from where the bot is (so it cuts corners rather
than zigzag from cell middle to cell middle), or the goal itself once
that's in a straight line. Never past a doorway's middle, though: a door's
opening is barely wider than you (0.6 for 0.5), so it's to the middle,
then straight through along it.

Enemies use it too (shared/steering.py), with their own `climb` (they
don't jump: a step's all they manage) and `radius`: a straight line then
has to be clear for the whole body, both its edges, not just its middle (a
doorway between jambs is 0.6 wide for a body of 0.5: cut the corner
towards one by its middle and the shoulder catches). A doorway's jambs
leave 0.6 for a 0.5 body, so with a radius a straight line through one
must run down its middle (DOOR_SLACK), and in one, or in the cell before
one on its way (a door's at one end of its doorway: its jambs are met
from there), it heads along the middle (a point CENTRE_AHEAD on), easing
onto it: touching a jamb, it slides along it into the gap. A goal's distances are a flow field
from it, shared by everyone heading there; the last MAX_GOALS are kept
(enemies chasing a player head for a new cell each time the player moves
on).
"""

import math
from collections import deque

from ok_doomer.shared.mapfile import GameMap

CLIMB = 0.3  # walls: a desk (0.25) can be jumped onto; a counter (0.375) can't
STAIR_CLIMB = 0.51  # walls: a stair cell's rise (half a storey), and a bit
MAX_GOALS = 256  # goals' distances kept (each a few KB)
DOOR_SLACK = 0.04  # cells: off a doorway's middle a body still gets through
CENTRE_AHEAD = 0.4  # cells: in a doorway, the point on its middle line to head for
LOOK_AHEAD = 6  # cells along the route to try for a straight line
SAMPLE = 0.2  # cells between the points tested along a straight line

Cell = tuple[int, int]
_STEPS = ((1, 0), (-1, 0), (0, 1), (0, -1))


class Routes:
    """Routes over one map (each goal's distances worked out once, kept)."""

    def __init__(self, game_map: GameMap, climb: float = CLIMB, radius: float = 0.0) -> None:
        self.map = game_map
        self.climb = climb  # walls: the most it gets up between cells (not stairs)
        self.radius = radius  # cells: a straight line is clear this far either side
        self._to: dict[Cell, dict[Cell, int]] = {}
        # Answers kept (the map doesn't change): asked again and again by the
        # straight-line checks, each Drone each tick.
        self._joined: dict[tuple[Cell, Cell], bool] = {}
        self._doorway: dict[Cell, bool] = {}

    def joined(self, a: Cell, b: Cell) -> bool:
        """Can you get between neighbouring cells a and b (either way)?"""
        known = self._joined.get((a, b))
        if known is None:
            known = self._joined[a, b] = self._joins(a, b)
        return known

    def _joins(self, a: Cell, b: Cell) -> bool:
        m = self.map
        ha, hb = m.floor_height(*a), m.floor_height(*b)
        if math.isinf(ha) or math.isinf(hb):
            return False
        climb = STAIR_CLIMB if m.is_stairs(*a) or m.is_stairs(*b) else self.climb
        return abs(ha - hb) <= climb

    def distances(self, goal: Cell) -> dict[Cell, int]:
        """Every cell the goal can be reached from, and how many cells away."""
        known = self._to.get(goal)
        if known is not None:
            self._to[goal] = self._to.pop(goal)  # the newest again
            return known
        out = {goal: 0}
        queue = deque([goal])
        top = self.map.floor_height(*goal)
        for cell in _around(goal):  # up on a counter, say: reached from beside it
            below = self.map.floor_height(*cell)
            if cell not in out and not math.isinf(below) and below <= top + self.climb:
                out[cell] = 1
                queue.append(cell)
        while queue:
            cell = queue.popleft()
            for dx, dy in _STEPS:
                nxt = (cell[0] + dx, cell[1] + dy)
                if nxt not in out and self.joined(cell, nxt):
                    out[nxt] = out[cell] + 1
                    queue.append(nxt)
        self._to[goal] = out
        if len(self._to) > MAX_GOALS:
            del self._to[next(iter(self._to))]  # the oldest
        return out

    def toward(self, x: float, y: float, gx: float, gy: float) -> tuple[float, float]:
        """The point to head for, at (x, y), to get to (gx, gy)."""
        here, goal = (math.floor(x), math.floor(y)), (math.floor(gx), math.floor(gy))
        if here == goal:
            return gx, gy
        distance = self.distances(goal)
        if self.radius > 0.0 and here in distance:
            nxt = self._next(here, distance)
            door = here if self.doorway(here) else nxt if self.doorway(nxt) else None
            if door is not None and not (
                self._down(x, y, gx, gy, door) and self._straight(x, y, gx, gy, distance)
            ):
                return self._down_the_middle(x, y, door, nxt[0] - here[0], nxt[1] - here[1])
        if here not in distance or self._straight(x, y, gx, gy, distance):
            return gx, gy  # in a straight line, or no route known: straight there
        target = (gx, gy)
        cell = here
        for _ in range(LOOK_AHEAD):
            cell = self._next(cell, distance)
            point = (cell[0] + 0.5, cell[1] + 0.5)
            if self.doorway(here):  # in a doorway: straight out along it, to the next cell
                return point
            if cell == goal or not self._straight(x, y, *point, distance):
                break
            target = point
            if self.doorway(cell):  # a doorway: to its middle, not cutting its corner
                break
        if target == (gx, gy):  # not even the next cell's in a line: its middle
            nearer = min(_around(here), key=lambda c: distance.get(c, math.inf))
            target = (nearer[0] + 0.5, nearer[1] + 0.5)
        return target

    def _down_the_middle(
        self, x: float, y: float, door: Cell, dx: int, dy: int
    ) -> tuple[float, float]:
        """In or before doorway `door`, going (dx, dy): a point CENTRE_AHEAD
        on along the doorway's middle line."""
        if dx:  # through it along x: its middle's at y = cy + 0.5
            return x + dx * CENTRE_AHEAD, door[1] + 0.5
        return door[0] + 0.5, y + dy * CENTRE_AHEAD

    def doorway(self, cell: Cell) -> bool:
        """A one-cell gap in a wall line (where doors go): full walls either
        side, across it."""
        known = self._doorway.get(cell)
        if known is None:
            known = self._doorway[cell] = self._is_doorway(cell)
        return known

    def _is_doorway(self, cell: Cell) -> bool:
        m, (x, y) = self.map, cell
        if math.isinf(m.floor_height(x, y)):
            return False
        return (m.is_full_wall(x - 1, y) and m.is_full_wall(x + 1, y)) or (
            m.is_full_wall(x, y - 1) and m.is_full_wall(x, y + 1)
        )

    def _next(self, cell: Cell, distance: dict[Cell, int]) -> Cell:
        """The neighbour a step nearer the goal (the cell itself at the goal)."""
        return min(
            (c for c in _around(cell) if distance.get(c, math.inf) < distance[cell]),
            key=lambda c: (distance[c], c),
            default=cell,
        )

    def _straight(
        self, x: float, y: float, tx: float, ty: float, distance: dict[Cell, int]
    ) -> bool:
        """Is the line from (x, y) to (tx, ty) over cells on the way to the
        goal, each step one you can make? With a `radius`, the lines along
        the body's edges too."""
        if self.radius <= 0.0:
            return self._line(x, y, tx, ty, distance)
        length = math.hypot(tx - x, ty - y)
        if length < 1e-9:
            return True
        r = self.radius - 0.01  # (a body against a wall: its edge just off it)
        ox, oy = -(ty - y) / length * r, (tx - x) / length * r
        return all(  # (down a doorway's middle: the body's middle, not its edges)
            self._line(x + ox * k, y + oy * k, tx + ox * k, ty + oy * k, distance, doors=k == 0)
            for k in (0, 1, -1)
        )

    def _line(
        self,
        x: float,
        y: float,
        tx: float,
        ty: float,
        distance: dict[Cell, int],
        doors: bool = True,
    ) -> bool:
        length = math.hypot(tx - x, ty - y)
        steps = max(1, math.ceil(length / SAMPLE))
        last = (math.floor(x), math.floor(y))
        if last not in distance:
            return False
        for k in range(1, steps + 1):
            f = k / steps
            cell = (math.floor(x + (tx - x) * f), math.floor(y + (ty - y) * f))
            if cell == last:
                continue
            if cell not in distance or not self.joined(last, cell):
                return False
            in_doorway = doors and self.radius > 0.0 and self.doorway(cell)
            if in_doorway and not self._down(x, y, tx, ty, cell):
                return False
            if abs(cell[0] - last[0]) + abs(cell[1] - last[1]) > 1:  # a corner: both ways round
                side_a, side_b = (cell[0], last[1]), (last[0], cell[1])
                if side_a not in distance or side_b not in distance:
                    return False
            last = cell
        return True

    def _down(self, x: float, y: float, tx: float, ty: float, cell: Cell) -> bool:
        """Does the line from (x, y) to (tx, ty) go through doorway `cell`
        down its middle (within DOOR_SLACK where it enters and leaves the
        cell: its door's at one end), along it?"""
        m = self.map
        along_x = m.is_full_wall(cell[0], cell[1] - 1) and m.is_full_wall(cell[0], cell[1] + 1)
        a, b = (x, tx) if along_x else (y, ty)  # along the passage
        c0, c1 = (y, ty) if along_x else (x, tx)  # across it
        start = cell[0] if along_x else cell[1]
        centre = (cell[1] if along_x else cell[0]) + 0.5
        if abs(b - a) < 1e-9:
            return False  # across it, not through it
        for edge in (start, start + 1):
            f = min(1.0, max(0.0, (edge - a) / (b - a)))
            if abs(c0 + (c1 - c0) * f - centre) > DOOR_SLACK:
                return False
        return True


def _around(cell: Cell) -> list[Cell]:
    return [(cell[0] + dx, cell[1] + dy) for dx, dy in _STEPS]
