"""What enemies cost the server: ms a tick with more and more of them.

    python -m ok_doomer.server.bench                  # 12, 24, 48 and 96 Drones
    python -m ok_doomer.server.bench --drones 12 200 --seconds 20
    python -m ok_doomer.server.bench --profile 96     # where the time goes

The ground floor (maps/office.map), co-op, the power on (enemies see their
furthest), and a worst case: two players running up and down the corridor
firing staples all the while, so every Drone in earshot comes, chases,
swings and gets hit. Nobody dies (their health is put back each tick), so
the count holds. Past the map's own Drones, more stand in open cells chosen
at random (seeded: the same each run).

Each tick is GameServer.tick's (server/game.py): the simulation (moving,
hits), the enemies thinking (shared/ai.py), and the snapshot (captured,
made a delta against the tick before, and encoded once for everyone, as
server/game.py and server/net.py do). Sizes: a keyframe (the world whole,
sent on joining and each new floor) and the median and p90 delta, what
every client gets each tick. A tick has 1/60 s, 16.7
ms; the server runs on a Raspberry Pi, a few times slower than a desktop.
Standard library and ok_doomer.shared only, like the rest of the server.
"""

import argparse
import cProfile
import math
import platform
import pstats
import random
import statistics
import sys
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from ok_doomer.shared.ai import think
from ok_doomer.shared.attacks import resolve_attacks
from ok_doomer.shared.combat import check_match, respawn_due
from ok_doomer.shared.enemies import ENEMY_TYPES
from ok_doomer.shared.furniture import placed_footprints
from ok_doomer.shared.mapfile import GameMap, parse_map
from ok_doomer.shared.player import PlayerInput, PlayerState
from ok_doomer.shared.protocol import Update, encode
from ok_doomer.shared.sim import step
from ok_doomer.shared.snapshot import Snapshot, capture, delta
from ok_doomer.shared.switches import POWER
from ok_doomer.shared.things import THING_TYPES
from ok_doomer.shared.world import World, drain_events, new_world

MAP = Path(__file__).resolve().parents[2] / "maps" / "office.map"
COUNTS = (12, 24, 48, 96)
WARM_UP = 60  # ticks run before timing (routes built, everyone alerted)
TURN_EVERY = 4.0  # seconds: the players turn round and run back
# Where the two players run: along the corridor, one each way.
RUNNERS = ((9.5, 11.5, 0.0), (30.5, 12.5, math.pi))
BUDGET_MS = 1000.0 / 60.0


@dataclass(frozen=True, slots=True)
class Result:
    drones: int
    tick: list[float]  # ms, each part of each tick
    sim: list[float]
    think: list[float]
    snapshot: list[float]
    bytes: int  # the last snapshot, encoded whole (a keyframe)
    deltas: list[int]  # each tick's Update, encoded as sent: a delta


def with_drones(text: str, count: int, seed: int = 0) -> str:
    """The map's text with Drones added to make `count` enemies (none taken
    away): each in an open cell's middle, clear of walls, low blocks and
    furniture."""
    game_map = parse_map(text)
    have = sum(1 for t in game_map.things if t.type in ENEMY_TYPES)
    open_cells = [cell for cell in _open_cells(game_map)]
    rng = random.Random(seed)
    rng.shuffle(open_cells)
    lines = [
        f"drone {x + 0.5} {y + 0.5} {rng.choice((0, 90, 180, 270))}"
        for x, y in open_cells[: max(0, count - have)]
    ]
    return text.rstrip("\n") + "\n" + "\n".join(lines) + "\n"


def _open_cells(game_map: GameMap) -> list[tuple[int, int]]:
    blocked = set()
    for t in game_map.things:
        kind = THING_TYPES[t.type]
        if not kind.blocking:
            continue
        boxes = [(p.x0, p.y0, p.x1, p.y1) for p in placed_footprints(t)] or [
            (t.x - kind.radius, t.y - kind.radius, t.x + kind.radius, t.y + kind.radius)
        ]
        for x0, y0, x1, y1 in boxes:
            for cx in range(math.floor(x0 - 0.5), math.floor(x1 + 0.5) + 1):
                for cy in range(math.floor(y0 - 0.5), math.floor(y1 + 0.5) + 1):
                    blocked.add((cx, cy))
    taken = {(math.floor(t.x), math.floor(t.y)) for t in game_map.things}
    return [
        (x, y)
        for y in range(game_map.height)
        for x in range(game_map.width)
        if not game_map.is_full_wall(x, y)
        and not game_map.is_low_block(x, y)
        and game_map.floor_height(x, y) == 0.0
        and (x, y) not in blocked | taken
    ]


def _world(count: int) -> World:
    world = new_world(parse_map(with_drones(MAP.read_text(), count)), "coop")
    world.flags.add(POWER)
    for pid, (x, y, angle) in enumerate(RUNNERS, start=1):
        p = PlayerState(pid, f"runner{pid}", x, y, angle)
        p.weapon, p.ammo = "staple_gun", {"staples": 999}
        world.players[pid] = p
    return world


def _inputs(world: World) -> dict[int, PlayerInput]:
    """Each runs the way they started, turning round every TURN_EVERY s,
    firing ahead all the while; kept alive and armed."""
    leg = int(world.tick * world.config.dt / TURN_EVERY) % 2
    out = {}
    for pid, p in world.players.items():
        p.health, p.ammo["staples"] = 100, 999
        angle = RUNNERS[pid - 1][2] + (math.pi if leg else 0.0)
        out[pid] = PlayerInput(forward=1.0, angle=angle, fire=True)
    for e in world.enemies:  # nor do the Drones (the count holds)
        e.health = e.kind.health
    return out


def run(count: int, ticks: int) -> Result:
    world = _world(count)
    last = capture(world)
    for _ in range(WARM_UP):
        last, _, _ = _tick(world, last)
    parts: list[tuple[float, float, float]] = []
    sizes: list[int] = []
    for _ in range(ticks):
        last, times, size = _tick(world, last)
        parts.append(times)
        sizes.append(size)
    sim, thinking, snap = (list(p) for p in zip(*parts, strict=True))
    total = [a + b + c for a, b, c in parts]
    size = len(encode(Update(0, capture(world))))
    return Result(len(world.enemies), total, sim, thinking, snap, size, sizes)


def _tick(world: World, last: Snapshot) -> tuple[Snapshot, tuple[float, float, float], int]:
    """One server tick (GameServer.tick's order): the snapshot, ms for each
    part, and the bytes of the Update sent."""
    t0 = time.perf_counter()
    step(world, _inputs(world))
    resolve_attacks(world)
    check_match(world)
    respawn_due(world)
    t1 = time.perf_counter()
    think(world, world.events)
    t2 = time.perf_counter()
    events = tuple(drain_events(world))
    snapshot = capture(world)
    line = encode(Update(0, delta(last, snapshot), events))
    t3 = time.perf_counter()
    return snapshot, ((t1 - t0) * 1000.0, (t2 - t1) * 1000.0, (t3 - t2) * 1000.0), len(line)


def _p90(values: Sequence[float]) -> float:
    return sorted(values)[int(0.9 * (len(values) - 1))]


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m ok_doomer.server.bench")
    parser.add_argument("--drones", type=int, nargs="*", default=list(COUNTS))
    parser.add_argument("--seconds", type=float, default=10.0, help="timed, each count")
    parser.add_argument("--profile", type=int, metavar="DRONES", help="profile one count")
    args = parser.parse_args(argv)
    ticks = round(args.seconds * 60)
    if args.profile:
        profiler = cProfile.Profile()
        profiler.enable()
        run(args.profile, ticks)
        profiler.disable()
        pstats.Stats(profiler, stream=sys.stdout).sort_stats("cumulative").print_stats(25)
        return
    print(f"{platform.system()} {platform.machine()}, Python {platform.python_version()}")
    print(f"{ticks} ticks each; a tick has {BUDGET_MS:.1f} ms\n")
    print(
        f"{'drones':>6}  {'tick ms':>7} {'p90':>6} {'worst':>6}   {'sim':>5} {'think':>6} ", end=""
    )
    print(f"{'snap':>5}   {'keyframe':>8}  {'delta':>6} {'p90':>6}")
    for count in args.drones:
        r = run(count, ticks)
        med = statistics.median
        print(
            f"{r.drones:>6}  {med(r.tick):>7.2f} {_p90(r.tick):>6.2f} {max(r.tick):>6.2f}   "
            f"{med(r.sim):>5.2f} {med(r.think):>6.2f} {med(r.snapshot):>5.2f}   "
            f"{r.bytes / 1024:>6.1f} KB  {med(r.deltas) / 1024:>4.2f} KB "
            f"{_p90(r.deltas) / 1024:>3.2f} KB"
        )


if __name__ == "__main__":
    main()
