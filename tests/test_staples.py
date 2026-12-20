"""The staple gun (shared/weapons.py, sim.py, projectiles.py, attacks.py):
ammo, staples in flight, what stops them, who they hurt; ammo pickups."""

import math

from ok_doomer.shared.attacks import resolve_attacks
from ok_doomer.shared.combat import respawn_due
from ok_doomer.shared.events import Event, Fired, Hurt, Refreshed, WeaponPickedUp
from ok_doomer.shared.mapfile import parse_map
from ok_doomer.shared.player import PlayerInput, PlayerState
from ok_doomer.shared.protocol import PROTOCOL_VERSION, Update, decode, encode
from ok_doomer.shared.rounding import DIGITS
from ok_doomer.shared.sim import PICKUP_RETURN_SECONDS, step
from ok_doomer.shared.snapshot import capture
from ok_doomer.shared.weapons import AMMO_MAX, STAPLE_GUN
from ok_doomer.shared.world import World, drain_events, new_world

NEAR = 10.0**-DIGITS  # what the simulation keeps (shared/rounding.py)

# A long room; a desk pod (cells 6-7, row 2, two units high) across the
# middle of the bottom row; a pillar at (10, 1).
ROOM = """\
[walls]
##############
#.........#..#
#.....dd.....#
##############

[floor]
00000000000000
00000000000000
00000022000000
00000000000000

[things]
dm_spawn 1.5 1.5 0
dm_spawn 12.5 1.5 0
dm_spawn 1.5 2.5 0
dm_spawn 12.5 2.5 0
"""
TICKS = 60


def _world(*players: tuple[int, float, float, float]) -> World:
    world = new_world(parse_map(ROOM), "deathmatch")
    for pid, x, y, angle in players:
        world.players[pid] = PlayerState(pid, f"p{pid}", x, y, angle)
    return world


def _gunned(world: World, pid: int, staples: int = 30) -> PlayerState:
    p = world.players[pid]
    p.weapons, p.weapon, p.ready_at, p.ammo = "staple_gun", "staple_gun", 0, {"staples": staples}
    return p


def _tick(world: World, inputs: dict[int, PlayerInput]) -> list[Event]:
    step(world, inputs)
    resolve_attacks(world)
    respawn_due(world)
    return drain_events(world)


def _fire(angle: float = 0.0, pitch: float = 0.0) -> PlayerInput:
    return PlayerInput(angle=angle, pitch=pitch, fire=True)


def test_each_shot_takes_a_staple_and_flies_from_the_eye() -> None:
    world = _world((1, 2.0, 1.5, 0.0))
    p = _gunned(world, 1)
    _tick(world, {1: _fire()})
    assert p.ammo["staples"] == 29
    (shot,) = world.projectiles
    assert shot.owner == 1 and shot.kind == "staple_gun"
    assert math.isclose(shot.z, 0.6)  # standing eye height
    assert shot.x > 2.0 + 0.25  # out past the shooter's body, already moving
    assert math.isclose(math.hypot(shot.vx, shot.vy), STAPLE_GUN.speed)


def test_looking_up_it_climbs() -> None:
    world = _world((1, 2.0, 1.5, 0.0))
    _gunned(world, 1)
    _tick(world, {1: _fire(pitch=0.3)})
    (shot,) = world.projectiles
    assert math.isclose(shot.vz, STAPLE_GUN.speed * math.sin(0.3), abs_tol=NEAR)


def test_a_staple_hurts_who_it_hits_not_who_fired_it() -> None:
    world = _world((1, 2.0, 1.5, 0.0), (2, 5.0, 1.5, math.pi))
    _gunned(world, 1)
    events: list[Event] = []
    for _ in range(20):
        events += _tick(world, {1: PlayerInput(angle=0.0, fire=not events)})
    hurts = [e for e in events if isinstance(e, Hurt)]
    assert [(h.player_id, h.amount, h.by) for h in hurts] == [(2, STAPLE_GUN.damage, 1)]
    assert world.projectiles == []  # used up on bob


def test_walls_stop_them() -> None:
    # Bob behind the pillar at (10, 1), ann firing at him from the west.
    world = _world((1, 8.0, 1.5, 0.0), (2, 11.5, 1.5, math.pi))
    _gunned(world, 1)
    events: list[Event] = []
    for i in range(30):
        events += _tick(world, {1: PlayerInput(angle=0.0, fire=i == 0)})
    assert not any(isinstance(e, Hurt) for e in events)
    assert world.projectiles == []


def test_over_a_desk_not_through_it() -> None:
    # The desk pod (top 0.25) between them on row 2.
    world = _world((1, 4.0, 2.5, 0.0), (2, 9.0, 2.5, math.pi))
    _gunned(world, 1)
    events: list[Event] = []
    for i in range(30):
        events += _tick(world, {1: PlayerInput(angle=0.0, fire=i == 0)})
    assert any(isinstance(e, Hurt) for e in events)  # at eye height: over it
    world = _world((1, 4.0, 2.5, 0.0), (2, 9.0, 2.5, math.pi))
    _gunned(world, 1).crouching = True  # crouched: the eye's at 0.35, over 0.25
    world.players[1].pitch = -0.07  # aimed a little down: into the desk, not the floor
    events = []
    for i in range(30):
        events += _tick(world, {1: PlayerInput(angle=0.0, pitch=-0.07, crouch=True, fire=i == 0)})
    assert not any(isinstance(e, Hurt) for e in events)


def test_a_staple_that_hits_nothing_is_gone_in_time() -> None:
    world = _world((1, 2.0, 1.5, 0.0))
    _gunned(world, 1)
    _tick(world, {1: _fire(pitch=0.0)})
    world.map = parse_map(ROOM.replace("#.........#..#", "#............#"))  # nothing in the way
    world.players[1].x = 1.2
    for _ in range(3 * TICKS):
        _tick(world, {})
    assert world.projectiles == []


def test_empty_it_will_not_fire_and_you_go_to_the_mop() -> None:
    world = _world((1, 2.0, 1.5, 0.0))
    p = _gunned(world, 1, staples=1)
    p.weapons = "mop,staple_gun"
    fired = []
    for _ in range(3 * TICKS):  # the shot, the gun's second's wait, the switch, a swing
        fired += [e for e in _tick(world, {1: _fire()}) if isinstance(e, Fired)]
    assert p.ammo["staples"] == 0
    assert [e.weapon for e in fired][0] == "staple_gun"
    assert p.weapon == "mop" and fired[-1].weapon == "mop"  # switched, then swinging


def test_picking_up_the_gun_brings_its_staples_and_boxes_add_more() -> None:
    room = ROOM.replace("dm_spawn 1.5 1.5 0", "dm_spawn 1.5 1.5 0\nstaple_gun 3.5 1.5 0")
    room = room.replace("dm_spawn 12.5 1.5 0", "dm_spawn 12.5 1.5 0\nstaples 5.5 1.5 0")
    world = new_world(parse_map(room), "deathmatch")
    p = world.players[1] = PlayerState(1, "ann", 2.6, 1.5, 0.0)
    events: list[Event] = []
    for _ in range(60):
        events += _tick(world, {1: PlayerInput(angle=0.0, forward=1.0)})
    assert any(isinstance(e, WeaponPickedUp) for e in events)
    added = [e for e in events if isinstance(e, Refreshed)]
    assert [(e.pickup, e.meter, e.amount) for e in added] == [("staples", "staples", 20)]
    assert p.ammo["staples"] == STAPLE_GUN.given + 20
    box = next(pk for pk in world.pickups if pk.type == "staples")
    assert box.taken  # an ammo box is taken (a weapon stays)
    p.x = 12.0  # out of reach, or she'd take it again as it came back
    for _ in range(round(PICKUP_RETURN_SECONDS * TICKS)):
        _tick(world, {})
    assert not box.taken  # deathmatch: it's back


def test_a_full_load_leaves_the_box() -> None:
    room = ROOM.replace("dm_spawn 1.5 1.5 0", "dm_spawn 1.5 1.5 0\nstaples 2.5 1.5 0")
    world = new_world(parse_map(room), "deathmatch")
    p = world.players[1] = PlayerState(1, "ann", 2.5, 1.5, 0.0)
    p.ammo = {"staples": AMMO_MAX["staples"]}
    _tick(world, {})
    assert not world.pickups[0].taken


def test_respawning_you_have_no_staples() -> None:
    world = _world((1, 2.0, 1.5, 0.0))
    p = _gunned(world, 1)
    p.respawn_at = world.tick
    _tick(world, {})
    assert p.ammo == {}


def test_staples_and_ammo_cross_the_wire() -> None:
    world = _world((1, 2.0, 1.5, 0.0))
    _gunned(world, 1)
    _tick(world, {1: _fire()})
    update = Update(1, capture(world), ())
    back = decode(encode(update))
    assert back == update and PROTOCOL_VERSION >= 7


def test_the_status_bar_shows_the_ammo_of_the_weapon_in_hand() -> None:
    import numpy as np

    from ok_doomer.client.statusbar import AMMO, DIGITS, StatusBar

    you = PlayerState(1, "ann", 2.5, 2.5, 0.0)
    plain, gunned = np.zeros((320, 32), np.uint8), np.zeros((320, 32), np.uint8)
    StatusBar().draw(plain, you, set())
    you.weapon, you.ammo = "staple_gun", {"staples": 30}
    StatusBar().draw(gunned, you, set())
    window = slice(*AMMO)
    assert not (plain[window] == DIGITS).any()  # nothing in hand: greyed
    assert (gunned[window] == DIGITS).any()  # 30, STAPLES


def test_the_crosshair_is_in_the_middle_of_the_view() -> None:
    import numpy as np

    from ok_doomer.client.hud import NAME_COLOUR, Hud

    you = PlayerState(1, "ann", 2.5, 2.5, 0.0)
    view = np.zeros((320, 168), np.uint8)  # the 3D view, over the status bar
    Hud().draw_status(view, you, None)
    tips = [(163, 84), (157, 84), (160, 87), (160, 81)]  # the arms' ends round (160, 84)
    assert all(view[t] == NAME_COLOUR for t in tips) and view[160, 84] != NAME_COLOUR
    dead = np.zeros((320, 168), np.uint8)
    Hud().draw_status(dead, you, 2.0)  # dead: KILLED BY across the middle, no cross
    assert not all(dead[t] == NAME_COLOUR for t in tips)


def test_staples_are_drawn_where_they_are_now() -> None:
    """Carried on from the last snapshot by the time since, not drawn where
    it was (client/network.py)."""
    from ok_doomer.client.local import LocalSession
    from ok_doomer.client.sprites import STAPLE_NAMES
    from ok_doomer.shared.building import arena_map_text
    from ok_doomer.shared.shots import Projectile

    session = LocalSession(arena_map_text(), "ann", "deathmatch")
    world = session.mirror.world
    world.projectiles = [Projectile(5, "staple_gun", 9, 11.0, 6.5, 0.6, 20.0, 0.0, 0.0, world.tick)]
    session._newest = (world.tick * world.config.dt, session._clock - 0.05)  # 50 ms ago
    (staple,) = [s for s in session.sprites() if s.name in STAPLE_NAMES]
    assert staple.x > 11.0 and staple.y == 6.5  # carried on east, along its flight


def test_looking_up_or_down_it_starts_on_the_line_you_look_along() -> None:
    """On the crosshair: from the eye along the way you look, not from the
    eye's height a step ahead (which flew parallel to it, just under)."""
    from ok_doomer.shared.projectiles import launch

    for pitch in (-0.3, 0.0, 0.25):
        x, y, z, vx, vy, vz = launch(2.0, 1.5, 0.6, 0.4, pitch, 20.0, 0.25)
        # The start, and the velocity, are both along the look's direction
        # (each to 4 places, shared/rounding.py: the start's 0.3 cells out,
        # so its slope is good to ~0.0003).
        dx, dy, dz = x - 2.0, y - 1.5, z - 0.6
        assert math.isclose(dz / math.hypot(dx, dy), math.tan(pitch), abs_tol=1e-3)
        assert math.isclose(vz / math.hypot(vx, vy), math.tan(pitch), abs_tol=1e-4)


def test_in_deathmatch_coffee_comes_back_too() -> None:
    room = ROOM.replace("dm_spawn 1.5 1.5 0", "dm_spawn 1.5 1.5 0\ncoffee_cup 2.5 1.5 0")
    world = new_world(parse_map(room), "deathmatch")
    p = world.players[1] = PlayerState(1, "ann", 2.5, 1.5, 0.0)
    _tick(world, {})
    cup = world.pickups[0]
    assert cup.taken and p.coffee == 5
    p.x = 12.0
    for _ in range(round(PICKUP_RETURN_SECONDS * TICKS)):
        _tick(world, {})
    assert not cup.taken


def test_what_can_be_hit_matches_the_pose_drawn() -> None:
    from ok_doomer.shared.projectiles import body_hit
    from ok_doomer.shared.shots import Projectile

    world = new_world(parse_map(ROOM), "deathmatch")
    bob = world.players[2] = PlayerState(2, "bob", 5.0, 1.5, 0.0)

    def hit_at(z: float) -> bool:
        return body_hit(world, Projectile(1, "staple_gun", 1, 5.0, 1.5, z, 0, 0, 0, 0)) is bob

    assert hit_at(0.6) and not hit_at(0.7)  # standing: 0.67 tall
    bob.crouching = True
    assert hit_at(0.48)  # the squatting head, above the 0.42 you crouch under things with
    assert not hit_at(0.6)
    bob.crouching, bob.on_ground = False, False
    assert not hit_at(0.02) and hit_at(0.1)  # in the air: the feet tucked up
