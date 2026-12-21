"""Weapons (shared/weapons.py, sim.py, attacks.py): picked up by walking over
them (they stay for others), switched by number key, fired while the button's
held once each cooldown; the mop hurts everyone in its reach and arc, at its
heights, not through walls."""

import math

import pytest

from ok_doomer.server.game import merge_inputs
from ok_doomer.shared.attacks import in_reach, resolve_attacks
from ok_doomer.shared.combat import respawn_due
from ok_doomer.shared.events import Fired, Hurt, WeaponPickedUp
from ok_doomer.shared.mapfile import parse_map
from ok_doomer.shared.player import PlayerInput, PlayerState
from ok_doomer.shared.protocol import Input
from ok_doomer.shared.sim import step
from ok_doomer.shared.weapons import FISTS, MOP, SWITCH_SECONDS, holding, in_slot
from ok_doomer.shared.world import World, drain_events, new_world

# A room with a pillar (cell 5, 3) in it; a mop on the floor.
ROOM = """\
[walls]
##########
#........#
#........#
#....#...#
#........#
##########

[things]
dm_spawn 1.5 1.5 0
dm_spawn 8.5 1.5 0
dm_spawn 1.5 4.5 0
dm_spawn 8.5 4.5 0
mop 2.5 2.5 0
"""
TICKS = 60  # a second


def _world(*players: tuple[int, float, float, float]) -> World:
    world = new_world(parse_map(ROOM), "deathmatch")
    for pid, x, y, angle in players:
        world.players[pid] = PlayerState(pid, f"p{pid}", x, y, angle)
    return world


def _armed(world: World, pid: int) -> PlayerState:
    p = world.players[pid]
    p.weapons, p.weapon, p.ready_at = "mop", "mop", 0
    return p


def _tick(world: World, inputs: dict[int, PlayerInput]) -> list[object]:
    step(world, inputs)
    resolve_attacks(world)
    respawn_due(world)
    return list(drain_events(world))


def _fire(angle: float = 0.0) -> PlayerInput:
    return PlayerInput(angle=angle, fire=True)


def test_walking_over_the_mop_picks_it_up_into_your_hand_and_it_stays() -> None:
    world = _world((1, 2.5, 3.6, 0.0), (2, 2.5, 1.4, 0.0))
    events = []
    for _ in range(21):
        events += _tick(world, {1: PlayerInput(angle=-math.pi / 2, forward=1.0)})
    ann = world.players[1]
    assert ann.weapons == "mop,fists" and ann.weapon == "mop"  # the mop first: key 1's better
    assert [e for e in events if isinstance(e, WeaponPickedUp)] == [
        WeaponPickedUp(ann.ready_at - round(SWITCH_SECONDS * TICKS), 1, "mop")
    ]
    (mop,) = world.pickups
    assert not mop.taken  # it stays: bob can have one too
    events = []
    for _ in range(20):
        events += _tick(world, {2: PlayerInput(angle=math.pi / 2, forward=1.0)})
    assert world.players[2].weapons == "mop,fists"
    assert sum(isinstance(e, WeaponPickedUp) for e in events) == 1  # ann didn't take it twice


def test_you_spawn_with_your_fists_in_hand_and_punch() -> None:
    world = _world((1, 2.0, 1.5, 0.0), (2, 2.6, 1.5, 0.0))
    world.pickups.clear()
    assert (world.players[1].weapons, world.players[1].weapon) == ("fists", "fists")
    events = _tick(world, {1: _fire()})
    assert [e for e in events if isinstance(e, Fired)] == [Fired(0, 1, "fists")]
    assert [(e.player_id, e.amount) for e in events if isinstance(e, Hurt)] == [(2, FISTS.damage)]


def test_fists_are_short_and_narrow() -> None:
    world = _world((1, 2.0, 1.5, 0.0), (2, 2.95, 1.5, 0.0), (3, 2.2, 2.1, 0.0))
    world.pickups.clear()
    events = _tick(world, {1: _fire()})  # 2 out of reach (the mop's), 3 off to the side
    assert any(isinstance(e, Fired) for e in events)
    assert not any(isinstance(e, Hurt) for e in events)
    _armed(world, 1)  # the mop reaches both
    for _ in range(TICKS):
        events = _tick(world, {1: _fire()})
        if any(isinstance(e, Hurt) for e in events):
            break
    assert sorted(e.player_id for e in events if isinstance(e, Hurt)) == [2, 3]


def test_key_1_takes_the_mop_then_your_fists_and_back() -> None:
    assert holding("fists", "mop") == "mop,fists" == holding("mop", "fists")
    assert in_slot("mop,fists", 1) == "mop"  # the better first
    assert in_slot("mop,fists", 1, "staple_gun") == "mop"
    assert in_slot("mop,fists", 1, "mop") == "fists"  # pressed again: the other
    assert in_slot("mop,fists", 1, "fists") == "mop"
    assert in_slot("fists", 1, "fists") == "fists"
    assert in_slot("fists", 2) is None


def test_holding_key_1_switches_once_press_it_again_to_switch_back() -> None:
    world = _world((1, 2.0, 1.5, 0.0))
    world.pickups.clear()
    p = world.players[1]
    p.weapons, p.weapon = "mop,fists", "mop"
    for _ in range(5):  # held: once, not mop, fists, mop... a tick
        _tick(world, {1: PlayerInput(weapon=1)})
    assert p.weapon == "fists"
    _tick(world, {1: PlayerInput()})  # let go
    _tick(world, {1: PlayerInput(weapon=1)})  # and press again
    assert p.weapon == "mop"


def test_out_of_staples_you_fall_back_to_the_mop_else_your_fists() -> None:
    world = _world((1, 2.0, 1.5, 0.0))
    world.pickups.clear()
    p = world.players[1]
    for weapons, expected in (("staple_gun,fists", "fists"), ("mop,staple_gun,fists", "mop")):
        p.weapons, p.weapon, p.ammo, p.ready_at = weapons, "staple_gun", {"staples": 0}, 0
        _tick(world, {1: _fire()})
        assert p.weapon == expected


def test_two_weapons_of_one_rank_can_t_share_a_key() -> None:
    from ok_doomer.shared.weapons import WeaponType, register_weapon

    with pytest.raises(ValueError, match="rank"):
        register_weapon(WeaponType("knuckles", "melee", slot=1, damage=1, cooldown=1.0))


def test_a_new_weapon_takes_a_moment_to_be_ready() -> None:
    world = _world((1, 2.0, 1.5, 0.0), (2, 2.6, 1.5, 0.0))
    world.pickups.clear()
    p = world.players[1]
    p.weapons = "mop"
    fired_at = []
    for _ in range(40):
        before = world.tick
        events = _tick(world, {1: PlayerInput(angle=0.0, weapon=1, fire=True)})
        fired_at += [before for e in events if isinstance(e, Fired)]
    assert fired_at[0] == round(SWITCH_SECONDS * TICKS)  # the switch, then the swing


def test_holding_fire_swings_once_each_cooldown() -> None:
    world = _world((1, 2.0, 1.5, 0.0))
    world.pickups.clear()
    _armed(world, 1)
    swings = []
    for _ in range(2 * TICKS):
        before = world.tick
        swings += [before for e in _tick(world, {1: _fire()}) if isinstance(e, Fired)]
    gap = round(MOP.cooldown * TICKS)
    assert swings == [0, gap, 2 * gap, 3 * gap]


def test_the_mop_hurts_whoever_it_reaches() -> None:
    world = _world((1, 2.0, 1.5, 0.0), (2, 2.9, 1.5, math.pi))
    world.pickups.clear()
    _armed(world, 1)
    events = _tick(world, {1: _fire()})
    hurts = [e for e in events if isinstance(e, Hurt)]
    assert [(h.player_id, h.amount, h.by) for h in hurts] == [(2, MOP.damage, 1)]
    assert world.players[2].health == 100 - MOP.damage


def test_enough_swings_and_they_are_down() -> None:
    world = _world((1, 2.0, 1.5, 0.0), (2, 2.9, 1.5, math.pi))
    world.pickups.clear()
    _armed(world, 1)
    swings = math.ceil(world.players[2].health / MOP.damage)  # seven, at 15
    hits = 0
    for _ in range((swings + 1) * round(MOP.cooldown * TICKS)):
        events = _tick(world, {1: _fire()})
        hits += sum(1 for e in events if isinstance(e, Hurt) and e.player_id == 2)
        if world.players[2].dead:
            break
    assert world.players[2].dead and world.players[1].frags == 1
    assert hits == swings


@pytest.mark.parametrize(
    ("where", "hit"),
    [
        ((3.0, 1.5), True),  # 1 in front: within reach of their body's edge
        ((3.2, 1.5), False),  # too far
        ((2.6, 2.0), True),  # off to the side, inside the arc
        ((2.1, 2.5), False),  # beside you, well outside the arc
        ((1.4, 1.5), False),  # behind you
    ],
)
def test_reach_and_arc(where: tuple[float, float], hit: bool) -> None:
    world = _world((1, 2.0, 1.5, 0.0), (2, *where, 0.0))
    reached = in_reach(world, world.players[1], MOP.reach, MOP.arc, (0.05, 0.6))
    assert (world.players[2] in reached) == hit


def test_not_through_a_wall() -> None:
    # Ann west of the pillar (cell 5, 3), facing east; bob east of it.
    world = _world((1, 4.7, 3.5, 0.0), (2, 6.3, 3.5, math.pi))
    assert in_reach(world, world.players[1], 5.0, MOP.arc, (0.05, 0.6)) == []
    world.players[1].y = 2.5  # the same, a row up: nothing between
    world.players[2].y = 2.5
    assert in_reach(world, world.players[1], 5.0, MOP.arc, (0.05, 0.6)) == [world.players[2]]


def test_not_someone_above_the_swing() -> None:
    world = _world((1, 2.0, 1.5, 0.0), (2, 2.9, 1.5, math.pi))
    world.players[2].z = 0.7  # up on something, their feet above the swing
    assert in_reach(world, world.players[1], MOP.reach, MOP.arc, (0.05, 0.6)) == []


def test_the_dead_are_not_hit_and_do_not_swing() -> None:
    world = _world((1, 2.0, 1.5, 0.0), (2, 2.9, 1.5, math.pi))
    world.pickups.clear()
    _armed(world, 1)
    _armed(world, 2).respawn_at = 999
    events = _tick(world, {1: _fire(), 2: _fire(math.pi)})
    assert [e.player_id for e in events if isinstance(e, Fired)] == [1]
    assert not any(isinstance(e, Hurt) for e in events)


def test_respawning_you_have_only_your_fists() -> None:
    world = _world((1, 2.0, 1.5, 0.0))
    world.pickups.clear()
    p = _armed(world, 1)
    world.dispensers = []
    p.respawn_at = world.tick
    _tick(world, {})
    assert (p.weapons, p.weapon, p.dead) == ("fists", "fists", False)


def test_deathmatch_respawn_refills_the_dispensers_for_you() -> None:
    room = ROOM.replace("mop 2.5 2.5 0", "water_cooler 4.5 1.5 0")
    world = new_world(parse_map(room), "deathmatch")
    world.players[1] = PlayerState(1, "ann", 2.0, 1.5, 0.0)
    world.players[2] = PlayerState(2, "bob", 8.0, 1.5, 0.0)
    (cooler,) = world.dispensers
    cooler.used = {1: 25, 2: 25}
    world.players[1].respawn_at = world.tick
    _tick(world, {})
    assert cooler.used == {2: 25}


def test_a_fire_or_weapon_tap_survives_merged_inputs() -> None:
    tap, after = Input(1, PlayerInput(fire=True, weapon=1)), Input(2, PlayerInput())
    merged = merge_inputs(tap, after).input
    assert merged.fire and merged.weapon == 1


def test_held_weapons_in_slot_order() -> None:
    assert holding("", "mop") == "mop"
    assert holding("mop", "mop") == "mop"
    assert in_slot("mop", 1) == "mop" and in_slot("mop", 2) is None


def test_in_the_arena_through_the_server_pick_up_the_mop_and_hit_someone() -> None:
    """The whole slice, as the game runs it: the server's tick (step, then
    what the swing hit), the events in each player's update."""
    from ok_doomer.server.config import ServerConfig
    from ok_doomer.server.game import GameServer
    from ok_doomer.shared.protocol import PROTOCOL_VERSION, Hello, Update, Welcome

    server = GameServer(ServerConfig(mode="deathmatch"))
    ids = []
    for name in ("ann", "bob"):
        welcome = server.join(Hello(PROTOCOL_VERSION, name))
        assert isinstance(welcome, Welcome)
        ids.append(welcome.player_id)
    ann, bob = (server.world.players[i] for i in ids)
    (mop,) = [p for p in server.world.pickups if p.type == "mop"]
    ann.x, ann.y = mop.x - 0.6, mop.y  # beside the mop, bob just past it
    bob.x, bob.y = mop.x + 0.3, mop.y
    seen: list[object] = []
    seq = 0

    def tick(inp: PlayerInput) -> None:
        nonlocal seq
        seq += 1
        server.receive(ids[0], Input(seq, inp))
        for message in server.tick()[ids[0]]:
            if isinstance(message, Update):
                seen.extend(message.events)

    while "mop" not in ann.weapons and seq < 30:
        tick(PlayerInput(angle=0.0, forward=1.0))
    assert ann.weapon == "mop"
    for _ in range(40):  # it gets ready, then the swing
        tick(PlayerInput(angle=0.0, fire=True))
    assert any(isinstance(e, WeaponPickedUp) and e.player_id == ann.id for e in seen)
    hurts = [e for e in seen if isinstance(e, Hurt)]
    assert hurts and hurts[0].player_id == bob.id and hurts[0].by == ann.id
    assert bob.health < 100
