"""The campaign alone (shared/modes.py, SOLO): no classes, the Newb
throughout, and every weapon and ammo box is yours, kept up the lift."""

import subprocess
import sys

import pytest

from ok_doomer.client.local import LocalSession
from ok_doomer.client.tips import Tips
from ok_doomer.shared.building import floor_map_text
from ok_doomer.shared.combat import hurt, respawn_due
from ok_doomer.shared.mapfile import GameMap, MapError, format_map, load_map, parse_map
from ok_doomer.shared.modes import SOLO, supported_modes
from ok_doomer.shared.player import PlayerInput, PlayerState
from ok_doomer.shared.roles import NEWB, come_back, loadout
from ok_doomer.shared.sim import step
from ok_doomer.shared.spawn import arrive_on_floor, spawn_player
from ok_doomer.shared.validate import check_map
from ok_doomer.shared.weapons import AMMO_MAX, WEAPONS, held
from ok_doomer.shared.world import World, new_world

GUNS = [w for w in WEAPONS if w != "fists"]
BOXES = ["staples", "nails", "floppies"]
ROOM = """\
[walls]
##############
#............#
##############

[things]
coop_start 1.5 1.5 0
exit 12.5 1.5 0
""" + "\n".join(f"{t} {2.5 + i} 1.5 0" for i, t in enumerate(GUNS + BOXES))


def _shopped() -> tuple[World, PlayerState]:
    """Having walked over every weapon and box."""
    world = new_world(parse_map(ROOM), SOLO.name)
    you = spawn_player(world, 1, "ann")
    while you.x < 11.0:
        step(world, {1: PlayerInput(forward=1.0)})
    return world, you


def test_every_weapon_and_box_is_yours_and_youre_still_the_newb() -> None:
    _, you = _shopped()
    assert set(held(you.weapons)) == set(WEAPONS)
    assert (you.role, you.health) == (NEWB, 100)
    assert you.ammo == {"staples": 50, "nails": 90, "floppies": 11}


def test_a_key_goes_round_all_its_weapons() -> None:
    world, you = _shopped()
    for slot, names in ((1, ["keyboard", "mop", "fists"]), (3, ["disk_drive", "nail_gun"])):
        you.weapon = "staple_gun"
        for name in [*names, names[0]]:
            step(world, {1: PlayerInput(weapon=slot)})
            step(world, {1: PlayerInput()})
            assert you.weapon == name


def test_all_of_it_goes_up_the_lift_and_through_dying() -> None:
    world, you = _shopped()
    you.weapon = "staple_gun"
    up = arrive_on_floor(world, floor_map_text("1"))
    ann = up.players[1]
    assert (ann.weapons, ann.weapon, ann.ammo) == (you.weapons, "staple_gun", you.ammo)
    hurt(up, ann, 1000)
    up.tick = ann.respawn_at
    respawn_due(up)
    assert up.lives == 2 and ann.weapons == you.weapons
    assert ann.ammo == {"staples": 38, "nails": 68, "floppies": 9}


def test_the_real_floors_play_solo_with_enemies_and_lives() -> None:
    session = LocalSession(floor_map_text("1"), "ann", SOLO.name)
    assert session.world.enemies and session.lives() == 3


def test_its_never_offered_as_a_maps_mode_nor_hosted() -> None:
    assert SOLO.name not in supported_modes(load_map("maps/office.map"))
    command = [sys.executable, "-m", "ok_doomer.server", "--mode", "solo"]
    refused = subprocess.run(command, capture_output=True, text=True, timeout=30)
    assert refused.returncode == 1 and "single player" in refused.stderr


def test_the_loadout_alone_is_everything() -> None:
    you = PlayerState(1, "ann", 0.0, 0.0, 0.0)
    loadout(you, "", classes=False)
    assert set(held(you.weapons)) == set(WEAPONS) and you.ammo == AMMO_MAX
    assert you.charge == 0


def test_tips_name_no_class_but_do_say_what_right_click_does() -> None:
    office = load_map("maps/office.map")
    mop = next(t for t in office.things if t.type == "mop")
    tips = Tips("Q", classes=False)
    you = PlayerState(1, "ann", mop.x - 1.5, mop.y + 1.0, 0.0)
    assert tips.update(office, you, power=True) == []
    you.weapon = "mop"
    assert tips.update(office, you, power=True) == ["RIGHT CLICK: SHOVE WITH THE MOP"]
    you.weapon = "keyboard"
    assert tips.update(office, you, power=True) == ["RIGHT CLICK: BLOCK WITH THE KEYBOARD"]
    you.weapon = "mop"
    assert tips.update(office, you, power=True) == []


def test_alone_the_cupboard_has_only_the_mop_and_the_servers_the_keyboard() -> None:
    office = load_map("maps/office.map")
    solo, coop = (new_world(office, mode).map for mode in (SOLO.name, "coop"))
    labels = {"caretaker", "it_guy"}

    def there(game_map: GameMap) -> tuple[list[float], list[float], set[str | None]]:
        mops, keyboards = (
            [t.x for t in game_map.things if t.type == k] for k in ("mop", "keyboard")
        )
        return mops, keyboards, {t.prop("kind") for t in game_map.things_of_type("poster")} & labels

    assert there(coop) == ([30.55], [30.55], labels)
    assert there(solo) == ([30.55], [29.5], set())
    (keyboard,) = solo.things_of_type("keyboard")
    assert keyboard.y > 14  # the server room
    for game_map in (solo, coop):  # each lit
        for thing in (*game_map.things_of_type("mop"), *game_map.things_of_type("keyboard")):
            spots = [(s.x, s.y) for s in game_map.things_of_type("spotlight")]
            assert (thing.x, thing.y) in spots
        assert len(spots) == 2
    assert new_world(office, "deathmatch").map.things == coop.things


def test_both_ends_play_the_same_things() -> None:
    session = LocalSession(floor_map_text("G"), "ann", SOLO.name)
    assert session.game_map.things == session.world.map.things
    assert session.game_map.things_of_type("keyboard")[0].x == 29.5


def test_a_map_says_yes_or_no_and_keeps_it() -> None:
    text = ROOM + "\nmop 2.5 1.5 0 alone=yes\n"
    assert format_map(parse_map(text)).count("alone=yes") == 1
    with pytest.raises(MapError, match="expected yes or no"):
        parse_map(ROOM + "\nmop 2.5 1.5 0 alone=maybe\n")


def test_the_checker_checks_a_floor_alone_too() -> None:
    lost = ROOM.replace("exit 12.5 1.5 0", "exit 12.5 1.5 0 alone=no")
    assert any(p.startswith("solo: ") for p in check_map(parse_map(lost)))
    assert not any(p.startswith("coop: ") for p in check_map(parse_map(lost)))


@pytest.mark.parametrize(
    "ammo, after",
    [
        ({}, {"staples": 20, "nails": 40, "floppies": 5}),
        ({"staples": 21, "nails": 41, "floppies": 8}, {"staples": 20, "nails": 40, "floppies": 6}),
        ({"staples": 40, "nails": 80, "floppies": 2}, {"staples": 30, "nails": 60, "floppies": 5}),
    ],
)
def test_back_from_dying_theres_a_box_at_least_for_each_gun(
    ammo: dict[str, int], after: dict[str, int]
) -> None:
    you = PlayerState(1, "ann", 0.0, 0.0, 0.0, weapons=",".join(WEAPONS), ammo=dict(ammo))
    come_back(you, 0.25)
    assert you.ammo == after
    bare = PlayerState(1, "ann", 0.0, 0.0, 0.0, weapons="fists,mop")
    come_back(bare, 0.25)
    assert not bare.ammo  # no gun, no box
