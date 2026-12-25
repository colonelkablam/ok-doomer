"""The classes' heavy weapons (shared/weapons.py): the Caretaker's nail gun
and the IT Guy's disk drive, whose floppies explode (shared/attacks.py)."""

import math

import pytest

from ok_doomer.client.session import BLAST_SECONDS, Blast, blast_sprites
from ok_doomer.client.sounds import SOUNDS
from ok_doomer.client.sprites import HELD_SPRITES, SPRITES
from ok_doomer.client.standin import in_flight
from ok_doomer.client.viewmodel import bake_held, muzzle
from ok_doomer.shared.ai import think
from ok_doomer.shared.attacks import resolve_attacks
from ok_doomer.shared.building import floor_map_text
from ok_doomer.shared.events import EnemyHurt, Event, Exploded, Fired, Hurt
from ok_doomer.shared.mapfile import parse_map
from ok_doomer.shared.player import PlayerInput, PlayerState
from ok_doomer.shared.roles import equip, loadout, may_take, may_use, role_of
from ok_doomer.shared.sim import step
from ok_doomer.shared.spawn import arrive_on_floor, spawn_player
from ok_doomer.shared.weapons import (
    AMMO_MAX,
    AMMO_PICKUPS,
    DISK_DRIVE,
    NAIL_GUN,
    SELF_SPLASH,
    WEAPONS,
    held,
)
from ok_doomer.shared.world import World, drain_events, new_world

HEAVY = ("nail_gun", "disk_drive")
ROOM = """
[walls]
################
#..............#
#..............#
#..............#
#......#.......#
################

[things]
coop_start 1.5 2.5 0
exit 14.5 4.5 0
dm_spawn 1.5 2.5 0
dm_spawn 1.5 1.5 0
dm_spawn 1.5 3.5 0
dm_spawn 1.5 4.5 0
"""


def _world(things: str = "", mode: str = "coop", room: str = ROOM) -> tuple[World, PlayerState]:
    world = new_world(parse_map(room + things), mode, seed=1)
    ann = spawn_player(world, 1, "ann")
    ann.x, ann.y, ann.angle = 1.5, 2.5, 0.0
    drain_events(world)
    return world, ann


def _arm(player: PlayerState, weapon: str, ammo: int = 20) -> None:
    player.weapons, player.weapon, player.ready_at = f"fists,{weapon}", weapon, 0
    player.ammo = {WEAPONS[weapon].ammo: ammo}


def _play(world: World, ticks: int, fire: int = 0, walk: float = 0.0) -> list[Event]:
    """`ticks` of the server's, player 1 holding fire for the first `fire`."""
    out: list[Event] = []
    for i in range(ticks):
        me = world.players[1]
        go = PlayerInput(forward=walk, angle=me.angle, pitch=me.pitch, fire=i < fire)
        others = {p: PlayerInput(angle=world.players[p].angle) for p in world.players if p != 1}
        step(world, {1: go, **others})
        resolve_attacks(world)
        out += drain_events(world)
    return out


def _bystander(world: World, pid: int, x: float, y: float) -> PlayerState:
    p = spawn_player(world, pid, f"p{pid}")
    p.x, p.y, p.health = x, y, 100
    drain_events(world)
    return p


# -- whose they are -----------------------------------------------------------------


def test_each_class_has_its_own_heavy_weapon_and_ammo() -> None:
    assert role_of("nail_gun") == "caretaker" and role_of("disk_drive") == "it_guy"
    assert may_take("caretaker", "nail_gun") and not may_take("it_guy", "nail_gun")
    assert may_use("caretaker", "nails") and not may_use("caretaker", "floppies")
    assert may_use("it_guy", "floppies") and not may_use("it_guy", "nails")
    assert not may_use("", "nails") and may_use("", "staples")  # the Newb


def test_another_classs_ammo_is_left_for_them_in_the_campaign() -> None:
    boxes = "nails 3.5 2.5 0\nfloppies 3.5 2.6 0\n"
    world, ann = _world(boxes)
    ann.role = "it_guy"
    _play(world, 60, walk=1.0)
    assert ann.ammo == {"floppies": AMMO_PICKUPS["floppies"][1]}
    assert [p.type for p in world.pickups if not p.taken] == ["nails"]
    world, ann = _world(boxes, "deathmatch")  # classless: anyone's
    _play(world, 60, walk=1.0)
    assert set(ann.ammo) == {"nails", "floppies"}


def test_taking_one_makes_the_newb_its_class() -> None:
    world, ann = _world("nail_gun 3.5 2.5 0\n")
    _play(world, 60, walk=1.0)
    assert ann.role == "caretaker" and ann.weapon == "nail_gun"
    assert ann.ammo == {"nails": NAIL_GUN.given}


def test_starting_over_you_have_your_melee_not_your_heavy() -> None:
    ann = PlayerState(1, "ann", 0.0, 0.0, 0.0, role="caretaker")
    _arm(ann, "nail_gun")
    equip(ann)
    assert held(ann.weapons) == ["mop", "fists"] and ann.weapon == "mop" and ann.ammo == {}


def test_up_the_lift_you_keep_your_heavy_and_its_ammo_but_not_dead() -> None:
    world, ann = _world()
    ann.role, ann.weapons, ann.weapon = (
        "it_guy",
        "keyboard,fists,staple_gun,disk_drive",
        "disk_drive",
    )
    ann.ammo = {"staples": 40, "floppies": 7}
    up = arrive_on_floor(world, floor_map_text("1")).players[1]
    assert held(up.weapons) == ["keyboard", "fists", "disk_drive"]
    assert up.weapon == "disk_drive" and up.ammo == {"floppies": 7}
    ann.respawn_at = world.tick + 60  # dead as the lift arrives
    up = arrive_on_floor(world, floor_map_text("1")).players[1]
    assert held(up.weapons) == ["keyboard", "fists"] and up.ammo == {}


@pytest.mark.parametrize(("role", "weapon"), [("caretaker", "nail_gun"), ("it_guy", "disk_drive")])
def test_the_test_loadout_has_it_full_and_only_ammo_you_can_fire(role: str, weapon: str) -> None:
    ann = PlayerState(1, "ann", 0.0, 0.0, 0.0)
    loadout(ann, role)
    ammo = WEAPONS[weapon].ammo
    assert weapon in held(ann.weapons)
    assert ann.ammo == {"staples": AMMO_MAX["staples"], ammo: AMMO_MAX[ammo]}


# -- the nail gun -------------------------------------------------------------------


def test_the_nail_gun_fires_ten_a_second_while_held() -> None:
    world, ann = _world()
    _arm(ann, "nail_gun", 50)
    fired = [e for e in _play(world, 60, fire=60) if isinstance(e, Fired)]
    assert len(fired) == 10 and ann.ammo["nails"] == 40


def test_six_nails_put_down_a_drone_and_make_no_blast() -> None:
    world, ann = _world("drone 5.5 2.5 180\n")
    _arm(ann, "nail_gun")
    events = _play(world, 60, fire=31)  # six shots
    assert world.enemies[0].dead
    assert sum(isinstance(e, EnemyHurt) for e in events) == 6
    assert not any(isinstance(e, Exploded) for e in events)


# -- floppies -----------------------------------------------------------------------


def test_a_floppy_blows_up_on_a_wall_on_the_near_side() -> None:
    world, ann = _world()
    _arm(ann, "disk_drive")
    blasts = [e for e in _play(world, 120, fire=1) if isinstance(e, Exploded)]
    assert len(blasts) == 1 and not world.projectiles
    b = blasts[0]
    assert (b.player_id, b.weapon) == (1, "disk_drive") and 14.7 < b.x < 14.96


def test_a_blast_hurts_everyone_near_less_the_further_out() -> None:
    world, ann = _world(
        "drone 8.5 2.5 180\ndrone 8.5 3.4 180\ndrone 8.5 1.1 180\ndrone 12.5 2.5 0\n"
    )
    _arm(ann, "disk_drive")
    events = _play(world, 90, fire=1)
    lost = {e.enemy_id: e.amount for e in events if isinstance(e, EnemyHurt)}
    struck, near, further, far = (e.id for e in world.enemies)
    assert lost[struck] == DISK_DRIVE.damage  # its hit, not the splash on top
    assert DISK_DRIVE.splash > lost[near] > lost[further] > 0
    assert far not in lost


def test_a_wall_shields_you_from_a_blast() -> None:
    world, ann = _world()  # the wall's at (7, 4)
    _arm(ann, "disk_drive")
    ann.x, ann.y = 3.5, 4.5
    behind = _bystander(world, 2, 8.3, 4.5)  # 1.35 cells from the blast, but behind it
    beside = _bystander(world, 3, 6.6, 3.4)
    _play(world, 60, fire=1)
    assert behind.health == 100 and beside.health < 100


def test_your_own_blast_hurts_you_by_half_and_berserk_doesnt_double_that() -> None:
    lost = []
    for boosting in (False, True):
        world, ann = _world()
        _arm(ann, "disk_drive")
        ann.role, ann.x = "it_guy", 14.0  # close to the east wall
        ann.boosting, ann.charge = boosting, 200
        hurts = [e for e in _play(world, 30, fire=1) if isinstance(e, Hurt)]
        assert [(e.player_id, e.by) for e in hurts] == [(1, 1)]
        lost.append(hurts[0].amount)
    assert lost[0] == lost[1] and 0 < lost[0] <= DISK_DRIVE.splash * SELF_SPLASH


def test_berserk_doubles_the_hit_and_the_splash_on_others() -> None:
    totals = []
    for boosting in (False, True):
        world, ann = _world("sales_manager 8.5 2.5 180\n")
        _arm(ann, "disk_drive")
        ann.role, ann.boosting, ann.charge = "it_guy", boosting, 200
        beside = _bystander(world, 2, 8.4, 3.7)
        beside.health = 150
        events = _play(world, 60, fire=1)
        boss = sum(e.amount for e in events if isinstance(e, EnemyHurt))
        splash = sum(e.amount for e in events if isinstance(e, Hurt))
        totals.append((boss, splash))
    assert totals[1][0] == 2 * totals[0][0] == 2 * DISK_DRIVE.damage
    assert abs(totals[1][1] - 2 * totals[0][1]) <= 1 and totals[0][1] > 0


def test_a_block_takes_its_share_of_a_floppy_not_all_of_it() -> None:
    world, ann = _world(mode="deathmatch")
    _arm(ann, "disk_drive")
    bob = _bystander(world, 2, 6.5, 2.5)
    bob.angle, bob.weapons, bob.weapon = math.pi, "keyboard,fists", "keyboard"
    guard = PlayerInput(angle=math.pi, alt=True)
    for i in range(40):
        step(world, {1: PlayerInput(fire=i == 0), 2: guard})
        resolve_attacks(world)
    assert 100 - bob.health == DISK_DRIVE.damage - round(DISK_DRIVE.damage * 0.7)


def test_enemies_hear_the_blast_where_it_went_off() -> None:
    world, ann = _world("drone 11.5 1.5 0\n")  # facing away; out of the blast
    _arm(ann, "disk_drive")
    x, y = 14.0, 3.5
    world.events.append(Exploded(world.tick, 1, "disk_drive", x, y, 0.5))
    think(world, world.events)
    known = world.minds[world.enemies[0].id].knows[1]
    assert (known.x, known.y, known.sense) == (x, y, "sound")


def test_one_hurt_by_the_blast_knows_who_did_it() -> None:
    world, ann = _world("drone 11.5 1.5 0\n")
    drone = world.enemies[0]
    world.events += [
        EnemyHurt(world.tick, drone.id, "drone", 5, 1, 25, 5.0),
        Exploded(world.tick, 1, "disk_drive", 11.0, 1.5, 0.5),
    ]
    think(world, world.events)
    known = world.minds[drone.id].knows[1]
    assert (known.x, known.y, known.sense) == (ann.x, ann.y, "pain")


# -- what you see and hear ----------------------------------------------------------


def test_they_have_everything_drawn_and_heard() -> None:
    frames = bake_held()
    for name in HEAVY:
        ammo = WEAPONS[name].ammo
        assert HELD_SPRITES[name] in SPRITES
        assert len(frames[name]) > 1 and muzzle(name, 0.0) is not None
        assert {f"fire_{name}", f"hit_{name}", f"pickup_{ammo}"} <= SOUNDS.keys()
        assert in_flight(name, 1.0, 1.0, 0.5, 0.0, 0.1).name in SPRITES
    assert "blast" in SOUNDS


def test_a_blast_is_drawn_from_flash_to_smoke_then_gone() -> None:
    world, _ = _world()
    blast = Blast(5.0, 2.5, 0.05, began=10.0)
    names = []
    for i in range(20):
        now = 10.0 + BLAST_SECONDS * i / 20
        assert not blast.gone(now)
        (sprite,) = blast_sprites(world, [blast], now)
        assert sprite.name in SPRITES and sprite.z >= 0.0  # on the floor, not in it
        names.append(sprite.name)
    assert len(set(names)) == 7 and blast.gone(10.01 + BLAST_SECONDS)


def test_both_wait_in_the_lobby_too_far_apart_to_take_by_accident() -> None:
    game_map = parse_map(floor_map_text("G"))
    start = game_map.things_of_type("coop_start")[0]
    nail, drive = (game_map.things_of_type(name)[0] for name in HEAVY)
    assert math.dist((nail.x, nail.y), (drive.x, drive.y)) > 2.0
    assert all(math.dist((start.x, start.y), (t.x, t.y)) > 1.5 for t in (nail, drive))
    # Nor by calling a lift: a Newb who did would be made its class.
    lifts = game_map.things_of_type("door_lift")
    assert lifts
    for lift in lifts:
        assert all(math.dist((lift.x, lift.y - 1.1), (t.x, t.y)) > 0.9 for t in (nail, drive))
    for name in HEAVY:
        assert len(game_map.things_of_type(WEAPONS[name].ammo)) == 2
