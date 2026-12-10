"""What enemies do (shared/brains.py, shared/steering.py): chase who they
see, through doorways and doors; go to see what they heard; search where
they lost you, give up and go back; stop when hit; keep apart."""

import math
import random

import pytest

from ok_doomer.shared.ai import THINK_TICKS, think
from ok_doomer.shared.attacks import resolve_attacks
from ok_doomer.shared.brains import BRAINS, GOALS, PAIN_SECONDS, SEARCH_SECONDS
from ok_doomer.shared.combat import hurt_enemy
from ok_doomer.shared.enemies import DRONE, ENEMY_ATTACKS, ENEMY_TYPES, SWIPE, Enemy, Sighting
from ok_doomer.shared.events import Died, EnemyAttacked, Event, Hurt
from ok_doomer.shared.mapfile import parse_map
from ok_doomer.shared.player import PlayerInput, PlayerState
from ok_doomer.shared.sim import step
from ok_doomer.shared.world import World, drain_events, new_world

# Two rooms, a doorway between them at (6, 3); a drone in the east room
# facing east.
ROOMS = """\
[walls]
##############
#.....#......#
#.....#......#
#............#
#.....#......#
#.....#......#
##############

[things]
coop_start 1.5 1.5 0
exit 12.5 5.5 0
drone 9.5 3.5 0
"""
RATE = 60
CLOSE = DRONE.radius + 0.25 + 0.15  # its body, a player's, the gap it stops at


def _world(text: str = ROOMS) -> World:
    return new_world(parse_map(text), "coop")


def _player(world: World, x: float, y: float, pid: int = 1) -> PlayerState:
    world.players[pid] = PlayerState(pid, f"p{pid}", x, y, 0.0)
    return world.players[pid]


def _run(world: World, ticks: int, inputs: dict[int, PlayerInput] | None = None) -> list[Event]:
    out: list[Event] = []
    for _ in range(ticks):
        step(world, inputs or {})
        resolve_attacks(world)
        think(world, world.events)
        out += drain_events(world)
    return out


def _drone(world: World) -> Enemy:
    return world.enemies[0]


def _gap(world: World, p: PlayerState) -> float:
    d = _drone(world)
    return math.hypot(p.x - d.x, p.y - d.y)


def test_every_brain_lists_registered_goals() -> None:
    assert all(name in GOALS for names in BRAINS.values() for name in names)
    assert all(kind.brain in BRAINS for kind in ENEMY_TYPES.values())


def test_it_chases_someone_it_sees_and_stops_close_facing_them() -> None:
    world = _world()
    p = _player(world, 12.5, 2.5)
    _run(world, 3 * RATE)
    d = _drone(world)
    assert d.goal == "attack"  # there: swinging at them (it stops when one starts)
    assert CLOSE - 0.05 < _gap(world, p) <= SWIPE.start_within + 0.25
    facing = math.atan2(p.y - d.y, p.x - d.x)
    assert abs((d.angle - facing + math.pi) % math.tau - math.pi) < 0.05


def test_it_shuffles_at_its_own_speed() -> None:
    world = _world()
    _player(world, 12.5, 3.5)
    _run(world, THINK_TICKS + round(DRONE.reaction_seconds * RATE) + 1)
    x0 = _drone(world).x
    _run(world, 30)
    assert math.isclose(_drone(world).x - x0, DRONE.speed * 0.5, rel_tol=0.02)


def test_it_follows_you_through_the_doorway() -> None:
    world = _world()
    _drone(world).angle = math.pi  # facing west, down the line of the doorway
    p = _player(world, 2.5, 3.5)  # seen through it
    _run(world, RATE)
    assert _drone(world).goal == "chase"
    p.x, p.y = 1.5, 2.5  # stepped aside, out of its line
    _run(world, 8 * RATE)
    # It went to where it last saw you, through the doorway, and saw you
    # from there.
    assert _drone(world).goal in ("chase", "attack")
    assert _drone(world).x < 6.0 and _gap(world, p) <= SWIPE.start_within + 0.25


def test_lost_round_a_corner_it_searches_then_gives_up_and_goes_home() -> None:
    world = _world()
    p = _player(world, 12.5, 3.5)
    _run(world, RATE)
    p.x, p.y = 1.5, 5.5  # gone round the corner, unseen
    goals = [_drone(world).goal]
    for _ in range(round((SEARCH_SECONDS + 8.0) * RATE)):
        _run(world, 1)
        if _drone(world).goal != goals[-1]:
            goals.append(_drone(world).goal)
    assert goals == ["chase", "search", "return", "idle"]
    d = _drone(world)
    assert math.hypot(d.x - 9.5, d.y - 3.5) <= 0.2 and abs(d.angle) < 0.05


def test_it_goes_to_see_what_it_heard() -> None:
    world = _world()
    shooter = _player(world, 3.5, 1.5)  # the west room
    shooter.weapons, shooter.weapon, shooter.ammo = "staple_gun", "staple_gun", {"staples": 1}
    _run(world, 2, {1: PlayerInput(angle=math.pi / 2, fire=True)})
    assert _drone(world).goal == "investigate"
    shooter.x, shooter.y = 1.5, 5.5  # moved on, quietly (out of its sight from the doorway)
    _run(world, 5 * RATE)
    assert _drone(world).x < 6.0  # through the doorway, to where the shot was


def test_it_opens_a_door_on_the_way_and_a_locked_one_stops_it() -> None:
    door = ROOMS.replace("drone 9.5", "door_hinged 6.5 3.5 0\ndrone 9.5")
    world = _world(door)
    shooter = _player(world, 3.5, 3.5)
    shooter.weapons, shooter.weapon, shooter.ammo = "staple_gun", "staple_gun", {"staples": 1}
    _run(world, 2, {1: PlayerInput(angle=math.pi / 2, fire=True)})
    _run(world, 5 * RATE)
    assert world.doors[0].open > 0.0 and _drone(world).x < 6.5
    locked = _world(door.replace("door_hinged 6.5 3.5 0", "door_hinged 6.5 3.5 0 lock=red"))
    shooter = _player(locked, 3.5, 3.5)
    shooter.weapons, shooter.weapon, shooter.ammo = "staple_gun", "staple_gun", {"staples": 1}
    _run(locked, 2, {1: PlayerInput(angle=math.pi / 2, fire=True)})
    _run(locked, 5 * RATE)
    assert locked.doors[0].open == 0.0 and _drone(locked).x > 6.0  # up against it


@pytest.mark.parametrize("door", ["", "door_hinged 6.5 3.5 0\n"])
@pytest.mark.parametrize("start_y", [3.5, 2.0])
def test_it_comes_through_a_doorway_from_an_angle_without_sticking(
    door: str, start_y: float
) -> None:
    # A doorway's gap is barely wider than a drone: aimed at its corner it
    # would grind on the jamb. It lines up on the doorway's middle first.
    world = _world(ROOMS.replace("drone 9.5 3.5 0", f"{door}drone 9.5 {start_y} 180"))
    shooter = _player(world, 2.5, 3.5)
    shooter.weapons, shooter.weapon, shooter.ammo = "staple_gun", "staple_gun", {"staples": 1}
    _run(world, 2, {1: PlayerInput(angle=math.pi / 2, fire=True)})  # heard
    for _ in range(4 * RATE):
        _run(world, 1)
        if _drone(world).x < 5.5:
            break
    assert _drone(world).x < 5.5  # through in under 4 s (about 2.5 s: no stops)


class _Always(random.Random):
    def random(self) -> float:
        return 0.0  # every chance comes up


def test_a_hit_can_stop_it_a_moment() -> None:
    world = _world()
    world.rng = _Always()
    p = _player(world, 12.5, 3.5)
    _run(world, RATE)
    assert _drone(world).goal == "chase"
    hurt_enemy(world, _drone(world), 5, by=p.id)
    _run(world, 1)
    assert _drone(world).goal == "recoil"
    x = _drone(world).x
    _run(world, round(PAIN_SECONDS * RATE) - 2)
    assert _drone(world).x == x
    _run(world, 3)
    assert _drone(world).goal == "chase"


def test_drones_keep_apart_and_dont_walk_through_you() -> None:
    world = _world(ROOMS.replace("drone 9.5 3.5 0", "drone 9.5 3.0 0\ndrone 9.5 4.0 0"))
    p = _player(world, 12.5, 3.5)
    _run(world, 4 * RATE)
    a, b = world.enemies
    assert math.hypot(a.x - b.x, a.y - b.y) >= 2 * DRONE.radius - 1e-6
    for e in world.enemies:
        assert math.hypot(e.x - p.x, e.y - p.y) >= DRONE.radius + 0.25 - 1e-6


# -- the swipe ------------------------------------------------------------------

WIND_UP = round(SWIPE.wind_up * RATE)
CYCLE = WIND_UP + round(SWIPE.recovery * RATE) + 1  # a swing, and the tick to start the next


def _in_its_face(world: World) -> PlayerState:
    """A player just in front of the drone (it faces west, at them)."""
    _drone(world).angle = math.pi
    return _player(world, 8.7, 3.5)


def test_every_enemy_attack_is_registered() -> None:
    for kind in ENEMY_TYPES.values():
        assert all(a in ENEMY_ATTACKS for a in kind.attacks)


def test_stood_in_front_of_it_you_get_hit_after_its_wind_up() -> None:
    world = _world()
    p = _in_its_face(world)
    events = _run(world, 3 * RATE)
    starts = [e for e in events if isinstance(e, EnemyAttacked)]
    hits = [e for e in events if isinstance(e, Hurt)]
    assert starts and starts[0].player_id == p.id and starts[0].attack == "swipe"
    assert hits[0].tick == starts[0].tick + WIND_UP  # the warning, then the hit
    assert hits[0].amount == SWIPE.damage and hits[0].by == 0  # (no player did it)
    assert [h.tick - hits[0].tick for h in hits] == [k * CYCLE for k in range(len(hits))]
    assert p.health == 100 - SWIPE.damage * len(hits)


def test_back_off_in_its_wind_up_and_it_misses() -> None:
    world = _world()
    p = _in_its_face(world)
    for _ in range(3 * RATE):
        if any(isinstance(e, EnemyAttacked) for e in _run(world, 1)):
            break
    back = PlayerInput(forward=-1.0, angle=0.0)  # facing it, east: backing away west
    events = _run(world, WIND_UP + 1, {p.id: back})
    assert not any(isinstance(e, Hurt) for e in events) and p.health == 100


@pytest.mark.parametrize("door", [False, True])
def test_a_shut_door_stops_its_swing(door: bool) -> None:
    # Either side of where a door's shut (its panel's at x = 6.05), in reach.
    text = ROOMS.replace("drone 9.5 3.5 0", "drone 6.35 3.5 180")
    if door:
        text = text.replace("drone 6.35", "door_hinged 6.5 3.5 0\ndrone 6.35")
    world = _world(text)
    p = _player(world, 5.75, 3.5)
    _run(world, 1)
    d = _drone(world)
    world.minds[d.id].knows[p.id] = Sighting(p.x, p.y, world.tick, "sight", 0, in_sight=True)
    d.swing_at = world.tick  # mid-swing
    events = _run(world, WIND_UP + 2)
    assert any(isinstance(e, Hurt) for e in events) is not door


def test_a_stunning_hit_cancels_its_swing() -> None:
    world = _world()
    world.rng = _Always()  # every hit stuns it
    p = _in_its_face(world)
    for _ in range(3 * RATE):
        if any(isinstance(e, EnemyAttacked) for e in _run(world, 1)):
            break
    hurt_enemy(world, _drone(world), 5, by=p.id)
    _run(world, 1)
    assert _drone(world).goal == "recoil" and _drone(world).swing_at == -1
    events = _run(world, WIND_UP)  # (the recoil's shorter: it may start another)
    assert not any(isinstance(e, Hurt) for e in events) and p.health == 100


def test_killed_by_one_says_so() -> None:
    world = _world()
    p = _in_its_face(world)
    p.health = SWIPE.damage
    events = _run(world, 3 * RATE)
    (died,) = [e for e in events if isinstance(e, Died)]
    assert died.by == 0 and died.by_name == "an Office Drone" and p.frags == 0
