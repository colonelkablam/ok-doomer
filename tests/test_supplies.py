"""A boss's floor's ammo and charge (shared/supplies.py)."""

import math
from pathlib import Path

import pytest

from ok_doomer.shared.dispensers import charge_by_role
from ok_doomer.shared.enemies import ENEMY_TYPES
from ok_doomer.shared.mapfile import GameMap, load_map, parse_map
from ok_doomer.shared.roles import ROLES
from ok_doomer.shared.supplies import (
    BOSS_NEED,
    CHARGE_WORTH,
    MOST,
    check_supplies,
    need,
    supplied,
)
from ok_doomer.shared.validate import check_floor
from ok_doomer.shared.weapons import AMMO_PICKUPS, WEAPONS

MAPS = Path(__file__).parent.parent / "maps"


def _floor1(without: str = "", extra: str = "") -> GameMap:
    lines = (MAPS / "floor1.map").read_text().splitlines()
    kept = [line for line in lines if not without or line.split()[:1] != [without]]
    return parse_map("\n".join(kept) + "\n" + extra)


def test_every_boss_floor_has_what_each_class_needs_and_can_get_at_it() -> None:
    floors = [load_map(path) for path in sorted(MAPS.glob("*.map"))]
    bossed = [f for f in floors if any(t.type == "sales_manager" for t in f.things)]
    assert bossed
    for floor in bossed:
        assert check_supplies(floor) == []
        cells = check_floor(floor).cells
        supplies = {"staple_gun", "nail_gun", "disk_drive", *AMMO_PICKUPS}
        for t in floor.things:
            if t.type in supplies:
                assert (math.floor(t.x), math.floor(t.y)) in cells, t


def test_what_a_floor_needs_and_gives_is_added_up_in_damage() -> None:
    floor = _floor1()
    team = 4 * ENEMY_TYPES["manager"].health + 3 * ENEMY_TYPES["drone"].health
    boss = ENEMY_TYPES["sales_manager"].health
    for role, weapon in (("caretaker", "nail_gun"), ("it_guy", "disk_drive")):
        assert need(floor, role) == team + BOSS_NEED[role] * boss
        ammo = WEAPONS[weapon].ammo
        boxes = len(floor.things_of_type(ammo)) * AMMO_PICKUPS[ammo][1]
        charge = charge_by_role(floor)[role] * CHARGE_WORTH
        assert supplied(floor, role) == boxes * WEAPONS[weapon].damage + charge


@pytest.mark.parametrize(("ammo", "who"), [("nails", "Caretaker"), ("floppies", "IT Guy")])
def test_too_little_or_too_much_is_said_and_for_whom(ammo: str, who: str) -> None:
    (short,) = check_supplies(_floor1(without=ammo))
    assert "too little" in short and who in short
    (over,) = check_supplies(_floor1(extra=f"{ammo} 4.5 10.0 0\n" * 8))
    assert "too much" in over and who in over


def test_a_floor_stocked_for_one_class_is_only_checked_for_it() -> None:
    floor = _floor1(without="floppies")
    assert check_supplies(floor, ["caretaker"]) == []
    assert check_supplies(floor, ["it_guy"]) != [] and check_supplies(floor, []) == []


def test_the_classes_charge_must_be_in_the_band_and_near_each_other() -> None:
    assert any("100 to 250" in p for p in check_supplies(_floor1(without="server")))
    more = "server 1.5 5.22 180 kind=tape at=w\n"  # 135 to 100
    assert any("too far apart" in p for p in check_supplies(_floor1(extra=more)))


def test_floors_without_a_boss_arent_held_to_it() -> None:
    assert check_supplies(load_map(MAPS / "office.map")) == []


def test_every_class_has_a_need_and_there_is_room_to_meet_it() -> None:
    assert BOSS_NEED.keys() == ROLES.keys() and MOST > 1.0
