"""Classes (shared/roles.py): in the campaign, picking up the mop makes
you the Caretaker and the keyboard the IT Guy; a class's weapons are then
the other class's no longer to take. Kept through dying and up the lift.
Deathmatch is classless."""

import pytest

from ok_doomer.shared.combat import hurt, respawn_due
from ok_doomer.shared.events import WeaponPickedUp
from ok_doomer.shared.mapfile import parse_map
from ok_doomer.shared.player import PlayerInput, PlayerState
from ok_doomer.shared.roles import NEWB, ROLES, equip, may_take, role_of
from ok_doomer.shared.sim import step
from ok_doomer.shared.spawn import arrive_on_floor, return_player
from ok_doomer.shared.weapons import KEYBOARD, MOP, WEAPONS
from ok_doomer.shared.world import World, drain_events, new_world

# A corridor: the mop at x 3.5, the keyboard at 5.5, the staple gun at 7.5.
MAP = """\
[walls]
###########
#.........#
###########

[things]
coop_start 1.5 1.5 0
exit 9.5 1.5 0
dm_spawn 1.5 1.5 0
dm_spawn 9.5 1.5 0
dm_spawn 2.5 1.5 0
dm_spawn 8.5 1.5 0
mop 3.5 1.5 0
keyboard 5.5 1.5 0
staple_gun 7.5 1.5 0
"""


def _world(mode: str = "coop") -> World:
    world = new_world(parse_map(MAP), mode)
    world.players[1] = PlayerState(1, "ann", 1.5, 1.5, 0.0)
    return world


def _walk_to(world: World, x: float, pid: int = 1) -> list[object]:
    """Walk east until past x (east is angle 0)."""
    events: list[object] = []
    for _ in range(600):
        if world.players[pid].x >= x:
            break
        step(world, {pid: PlayerInput(forward=1.0)})
        events += drain_events(world)
    return events


def test_each_class_owns_its_melee_weapon_and_the_staple_gun_is_anyones() -> None:
    assert role_of("mop") == "caretaker" and role_of("keyboard") == "it_guy"
    assert role_of("staple_gun") is None and role_of("fists") is None
    assert may_take(NEWB, "mop") and may_take(NEWB, "keyboard")
    assert may_take("caretaker", "mop") and not may_take("caretaker", "keyboard")
    assert may_take("it_guy", "staple_gun")
    for role in ROLES.values():
        assert all(WEAPONS[w].kind == "melee" for w in role.kit)


def test_the_keyboard_is_the_mops_opposite_narrow_and_hard() -> None:
    assert KEYBOARD.slot == MOP.slot and KEYBOARD.arc < MOP.arc
    assert KEYBOARD.damage > MOP.damage
    assert KEYBOARD.damage / KEYBOARD.cooldown == pytest.approx(MOP.damage / MOP.cooldown)


def test_the_first_class_weapon_you_take_makes_you_that_class() -> None:
    world = _world()
    events = _walk_to(world, 4.0)
    ann = world.players[1]
    assert ann.role == "caretaker" and ann.weapon == "mop"
    picked = [e for e in events if isinstance(e, WeaponPickedUp)]
    assert [(e.weapon, e.became) for e in picked] == [("mop", "caretaker")]
    # On past the keyboard: not hers to take. The staple gun's anyone's.
    events = _walk_to(world, 8.0)
    assert ann.role == "caretaker"
    assert ann.weapons == "mop,fists,staple_gun"
    picked = [e for e in events if isinstance(e, WeaponPickedUp)]
    assert [(e.weapon, e.became) for e in picked] == [("staple_gun", "")]
    assert not any(p.taken for p in world.pickups)  # weapons stay for others


def test_two_players_can_be_the_same_class() -> None:
    world = _world()
    world.players[2] = PlayerState(2, "bob", 1.5, 1.5, 0.0)
    _walk_to(world, 4.0, 1)
    _walk_to(world, 4.0, 2)
    assert world.players[1].role == world.players[2].role == "caretaker"


def test_deathmatch_is_classless() -> None:
    world = _world("deathmatch")
    _walk_to(world, 8.0)
    ann = world.players[1]
    assert ann.role == NEWB
    assert set(ann.weapons.split(",")) == {"fists", "mop", "keyboard", "staple_gun"}


def test_dying_you_come_back_with_every_weapon_and_less_ammo() -> None:
    world = _world()
    _walk_to(world, 8.0)
    ann = world.players[1]
    held_before = ann.weapons, ann.weapon
    ann.ammo = {"staples": 41, "nails": 3}
    hurt(world, ann, 500)
    world.tick = ann.respawn_at
    respawn_due(world)
    assert ann.role == "caretaker"
    assert "staple_gun" in ann.weapons and (ann.weapons, ann.weapon) == held_before
    assert ann.ammo == {"staples": 31, "nails": 3}  # a quarter gone, rounded down


def test_a_newb_comes_back_with_fists() -> None:
    ann = PlayerState(1, "ann", 0.0, 0.0, 0.0, weapons="fists,staple_gun", weapon="staple_gun")
    equip(ann)
    assert (ann.weapons, ann.weapon) == ("fists", "fists")


def test_class_look_and_weapon_go_up_the_lift_and_come_back_on_rejoining() -> None:
    world = _world()
    ann = world.players[1]
    ann.role, ann.look = "it_guy", "abc"
    ann.weapons, ann.weapon = "keyboard,fists", "keyboard"
    upstairs = arrive_on_floor(world, MAP)
    there = upstairs.players[1]
    assert (there.role, there.look, there.weapon) == ("it_guy", "abc", "keyboard")
    back = return_player(upstairs, 7, there)
    assert (back.role, back.weapons, back.weapon) == ("it_guy", "keyboard,fists", "keyboard")


def test_a_class_has_its_own_health_and_speed() -> None:
    from ok_doomer.shared.roles import NEWB_HEALTH, max_health, speed

    assert max_health(NEWB) == NEWB_HEALTH and speed(NEWB) == 1.0
    assert max_health("caretaker") > NEWB_HEALTH > max_health("it_guy")
    assert speed("caretaker") < 1.0 < speed("it_guy")


def test_becoming_a_class_scales_your_health_to_its_most() -> None:
    world = _world()
    _walk_to(world, 4.0)  # the mop: the Caretaker
    assert world.players[1].health == 150  # full stays full
    world = _world()
    world.players[1].health = 50
    world.players[1].x = 4.6
    _walk_to(world, 6.0)  # the keyboard: the IT Guy
    assert world.players[1].health == 40  # half stays half


def test_dying_you_come_back_with_your_class_health() -> None:
    world = _world()
    ann = world.players[1]
    ann.role = "caretaker"
    hurt(world, ann, 500)
    world.tick = ann.respawn_at
    respawn_due(world)
    assert ann.health == 150


def test_the_caretaker_walks_slower_than_the_it_guy() -> None:
    def walked(role: str) -> float:
        world = _world("deathmatch")  # classless: nothing picked up changes it
        world.pickups.clear()
        world.players[1].role = role
        for _ in range(30):
            step(world, {1: PlayerInput(forward=1.0)})
        return world.players[1].x - 1.5

    assert walked("caretaker") < walked(NEWB) < walked("it_guy")
    assert walked("it_guy") / walked(NEWB) == pytest.approx(1.1, rel=0.02)


def test_loadout_arms_a_class_fully() -> None:
    from ok_doomer.shared.pickups import MAX_CHARGE, MAX_COFFEE
    from ok_doomer.shared.roles import loadout
    from ok_doomer.shared.weapons import held

    p = PlayerState(1, "p", 1.5, 1.5, 0.0)
    loadout(p, "caretaker")
    assert set(held(p.weapons)) == {"fists", "mop", "staple_gun", "nail_gun"}
    assert p.weapon == max(held(p.weapons), key=lambda n: WEAPONS[n].rank)
    assert (p.health, p.coffee, p.charge, p.ammo["staples"]) == (150, MAX_COFFEE, MAX_CHARGE, 100)
    loadout(p, "it_guy")
    assert set(held(p.weapons)) == {"fists", "keyboard", "staple_gun", "disk_drive"}
