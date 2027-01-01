"""Generated floors (shared/generator/): what every one must be, whatever
its seed."""

import contextlib
import math
from collections import Counter
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path

import pytest

from ok_doomer.shared.dispensers import DISPENSERS, charge_by_role
from ok_doomer.shared.doors import door_walls
from ok_doomer.shared.enemies import ENEMY_TYPES
from ok_doomer.shared.generator.floor import TRIES, Floor, attempt, check, generate
from ok_doomer.shared.generator.furnish import CABINETS
from ok_doomer.shared.generator.plan import (
    BOSS,
    LOBBY,
    MEETING,
    NEEDED,
    SHAPES,
    SUPPLY,
    WORK,
    Misfit,
    Rect,
)
from ok_doomer.shared.generator.schedule import SCHEDULE, Team
from ok_doomer.shared.generator.stock import BREAKER_WALK
from ok_doomer.shared.mapfile import GameMap, Thing, format_map, parse_map
from ok_doomer.shared.run_checks import BOSS_ROOM, BOSS_WALK, room_round
from ok_doomer.shared.seeds import stream
from ok_doomer.shared.steering import routes
from ok_doomer.shared.supplies import need, supplied
from ok_doomer.shared.switches import POWER
from ok_doomer.shared.walking import Walker
from ok_doomer.shared.world import new_world

SEEDS = range(200)


def _drawn(seed: int, storey: str = "1", team: Team | None = None) -> Floor:
    """The first try that can be finished, not checked (a check's a second
    or two: `test_floors_pass_every_check` does that for a few)."""
    for n in range(TRIES):
        with contextlib.suppress(Misfit):
            return attempt(seed, storey, team or Team(), n)
    raise AssertionError(f"run {seed}: {TRIES} misfits")


@pytest.fixture(scope="module")
def floors() -> list[Floor]:
    return [_drawn(seed) for seed in SEEDS]


def test_a_run_has_the_same_floor_every_time_and_others_have_others(floors: list[Floor]) -> None:
    assert _drawn(7) == floors[7]
    texts = {format_map(f.game_map) for f in floors}
    assert len(texts) == len(floors)
    assert _drawn(7, "2").game_map.walls != floors[7].game_map.walls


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
        (him,) = floor.game_map.things_of_type("sales_manager")
        stands = (math.floor(him.x), math.floor(him.y))
        walk = routes(new_world(floor.game_map, "coop")).distances(lift)[stands]
        assert walk >= BOSS_WALK


def test_the_work_area_or_the_meeting_room_is_the_biggest_after_the_boss(
    floors: list[Floor],
) -> None:
    for floor in floors:
        others = [r for r in floor.plan.rooms if r.use not in (BOSS, WORK, MEETING)]
        assert floor.plan.room(WORK).rect.area > max(r.rect.area for r in others)
        assert floor.plan.room(LOBBY).rect.area >= 30


@pytest.mark.parametrize(
    ("seed", "storey", "roles"),
    [
        (1, "1", ("caretaker", "it_guy")),
        (2, "1", ()),
        (3, "1", ("caretaker",)),
        (5, "2", ("caretaker", "it_guy")),
        (6, "2", ()),
        (7, "2", ("it_guy",)),
    ],
)
def test_floors_pass_every_check(seed: int, storey: str, roles: tuple[str, ...]) -> None:
    team = Team(roles)
    assert check(generate(seed, storey, team).game_map, team) == []


def test_you_can_walk_to_all_of_every_room(floors: list[Floor]) -> None:
    for floor in floors[::25]:
        m = floor.game_map
        world = new_world(m, "coop")
        start = m.things_of_type("coop_start")[0]
        panels = [w for d in world.doors for w in door_walls(replace(d, open=1.0))]
        spots = Walker(world).flood(panels, start.x, start.y, jumps=False)
        stood = {(math.floor(x), math.floor(y)) for x, y, _ in spots}
        for room in floor.plan.rooms:
            missed = [c for c in room.rect.cells() if not m.is_solid(*c) and c not in stood]
            assert len(missed) <= 2, room  # (under the boss's desk)


def _worth(m: GameMap, kinds: Mapping[str, float]) -> float:
    return sum(kinds.get(t.type, 0) for t in m.things)


def test_every_floor_has_what_the_schedule_says(floors: list[Floor]) -> None:
    healing = {k: float(d.allowance) for k, d in DISPENSERS.items() if d.meter == "health"}
    health = {k: float(e.health) for k, e in ENEMY_TYPES.items() if not e.boss}
    for floor in floors:
        m = floor.game_map
        assert _worth(m, health) == 560
        assert _worth(m, healing) == 140
        assert charge_by_role(m) == {"it_guy": 120, "caretaker": 100}
        assert [t.prop("drops") for t in m.things_of_type("sales_manager")] == ["pass_gold"]
        for one in ("pass_red", "nail_gun", "disk_drive"):
            assert len(m.things_of_type(one)) == 1
        assert not m.things_of_type("contract")
        assert len(m.things_of_type("mac")) <= 60  # (many in view are slow)


def test_ammo_is_the_schedules_share_of_whats_needed(floors: list[Floor]) -> None:
    both = [f.game_map for f in floors[:60]] + [_drawn(s, "2").game_map for s in range(60)]
    for m in both:
        for role in ("caretaker", "it_guy"):
            assert 1.15 <= supplied(m, role) / need(m, role) <= 1.45
    for seed in range(20):  # alone: no charge, one heavy weapon's ammo
        m = _drawn(seed, team=Team(())).game_map
        role = "caretaker" if m.things_of_type("nails") else "it_guy"
        boxes = len(m.things_of_type("nails")) + len(m.things_of_type("floppies"))
        assert 1.15 <= boxes * 200 / need(m, role) <= 1.45


def _apart_from_supplies(m: GameMap) -> list[Thing]:
    supplies = ("nail_gun", "disk_drive", "nails", "floppies", "staples", "contract")
    return [t for t in m.things if t.type not in supplies]


def test_the_team_changes_what_lies_about_and_nothing_else() -> None:
    both = _drawn(11).game_map
    for roles, there, not_there in (
        (("caretaker",), "nails", "floppies"),
        (("it_guy",), "floppies", "nails"),
    ):
        m = _drawn(11, team=Team(roles)).game_map
        assert m.walls == both.walls
        assert _apart_from_supplies(m) == _apart_from_supplies(both)
        assert m.things_of_type(there) and not m.things_of_type(not_there)


def test_alone_the_run_picks_one_heavy_weapon_and_keeps_to_it() -> None:
    picked = set()
    for seed in range(12):
        first, second = (_drawn(seed, storey, Team(())).game_map for storey in ("1", "2"))
        guns = [t.type for t in first.things if t.type in ("nail_gun", "disk_drive")]
        assert len(guns) == 1
        ammo = {"nail_gun": "nails", "disk_drive": "floppies"}[guns[0]]
        assert first.things_of_type(ammo) and second.things_of_type(ammo)
        assert not {"nail_gun", "disk_drive"} & {t.type for t in second.things}
        picked.add(guns[0])
    assert len(picked) == 2


def test_floor_2_has_a_contract_and_more_enemies() -> None:
    assert SCHEDULE["2"].drones > SCHEDULE["1"].drones
    for seed in range(20):
        assert len(_drawn(seed, "2").game_map.things_of_type("contract")) == 1


def test_floor_2_starts_in_a_power_cut_with_the_breaker_a_walk_away() -> None:
    for seed in range(40):
        floor = _drawn(seed, "2")
        m = floor.game_map
        (breaker,) = m.things_of_type("breaker")
        there = (math.floor(breaker.x), math.floor(breaker.y))
        assert floor.plan.room(SUPPLY).rect.holds(there)
        start = m.things_of_type("coop_start")[0]
        world = new_world(m, "coop")
        assert POWER not in world.flags
        walk = routes(world).distances((math.floor(start.x), math.floor(start.y)))
        assert walk[there] >= BREAKER_WALK
        # Lives aren't by it, where everyone goes.
        (contract,) = m.things_of_type("contract")
        assert not floor.plan.room(SUPPLY).rect.holds((int(contract.x), int(contract.y)))
        # A sign on each side of the lobby's and the breaker room's doors.
        doorways = [d for r in (LOBBY, SUPPLY) for d in floor.plan.room(r).doorways]
        for d in doorways:
            x, y = d.cell[0] + 0.5, d.cell[1] + 0.5
            over = [t for t in m.things_of_type("exit_sign") if math.dist((t.x, t.y), (x, y)) < 0.6]
            assert len(over) == 2


def test_only_floor_2_is_dark_and_full_of_cabinets(floors: list[Floor]) -> None:
    def banks(m: GameMap) -> int:
        return sum(row.count(CABINETS) for row in m.walls)

    for floor in floors:
        m = floor.game_map
        assert not banks(m) and not m.things_of_type("breaker")
        assert not m.things_of_type("exit_sign")
    for seed in range(40):
        m = _drawn(seed, "2").game_map
        assert banks(m) >= 3 and m.things_of_type("mac")


def test_one_stage_drawing_more_numbers_doesnt_change_the_next() -> None:
    a, b = stream(3, "1", 0, "plan"), stream(3, "1", 0, "enemies")
    alone = stream(3, "1", 0, "enemies").random()
    a.random()
    assert b.random() == alone


def test_the_picture_tool_draws_generated_and_made_floors(tmp_path: Path) -> None:
    from ok_doomer.client.floorplan import main

    main(["--seed", "3", "--count", "2", "--out", str(tmp_path / "two.png")])
    text = tmp_path / "floor.map"
    main(["--seed", "3", "--out", str(tmp_path / "one.png"), "--text", str(text)])
    main([str(text), "--out", str(tmp_path / "made.png")])
    assert parse_map(text.read_text("utf-8")).storey == "1"
    assert all((tmp_path / f"{n}.png").stat().st_size > 1000 for n in ("two", "one", "made"))
