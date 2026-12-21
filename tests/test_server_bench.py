"""The enemy benchmark (server/bench.py) and the lookup it led to
(sim.obstacles_near)."""

import math
import random

from ok_doomer.server import bench
from ok_doomer.shared.building import MAPS_DIR
from ok_doomer.shared.collision import Obstacle
from ok_doomer.shared.mapfile import parse_map
from ok_doomer.shared.sim import all_obstacles, obstacles_near
from ok_doomer.shared.world import new_world


def _near_by_scan(obstacles: list[Obstacle], x: float, y: float, reach: float) -> list[Obstacle]:
    return [
        ob
        for ob in obstacles
        if abs(ob.x - x) <= ob.half_x + reach and abs(ob.y - y) <= ob.half_y + reach
    ]


def test_obstacles_near_finds_what_checking_every_one_finds() -> None:
    world = new_world(parse_map((MAPS_DIR / "office.map").read_text()), "coop")
    rng = random.Random(1)
    for _ in range(2000):
        x, y = rng.uniform(0, world.map.width), rng.uniform(0, world.map.height)
        reach = rng.choice((0.0, 0.1, 0.4, 1.3, 40.0))  # (the last: past the grid)
        assert obstacles_near(world, x, y, reach) == _near_by_scan(
            all_obstacles(world), x, y, reach
        )


def test_the_extra_drones_stand_in_open_cells_the_same_each_time() -> None:
    text = (MAPS_DIR / "office.map").read_text()
    a, b = bench.with_drones(text, 40), bench.with_drones(text, 40)
    assert a == b
    game_map = parse_map(a)
    drones = game_map.things_of_type("drone")
    assert len(drones) + len(game_map.things_of_type("manager")) == 40  # enemies in all
    for d in drones:
        cx, cy = math.floor(d.x), math.floor(d.y)
        assert not game_map.is_full_wall(cx, cy) and not game_map.is_low_block(cx, cy)


def test_a_short_run_times_every_tick_and_keeps_every_drone() -> None:
    result = bench.run(16, ticks=30)
    assert result.drones == 16
    assert len(result.tick) == len(result.think) == 30
    assert all(t > 0 for t in result.tick)
    assert result.bytes > 0
