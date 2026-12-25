"""Stand-in staples (client/standin.py): yours, drawn from the gun's muzzle,
on the real line (from the eye, along the crosshair) within CONVERGE, stopped
as the server's are; your own server staples aren't drawn, others' are."""

import math
import random

from ok_doomer.client.local import LocalSession
from ok_doomer.client.render import Camera
from ok_doomer.client.sprites import STAPLE_NAMES
from ok_doomer.client.standin import CONVERGE, StandIns
from ok_doomer.client.viewmodel import muzzle
from ok_doomer.shared.building import arena_map_text
from ok_doomer.shared.config import SimConfig
from ok_doomer.shared.mapfile import parse_map
from ok_doomer.shared.player import PlayerState
from ok_doomer.shared.shots import Projectile
from ok_doomer.shared.weapons import STAPLE_GUN
from ok_doomer.shared.world import World

ROOM = "[walls]\n############\n#..........#\n#..........#\n############\n"
SPEED = 20.0


def _world() -> World:
    return World(parse_map(ROOM), "deathmatch", SimConfig(), random.Random(0))


def _launched(world: World, pitch: float = 0.0) -> tuple[StandIns, Camera]:
    cam = Camera(1.5, 1.5, 0.0, z=0.6, pitch=pitch)
    standins = StandIns()
    out = muzzle("staple_gun", pitch)
    assert out is not None
    standins.launch(world, 1, cam, out, STAPLE_GUN, 0)
    return standins, cam


def test_it_starts_at_the_muzzle() -> None:
    world = _world()
    standins, cam = _launched(world)
    forward, right, up = muzzle("staple_gun", 0.0)  # type: ignore[misc]
    (s,) = standins.flying
    x, y, z = s.drawn_at()
    assert math.isclose(x, cam.x + forward) and math.isclose(y, cam.y + right)
    assert math.isclose(z, cam.z + up)


def test_it_is_on_the_line_from_the_eye_once_it_has_flown_converge() -> None:
    world = _world()
    standins, cam = _launched(world)
    steps = 0
    while standins.flying[0].flown < CONVERGE:
        standins.fly(world, 1 / 60)
        steps += 1
    (s,) = standins.flying
    x, y, z = s.drawn_at()
    assert (y, z) == (cam.y, cam.z)  # on the crosshair's line, straight ahead
    assert x > cam.x + CONVERGE
    assert steps < 10  # about 0.075 s: a few frames


def test_it_stops_where_the_servers_would() -> None:
    world = _world()
    standins, _ = _launched(world)
    for _ in range(40):  # half a second: the far wall (x 11) is 9.5 cells off
        standins.fly(world, 1 / 60)
    assert standins.flying == []


def test_it_stops_at_a_player_in_the_way_not_at_you() -> None:
    world = _world()
    world.players[1] = PlayerState(1, "you", 1.5, 1.5, 0.0)
    world.players[2] = PlayerState(2, "bob", 4.0, 1.5, 0.0)
    standins, _ = _launched(world)
    for _ in range(10):
        standins.fly(world, 1 / 60)
    assert standins.flying == []  # stopped at bob, ~2 cells off


def test_your_own_server_staples_are_not_drawn_others_are() -> None:
    session = LocalSession(arena_map_text(), "ann", "deathmatch")
    world = session.mirror.world
    me = session.me()
    world.projectiles = [
        Projectile(1, "staple_gun", me, 11.0, 6.5, 0.6, 20.0, 0.0, 0.0, world.tick),
        Projectile(2, "staple_gun", me + 1, 11.0, 7.5, 0.6, 20.0, 0.0, 0.0, world.tick),
    ]
    drawn = [s for s in session.sprites() if s.name in STAPLE_NAMES]
    assert [round(s.y, 1) for s in drawn] == [7.5]  # only bob's


def test_a_staple_tumbles_end_over_end_as_it_flies() -> None:
    from ok_doomer.client.sprites import SPRITES, STAPLE_POSES, staple_name
    from ok_doomer.client.standin import TUMBLE_FRAME, staple_in_flight

    names = [staple_in_flight(0, 0, 0.6, 0.5, TUMBLE_FRAME * (k + 0.5)).name for k in range(9)]
    assert names == [staple_name(k) for k in range(9)]  # each pose in turn, round again
    assert names[0] == names[STAPLE_POSES]
    assert all(n in SPRITES for n in names)
    s = staple_in_flight(0, 0, 0.6, 0.5, 0.0)
    assert s.angle == 0.5 and s.z < 0.6  # facing its flight; its middle at the height given
    poses = [SPRITES[staple_name(k)].index[0] for k in range(STAPLE_POSES)]
    assert len({p.tobytes() for p in poses}) > STAPLE_POSES // 2  # they differ: it turns


def test_not_drawn_until_it_is_out_of_the_guns_kick() -> None:
    from ok_doomer.client.standin import SHOW_AFTER

    world = _world()
    standins, _ = _launched(world)
    assert standins.sprites() == []  # at the muzzle: close up it'd be huge
    while standins.flying[0].flown < SHOW_AFTER:
        standins.fly(world, 1 / 60)
    assert len(standins.sprites()) == 1
