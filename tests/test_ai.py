"""What enemies notice and remember (shared/ai.py): sight ahead, past walls
and shut doors not, after a reaction; hearing along the way a sound goes;
pain at once; memory that fades; darkness cuts sight."""

import math

from ok_doomer.shared.ai import FEEL, MUFFLE, NOISES, THINK_TICKS, noise_reach, target, think
from ok_doomer.shared.attacks import resolve_attacks
from ok_doomer.shared.combat import hurt_enemy
from ok_doomer.shared.enemies import DRONE, Enemy
from ok_doomer.shared.events import EnemyAlerted, Event, Fired
from ok_doomer.shared.mapfile import parse_map
from ok_doomer.shared.player import PlayerInput, PlayerState
from ok_doomer.shared.sim import step
from ok_doomer.shared.world import World, drain_events, new_world

# Two rooms, a doorway between them at (6, 3); a drone in the east room
# facing east. A sealed room to the south (no way in).
ROOMS = """\
[walls]
##############
#.....#......#
#.....#......#
#............#
#.....#......#
#.....#......#
##############
#............#
##############

[things]
coop_start 1.5 1.5 0
exit 12.5 5.5 0
drone 9.5 3.5 0
"""
RATE = 60
REACTION = round(DRONE.reaction_seconds * RATE)


def _world(text: str = ROOMS) -> World:
    return new_world(parse_map(text), "coop")


def _player(world: World, x: float, y: float, pid: int = 1) -> PlayerState:
    world.players[pid] = PlayerState(pid, f"p{pid}", x, y, 0.0)
    return world.players[pid]


def _run(world: World, ticks: int, inputs: dict[int, PlayerInput] | None = None) -> list[Event]:
    """The server's tick, as GameServer.tick runs it."""
    out: list[Event] = []
    for _ in range(ticks):
        step(world, inputs or {})
        resolve_attacks(world)
        think(world, world.events)
        out += drain_events(world)
    return out


def _drone(world: World) -> Enemy:
    return world.enemies[0]


def test_a_player_ahead_is_acted_on_after_its_reaction() -> None:
    world = _world()
    _player(world, 12.5, 3.5)
    _run(world, THINK_TICKS)  # it's had a look
    assert target(world, _drone(world)) is None  # seen, not yet acted on
    assert _drone(world).goal == "idle"
    events = _run(world, REACTION)
    (pid, sighting) = target(world, _drone(world)) or (0, None)
    assert pid == 1 and sighting is not None and sighting.in_sight
    assert _drone(world).goal == "chase"
    alerted = [e for e in events if isinstance(e, EnemyAlerted)]
    assert [(e.player_id, e.sense) for e in alerted] == [(1, "sight")]
    assert not [e for e in _run(world, 60) if isinstance(e, EnemyAlerted)]  # once


def test_it_doesnt_see_behind_it_unless_you_are_right_there() -> None:
    world = _world()
    _player(world, 7.5, 3.5)  # behind, across the room
    _run(world, 60)
    assert target(world, _drone(world)) is None
    world.players[1].x = 9.5 - FEEL + 0.2  # at its back
    _run(world, 60)
    assert target(world, _drone(world)) is not None


def test_walls_and_shut_doors_hide_you() -> None:
    world = _world()
    _drone(world).angle = math.pi  # facing west, towards the doorway
    _player(world, 3.5, 1.5)  # round the corner, through the wall
    _run(world, 60)
    assert target(world, _drone(world)) is None
    world.players[1].y = 3.5  # in line with the doorway: seen through it
    _run(world, 60)
    assert target(world, _drone(world)) is not None
    shut = _world(ROOMS.replace("drone 9.5", "door_hinged 6.5 3.5 0\ndrone 9.5"))
    _drone(shut).angle = math.pi
    _player(shut, 3.5, 3.5)
    _run(shut, 60)
    assert target(shut, _drone(shut)) is None


def test_a_shot_is_heard_round_the_corner_not_through_a_sealed_wall() -> None:
    world = _world()
    shooter = _player(world, 3.5, 1.5)  # the west room, out of sight
    shooter.weapons, shooter.weapon, shooter.ammo = "staple_gun", "staple_gun", {"staples": 5}
    events = _run(world, 2, {1: PlayerInput(angle=math.pi / 2, fire=True)})
    assert any(isinstance(e, Fired) for e in events)
    (pid, heard) = target(world, _drone(world)) or (0, None)
    assert pid == 1 and heard is not None and heard.sense == "sound"
    assert (heard.x, heard.y) == (3.5, 1.5)
    sealed = _world()
    shooter = _player(sealed, 9.5, 7.5)  # the sealed room: a wall away, no way round
    shooter.weapons, shooter.weapon, shooter.ammo = "staple_gun", "staple_gun", {"staples": 5}
    _run(sealed, 2, {1: PlayerInput(angle=math.pi / 2, fire=True)})
    assert target(sealed, _drone(sealed)) is None


def test_a_shut_door_muffles_a_noise() -> None:
    world = _world(ROOMS.replace("drone 9.5", "door_hinged 6.5 3.5 0\ndrone 9.5"))
    loud = NOISES["staple_gun"]
    reach = noise_reach(world, 3.5, 3.5, loud)
    assert reach[(9, 3)] == 6 + MUFFLE
    assert (12, 3) not in reach  # 9 + MUFFLE: too far, the door shut
    world.doors[0].open = 1.0
    assert noise_reach(world, 3.5, 3.5, loud)[(12, 3)] == 9


def test_a_hit_from_behind_says_who_at_once() -> None:
    world = _world()
    _player(world, 7.5, 3.5)  # behind it, unseen
    _run(world, 60)
    assert target(world, _drone(world)) is None
    hurt_enemy(world, _drone(world), 5, by=1)
    events = _run(world, 1)  # the tick's events include the hit
    (pid, felt) = target(world, _drone(world)) or (0, None)
    assert pid == 1 and felt is not None and felt.sense == "pain"
    assert any(isinstance(e, EnemyAlerted) and e.sense == "pain" for e in events)


def test_in_the_dark_it_sees_only_close_unless_youre_by_an_exit_sign() -> None:
    dark = ROOMS.replace("drone 9.5", "breaker 1.5 5.5 0\ndrone 9.5")
    world = _world(dark)
    assert "power" not in world.flags
    p = _player(world, 9.5 + DRONE.dark_sight + 1.0, 3.5)  # ahead, beyond its dark sight
    _run(world, 60)
    assert target(world, _drone(world)) is None
    p.x = 9.5 + DRONE.dark_sight - 0.5
    _run(world, 60)
    assert target(world, _drone(world)) is not None
    lit = _world(dark.replace("drone 9.5", "exit_sign 12.5 3.5 0\ndrone 9.5"))
    _player(lit, 12.5, 3.5)  # in the sign's glow: seen from across the room
    _run(lit, 60)
    assert target(lit, _drone(lit)) is not None


def test_it_forgets_who_it_hasnt_sensed_in_a_while() -> None:
    from ok_doomer.shared.ai import _forget

    world = _world()
    _player(world, 12.5, 3.5)
    _run(world, THINK_TICKS + REACTION)
    mind = world.minds[_drone(world).id]
    assert 1 in mind.knows
    world.tick += round(DRONE.memory_seconds * RATE) + 1
    _forget(world, _drone(world), mind)
    assert mind.knows == {}


def test_the_dead_think_nothing() -> None:
    world = _world()
    _player(world, 12.5, 3.5)
    _drone(world).dead_at = 0
    _run(world, 60)
    assert world.minds == {} and _drone(world).goal == "idle"
