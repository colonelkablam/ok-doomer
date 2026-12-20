"""Deltas: what changed from one snapshot to the next. patch(old, delta(old,
new)) is new, exactly, over a run that changes everything; a client fed a
keyframe then deltas has the world a client fed whole snapshots has; and
nothing changing sends (next to) nothing (docs/DESIGN.md, Networking,
"Sending less")."""

import dataclasses
import random
from collections.abc import Callable

import pytest

from ok_doomer.client.local import LocalLink, LocalSession
from ok_doomer.client.network import OUT_OF_STEP
from ok_doomer.server.config import ServerConfig
from ok_doomer.server.game import GameServer
from ok_doomer.shared.doors import LIFT
from ok_doomer.shared.mapfile import parse_map
from ok_doomer.shared.mirror import WorldMirror
from ok_doomer.shared.player import PlayerInput
from ok_doomer.shared.protocol import (
    PROTOCOL_VERSION,
    Encoder,
    Hello,
    NewFloor,
    ProtocolError,
    Update,
    Welcome,
    decode,
    encode,
)
from ok_doomer.shared.shots import Projectile
from ok_doomer.shared.sim import RIDE_SECONDS, step
from ok_doomer.shared.snapshot import (
    Delta,
    Rows,
    Snapshot,
    SnapshotMismatch,
    apply,
    capture,
    delta,
    patch,
)
from ok_doomer.shared.spawn import spawn_player
from ok_doomer.shared.world import World, new_world
from tests.test_snapshot import OFFICE, _inputs, _played_world, _state, _use_at


def _wire(d: Delta) -> Delta:
    """A delta through JSON and back, as a client gets it."""
    update = decode(encode(Update(0, d)))
    assert isinstance(update, Update) and isinstance(update.snapshot, Delta)
    return update.snapshot


def _wired(d: Delta, through: list[bool]) -> Delta:
    """`_wire`, where it can be: the run's use of a wall switch stands player
    1 inside the wall (from the switch's far side), where the floor is
    `inf` (a full wall) and so is their z, which JSON can't carry. Real play
    can't get into a wall; the run's for coverage of what changes."""
    try:
        wired = _wire(d)
    except ValueError:
        through.append(False)
        return d
    assert wired == d
    through.append(True)
    return wired


def _play_everything(world: World, after: Callable[[], None]) -> None:
    """The snapshot tests' run: wandering, the lift arriving, every switch,
    dispenser, cubicle door and door used, every pickup walked over."""
    lift = next(d for d in world.doors if d.kind == LIFT)
    lift.arrive_in = 1.0
    rng = random.Random(4)
    for t in range(300):
        step(world, _inputs(rng, [1, 2, 3], t))
        after()
    targets = [(s.x, s.y) for s in world.switches] + [(d.x, d.y) for d in world.dispensers]
    targets += [d.centre() for d in world.cubicle_doors] + [(d.x, d.y) for d in world.doors]
    world.players[1].health = 50
    for x, y in targets:
        _use_at(world, x, y, after)
    for pickup in world.pickups:
        world.players[1].x, world.players[1].y = pickup.x, pickup.y
        step(world, {})
        after()
    for _ in range(60):
        step(world, {})
        after()


def test_patching_each_delta_gives_each_snapshot_exactly() -> None:
    world = _played_world()
    held = capture(world)  # the client's, as patched
    through: list[bool] = []

    def check() -> None:
        nonlocal held
        new = capture(world)
        held = patch(held, _wired(delta(held, new), through))
        assert held == new

    _play_everything(world, check)
    assert len(through) > 400 and through.count(True) > 0.9 * len(through)


def test_a_keyframe_then_deltas_makes_the_same_world_as_whole_snapshots() -> None:
    world = _played_world()
    by_snapshots = new_world(parse_map(OFFICE), "coop")
    by_deltas = new_world(parse_map(OFFICE), "coop")
    held = capture(world)
    apply(by_snapshots, held)
    apply(by_deltas, held)

    def check() -> None:
        nonlocal held
        new = capture(world)
        apply(by_snapshots, new)
        held = patch(held, _wired(delta(held, new), []))
        apply(by_deltas, held)
        assert _state(by_deltas) == _state(by_snapshots)

    _play_everything(world, check)
    assert _state(by_deltas) == _state(world)
    # ...and plays on the same as the server's (what prediction relies on).
    rng_a, rng_b = random.Random(5), random.Random(5)
    for t in range(120):
        step(world, _inputs(rng_a, [1, 2, 3], t))
        step(by_deltas, _inputs(rng_b, [1, 2, 3], t))
    assert capture(by_deltas) == capture(world)


def test_nothing_changing_sends_next_to_nothing() -> None:
    snap = capture(_played_world())
    d = delta(snap, dataclasses.replace(snap, tick=snap.tick + 1))
    assert d == Delta(snap.tick, snap.tick + 1)
    assert encode(Update(7, d)) == (
        b'{"type":"update","ack":7,"delta":{"base":%d,"tick":%d},"events":[]}\n'
        % (snap.tick, snap.tick + 1)
    )


def test_a_moving_player_sends_only_what_moved() -> None:
    world = new_world(parse_map(OFFICE), "coop")
    spawn_player(world, 1, "ann")
    spawn_player(world, 2, "bob")
    before = capture(world)
    world.players[2].x += 0.25
    world.players[2].angle = 1.0
    d = delta(before, capture(world))
    assert d.players is not None and d.players.changed == ((2, 2, world.players[2].x, 4, 1.0),)
    assert (d.doors, d.enemies, d.pickups) == (None, None, None)


def test_rows_come_and_go_by_id() -> None:
    world = _played_world()
    world.projectiles = [Projectile(7, "staple_gun", 2, 3.5, 2.25, 0.6, 20.0, 0.0, 0.5, 40)]
    before = capture(world)
    del world.players[2]
    spawn_player(world, 9, "new")
    world.projectiles = [Projectile(8, "staple_gun", 1, 4.5, 2.25, 0.6, 20.0, 0.0, 0.5, 41)]
    after = capture(world)
    d = delta(before, after)
    assert d.players is not None and d.players.gone == (2,) and d.players.added[0][0] == 9
    assert d.projectiles == Rows(added=after.projectiles, gone=(7,))
    assert patch(before, _wire(d)) == after


def test_a_new_order_is_sent_when_it_isnt_the_natural_one() -> None:
    world = _played_world()
    before = capture(world)
    world.enemies.reverse()
    after = capture(world)
    d = delta(before, after)
    assert d.enemies is not None and d.enemies.order == tuple(r[0] for r in after.enemies)
    assert patch(before, _wire(d)) == after
    assert delta(after, after).enemies is None


BAD_DELTAS = {
    "another base": lambda s: Delta(s.tick - 1, s.tick + 1),
    "a door that isn't there": lambda s: Delta(s.tick, s.tick, doors=Rows(((999, 0, 1.0),))),
    "a field that isn't there": lambda s: Delta(s.tick, s.tick, doors=Rows(((0, 99, 1.0),))),
    "a field numbered by a bool": lambda s: Delta(s.tick, s.tick, doors=Rows(((0, True, 1.0),))),
    "an odd edit": lambda s: Delta(s.tick, s.tick, doors=Rows(((0, 0),))),
    "doors coming": lambda s: Delta(s.tick, s.tick, doors=Rows(added=(s.doors[0],))),
    "an unknown player going": lambda s: Delta(s.tick, s.tick, players=Rows(gone=(99,))),
    "an unknown player changing": lambda s: Delta(s.tick, s.tick, players=Rows(((99, 2, 1.0),))),
    "a player added twice": lambda s: Delta(s.tick, s.tick, players=Rows(added=(s.players[0],))),
    "an order of other ids": lambda s: Delta(s.tick, s.tick, players=Rows(order=(1, 2, 99))),
}


@pytest.mark.parametrize("name", sorted(BAD_DELTAS))
def test_a_delta_that_doesnt_fit_is_refused(name: str) -> None:
    snap = capture(_played_world())
    with pytest.raises(SnapshotMismatch):
        patch(snap, BAD_DELTAS[name](snap))


BAD_UPDATES = {
    "both": b'{"type":"update","ack":0,"delta":{"base":1,"tick":2},"snapshot":{},"events":[]}',
    "neither": b'{"type":"update","ack":0,"events":[]}',
    "no base": b'{"type":"update","ack":0,"delta":{"tick":2},"events":[]}',
    "unknown part": b'{"type":"update","ack":0,"delta":{"base":1,"tick":2,"x":1},"events":[]}',
    "unknown rows part": (
        b'{"type":"update","ack":0,"delta":{"base":1,"tick":2,"doors":{"x":[]}},"events":[]}'
    ),
    "an edit without a value": (
        b'{"type":"update","ack":0,"delta":{"base":1,"tick":2,"doors":{"changed":[[0,1]]}},'
        b'"events":[]}'
    ),
    "a field numbered by a float": (
        b'{"type":"update","ack":0,"delta":{"base":1,"tick":2,"doors":{"changed":[[0,1.5,2]]}},'
        b'"events":[]}'
    ),
    "a NaN": (b'{"type":"update","ack":0,"delta":{"base":1,"tick":2,"ride":NaN},"events":[]}'),
    "gone not ids": (
        b'{"type":"update","ack":0,"delta":{"base":1,"tick":2,"players":{"gone":["a"]}},'
        b'"events":[]}'
    ),
}


@pytest.mark.parametrize("name", sorted(BAD_UPDATES))
def test_a_malformed_delta_is_a_protocol_error(name: str) -> None:
    with pytest.raises(ProtocolError):
        decode(BAD_UPDATES[name] + b"\n")


# -- the server and the client ----------------------------------------------


def _join(server: GameServer, name: str) -> int:
    welcome = server.join(Hello(PROTOCOL_VERSION, name))
    assert isinstance(welcome, Welcome)
    return welcome.player_id


def test_a_newcomer_gets_the_world_whole_and_everyone_else_a_delta() -> None:
    server = GameServer(ServerConfig(mode="coop"), map_text=OFFICE)
    ann = _join(server, "ann")
    first = server.tick()[ann][0]
    assert isinstance(first, Update) and isinstance(first.snapshot, Snapshot)
    second = server.tick()[ann][0]
    assert isinstance(second, Update) and isinstance(second.snapshot, Delta)
    bob = _join(server, "bob")
    out = server.tick()
    for_ann, for_bob = out[ann][0], out[bob][0]
    assert isinstance(for_ann, Update) and isinstance(for_ann.snapshot, Delta)
    assert isinstance(for_bob, Update) and isinstance(for_bob.snapshot, Snapshot)
    encoder = Encoder()  # both kinds in one tick, each encoded once, each right
    for _ in range(2):
        assert encoder.encode(for_ann) == encode(for_ann)
        assert encoder.encode(for_bob) == encode(for_bob)


def test_the_join_update_is_followed_by_a_whole_one() -> None:
    """Single player's first update is taken between ticks (update_for):
    the next tick's delta is against a snapshot from before they joined,
    so they get that tick whole too."""
    server = GameServer(ServerConfig(mode="coop"), map_text=OFFICE)
    _join(server, "ann")
    server.tick()
    bob = _join(server, "bob")
    server.update_for(bob)
    update = server.tick()[bob][0]
    assert isinstance(update, Update) and isinstance(update.snapshot, Snapshot)


def test_a_mirror_keeps_in_step_up_a_floor() -> None:
    server = GameServer(ServerConfig(storey="G"))
    welcome = server.join(Hello(PROTOCOL_VERSION, "ann"))
    assert isinstance(welcome, Welcome)
    mirror = WorldMirror.from_welcome(welcome)
    for _ in range(3):
        for m in server.tick()[1]:
            mirror.handle(decode(encode(m)))
    server.world.ride = RIDE_SECONDS - server.world.config.dt / 2
    out = server.tick()[1]
    assert [type(m) for m in out] == [NewFloor, Update]
    for m in out:
        mirror.handle(decode(encode(m)))
    for _ in range(3):
        for m in server.tick()[1]:
            mirror.handle(decode(encode(m)))
    assert mirror.floors == 2 and capture(mirror.world) == capture(server.world)


def test_a_mirror_refuses_a_delta_it_cant_patch() -> None:
    server = GameServer(ServerConfig(mode="coop"), map_text=OFFICE)
    welcome = server.join(Hello(PROTOCOL_VERSION, "ann"))
    assert isinstance(welcome, Welcome)
    mirror = WorldMirror.from_welcome(welcome)
    with pytest.raises(ProtocolError, match="before any snapshot"):
        mirror.handle(Update(0, Delta(0, 1)))
    mirror.handle(server.tick()[1][0])
    with pytest.raises(ProtocolError, match="doesn't fit"):
        mirror.handle(Update(0, Delta(999, 1000)))


def test_a_game_out_of_step_ends_saying_so() -> None:
    session = LocalSession(OFFICE, "ann")
    session.update(1 / 60, PlayerInput())
    assert session.ended() is None
    link = session.connection
    assert isinstance(link, LocalLink)
    link._out.append(Update(0, Delta(999, 1000)))  # as if from the server
    session.update(1 / 60, PlayerInput())
    assert session.ended() == OUT_OF_STEP
