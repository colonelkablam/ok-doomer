"""What the simulation sends is rounded where it's worked out
(shared/rounding.py): players' positions after each move, on the server
and in prediction alike; staples, doors and the lift; so it all goes short
on the wire. What
that mustn't do: let rounding put someone a hair inside what stopped them,
and so let them walk on through it (collision lets a box that's already
inside something walk out, for one spawned there)."""

import math
import random

from ok_doomer.server import bench
from ok_doomer.shared.building import floor_map_path
from ok_doomer.shared.collision import Obstacle, obstacles_in_the_way
from ok_doomer.shared.mapfile import parse_map
from ok_doomer.shared.player import PlayerInput, PlayerState
from ok_doomer.shared.rounding import DIGITS
from ok_doomer.shared.sim import all_obstacles, enemy_bodies, step
from ok_doomer.shared.snapshot import BY_ID, DRAWN_DIGITS, POSITIONAL, Snapshot, capture
from ok_doomer.shared.spawn import spawn_player
from ok_doomer.shared.world import World, new_world
from tests.test_delta import _play_everything
from tests.test_snapshot import _played_world

NEAR = 10.0**-DIGITS


def _deep_inside(world: World, p: PlayerState) -> list[Obstacle]:
    """What the player's box is inside by more than a rounding step, on both
    axes (touching, or a rounding's hair in, is allowed)."""
    move = world.config.movement
    stopping = obstacles_in_the_way(
        all_obstacles(world) + enemy_bodies(world), p.z, move.step_height
    )
    r = move.radius
    return [
        ob
        for ob in stopping
        if abs(p.x - ob.x) < r + ob.half_x - NEAR and abs(p.y - ob.y) < r + ob.half_y - NEAR
    ]


def test_walking_into_drones_and_furniture_never_gets_you_inside() -> None:
    world = new_world(parse_map(floor_map_path("G").read_text()), "coop", seed=1)
    rng = random.Random(7)
    for e in world.enemies:  # off the cell middles: contact points with every digit
        e.x += rng.uniform(-0.05, 0.05)
        e.y += rng.uniform(-0.05, 0.05)
    p = spawn_player(world, 1, "ann")
    r = world.config.movement.radius
    targets = enemy_bodies(world) + [
        ob for ob in all_obstacles(world) if ob.top > world.config.movement.step_height
    ]
    tried = 0
    for _ in range(600):
        ob = rng.choice(targets)
        side = rng.uniform(0, math.tau)
        gap = rng.uniform(0.01, 0.2)
        p.x = ob.x + math.cos(side) * (ob.half_x + r + gap) * 1.42
        p.y = ob.y + math.sin(side) * (ob.half_y + r + gap) * 1.42
        p.z, p.z_velocity, p.on_ground = 0.0, 0.0, True
        corners = [(p.x + sx * r, p.y + sy * r) for sx in (-1, 1) for sy in (-1, 1)]
        if any(world.map.is_solid(math.floor(x), math.floor(y)) for x, y in corners):
            continue  # (half in a wall: nowhere a player can be)
        if _deep_inside(world, p):
            continue
        tried += 1
        toward = math.atan2(ob.y - p.y, ob.x - p.x) + rng.uniform(-0.7, 0.7)
        for t in range(30):  # into it, sliding along it, wobbling
            angle = (toward + 0.3 * math.sin(t * 0.7)) % math.tau
            step(
                world,
                {1: PlayerInput(forward=1.0, strafe=rng.choice((-1.0, 0.0, 1.0)), angle=angle)},
            )
            assert not _deep_inside(world, p), f"inside {ob} at ({p.x}, {p.y})"
    assert tried > 200


def test_positions_and_view_are_rounded_after_a_move() -> None:
    world = new_world(parse_map(floor_map_path("G").read_text()), "coop")
    p = spawn_player(world, 1, "ann")
    step(
        world,
        {1: PlayerInput(forward=1.0, strafe=0.3, angle=0.123456789, pitch=0.2222222, jump=True)},
    )
    for value, digits in (
        (p.x, DIGITS),
        (p.y, DIGITS),
        (p.z, DIGITS),
        (p.z_velocity, DIGITS),
        (p.angle, DIGITS),
        (p.pitch, DIGITS),
    ):
        assert value == round(value, digits) and len(repr(value)) <= digits + 4


def test_an_angle_just_short_of_a_turn_is_none() -> None:
    world = new_world(parse_map(floor_map_path("G").read_text()), "coop")
    p = spawn_player(world, 1, "ann")
    step(world, {1: PlayerInput(angle=math.tau - 1e-6)})
    assert p.angle == 0.0  # not 6.2832, past a full turn


def _long_floats(snap: Snapshot) -> list[tuple[str, int, float]]:
    """Each float in a snapshot with more places than it's kept to: the
    simulation's to DIGITS (shared/rounding.py), enemies' on the wire to
    DRAWN_DIGITS (clients only draw them)."""
    out = []
    for section in (*POSITIONAL, *BY_ID):
        places = DRAWN_DIGITS if section == "enemies" else DIGITS
        for row in getattr(snap, section):
            out += [
                (section, i, v)
                for i, v in enumerate(row)
                if isinstance(v, float) and math.isfinite(v) and v != round(v, places)
            ]
    if snap.ride != round(snap.ride, DIGITS):
        out.append(("ride", 0, snap.ride))
    return out


def test_everything_sent_is_short() -> None:
    """Over the run that uses every door, switch and dispenser (the lift
    arriving), then a fight (staples flying, Drones chasing and swinging,
    doors opening for them), and a lift ride: nothing goes long. A float
    added to the state later, not rounded, fails here."""
    world = _played_world()
    _play_everything(world, lambda: _check(world))
    fight = bench._world(12)
    last = capture(fight)
    for _ in range(600):
        last, _, _ = bench._tick(fight, last)
        assert not _long_floats(last)
    ride = _played_world()
    ride.ride = 0.0  # the lift departing: the cars climb
    for _ in range(100):
        step(ride, {})
        _check(ride)
    assert 0.0 < ride.ride < 2.0 and any(d.car_floor % 1 for d in ride.doors)


def _check(world: World) -> None:
    long = _long_floats(capture(world))
    assert not long, long
