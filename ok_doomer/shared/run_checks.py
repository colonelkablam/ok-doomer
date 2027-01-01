"""Is a floor fit to be one of a run's? What the map checker
(shared/validate.py) asks of any co-op floor is that it can be finished;
these are the rules a run's floors are balanced by (docs/LEVELS.md, "Checks
for a run's floors"), for the generator and for hand-made ones:

- it can be finished walking: nobody should have to jump a desk;
- the boss is a good walk from the lift, in a room big enough to fight
  him in, with cover, that he can move about in;
- no enemy waits by the lift, where the dead come back; every enemy can
  walk to the players, and there's room by it for a full team's extras;
- a temp's contract is off the way to the boss, and got before him.

Each problem comes back as a sentence. Standard library only.
"""

import math

from ok_doomer.shared.config import SimConfig
from ok_doomer.shared.enemies import Enemy
from ok_doomer.shared.mapfile import GameMap
from ok_doomer.shared.modes import COOP
from ok_doomer.shared.pickups import CONTRACT
from ok_doomer.shared.reinforce import put_another
from ok_doomer.shared.routes import Cell, Routes
from ok_doomer.shared.slices import Work, finish
from ok_doomer.shared.steering import clearance, routes
from ok_doomer.shared.validate import State, exploring, open_panels, route_problems
from ok_doomer.shared.walking import SPACING, Walker
from ok_doomer.shared.world import ModeNotSupported, World, new_world

BOSS_WALK = 20  # cells from the lift to the boss, at least, the shortest way
BOSS_ROOM = (10, 11)  # cells, either way round: the least his room may be
BOSS_COVER = 3  # cells of pillar, table or counter standing in it, at least
BOSS_ROAM = 0.6  # of his room's cells: what he must be able to walk to
LIFT_CLEAR = 8  # cells' walk from the lift with no enemy in
CONTRACT_OFF = 4  # cells' walk from the way to the boss, at least
FULL_TEAM = 8  # players: what the room for extras is tried with

Rect = tuple[int, int, int, int]  # x0, y0, x1, y1: cells, x1 and y1 not in it


def check_run_floor(
    game_map: GameMap, config: SimConfig | None = None, mode: str = COOP.name
) -> list[str]:
    """What's wrong with `game_map` as a floor of a run, a sentence each."""
    return finish(checking_run_floor(game_map, config, mode))


def checking_run_floor(
    game_map: GameMap, config: SimConfig | None = None, mode: str = COOP.name
) -> Work[list[str]]:
    """`check_run_floor`, in slices."""
    try:
        world = new_world(game_map, mode, config)
    except ModeNotSupported as e:
        return [str(e)]
    start = game_map.things_of_type("coop_start")[0]
    lift = cell_at(start.x, start.y)
    yield
    ways = routes(world)
    from_lift = ways.distances(lift)
    yield
    walker = Walker(world)
    state, spots = yield from exploring(world, walker, jumps=False)
    out = [f"without jumping: {p}" for p in route_problems(world, walker, state, spots, False)]
    yield
    out += yield from _enemy_problems(world, state, from_lift)
    bosses = [e for e in world.enemies if e.kind.boss]
    if len(bosses) != 1:
        return [*out, f"a run's floor has one boss, not {len(bosses)}"]
    out += yield from _boss_problems(world, state, bosses[0], from_lift)
    yield
    out += _contract_problems(world, ways, bosses[0], lift, from_lift)
    return out


def _enemy_problems(world: World, state: State, from_lift: dict[Cell, int]) -> Work[list[str]]:
    out = []
    # One flood for them all, by the biggest body there is. From the enemy's
    # side it's the same walk (no drops, no jumps).
    ordinary = [e for e in world.enemies if not e.kind.boss]  # (he: `_boss_problems`)
    if ordinary:
        move = world.config.movement
        start = world.map.things_of_type("coop_start")[0]
        size = (
            max(e.kind.radius for e in ordinary),
            max(clearance(e.kind, move) for e in ordinary),
        )
        spots = yield from Walker(world, *size, falls=False).flooding(
            open_panels(world, state), start.x, start.y, jumps=False
        )
    for e in ordinary:
        where = f"the {e.type} at ({e.x:g}, {e.y:g})"
        if not any(max(abs(e.x - x), abs(e.y - y)) <= SPACING for x, y, _ in spots):
            out.append(f"{where} can't walk to the lift")
        elif from_lift.get(cell_at(e.x, e.y), 0) < LIFT_CLEAR:
            out.append(f"{where} is within {LIFT_CLEAR} cells' walk of the lift")
    out += yield from _crowded(world)
    return out


def _crowded(world: World) -> Work[list[str]]:
    """Enemies with no room beside them for a full team's extras, which
    would then stand in the same spot."""
    before = list(world.enemies)
    for first in before:
        if not first.kind.boss:
            for _ in range(FULL_TEAM - 1):
                put_another(world, first)
                yield
    stood: dict[tuple[float, float], int] = {}
    for e in world.enemies:
        stood[e.x, e.y] = stood.get((e.x, e.y), 0) + 1
    world.enemies = before
    return [
        f"there's no room by the {e.type} at ({e.x:g}, {e.y:g}) for a full team's extras"
        for e in before
        if stood[e.x, e.y] > 1
    ]


def _boss_problems(
    world: World, state: State, boss: Enemy, from_lift: dict[Cell, int]
) -> Work[list[str]]:
    where = f"the {boss.type} at ({boss.x:g}, {boss.y:g})"
    out = []
    walk = from_lift.get(cell_at(boss.x, boss.y))
    if walk is None:
        return [f"{where} can't be walked to"]
    if walk < BOSS_WALK:
        out.append(f"{where} is {walk} cells' walk from the lift, should be {BOSS_WALK} or more")
    room = room_round(world.map, cell_at(boss.x, boss.y))
    x0, y0, x1, y1 = room
    size = (x1 - x0, y1 - y0)
    if min(size) < min(BOSS_ROOM) or max(size) < max(BOSS_ROOM):
        least = " x ".join(map(str, BOSS_ROOM))
        return [*out, f"{where} has {size[0]} x {size[1]} cells to fight in, should be {least}"]
    inside = [(x, y) for x in range(x0, x1) for y in range(y0, y1)]
    cover = sum(world.map.is_solid(*c) for c in inside)
    if cover < BOSS_COVER:
        out.append(f"{where} has {cover} cells of cover in the room, should be {BOSS_COVER}")
    walker = Walker(
        world, boss.kind.radius, clearance(boss.kind, world.config.movement), falls=False
    )
    spots = yield from walker.flooding(open_panels(world, state), boss.x, boss.y, jumps=False)
    roamed = {cell_at(x, y) for x, y, _ in spots} & set(inside)
    if len(roamed) < BOSS_ROAM * (len(inside) - cover):
        out.append(f"{where} can only get to {len(roamed)} of the room's cells")
    return out


def _contract_problems(
    world: World, ways: Routes, boss: Enemy, lift: Cell, from_lift: dict[Cell, int]
) -> list[str]:
    out = []
    x0, y0, x1, y1 = room_round(world.map, cell_at(boss.x, boss.y))
    for p in world.pickups:
        if p.type != CONTRACT:
            continue
        cell = cell_at(p.x, p.y)
        where = f"the contract at ({p.x:g}, {p.y:g})"
        if x0 <= cell[0] < x1 and y0 <= cell[1] < y1:
            out.append(f"{where} is in the boss's room: it's to be found before him")
            continue
        # How far off the way to the boss: what going by it adds, there and back.
        to_boss = ways.distances(cell_at(boss.x, boss.y))
        if cell not in from_lift or cell not in to_boss or lift not in to_boss:
            continue  # (cut off: said already)
        off = (from_lift[cell] + to_boss[cell] - to_boss[lift]) / 2
        if off < CONTRACT_OFF:
            out.append(f"{where} is on the way to the boss, should be {CONTRACT_OFF} cells off it")
    return out


def room_round(game_map: GameMap, cell: Cell) -> Rect:
    """The biggest rectangle of cells round `cell` with no wall in it: the
    room it's in, for a room that's a rectangle. Pillars (a wall cell with
    none beside it) and low blocks count as room."""

    def wall(x: int, y: int) -> bool:
        if not game_map.is_full_wall(x, y):
            return False
        around = [(x + i, y + j) for i in (-1, 0, 1) for j in (-1, 0, 1) if i or j]
        return any(game_map.is_full_wall(*c) for c in around)

    cx, cy = cell
    best = (cx, cy, cx + 1, cy + 1)
    # Each run of rows holding the cell: how far left and right it's clear.
    reach: dict[int, tuple[int, int]] = {}

    def clear(y: int) -> tuple[int, int] | None:
        if wall(cx, y):
            return None
        if y not in reach:
            left = right = cx
            while not wall(left - 1, y):
                left -= 1
            while not wall(right + 1, y):
                right += 1
            reach[y] = (left, right + 1)
        return reach[y]

    top = cy
    lo, hi = -math.inf, math.inf
    while (span := clear(top)) is not None:
        lo, hi = max(lo, span[0]), min(hi, span[1])
        left, right, bottom = lo, hi, cy
        while (below := clear(bottom)) is not None:
            left, right = max(left, below[0]), min(right, below[1])
            bottom += 1
            if (right - left) * (bottom - top) > (best[2] - best[0]) * (best[3] - best[1]):
                best = (int(left), top, int(right), bottom)
        top -= 1
    return best


def cell_at(x: float, y: float) -> Cell:
    return math.floor(x), math.floor(y)
