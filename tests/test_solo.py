"""The campaign alone (shared/modes.py, SOLO): no classes, the Newb
throughout, and every weapon and ammo box is yours, kept up the lift."""

import subprocess
import sys

from ok_doomer.client.local import LocalSession
from ok_doomer.client.tips import Tips
from ok_doomer.shared.building import floor_map_text
from ok_doomer.shared.combat import hurt, respawn_due
from ok_doomer.shared.mapfile import load_map, parse_map
from ok_doomer.shared.modes import SOLO, supported_modes
from ok_doomer.shared.player import PlayerInput, PlayerState
from ok_doomer.shared.roles import NEWB, loadout
from ok_doomer.shared.sim import step
from ok_doomer.shared.spawn import arrive_on_floor, spawn_player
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
