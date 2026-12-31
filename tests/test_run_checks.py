"""Is a floor fit for a run (shared/run_checks.py)?"""

from pathlib import Path

import pytest

from ok_doomer.shared.enemies import ENEMY_TYPES
from ok_doomer.shared.mapfile import load_map, parse_map
from ok_doomer.shared.run_checks import check_run_floor, room_round

MAPS = Path(__file__).parent.parent / "maps"
FLOOR1 = (MAPS / "floor1.map").read_text(encoding="utf-8")


def _floor1(old: str = "", new: str = "", extra: str = "") -> list[str]:
    assert old in FLOOR1
    return check_run_floor(parse_map(FLOOR1.replace(old, new, 1) + extra))


def test_every_made_floor_with_a_boss_is_fit_for_a_run() -> None:
    maps = [load_map(path) for path in sorted(MAPS.glob("*.map"))]
    bossed = [
        m for m in maps if any(t.type in ENEMY_TYPES and ENEMY_TYPES[t.type].boss for t in m.things)
    ]
    assert bossed
    assert [check_run_floor(m) for m in bossed] == [[]] * len(bossed)


def test_the_room_round_the_boss_is_found_pillars_and_table_and_all() -> None:
    assert room_round(parse_map(FLOOR1), (31, 9)) == (22, 1, 33, 16)


def test_nobody_should_have_to_jump() -> None:
    # Desks right across the corridor: over them you'd have to jump, and no
    # enemy can.
    lines = FLOOR1.splitlines()
    walls = lines.index("[walls]") + 1
    floor, facing = lines.index("[floor]") + 1, lines.index("[facing]")
    assert facing > floor
    for y in (9, 10):
        for start, char in ((walls, "d"), (floor, "2")):
            row = lines[start + y]
            lines[start + y] = row[:16] + char + row[17:]
    problems = check_run_floor(parse_map("\n".join(lines)))
    assert any(p.startswith("without jumping: ") for p in problems)
    assert any("can't walk to the lift" in p for p in problems)


def test_no_enemy_waits_by_the_lift() -> None:
    (problem,) = _floor1(extra="drone 6.0 14.2 0\n")
    assert problem == "the drone at (6, 14.2) is within 8 cells' walk of the lift"


def test_no_boss_or_an_enemy_boxed_in_is_a_problem() -> None:
    problems = _floor1("sales_manager   31.5  9.0   180   drops=pass_gold", "")
    assert problems[-1] == "a run's floor has one boss, not 0"
    # Shut in the manager's office with no red pass to let him out.
    problems = _floor1("pass_red        10.78 6.86  0", "")
    assert "the manager at (19.5, 6.2) can't walk to the lift" in problems


@pytest.mark.parametrize(
    ("x", "y", "said"),
    [
        (12.5, 10.5, "is on the way to the boss"),
        (24.5, 13.0, "is in the boss's room"),
        (13.5, 1.5, None),  # the far corner of the sales floor: off the way
    ],
)
def test_a_contract_is_off_the_way_to_the_boss(x: float, y: float, said: str | None) -> None:
    problems = _floor1(extra=f"contract {x} {y} 0\n")
    if said is None:
        assert problems == []
    else:
        assert len(problems) == 1 and said in problems[0]


def test_the_boss_needs_a_walk_a_room_and_cover() -> None:
    moved = "sales_manager 9.5 10.0 180 drops=pass_gold"  # the corridor
    problems = _floor1("sales_manager   31.5  9.0   180   drops=pass_gold", moved)
    assert any("cells to fight in" in p for p in problems)
    assert any("cells' walk from the lift, should be 20" in p for p in problems)
    bare = FLOOR1.replace("aaa", "...").replace(".1...1...4", ".........4")
    assert any("cells of cover" in p for p in check_run_floor(_flat(bare)))


def _flat(text: str):  # type: ignore[no-untyped-def]
    """`text`'s map with the boss's table gone from [floor] too."""
    start = text.index("[floor]")
    return parse_map(text[:start] + text[start:].replace("22200000\n", "00000000\n"))
