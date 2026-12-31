"""Generated floors (shared/generator/): what every one must be, whatever
its seed."""

import math
from collections import Counter
from dataclasses import replace
from pathlib import Path

import pytest

from ok_doomer.shared.doors import LIFT, door_walls
from ok_doomer.shared.generator.floor import Floor, generate
from ok_doomer.shared.generator.plan import (
    BOSS,
    LOBBY,
    MEETING,
    NEEDED,
    SHAPES,
    WORK,
    Rect,
)
from ok_doomer.shared.mapfile import format_map, parse_map
from ok_doomer.shared.run_checks import BOSS_ROOM, BOSS_WALK, room_round
from ok_doomer.shared.steering import routes
from ok_doomer.shared.walking import Walker
from ok_doomer.shared.world import new_world

SEEDS = range(200)


@pytest.fixture(scope="module")
def floors() -> list[Floor]:
    return [generate(seed, "1") for seed in SEEDS]


def test_a_run_has_the_same_floor_every_time_and_others_have_others(floors: list[Floor]) -> None:
    assert generate(7, "1") == floors[7]
    texts = {format_map(f.game_map) for f in floors}
    assert len(texts) == len(floors)
    assert generate(7, "2").game_map.walls != floors[7].game_map.walls


def test_a_floor_is_a_map_file_like_any_other(floors: list[Floor]) -> None:
    for floor in floors[:40]:
        assert format_map(parse_map(format_map(floor.game_map))) == format_map(floor.game_map)


def test_every_shape_comes_up_and_few_need_many_tries(floors: list[Floor]) -> None:
    shapes = Counter(f.plan.shape for f in floors)
    assert shapes.keys() == SHAPES.keys() and min(shapes.values()) > len(floors) / 10
    assert max(f.tries for f in floors) <= 6


def _apart(a: Rect, b: Rect) -> bool:
    """A wall between them, at least?"""
    return a.x1 < b.x0 or b.x1 < a.x0 or a.y1 < b.y0 or b.y1 < a.y0


def test_rooms_have_walls_between_them_and_every_use_has_one(floors: list[Floor]) -> None:
    for floor in floors:
        plan, size = floor.plan, Rect(1, 1, floor.plan.width - 1, floor.plan.height - 1)
        assert {r.use for r in plan.rooms} >= set(NEEDED)
        for i, room in enumerate(plan.rooms):
            r = room.rect
            assert size.x0 <= r.x0 < r.x1 <= size.x1 and size.y0 <= r.y0 < r.y1 <= size.y1
            assert all(_apart(r, other.rect) for other in plan.rooms[i + 1 :])
            assert all(_apart(r, corridor) for corridor in plan.corridors)


def test_every_doorway_is_a_gap_from_its_room_to_a_corridor(floors: list[Floor]) -> None:
    for floor in floors:
        ways = routes(new_world(floor.game_map, "coop"))
        for room in floor.plan.rooms:
            assert room.doorways
            for d in room.doorways:
                (x, y), (dx, dy) = d.cell, d.out
                assert ways.doorway(d.cell)
                assert room.rect.holds((x - dx, y - dy))
                assert any(c.holds((x + dx, y + dy)) for c in floor.plan.corridors)


def test_the_boss_has_his_room_a_good_walk_from_the_lift(floors: list[Floor]) -> None:
    for floor in floors:
        boss = floor.plan.room(BOSS).rect
        middle = ((boss.x0 + boss.x1) // 2, (boss.y0 + boss.y1) // 2)
        assert room_round(floor.game_map, middle) == boss
        sides = sorted((boss.width, boss.height))
        assert sides[0] >= BOSS_ROOM[0] and sides[1] >= BOSS_ROOM[1]
        start = floor.game_map.things_of_type("coop_start")[0]
        lift = (math.floor(start.x), math.floor(start.y))
        walk = routes(new_world(floor.game_map, "coop")).distances(lift)[middle]
        assert walk >= BOSS_WALK


def test_the_work_area_or_the_meeting_room_is_the_biggest_after_the_boss(
    floors: list[Floor],
) -> None:
    for floor in floors:
        others = [r for r in floor.plan.rooms if r.use not in (BOSS, WORK, MEETING)]
        assert floor.plan.room(WORK).rect.area > max(r.rect.area for r in others)
        assert floor.plan.room(LOBBY).rect.area >= 30


def test_you_can_walk_from_the_lift_to_every_corner(floors: list[Floor]) -> None:
    for floor in floors[::10]:
        world = new_world(floor.game_map, "coop")
        start = floor.game_map.things_of_type("coop_start")[0]
        panels = [w for d in world.doors for w in door_walls(replace(d, open=1.0))]
        spots = Walker(world).flood(panels, start.x, start.y, jumps=False)
        stood = {(math.floor(x), math.floor(y)) for x, y, _ in spots}
        assert {c for r in floor.plan.rooms for c in r.rect.cells()} <= stood
        assert {c for r in floor.plan.corridors for c in r.cells()} <= stood
        assert sum(d.kind == LIFT for d in world.doors) == 3


def test_the_picture_tool_draws_generated_and_made_floors(tmp_path: Path) -> None:
    from ok_doomer.client.floorplan import main

    main(["--seed", "3", "--count", "2", "--out", str(tmp_path / "two.png")])
    text = tmp_path / "floor.map"
    main(["--seed", "3", "--out", str(tmp_path / "one.png"), "--text", str(text)])
    main([str(text), "--out", str(tmp_path / "made.png")])
    assert parse_map(text.read_text("utf-8")).storey == "1"
    assert all((tmp_path / f"{n}.png").stat().st_size > 1000 for n in ("two", "one", "made"))
