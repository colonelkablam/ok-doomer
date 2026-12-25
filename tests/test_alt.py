"""Right-click (shared/weapons.py, GUARD_ARC): the keyboard's block and
the mop's shove."""

import math

from ok_doomer.shared.ai import think
from ok_doomer.shared.attacks import resolve_attacks
from ok_doomer.shared.combat import hurt
from ok_doomer.shared.enemies import Enemy
from ok_doomer.shared.events import Blocked, BossDazed, EnemyShoved, Event, Fired, Hurt, Shoved
from ok_doomer.shared.mapfile import parse_map
from ok_doomer.shared.player import PlayerInput, PlayerState
from ok_doomer.shared.roles import loadout
from ok_doomer.shared.sim import step
from ok_doomer.shared.weapons import GUARD_PACE, KEYBOARD, MOP
from ok_doomer.shared.world import World, drain_events, new_world

ROOM = """\
[walls]
################
#..............#
#..............#
#..............#
#..............#
#..............#
################

[things]
coop_start 1.5 1.5 0
exit 1.5 5.5 0
{enemy} {x} 3.5 180
"""


def _world(enemy: str = "drone", x: float = 5.0) -> World:
    return new_world(parse_map(ROOM.format(enemy=enemy, x=x)), "coop")


def _player(world: World, role: str, x: float = 3.5, angle: float = 0.0) -> PlayerState:
    p = world.players[1] = PlayerState(1, "p", x, 3.5, angle)
    loadout(p, role)
    p.weapon = KEYBOARD.name if role == "it_guy" else MOP.name
    return p


def _run(world: World, ticks: int, alt: bool = False, **held: object) -> list[Event]:
    out: list[Event] = []
    for _ in range(ticks):
        angle = world.players[1].angle
        step(world, {1: PlayerInput(angle=angle, alt=alt, **held)})  # type: ignore[arg-type]
        resolve_attacks(world)
        think(world, world.events)
        out += drain_events(world)
    return out


def _enemy(world: World) -> Enemy:
    return world.enemies[0]


def test_holding_the_keyboard_up_slows_you_and_stops_you_attacking() -> None:
    world = _world(x=12.5)
    p = _player(world, "it_guy")
    events = _run(world, 30, alt=True, fire=True, forward=1.0)
    assert p.guarding and not any(isinstance(e, Fired) for e in events)
    guarded = p.x - 3.5
    world2 = _world(x=12.5)
    p2 = _player(world2, "it_guy")
    _run(world2, 30, forward=1.0)
    assert math.isclose(guarded, (p2.x - 3.5) * GUARD_PACE, rel_tol=0.05)
    _run(world, 1)
    assert not p.guarding  # let go


def test_a_block_takes_most_of_a_blow_from_in_front_and_none_from_behind() -> None:
    world = _world(x=12.5)
    p = _player(world, "it_guy")
    p.coffee = 0
    _run(world, 1, alt=True)
    hurt(world, p, 20, source=(p.x + 1, p.y))
    assert p.health == 80 - 6
    assert any(isinstance(e, Blocked) and e.stopped == 14 for e in world.events)
    hurt(world, p, 20, source=(p.x - 1, p.y))  # from behind
    assert p.health == 80 - 6 - 20
    before = p.health
    hurt(world, p, 15)  # a slam's ring: no way it came, no blocking it
    assert p.health == before - 15


def test_a_block_stops_a_thrown_thing_whole() -> None:
    world = _world(x=12.5)
    p = _player(world, "it_guy")
    _run(world, 1, alt=True)
    hurt(world, p, 8, source=(p.x + 3, p.y), thrown=True)
    assert p.health == 80
    assert not any(isinstance(e, Hurt) for e in world.events)


def test_the_mop_shoves_a_drone_back_and_staggers_it_once_a_cooldown() -> None:
    world = _world(x=4.6)
    _player(world, "caretaker")
    drone = _enemy(world)
    events = _run(world, 1, alt=True)
    events += _run(world, 1)
    assert any(isinstance(e, Shoved) for e in events)
    assert any(isinstance(e, EnemyShoved) and e.push == 1.5 for e in events)
    assert world.minds[drone.id].pain_until > world.tick  # staggered
    _run(world, 40)
    assert drone.x - 4.6 > 1.2  # pushed (most of) 1.5 cells
    assert drone.health == drone.kind.health  # unhurt
    again = _run(world, 1, alt=True) + _run(world, 1)
    assert not any(isinstance(e, Shoved) for e in again)  # 3 s to wait


def test_a_boss_shoved_into_a_wall_is_dazed() -> None:
    world = _world("sales_manager", x=14.3)
    _player(world, "caretaker", x=13.0)
    boss = _enemy(world)
    boss.swing_at = -1
    events = _run(world, 1, alt=True) + _run(world, 20)
    assert any(isinstance(e, EnemyShoved) for e in events)
    assert any(isinstance(e, BossDazed) for e in events)


def test_a_boss_mid_charge_is_braced_against_a_shove() -> None:
    world = _world("sales_manager", x=6.0)
    _player(world, "caretaker", x=4.8)
    boss = _enemy(world)
    boss.attack, boss.swing_at = "sales_manager_charge", world.tick
    events = _run(world, 1, alt=True) + _run(world, 1)
    assert any(isinstance(e, EnemyShoved) for e in events)
    assert world.minds[boss.id].shoved_until < 0 and world.minds[boss.id].knock == (0.0, 0.0)


def test_a_boss_shoved_in_the_open_slides_back_undazed() -> None:
    world = _world("sales_manager", x=8.0)
    _player(world, "caretaker", x=6.7)
    boss = _enemy(world)
    events = _run(world, 1, alt=True) + _run(world, 30)
    assert any(isinstance(e, EnemyShoved) and e.push == 0.75 for e in events)
    assert not any(isinstance(e, BossDazed) for e in events)
    assert boss.x > 8.4
