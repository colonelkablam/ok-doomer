"""The map checker: can a co-op floor be finished? Is a deathmatch arena
playable?

From the co-op start, flood the space a player can walk to, by the
simulation's own rules (it calls the same collision and height tests): walls
and furniture block, rises up to a step are climbed, a jump gets you onto a
desk but not a counter, balcony railings stop you walking off, cubicle
screens and door leaves are thin walls. A door is open only if the team can
open it: unlocked, or its pass already in hand; a lift's doors only with
power. Passes within reach of where you can stand are taken, and the breaker
thrown, which can open more doors: flood again, until nothing changes.

Then the floor is completable if every locked door's pass is reachable (so
the door is), the breaker (if any) is reachable, and you can get into a lift
car with the power on (and its pass, if it's locked), or to an exit. A
floor the team arrives on by lift starts with them in its car, its doors
open. Each problem comes back as a sentence.

In any mode, everything to take or use (ammo, coffee, the snack machine)
must be somewhere you can get to; and a pickup on a desk or table (anything low enough to reach
from the floor, HEIGHT_REACH) must be reachable from beside it, not only
by jumping up onto it (the user, 21 Dec 2026): `out_of_reach`.

A boss's floor must have the ammo and charge for either class to win it
(shared/supplies.py).

A deathmatch arena (`check_arena`; every door open to all, the power on):
every spawn point can be walked to from the first, and no two are closer
than `MIN_SPAWN_GAP` (spawning on top of someone isn't a fair start).
`check_map` checks a map for each mode it supports.

Standard library only: the server, tools and the level generator use it.
"""

import math
from collections.abc import Collection, Iterable, Iterator
from dataclasses import dataclass, field, replace

from ok_doomer.shared import dispensers
from ok_doomer.shared.collision import ThinWall
from ok_doomer.shared.config import SimConfig
from ok_doomer.shared.dispensers import Dispenser
from ok_doomer.shared.doors import LIFT, Door, door_walls
from ok_doomer.shared.mapfile import GameMap
from ok_doomer.shared.modes import COOP, SOLO, supported_modes
from ok_doomer.shared.pickups import HEIGHT_REACH, REACH, Pickup
from ok_doomer.shared.roles import ROLES
from ok_doomer.shared.slices import Work, finish
from ok_doomer.shared.supplies import check_supplies
from ok_doomer.shared.switches import POWER, USE_REACH, Switch
from ok_doomer.shared.things import DM_SPAWN, EXIT
from ok_doomer.shared.walking import SPACING, Spot, Walker
from ok_doomer.shared.world import ModeNotSupported, World, new_world

MIN_SPAWN_GAP = 4.0  # cells between deathmatch spawn points, at least
_EPS = 1e-6


@dataclass(frozen=True, slots=True)
class Report:
    """What the checker found. `ok` when there are no problems."""

    problems: tuple[str, ...]
    passes: frozenset[str]  # the passes the team can get
    power: bool  # whether the power can be on
    cells: frozenset[tuple[int, int]]  # the cells a player can stand in

    @property
    def ok(self) -> bool:
        return not self.problems


@dataclass(slots=True)
class State:
    passes: set[str] = field(default_factory=set)
    power: bool = False


def check_floor(
    game_map: GameMap,
    config: SimConfig | None = None,
    mode: str = COOP.name,
    roles: Collection[str] = tuple(ROLES),
) -> Report:
    """Check a campaign floor, as `mode` plays it, stocked for a team of
    `roles`: see the module docstring."""
    return finish(checking_floor(game_map, config, mode, roles))


def checking_floor(
    game_map: GameMap,
    config: SimConfig | None = None,
    mode: str = COOP.name,
    roles: Collection[str] = tuple(ROLES),
) -> Work[Report]:
    """`check_floor`, in slices."""
    try:
        world = new_world(game_map, mode, config)
    except ModeNotSupported as e:
        return Report((str(e),), frozenset(), False, frozenset())
    yield
    walker = Walker(world)
    state, spots = yield from exploring(world, walker)
    problems = route_problems(world, walker, state, spots)
    yield
    for lost in _cutting_off(world, spots):
        problems += lost
        yield
    for p in world.pickups:
        problems += out_of_reach([p], spots)
        yield
    if mode == COOP.name:  # (alone: no rule for it yet, LEVELS.md, "Supplies")
        problems += check_supplies(world.map, roles)
    return Report(tuple(problems), frozenset(state.passes), state.power, _cells(spots))


def exploring(world: World, walker: Walker, jumps: bool = True) -> Work[tuple[State, list[Spot]]]:
    """From the co-op start, take the passes and throw the switches that can
    be got at, till there's no more: what the team ends up with, and
    everywhere they can stand. In slices."""
    start = world.map.things_of_type("coop_start")[0]
    state = State(power=POWER in world.flags)
    while True:
        spots = yield from walker.flooding(open_panels(world, state), start.x, start.y, jumps)
        yield
        passes = {p.pass_colour for p in world.pickups if p.pass_colour and _within(p, spots)}
        power = state.power or any(_can_throw(sw, spots) for sw in world.switches)
        if passes <= state.passes and power == state.power:
            return state, spots
        yield
        state = State(state.passes | passes, power)


def _cells(spots: Iterable[Spot]) -> frozenset[tuple[int, int]]:
    return frozenset((math.floor(x), math.floor(y)) for x, y, _ in spots)


def check_arena(game_map: GameMap, config: SimConfig | None = None) -> Report:
    """Check a deathmatch arena: see the module docstring."""
    try:
        world = new_world(game_map, "deathmatch", config)
    except ModeNotSupported as e:
        return Report((str(e),), frozenset(), False, frozenset())
    state = State(set(world.passes), True)
    spawns = game_map.things_of_type(DM_SPAWN.name)
    first = spawns[0]
    spots = Walker(world).flood(open_panels(world, state), first.x, first.y)
    problems = [
        f"the dm_spawn at ({s.x:g}, {s.y:g}) can't be reached from the one at "
        f"({first.x:g}, {first.y:g})"
        for s in spawns[1:]
        if not any(math.hypot(s.x - x, s.y - y) <= SPACING for x, y, _ in spots)
    ]
    problems += [
        f"the dm_spawns at ({a.x:g}, {a.y:g}) and ({b.x:g}, {b.y:g}) are closer than "
        f"{MIN_SPAWN_GAP:g} cells"
        for i, a in enumerate(spawns)
        for b in spawns[i + 1 :]
        if math.hypot(a.x - b.x, a.y - b.y) < MIN_SPAWN_GAP
    ]
    problems += _cut_off(world, spots)
    problems += out_of_reach(world.pickups, spots)
    return Report(tuple(problems), frozenset(state.passes), True, _cells(spots))


def check_map(game_map: GameMap, config: SimConfig | None = None) -> list[str]:
    """Problems with a map, for each mode it supports (each prefixed by the
    mode); a map that supports none is checked as a co-op floor."""
    checks = {"coop": check_floor, "deathmatch": check_arena}
    modes = [m for m in supported_modes(game_map) if m in checks] or ["coop"]
    out = [f"{mode}: {p}" for mode in modes for p in checks[mode](game_map, config).problems]
    if "coop" in modes and any(t.prop("alone") for t in game_map.things):  # it differs, alone
        alone = check_floor(game_map, config, SOLO.name).problems
        out += [f"solo: {p}" for p in alone]
    return out


def route_problems(
    world: World, walker: Walker, state: State, spots: list[Spot], jumps: bool = True
) -> list[str]:
    """What stops the team finishing the floor, having explored it."""
    start = world.map.things_of_type("coop_start")[0]
    out = []
    for door in world.doors:
        colour = door.lock
        if colour is None or colour in state.passes:
            continue
        where = f"({door.x:g}, {door.y:g})"
        holders = [p for p in world.pickups if p.pass_colour == colour]
        if not holders:
            out.append(f"the {colour}-locked door at {where} can't open: no {colour} pass")
            continue
        # Would the pass be reachable if its own door were open? Then it's
        # locked in behind the door it opens.
        unlocked = State(state.passes | {colour}, state.power)
        beyond = walker.flood(open_panels(world, unlocked), start.x, start.y, jumps)
        if any(_within(p, beyond) for p in holders):
            out.append(
                f"the {colour} pass is only reachable through the {colour}-locked door at {where}"
            )
        else:
            p = holders[0]
            out.append(f"the {colour} pass at ({p.x:g}, {p.y:g}) can't be reached")
    for sw in world.switches:
        if not _can_throw(sw, spots):
            out.append(f"the {sw.type} at ({sw.x:g}, {sw.y:g}) can't be reached")
    cars = {
        door.car for door in world.doors if door.kind == LIFT and door.unlocked_by(state.passes)
    }
    exits = {(math.floor(t.x), math.floor(t.y)) for t in world.map.things_of_type(EXIT.name)}
    standing = _cells(spots)
    if not (state.power and standing & cars) and not standing & exits:
        if cars and not state.power:
            out.append("no way out: the lifts need power, and it can't be restored")
        else:
            out.append("no way out: no lift car or exit can be reached")
    return out


def _cut_off(world: World, spots: list[Spot]) -> list[str]:
    return [problem for lost in _cutting_off(world, spots) for problem in lost]


def _cutting_off(world: World, spots: list[Spot]) -> Iterator[list[str]]:
    """Things to take or use that nobody can get to, looked at one at a time
    (a list of none or one, for each). (Passes and switches
    are the route's: `route_problems`. What an enemy carries lies where it
    falls.)"""
    for p in world.pickups:
        if not p.pass_colour and not p.taken:
            yield [] if _within(p, spots) else [_out_of_it(p)]
    for d in world.dispensers:
        yield [] if _can_use(d, spots) else [_out_of_it(d)]


def _out_of_it(thing: Pickup | Dispenser) -> str:
    return f"the {thing.type} at ({thing.x:g}, {thing.y:g}) can't be reached"


def out_of_reach(pickups: Iterable[Pickup], spots: list[Spot]) -> list[str]:
    """Pickups lying on furniture (above the floor, within HEIGHT_REACH of
    it) that a player can reach only by getting up on it: from no spot
    lower than the surface it lies on. Out of the way altogether is the
    business of `route_problems` and `_cut_off`, not this."""
    out = []
    for p in pickups:
        if not 0.0 < p.z <= HEIGHT_REACH or not _within(p, spots):
            continue
        if not _within(p, [s for s in spots if s[2] < p.z - _EPS]):
            out.append(f"the {p.type} at ({p.x:g}, {p.y:g}) can only be taken from on top")
    return out


def _within(p: Pickup, spots: Iterable[Spot]) -> bool:
    """Can a player standing at one of `spots` take pickup `p`?"""
    return any(
        math.hypot(p.x - x, p.y - y) <= REACH and abs(p.z - z) <= HEIGHT_REACH for x, y, z in spots
    )


def _can_throw(sw: Switch, spots: Iterable[Spot]) -> bool:
    """Can a player standing at one of `spots` throw switch `sw` (within reach:
    they can always turn to face it)?"""
    return any(_EPS < math.hypot(sw.x - x, sw.y - y) <= USE_REACH for x, y, _ in spots)


def _can_use(d: Dispenser, spots: Iterable[Spot]) -> bool:
    """Can a player standing at one of `spots` use dispenser `d`?"""
    return any(_EPS < math.hypot(d.x - x, d.y - y) <= dispensers.USE_REACH for x, y, _ in spots)


def open_panels(world: World, state: State) -> list[ThinWall]:
    """What of the doorways is shut, to a team with what `state` says."""
    return [
        wall
        for door in world.doors
        for wall in door_walls(replace(door, open=1.0 if _opens(door, state) else 0.0))
    ]


def _opens(door: Door, state: State) -> bool:
    if door.kind == LIFT and door.arrive_in > 0.0:
        return True  # the car the team arrives in opens to let them out
    if not door.unlocked_by(state.passes):
        return False
    return door.kind != LIFT or state.power


def main(argv: list[str] | None = None) -> int:
    """`python -m ok_doomer.shared.validate maps/office.map ...`: check maps
    (co-op floors, deathmatch arenas; a boss's floor also as one of a run's:
    shared/run_checks.py), say what's wrong; exit status 1 if any has a
    problem."""
    import argparse

    from ok_doomer.shared.enemies import ENEMY_TYPES
    from ok_doomer.shared.mapfile import load_map
    from ok_doomer.shared.run_checks import check_run_floor

    parser = argparse.ArgumentParser(description="Check co-op floors and deathmatch arenas.")
    parser.add_argument("maps", nargs="+", help="map files")
    args = parser.parse_args(argv)
    failed = 0
    for path in args.maps:
        game_map = load_map(path)
        problems = check_map(game_map)
        if any(t.type in ENEMY_TYPES and ENEMY_TYPES[t.type].boss for t in game_map.things):
            problems += [f"in a run: {p}" for p in check_run_floor(game_map)]
        if not problems:
            print(f"{path}: OK ({', '.join(supported_modes(game_map))})")
        else:
            failed += 1
            print(f"{path}: problems")
            for problem in problems:
                print(f"  - {problem}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
