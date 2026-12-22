"""The Middle Manager (shared/enemies.py): the soldier brain (shared/
brains.py) and its thrown memos (shared/projectiles.py)."""

import math

from ok_doomer.shared.ai import think
from ok_doomer.shared.attacks import resolve_attacks
from ok_doomer.shared.brains import BRAINS, GOALS
from ok_doomer.shared.enemies import ENEMY_ATTACKS, MANAGER, MEMO, Enemy, wind_up_ticks
from ok_doomer.shared.events import Died, EnemyAttacked, Event, Hurt
from ok_doomer.shared.mapfile import parse_map
from ok_doomer.shared.player import PlayerState
from ok_doomer.shared.projectiles import throw
from ok_doomer.shared.shots import enemy_owner, thrower
from ok_doomer.shared.sim import step
from ok_doomer.shared.world import DROP_ON_BODY, World, drain_events, new_world

# A long hall, 22 cells by 5, a Manager in its east end facing west.
HALL = """\
[walls]
########################
#......................#
#......................#
#......................#
#......................#
#......................#
########################

[things]
coop_start 1.5 1.5 0
exit 1.5 5.5 0
manager 20.5 3.5 180
"""
RATE = 60


def _world(text: str = HALL) -> World:
    return new_world(parse_map(text), "coop")


def _player(world: World, x: float, y: float, pid: int = 1) -> PlayerState:
    world.players[pid] = PlayerState(pid, f"p{pid}", x, y, 0.0)
    return world.players[pid]


def _run(world: World, ticks: int) -> list[Event]:
    out: list[Event] = []
    for _ in range(ticks):
        step(world, {})
        resolve_attacks(world)
        think(world, world.events)
        out += drain_events(world)
    return out


def _manager(world: World) -> Enemy:
    return next(e for e in world.enemies if e.type == "manager")


def _gap(world: World, p: PlayerState) -> float:
    m = _manager(world)
    return math.hypot(p.x - m.x, p.y - m.y)


def test_it_is_a_soldier_that_throws_memos() -> None:
    assert MANAGER.brain == "soldier" and all(g in GOALS for g in BRAINS["soldier"])
    assert MANAGER.attacks == ("memo",) and ENEMY_ATTACKS["memo"].kind == "throw"
    assert MANAGER.too_close < MANAGER.keep_range < MEMO.start_within <= MANAGER.sight


def test_it_comes_to_its_range_and_no_nearer() -> None:
    world = _world()
    p = _player(world, 8.5, 3.5)  # 12 cells: in sight, out of its throw
    _run(world, 8 * RATE)
    assert MANAGER.keep_range - 0.5 < _gap(world, p) < MEMO.start_within + 0.5


def test_it_throws_memos_that_fly_and_hurt() -> None:
    world = _world()
    p = _player(world, 13.5, 3.5)  # 7 cells off: in range
    flown = []
    events: list[Event] = []
    for _ in range(4 * RATE):
        events += _run(world, 1)
        flown += [s for s in world.projectiles if s.kind == "memo"]
    m = _manager(world)
    starts = [e for e in events if isinstance(e, EnemyAttacked)]
    assert starts and starts[0].attack == "memo"
    assert flown and all(thrower(s) == m.id and s.owner == enemy_owner(m.id) for s in flown)
    hits = [e for e in events if isinstance(e, Hurt) and e.player_id == p.id]
    assert hits and all(h.amount == MEMO.damage and h.by == 0 for h in hits)
    # The first memo leaves its hand at the wind-up's end and flies at its speed.
    swing = Enemy(m.id, m.type, 0.0, 0.0, 0.0, 1, swing_at=starts[0].tick)
    first = min(flown, key=lambda s: s.born)
    assert first.born == starts[0].tick + wind_up_ticks(swing, MEMO, RATE)
    assert math.isclose(math.hypot(first.vx, first.vy, first.vz), MEMO.speed, rel_tol=1e-3)


def test_a_memo_flies_past_other_enemies_harmlessly() -> None:
    text = HALL.replace("manager 20.5 3.5 180", "manager 20.5 3.5 180\ndrone 16.5 3.5 0")
    world = _world(text)
    m = _manager(world)
    drone = next(e for e in world.enemies if e.type == "drone")
    health = drone.health
    throw(world, m, MEMO, 10.5, 3.5, m.z + 0.4)
    _run(world, RATE)
    assert drone.health == health and not world.projectiles  # stopped, unhurt


def test_too_close_it_backs_off_facing_you() -> None:
    world = _world()
    p = _player(world, 18.8, 3.5)  # 1.7 cells: too close
    m = _manager(world)
    m.angle = math.pi
    _run(world, round(MANAGER.reaction_seconds * RATE) + 12)
    before = _gap(world, p)
    _run(world, RATE // 2)
    assert _gap(world, p) > before + 0.3
    facing = math.atan2(p.y - m.y, p.x - m.x)
    assert abs((m.angle - facing + math.pi) % math.tau - math.pi) < 0.3


def test_cornered_it_throws_from_where_it_stands() -> None:
    text = HALL.replace("manager 20.5 3.5 180", "manager 22.6 3.5 180")  # its back to the wall
    world = _world(text)
    p = _player(world, 20.8, 3.5)
    events = _run(world, 4 * RATE)
    assert any(isinstance(e, EnemyAttacked) and e.attack == "memo" for e in events)
    assert p.health < 100


def test_after_a_throw_it_steps_aside() -> None:
    world = _world()
    p = _player(world, 13.5, 3.5)
    m = _manager(world)
    for _ in range(4 * RATE):
        _run(world, 1)
        if world.projectiles:
            break
    y = m.y
    _run(world, RATE // 3)
    assert abs(m.y - y) > 0.3  # across the line to you, not along it
    assert not p.dead


def test_killed_by_one_says_so() -> None:
    world = _world()
    p = _player(world, 13.5, 3.5)
    p.health = MEMO.damage
    events = _run(world, 4 * RATE)
    (died,) = [e for e in events if isinstance(e, Died)]
    assert died.by == 0 and died.by_name == "a Middle Manager" and p.frags == 0


def test_a_thrown_memo_and_its_thrower_cross_the_wire() -> None:
    from ok_doomer.shared.protocol import Update, decode, encode
    from ok_doomer.shared.snapshot import Snapshot, apply, capture

    world = _world()
    m = _manager(world)
    throw(world, m, MEMO, 10.5, 3.5, 0.4)
    update = decode(encode(Update(0, capture(world))))
    assert isinstance(update, Update) and isinstance(update.snapshot, Snapshot)
    fresh = _world()
    apply(fresh, update.snapshot)
    (memo,) = fresh.projectiles
    assert memo.kind == "memo" and thrower(memo) == m.id
    assert _manager(fresh).type == "manager"


def test_one_that_carries_a_pass_drops_it_where_it_falls() -> None:
    from ok_doomer.shared.combat import hurt_enemy
    from ok_doomer.shared.snapshot import apply, capture

    text = HALL.replace("manager 20.5 3.5 180", "manager 20.5 3.5 180   drops=pass_green")
    world = _world(text)
    m = _manager(world)
    (carried,) = [p for p in world.pickups if p.type == "pass_green"]
    assert carried.taken and world.drops == {m.id: carried.id}  # with it: out of sight
    m.x, m.y = 18.25, 2.75  # it's moved
    fresh = _world(text)
    hurt_enemy(world, m, MANAGER.health, by=1)
    assert not carried.taken and (carried.x, carried.y, carried.z) == (18.25, 2.75, DROP_ON_BODY)
    apply(fresh, capture(world))  # the client puts it by the body (not sent)
    (sent,) = [p for p in fresh.pickups if p.type == "pass_green"]
    assert (sent.x, sent.y, sent.taken) == (18.25, 2.75, False)
    _player(world, 17.6, 2.75)  # in reach of it
    _run(world, 2)
    assert "green" in world.passes and carried.taken


def test_nothing_is_carried_where_there_are_no_enemies() -> None:
    text = HALL.replace("manager 20.5 3.5 180", "manager 20.5 3.5 180   drops=pass_green")
    spawns = "".join(f"\ndm_spawn {x}.5 1.5 0" for x in range(2, 6))
    text = text.replace("coop_start 1.5 1.5 0", "coop_start 1.5 1.5 0" + spawns)
    world = new_world(parse_map(text), "deathmatch")
    assert not world.drops and not [p for p in world.pickups if p.type == "pass_green"]
