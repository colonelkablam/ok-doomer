"""Enemies (shared/enemies.py): placed by the map, in co-op only; hit by
staples and the mop as players are; dead at no health, lying where they
fell; in the way while alive; sent to clients whole in snapshots."""

import dataclasses
import math

from ok_doomer.shared.attacks import resolve_attacks
from ok_doomer.shared.enemies import DRONE, ENEMY_TYPES, Enemy, enemies_from_map
from ok_doomer.shared.events import EnemyDied, EnemyHurt
from ok_doomer.shared.mapfile import parse_map
from ok_doomer.shared.player import PlayerInput, PlayerState
from ok_doomer.shared.sim import step
from ok_doomer.shared.snapshot import DRAWN_DIGITS, ENEMY_FIELDS, apply, capture
from ok_doomer.shared.things import THING_TYPES
from ok_doomer.shared.world import World, drain_events, new_world

# A room for both modes, a drone in the middle of it, facing west.
ROOM = """\
[walls]
############
#..........#
#..........#
#..........#
#..........#
############

[things]
coop_start 1.5 2.5 0
exit 10.5 4.5 0
dm_spawn 1.5 1.5 0
dm_spawn 10.5 1.5 0
dm_spawn 1.5 4.5 0
dm_spawn 10.5 4.5 0
drone 6.5 2.5 180
"""


def _world(mode: str = "coop") -> World:
    world = new_world(parse_map(ROOM), mode)
    world.players[1] = PlayerState(1, "ann", 4.5, 2.5, 0.0)
    return world


def _tick(world: World, inputs: dict[int, PlayerInput] | None = None) -> list[object]:
    step(world, inputs or {})
    resolve_attacks(world)
    return list(drain_events(world))


def test_a_drone_is_a_map_thing_and_comes_in_co_op_only() -> None:
    assert ENEMY_TYPES["drone"] is DRONE and "drone" in THING_TYPES
    world = _world()
    (drone,) = world.enemies
    assert (drone.type, drone.x, drone.y, drone.health) == ("drone", 6.5, 2.5, 30)
    assert math.isclose(drone.angle, math.pi)
    assert world.next_id == drone.id + 1  # what's fired later gets an id of its own
    assert _world("deathmatch").enemies == []


def test_ids_follow_on_from_the_first() -> None:
    game_map = parse_map(ROOM.replace("drone 6.5 2.5 180", "drone 6.5 2.5 0\ndrone 8.5 2.5 0"))
    assert [e.id for e in enemies_from_map(game_map, first_id=5)] == [5, 6]


def test_staples_hurt_a_drone_and_three_kill_it() -> None:
    world = _world()
    ann = world.players[1]
    ann.weapons, ann.weapon, ann.ready_at, ann.ammo = "staple_gun", "staple_gun", 0, {"staples": 9}
    events: list[object] = []
    for _ in range(200):  # one a second: three staples land within ~2.5 s
        events += _tick(world, {1: PlayerInput(angle=0.0, fire=True)})
    hurts = [e for e in events if isinstance(e, EnemyHurt)]
    assert [h.health for h in hurts] == [20, 10, 0]
    assert all(h.by == 1 and h.enemy == "drone" for h in hurts)
    (died,) = [e for e in events if isinstance(e, EnemyDied)]
    (drone,) = world.enemies
    assert drone.dead and died.tick == drone.dead_at and died.by == 1
    assert drone.hurt_at == hurts[-1].tick


def test_the_dead_lie_where_they_fell_and_staples_fly_over_them() -> None:
    world = _world()
    (drone,) = world.enemies
    drone.health, drone.dead_at = 0, 0
    ann = world.players[1]
    ann.weapons, ann.weapon, ann.ready_at, ann.ammo = "staple_gun", "staple_gun", 0, {"staples": 1}
    events: list[object] = []
    for _ in range(30):
        events += _tick(world, {1: PlayerInput(angle=0.0, fire=True)})
    assert not [e for e in events if isinstance(e, EnemyHurt)]
    assert (drone.x, drone.y) == (6.5, 2.5)


def test_the_mop_hits_a_drone_in_reach() -> None:
    world = _world()
    ann = world.players[1]
    ann.x = 6.5 - DRONE.radius - 0.5
    ann.weapons, ann.weapon, ann.ready_at = "mop", "mop", 0
    events = _tick(world, {1: PlayerInput(angle=0.0, fire=True)})
    events += _tick(world)
    (hurt,) = [e for e in events if isinstance(e, EnemyHurt)]
    assert hurt.amount == 15 and world.enemies[0].health == 15  # two swings to a Drone
    assert hurt.shove == 25.0  # as hard as before 15 (25 points' worth)


def test_a_living_drone_is_in_the_way_and_a_dead_one_isnt() -> None:
    world = _world()
    ann = world.players[1]
    for _ in range(60):
        _tick(world, {1: PlayerInput(angle=0.0, forward=1.0)})
    move = world.config.movement
    assert math.isclose(ann.x, 6.5 - DRONE.radius - move.radius, abs_tol=1e-6)
    world.enemies[0].dead_at = world.tick
    for _ in range(30):
        _tick(world, {1: PlayerInput(angle=0.0, forward=1.0)})
    assert ann.x > 7.0


def test_snapshots_carry_enemies_whole() -> None:
    server = _world()
    server.enemies[0].health, server.enemies[0].hurt_at = 12, 7
    client = _world()
    client.enemies = []
    apply(client, capture(server))
    # Every field, the floats to DRAWN_DIGITS (clients only draw enemies).
    assert client.enemies == [
        dataclasses.replace(e, angle=round(e.angle, DRAWN_DIGITS)) for e in server.enemies
    ]
    assert client.enemies[0] is not server.enemies[0]
    assert ENEMY_FIELDS[:2] == ("id", "type")
    assert isinstance(client.enemies[0], Enemy)


def test_the_ground_floor_has_drones_and_a_manager_in_co_op() -> None:
    from ok_doomer.shared.building import floor_map_text

    world = new_world(parse_map(floor_map_text("G")), "coop")
    drones = [e for e in world.enemies if e.type == "drone"]
    assert len(drones) >= 3 and {e.type for e in world.enemies} == {"drone", "manager"}


def test_the_client_draws_each_enemy_in_its_pose() -> None:
    from ok_doomer.client.animation import ENEMY_PAIN_SECONDS, enemy_pose
    from ok_doomer.client.sprites import ENEMY_ART, SPRITES

    art = ENEMY_ART["drone"]
    assert all(n in SPRITES for n in (art.stand, *art.move, art.pain, *art.fall, art.dead))
    assert "drone" not in SPRITES  # the map thing isn't drawn where it was put
    drone = Enemy(1, "drone", 0.0, 0.0, 0.0, 30)
    assert enemy_pose(drone, 100, 60) == art.stand
    drone.hurt_at = 100
    assert enemy_pose(drone, 100 + round(ENEMY_PAIN_SECONDS * 60) - 1, 60) == art.pain
    assert enemy_pose(drone, 100 + round(ENEMY_PAIN_SECONDS * 60), 60) == art.stand
    drone.dead_at = 101
    assert enemy_pose(drone, 101, 60) == art.fall[0]  # falling, a frame at a time
    assert enemy_pose(drone, 101 + 8, 60) == art.fall[1]
    assert enemy_pose(drone, 101 + 30, 60) == art.dead  # down


def test_the_client_draws_its_swing_wind_up_then_strike_then_stands() -> None:
    from ok_doomer.client.animation import STRIKE_SECONDS, enemy_pose
    from ok_doomer.client.sprites import ENEMY_ART, SPRITES
    from ok_doomer.shared.enemies import SWIPE, wind_up_ticks

    art = ENEMY_ART["drone"]
    assert art.wind_up in SPRITES and art.strike in SPRITES
    drone = Enemy(1, "drone", 0.0, 0.0, 0.0, 30, swing_at=200)
    strike = 200 + wind_up_ticks(drone, SWIPE, 60)
    assert enemy_pose(drone, 200, 60) == enemy_pose(drone, strike - 1, 60) == art.wind_up
    drone.hurt_at = 210  # hit, not stunned: the warning still shows
    assert enemy_pose(drone, 215, 60) == art.wind_up
    assert enemy_pose(drone, strike, 60) == art.strike
    assert enemy_pose(drone, strike + round(STRIKE_SECONDS * 60), 60) == art.stand


def test_a_drones_eyes_glow_seen_from_the_front_not_the_back() -> None:
    from ok_doomer.client.models import VIEWS
    from ok_doomer.client.sprites import ENEMY_ART, SPRITES

    stand = SPRITES[ENEMY_ART["drone"].stand]
    assert stand.glow is not None and not stand.fullbright
    assert stand.glow[0].sum() >= 4  # both eyes, from the front
    assert stand.glow[VIEWS // 2].sum() == 0  # the head hides them from behind
    assert SPRITES["office_worker"].glow is None


def test_a_single_player_co_op_game_draws_the_drones() -> None:
    from ok_doomer.client.local import LocalSession
    from ok_doomer.client.sprites import ENEMY_ART
    from ok_doomer.shared.building import floor_map_text

    session = LocalSession(floor_map_text("G"), "ann", "coop")
    for _ in range(3):
        session.update(1 / 60, PlayerInput())
    names = [s.name for s in session.sprites()]
    drones = [e for e in session.mirror.world.enemies if e.type == "drone"]
    assert names.count(ENEMY_ART["drone"].stand) == len(drones) >= 3


def test_moving_it_steps_through_its_gait_and_stands_when_it_stops() -> None:
    from ok_doomer.client.animation import SHUFFLE_CELLS, STILL_FRAMES, Gait, enemy_pose
    from ok_doomer.client.sprites import ENEMY_ART

    art, gait = ENEMY_ART["drone"], Gait()
    drone = Enemy(1, "drone", 0.0, 0.0, 0.0, 30)
    frames = []
    for k in range(40):
        drone.x = k * SHUFFLE_CELLS / 20  # two cycles
        frames.append(enemy_pose(drone, 0, 60, gait.step(drone.x, drone.y)))
    assert set(frames[1:]) == set(art.move)
    for _ in range(STILL_FRAMES):
        phase = gait.step(drone.x, drone.y)
    assert enemy_pose(drone, 0, 60, phase) == art.stand


def test_a_drone_just_hit_flashes_red_a_moment() -> None:
    from ok_doomer.client.animation import HIT_FLASH_SECONDS, flashing
    from ok_doomer.client.palette import BRICK, HIT_FLASH

    drone = Enemy(1, "drone", 0.0, 0.0, 0.0, 30, hurt_at=100)
    flash = round(HIT_FLASH_SECONDS * 60)
    assert not flashing(drone, 99, 60)
    assert all(flashing(drone, t, 60) for t in range(100, 100 + flash))
    assert not flashing(drone, 100 + flash, 60)
    assert not flashing(Enemy(2, "drone", 0.0, 0.0, 0.0, 30), 100, 60)  # never hit
    assert all(int(i) >> 4 == BRICK for i in HIT_FLASH)  # all of it red
    assert all(int(HIT_FLASH[i]) & 15 >= min(15, (i & 15) + 4) for i in range(256))  # brighter
