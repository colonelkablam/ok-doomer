"""Weapon levels (weapons.LEVELS) and what bosses leave (shared/loot.py):
GAME.md, "Weapon levels"."""

import math
import random
from dataclasses import replace

import numpy as np
import pytest

from ok_doomer.client.hud import draw_offer, message_for
from ok_doomer.client.local import LocalSession
from ok_doomer.client.session import lying_pickups
from ok_doomer.client.statusbar import StatusBar
from ok_doomer.client.tips import Tips
from ok_doomer.shared.ai import think
from ok_doomer.shared.attacks import resolve_attacks
from ok_doomer.shared.building import floor_map_text
from ok_doomer.shared.combat import hurt_enemy
from ok_doomer.shared.enemies import MEMO, Enemy
from ok_doomer.shared.events import EnemyHurt, Event, Exploded, Fired, Hurt, WeaponPickedUp
from ok_doomer.shared.loot import LOOT_REACH, in_reach, offers
from ok_doomer.shared.mapfile import parse_map
from ok_doomer.shared.pickups import Loot
from ok_doomer.shared.player import PlayerInput, PlayerState
from ok_doomer.shared.projectiles import throw
from ok_doomer.shared.roles import loadout
from ok_doomer.shared.sim import step
from ok_doomer.shared.snapshot import apply, capture
from ok_doomer.shared.spawn import arrive_on_floor, return_player, spawn_player
from ok_doomer.shared.weapons import (
    DISK_DRIVE,
    LEVELS,
    MAX_LEVEL,
    STAPLE_GUN,
    WEAPONS,
    at_level,
    held,
)
from ok_doomer.shared.world import World, drain_events, new_world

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
"""


def _world(things: str = "", weapon: str = "", level: int = 1, mode: str = "solo") -> World:
    """Ann at (1.5, 2.5) facing east, with `weapon` at `level`."""
    world = new_world(parse_map(ROOM + things), mode, seed=1)
    ann = spawn_player(world, 1, "ann")
    ann.x, ann.y, ann.angle = 1.5, 2.5, 0.0
    if weapon:
        ann.weapons, ann.weapon, ann.levels = f"fists,{weapon}", weapon, {weapon: level}
        if WEAPONS[weapon].ammo:
            ann.ammo = {WEAPONS[weapon].ammo: 20}
    drain_events(world)
    return world


def _play(
    world: World, ticks: int, fire: int = 0, alt: int = 0, thinking: bool = False
) -> list[Event]:
    out: list[Event] = []
    for i in range(ticks):
        me = world.players[1]
        step(world, {1: PlayerInput(angle=me.angle, pitch=me.pitch, fire=i < fire, alt=i < alt)})
        resolve_attacks(world)
        if thinking:
            think(world, world.events)
        out += drain_events(world)
    return out


def _lost(enemy: Enemy) -> int:
    return enemy.kind.health - enemy.health


# -- the levels -------------------------------------------------------------------


def test_every_weapon_but_fists_has_them_each_on_top_of_the_last() -> None:
    assert set(LEVELS) == set(WEAPONS) - {"fists"}
    for name in LEVELS:
        assert at_level(name) is WEAPONS[name]
        for level in range(2, MAX_LEVEL + 1):
            weapon = at_level(name, level)
            assert weapon.level == level and weapon.blurb
            assert weapon.per_use == WEAPONS[name].per_use  # no more ammo a shot
    assert at_level("staple_gun", 3).cooldown == at_level("staple_gun", 2).cooldown == 0.6
    assert at_level("fists", 3) is WEAPONS["fists"]


def test_staples_come_faster_then_in_pairs() -> None:
    def fired(level: int) -> tuple[int, int, int]:
        world = _world(weapon="staple_gun", level=level)
        shots = sum(isinstance(e, Fired) for e in _play(world, 180, fire=180))
        return shots, 20 - world.players[1].ammo["staples"], world.next_id

    one, two, three = (fired(level) for level in (1, 2, 3))
    assert one[:2] == (4, 4) and two[:2] == three[:2] == (5, 5)
    assert three[2] - two[2] == 5  # five more projectiles, for the same ammo


def test_a_pair_side_by_side_both_hit_a_drone_you_aim_at() -> None:
    world = _world("drone 8.5 2.5 180\n", "staple_gun", 3)
    _play(world, 60, fire=1)
    assert _lost(world.enemies[0]) == 2 * STAPLE_GUN.damage


def test_nails_go_through_one_into_the_next_and_no_further() -> None:
    things = "".join(f"manager {x}.5 2.5 180\n" for x in (4, 6, 8))
    for level, hit in ((1, [5, 0, 0]), (2, [5, 5, 0])):
        world = _world(things, "nail_gun", level)
        _play(world, 60, fire=1)
        assert [_lost(e) for e in world.enemies] == hit


def test_nails_bounce_once_and_then_hurt_enemies_but_no_player() -> None:
    def lands(level: int) -> tuple[int, int]:
        world = _world("drone 9.5 2.5 0\n", "nail_gun", level, mode="solo")
        ann = world.players[1]
        ann.x, ann.angle = 7.5, math.radians(-90)  # up at the wall, by the drone...
        ann.angle = math.atan2(-1.45, 1.0)  # ... and off it, down onto the drone
        _play(world, 60, fire=1)
        return _lost(world.enemies[0]), 100 - ann.health

    assert lands(2) == (0, 0)
    assert lands(3) == (5, 0)
    world = _world(weapon="nail_gun", level=3)
    ann, bob = world.players[1], spawn_player(world, 2, "bob")
    bob.x, bob.y, ann.x, ann.angle = 1.5, 2.5, 4.5, 0.0
    before = ann.health, bob.health
    events = _play(world, 120, fire=1)
    assert (ann.health, bob.health) == before and not any(isinstance(e, Hurt) for e in events)
    assert not world.projectiles  # the second wall stopped it


def test_a_bigger_burst_reaches_further() -> None:
    hurts = []
    for level in (1, 2):
        world = _world("drone 7.5 2.5 180\ndrone 10.2 2.5 180\n", "disk_drive", level)
        _play(world, 60, fire=1)
        hurts.append(_lost(world.enemies[1]))
    assert hurts[0] == 0 < hurts[1]


def test_one_that_dies_frozen_bursts_too_and_so_on_down_the_line() -> None:
    def bursts(level: int, frozen: bool = True) -> tuple[int, list[bool]]:
        things = "drone 4.5 2.5 180\ndrone 6.0 2.5 180\ndrone 7.5 2.5 180\n"
        world = _world(things, "disk_drive", level)
        _play(world, 1, thinking=True)
        for e in world.enemies:
            e.health = 5
            if frozen:
                world.minds[e.id].crashed_until = world.tick + 60
                world.minds[e.id].chain_by = 1 if at_level("disk_drive", level).chain else 0
        world.players[1].weapon = "mop"
        hurt_enemy(world, world.enemies[0], 5, by=1)
        resolve_attacks(world)
        events = drain_events(world)
        return sum(isinstance(e, Exploded) for e in events), [e.dead for e in world.enemies]

    assert bursts(3) == (3, [True, True, True])
    assert bursts(2) == (0, [True, False, False])
    assert bursts(3, frozen=False) == (0, [True, False, False])


def test_a_floppy_of_the_third_level_marks_who_it_freezes_to_burst() -> None:
    for level in (2, 3):
        world = _world("manager 6.5 2.5 180\n", "disk_drive", level)
        _play(world, 40, fire=1, thinking=True)
        assert world.minds[world.enemies[0].id].chain_by == (1 if level == 3 else 0)


def test_the_mop_shoves_all_round_and_sooner() -> None:
    things = "drone 5.3 2.5 0\ndrone 3.7 2.5 0\n"
    for level, moved in ((1, [True, False]), (2, [True, True])):
        world = _world(things, "mop", level)
        ann = world.players[1]
        ann.x = 4.5
        at = [e.x for e in world.enemies]
        for i in range(12):
            step(world, {1: PlayerInput(angle=0.0, alt=i == 0)})
            resolve_attacks(world)
            think(world, world.events)
            drain_events(world)
        assert [abs(e.x - x) > 0.5 for e, x in zip(world.enemies, at, strict=True)] == moved
        assert ann.alt_ready_at == round((3 if level == 1 else 2) * 60)


@pytest.mark.parametrize("level, damage", [(2, 0), (3, 30)])
def test_shoved_into_a_wall_or_another_it_hurts(level: int, damage: int) -> None:
    world = _world("manager 14.0 2.5 180\n", "mop", level)  # the wall's at 15
    world.players[1].x = 13.2
    _play(world, 40, alt=1, thinking=True)
    assert _lost(world.enemies[0]) == damage  # once
    world = _world("manager 6.0 2.5 180\nmanager 7.0 2.5 180\n", "mop", level)
    world.players[1].x = 5.2
    _play(world, 40, alt=1, thinking=True)
    assert [_lost(e) for e in world.enemies] == [damage, damage]


@pytest.mark.parametrize("level", [1, 2])
def test_a_blocked_throw_flies_back_at_whoever_threw_it(level: int) -> None:
    world = _world("manager 8.5 2.5 180\n", "keyboard", level)
    ann, enemy = world.players[1], world.enemies[0]
    throw(world, enemy, replace(MEMO, aim_spread=0.0), 1.5, 2.5, 0.5)
    events = _play(world, 150, alt=150)
    assert ann.health == 100
    assert _lost(enemy) == (MEMO.damage if level == 2 else 0)
    assert not world.projectiles
    assert sum(isinstance(e, EnemyHurt) for e in events) == level - 1


@pytest.mark.parametrize("level", [2, 3])
def test_a_blocked_blow_freezes_the_striker_not_a_boss(level: int) -> None:
    for kind, freezes in (("drone", level == 3), ("sales_manager", False)):
        world = _world(f"{kind} 2.4 2.5 180\n", "keyboard", level)
        world.players[1].health = 100
        goals = set()
        for _ in range(150):
            _play(world, 1, alt=1, thinking=True)
            goals.add(world.enemies[0].goal)
        assert "attack" in goals or kind != "drone"
        assert ("crashed" in goals) == freezes


# -- what a boss leaves -------------------------------------------------------------


def _player(
    role: str = "", weapons: str = "fists", levels: dict[str, int] | None = None
) -> PlayerState:
    return PlayerState(1, "ann", 0, 0, 0, 0, role=role, weapons=weapons, levels=levels or {})


def _offers(player: PlayerState, classes: bool) -> set[tuple[str, ...]]:
    return {tuple(sorted(offers(player, classes, random.Random(i)))) for i in range(60)}


def test_alone_two_different_of_all_you_could_have() -> None:
    all_of_them = "fists,staple_gun,mop,keyboard,nail_gun,disk_drive"
    seen = _offers(_player(weapons=all_of_them), classes=False)
    assert len(seen) == 10 and all(len(set(o)) == 2 for o in seen)  # every pair of the five
    one_left = {name: 3 for name in LEVELS if name != "mop"}
    assert _offers(_player(weapons=all_of_them, levels=one_left), False) == {("mop",)}
    assert _offers(_player(weapons=all_of_them, levels={**one_left, "mop": 3}), False) == {()}


def test_together_one_for_your_own_class_a_new_one_first() -> None:
    has_two = _player("caretaker", "fists,mop,staple_gun")
    assert _offers(has_two, classes=True) == {("nail_gun",)}
    has_all = _player("it_guy", "fists,keyboard,staple_gun,disk_drive", {"keyboard": 3})
    assert _offers(has_all, True) == {("staple_gun",), ("disk_drive",)}


def _beaten(mode: str = "solo", players: int = 1) -> World:
    world = new_world(parse_map(floor_map_text("1")), mode, seed=3)
    for i in range(players):
        p = spawn_player(world, i + 1, f"p{i + 1}")
        loadout(p, "caretaker" if i == 0 and mode == "coop" else "", mode == "coop")
    boss = next(e for e in world.enemies if e.kind.boss)
    hurt_enemy(world, boss, 10_000, by=1)
    drain_events(world)
    return world


def _face(player: PlayerState, item: Loot) -> None:
    player.x, player.y, player.z, player.angle = item.x - 0.6, item.y, item.z, 0.0


def test_you_take_one_with_e_and_the_other_goes() -> None:
    world = _beaten()
    ann = world.players[1]
    mine = list(world.loot)
    assert len(mine) == 2 and all(i.level == 2 for i in mine)
    boss = next(e for e in world.enemies if e.kind.boss)
    assert all(0.3 < math.dist((i.x, i.y), (boss.x, boss.y)) < 1 for i in mine)  # not on the pass
    _face(ann, mine[0])
    step(world, {1: PlayerInput()})  # over it, by itself, nothing happens
    assert len(world.loot) == 2
    step(world, {1: PlayerInput(use=True)})
    assert not world.loot and ann.levels == {mine[0].weapon: 2} and ann.weapon == mine[0].weapon
    got = [e for e in world.events if isinstance(e, WeaponPickedUp)]
    assert [(e.weapon, e.level) for e in got] == [(mine[0].weapon, 2)]
    said = message_for(got[0])
    assert said is not None and " II: " in said


def test_nobody_takes_or_sees_anothers() -> None:
    world = _beaten("coop", players=2)
    ann, bob = world.players[1], world.players[2]
    assert sorted(i.owner for i in world.loot) == [1, 2]
    hers = next(i for i in world.loot if i.owner == 1)
    _face(bob, hers)
    assert in_reach([hers], bob) is None
    drawn = [(s.x, s.y) for s in lying_pickups(world, ann.id)]
    his = next(i for i in world.loot if i.owner == 2)
    assert (hers.x, hers.y) in drawn and (his.x, his.y) not in drawn


def test_you_must_be_near_it_facing_it_and_alive() -> None:
    ann, item = _player(), Loot(9, 1, "mop", 1, 0.8, 0.0, 0.0)
    assert in_reach([item], ann) is item
    beside = Loot(10, 1, "keyboard", 1, 0.6, 0.6, 0.0)
    assert in_reach([beside, item], ann) is item  # the one you look at
    ann.angle = math.pi
    assert in_reach([item], ann) is None
    ann.angle, ann.x = 0.0, 0.7 - LOOT_REACH
    assert in_reach([item], ann) is None
    ann.x, ann.respawn_at = 0.0, 99
    assert in_reach([item], ann) is None


def test_a_weapon_you_havent_got_comes_with_its_ammo_at_level_one() -> None:
    world = _world()
    world.loot = [Loot(9, 1, "disk_drive", 1, 2.2, 2.5, 0.0)]
    _play(world, 1)
    step(world, {1: PlayerInput(use=True)})
    ann = world.players[1]
    assert ann.weapon == "disk_drive" and ann.ammo["floppies"] == DISK_DRIVE.given
    assert not ann.levels


def test_one_lying_about_never_raises_a_level() -> None:
    world = _world("mop 1.5 2.5 0\n", "mop", 2)
    _play(world, 5)
    assert world.players[1].levels == {"mop": 2}


def test_levels_last_through_the_lift_and_leaving() -> None:
    world = _beaten()
    ann = world.players[1]
    ann.levels = {"mop": 3}
    assert arrive_on_floor(world, floor_map_text("1")).players[1].levels == {"mop": 3}
    del world.players[1]
    back = return_player(world, 7, ann)
    assert back.levels == {"mop": 3} and {i.owner for i in world.loot} == {7}


def test_loot_and_levels_reach_the_client() -> None:
    world = _beaten()
    world.players[1].levels = {"mop": 2}
    client = new_world(parse_map(floor_map_text("1")), "solo")
    apply(client, capture(world))
    assert client.loot == world.loot and client.players[1].levels == {"mop": 2}


# -- what you see -------------------------------------------------------------------


@pytest.mark.parametrize("name", list(LEVELS))
def test_whats_offered_fits_the_view(name: str) -> None:
    for level in range(1, MAX_LEVEL + 1):
        px = np.zeros((320, 168), np.uint8)
        draw_offer(px, Loot(1, 1, name, level, 0, 0, 0), "E")
        assert px.any() and not px[:2].any() and not px[-2:].any()


def test_the_status_bar_shows_the_level() -> None:
    bar = StatusBar()

    def drawn(weapon: str, level: int) -> np.ndarray:
        px = np.zeros((320, 32), np.uint8)
        you = _player(weapons=f"fists,{weapon}", levels={weapon: level})
        you.weapon = weapon
        bar.draw(px, you, ())
        return px

    for weapon in LEVELS:
        assert len({drawn(weapon, level).tobytes() for level in (1, 2, 3)}) == 3


def test_youre_told_how_to_take_them() -> None:
    tips = Tips("Q")
    game_map = parse_map(ROOM)
    assert tips.update(game_map, _player(), True, 2) == [
        "THE BOSS LEFT YOU WEAPONS: TAKE ONE WITH E"
    ]
    assert not tips.update(game_map, _player(), True, 2)


@pytest.mark.parametrize("weapon", ["staple_gun", "nail_gun"])
def test_what_you_see_flies_as_the_servers_does_at_every_level(weapon: str) -> None:
    session = LocalSession(floor_map_text("G"), "ann")
    me = session.player
    me.weapons = me.weapon = weapon
    me.levels, me.ammo = {weapon: 3}, {WEAPONS[weapon].ammo: 50}
    session.update(1 / 60, PlayerInput())
    session.update(1 / 60, PlayerInput(fire=True))
    session.shoot(session.camera(0.0, 0.0), (0.3, 0.1, -0.1), 0)
    while not session.world.projectiles:
        session.update(1 / 60, PlayerInput())
    real = session.world.projectiles
    ours = [s.shot for s in session.standins.flying]
    assert len(real) == len(ours) == at_level(weapon, 3).count
    for a, b in zip(real, ours, strict=True):
        assert a.y == pytest.approx(b.y, abs=0.03) and a.level == b.level


def test_held_is_unchanged_by_levels() -> None:
    assert held(_player(weapons="fists,mop", levels={"mop": 3}).weapons) == ["fists", "mop"]
