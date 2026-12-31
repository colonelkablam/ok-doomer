"""The map checker (ok_doomer/shared/validate.py): can a co-op floor be
finished? Is a deathmatch arena playable?"""

from pathlib import Path

import pytest

from ok_doomer.shared.mapfile import load_map, parse_map
from ok_doomer.shared.validate import check_arena, check_floor, check_map

# Two rooms, north (y 1) and south (y 3), joined by a doorway at (3, 2).
TWO_ROOMS = """\
[walls]
#######
#.....#
###.###
#.....#
#######

[things]
coop_start 1.5 1.5 0
door_hinged 3.5 2.5 90 lock=red
"""


def _check(things: str, walls: str = TWO_ROOMS) -> list[str]:
    return list(check_floor(parse_map(walls + things)).problems)


@pytest.mark.parametrize("path", sorted(Path("maps").glob("*.map")), ids=lambda p: p.name)
def test_every_map_passes_the_checks_for_its_modes(path: Path) -> None:
    assert check_map(load_map(path)) == []


def test_the_office_needs_its_passes_and_the_power() -> None:
    report = check_floor(load_map("maps/office.map"))
    assert report.passes == {"blue", "green", "red"} and report.power


def test_a_pass_on_the_right_side_of_its_door_is_fine() -> None:
    assert _check("pass_red 4.5 1.5 0\nexit 5.5 3.5 0\n") == []


def test_a_pass_behind_the_door_it_opens() -> None:
    problems = _check("pass_red 1.5 3.5 0\nexit 5.5 3.5 0\n")
    assert "the red pass is only reachable through the red-locked door at (3.5, 2.5)" in problems
    assert "no way out: no lift car or exit can be reached" in problems


def test_a_pickup_on_a_desk_must_be_in_reach_from_beside_it() -> None:
    # A block of desks (c, 0.25 high), two cells each way, mid-room: a cup
    # near its edge is in reach from the floor; one in the middle only
    # from on top (you can jump up, but you shouldn't have to).
    walls = ["########", "#......#", "#......#", "#..cc..#", "#..cc..#", "#......#", "#......#"]
    floor = ["00000000", "00000000", "00000000", "00022000", "00022000", "00000000", "00000000"]
    room = "[walls]\n" + "\n".join([*walls, "########"]) + "\n\n"
    room += "[floor]\n" + "\n".join([*floor, "00000000"]) + "\n\n"
    room += "[things]\ncoop_start 1.5 1.5 0\nexit 6.5 6.5 0\n"
    assert _check("coffee_cup 3.15 4.0 0\n", room) == []
    assert _check("coffee_cup 4.0 4.0 0\n", room) == [
        "the coffee_cup at (4, 4) can only be taken from on top"
    ]


def test_a_lock_with_no_pass_for_it() -> None:
    problems = _check("exit 5.5 3.5 0\n")
    assert problems[0] == "the red-locked door at (3.5, 2.5) can't open: no red pass"


def test_an_unreachable_breaker_means_no_power_for_the_lifts() -> None:
    # A lift in the north wall (its car the cell (2, 0)); the breaker in a
    # sealed room to the south.
    sealed = "[walls]\n##.####\n#.....#\n#######\n#.....#\n#######\n\n[things]\n"
    sealed += "coop_start 1.5 1.5 0\ndoor_lift 2.5 0.5 90\n"
    problems = _check("breaker 3.5 3.99 270\n", sealed)
    assert "the breaker at (3.5, 3.99) can't be reached" in problems
    assert "no way out: the lifts need power, and it can't be restored" in problems
    # With the breaker in the lift's room, the floor's fine.
    assert _check("breaker 4.5 1.01 90\n", sealed) == []


def test_furniture_can_close_a_gap() -> None:
    # A filing cabinet in the doorway: the south room (and its exit) is cut off.
    walls = TWO_ROOMS.replace("door_hinged 3.5 2.5 90 lock=red\n", "")
    assert _check("exit 5.5 3.5 0\n", walls) == []
    blocked = _check("exit 5.5 3.5 0\nfiling_cabinet 3.5 2.5 0\n", walls)
    assert blocked == ["no way out: no lift car or exit can be reached"]


def test_a_desk_can_be_jumped_onto_but_not_a_counter() -> None:
    # A row of low blocks across the room, the exit beyond: a desk (2/8 high)
    # you can jump onto and over, a counter (3/8) you can't.
    room = "[walls]\n#####\n#...#\n#ddd#\n#...#\n#####\n\n"
    room += "[floor]\n00000\n00000\n0{h}{h}{h}0\n00000\n00000\n\n[things]\ncoop_start 2.5 1.5 0\n"
    assert _check("exit 2.5 3.5 0\n", room.format(h=2)) == []
    assert _check("exit 2.5 3.5 0\n", room.format(h=3)) == [
        "no way out: no lift car or exit can be reached"
    ]


def test_the_command_line_says_what_is_wrong(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from ok_doomer.shared.validate import main

    broken = tmp_path / "broken.map"
    broken.write_text(TWO_ROOMS + "pass_red 1.5 3.5 0\nexit 5.5 3.5 0\n", encoding="utf-8")
    assert main(["maps/office.map"]) == 0
    assert main([str(broken)]) == 1
    out = capsys.readouterr().out
    assert "office.map: OK (coop, deathmatch)" in out
    assert "only reachable through the red-locked door" in out


# An arena: a west room (x 1-5) and an east room (x 9-13), a passage between.
ARENA = """\
[walls]
###############
#.....###.....#
#.............#
#.....###.....#
###############

[things]
dm_spawn 1.5 1.5 0
dm_spawn 5.5 3.5 0
dm_spawn 9.5 1.5 0
dm_spawn 13.5 3.5 0
"""


def test_an_arena_whose_spawns_are_all_reachable_and_apart_passes() -> None:
    assert check_arena(parse_map(ARENA)).ok
    assert check_map(parse_map(ARENA)) == []  # deathmatch only: not a co-op floor


def test_a_spawn_walled_off_from_the_rest_is_a_problem() -> None:
    walled = ARENA.replace("#.............#", "#.....###.....#")
    problems = check_arena(parse_map(walled)).problems
    assert problems == (
        "the dm_spawn at (9.5, 1.5) can't be reached from the one at (1.5, 1.5)",
        "the dm_spawn at (13.5, 3.5) can't be reached from the one at (1.5, 1.5)",
    )


def test_spawns_too_close_together_are_a_problem() -> None:
    close = ARENA.replace("dm_spawn 5.5 3.5 0", "dm_spawn 2.5 2.5 0")
    problems = check_map(parse_map(close))
    assert problems == [
        "deathmatch: the dm_spawns at (1.5, 1.5) and (2.5, 2.5) are closer than 4 cells"
    ]


def test_a_map_for_no_mode_is_checked_as_a_floor() -> None:
    assert check_map(parse_map("[walls]\n###\n#.#\n###\n")) == [
        "coop: 'Untitled' can't be played as coop: needs a coop_start, needs an exit (or a lift)"
    ]


def test_things_nobody_can_get_to_are_a_problem() -> None:
    sealed = "[walls]\n#######\n#..#..#\n#..#..#\n#######\n\n[things]\n"
    sealed += "coop_start 1.5 1.5 0\nexit 2.5 2.5 0\n"
    assert _check("staples 1.5 2.5 0\nwater_cooler 2.5 1.5 0\n", sealed) == []
    assert _check("staples 5.5 2.5 0\nwater_cooler 5.5 1.5 0\n", sealed) == [
        "the staples at (5.5, 2.5) can't be reached",
        "the water_cooler at (5.5, 1.5) can't be reached",
    ]
    # An arena too: a room off to the south that nothing opens into.
    walled = ARENA.replace("[things]", "#######.#######\n###############\n\n[things]", 1)
    walled = walled.replace("###############\n\n#######.", "###############\n#######.")
    problems = check_arena(parse_map(walled + "coffee_cup 7.5 5.5 0\n")).problems
    assert problems == ("the coffee_cup at (7.5, 5.5) can't be reached",)
