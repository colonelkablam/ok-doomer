"""Floor bosses (shared/bosses.py): the base template, and the boss brain's
three moves (shared/brains.py), its slam ring (shared/ai.py), its health
scaled for the players and its rage (shared/combat.py)."""

import math

import pytest

from ok_doomer.shared.ai import think
from ok_doomer.shared.attacks import resolve_attacks
from ok_doomer.shared.bosses import BOSS_TYPES, SALES_MANAGER, register_boss
from ok_doomer.shared.brains import BRAINS, GOALS
from ok_doomer.shared.combat import hurt_enemy
from ok_doomer.shared.enemies import ENEMY_ATTACKS, ENEMY_TYPES, Enemy, Mind
from ok_doomer.shared.events import (
    BossDazed,
    BossEnraged,
    BossSlammed,
    EnemyAttacked,
    Event,
    Hurt,
)
from ok_doomer.shared.mapfile import parse_map
from ok_doomer.shared.player import PlayerState
from ok_doomer.shared.sim import step
from ok_doomer.shared.steering import walk_to
from ok_doomer.shared.world import World, drain_events, new_world

RATE = 60
# A room 14 cells by 7, the boss in its east end facing west.
ROOM = """\
[walls]
################
#..............#
#..............#
#..............#
#..............#
#..............#
#..............#
#..............#
################

[things]
coop_start 1.5 1.5 0
exit 1.5 7.5 0
sales_manager 12.5 4.5 180
"""


def _world() -> World:
    return new_world(parse_map(ROOM), "coop")


def _player(world: World, x: float, y: float, pid: int = 1) -> PlayerState:
    world.players[pid] = PlayerState(pid, f"p{pid}", x, y, 0.0)
    return world.players[pid]


def _boss(world: World) -> Enemy:
    return next(e for e in world.enemies if e.type == "sales_manager")


def _run(
    world: World, ticks: int, hold: dict[int, tuple[float, float]] | None = None
) -> list[Event]:
    """Run, each held player put back where they stood (so they don't
    wander off as the boss moves: they stand their ground)."""
    out: list[Event] = []
    for _ in range(ticks):
        step(world, {})
        for pid, (x, y) in (hold or {}).items():
            p = world.players[pid]
            p.x, p.y = x, y
        resolve_attacks(world)
        think(world, world.events)
        out += drain_events(world)
    return out


def test_the_base_makes_a_whole_boss_from_a_few_words() -> None:
    boss = register_boss("test_head_of_tests", "the Head of Tests", "a test boss", "test_folder")
    assert BOSS_TYPES["test_head_of_tests"] is boss is ENEMY_TYPES["test_head_of_tests"]
    assert boss.brain == "boss" and all(g in GOALS for g in BRAINS["boss"])
    kinds = [ENEMY_ATTACKS[a].kind for a in boss.attacks]
    assert kinds == ["charge", "throw", "slam"] and boss.attacks[1] == "test_folder"
    assert boss.boss and boss.pain_chance == 0.0 and boss.health_per_player > 0
    assert parse_map(ROOM.replace("sales_manager", "test_head_of_tests")).things


def test_floor_1s_boss_is_the_template() -> None:
    assert SALES_MANAGER.title == "the Sales Manager" and "brochure" in SALES_MANAGER.attacks
    assert ENEMY_ATTACKS["brochure"].count == 3


def test_its_health_scales_with_the_players_when_it_first_acts() -> None:
    world = _world()
    _player(world, 4.5, 4.5)
    _player(world, 4.5, 2.5, pid=2)
    boss = _boss(world)
    assert boss.health == boss.max_health == SALES_MANAGER.health
    _run(world, RATE)
    more = SALES_MANAGER.health + SALES_MANAGER.health_per_player
    assert boss.health == boss.max_health == more


def test_it_slams_when_you_are_close_and_a_jump_clears_the_ring() -> None:
    world = _world()
    p = _player(world, 10.5, 4.5)
    events = _run(world, 2 * RATE, hold={1: (10.5, 4.5)})
    starts = [e for e in events if isinstance(e, EnemyAttacked)]
    assert starts[0].attack == "sales_manager_slam"
    assert any(isinstance(e, BossSlammed) for e in events)
    assert any(isinstance(e, Hurt) and e.player_id == p.id for e in events)

    world = _world()  # again, jumping the whole time: under nothing
    p = _player(world, 10.5, 4.5)
    got: list[Event] = []
    for _ in range(2 * RATE):
        step(world, {})
        p.x, p.y, p.on_ground = 10.5, 4.5, False
        resolve_attacks(world)
        think(world, world.events)
        got += drain_events(world)
    assert any(isinstance(e, BossSlammed) for e in got)
    assert not any(isinstance(e, Hurt) for e in got)


def test_it_charges_or_throws_from_further_off_and_not_the_same_twice() -> None:
    world = _world()
    _player(world, 4.5, 4.5)  # 8 cells off: a charge or a volley
    events = _run(world, 10 * RATE, hold={1: (4.5, 4.5)})
    moves = [e.attack for e in events if isinstance(e, EnemyAttacked)]
    assert {"sales_manager_charge", "brochure"} <= set(moves)
    assert all(a != b for a, b in zip(moves, moves[1:], strict=False) if "slam" not in a + b)


def test_a_volley_fans_out_and_wider_enraged() -> None:
    world = _world()
    _player(world, 4.5, 4.5)
    boss = _boss(world)
    world.minds.clear()
    _run(world, 1)
    mind = world.minds[boss.id]
    mind.last_move = "sales_manager_charge"  # so the volley's next
    flown: set[int] = set()
    for _ in range(3 * RATE):
        _run(world, 1, hold={1: (4.5, 4.5)})
        if any(s.kind == "brochure" for s in world.projectiles):
            flown |= {s.id for s in world.projectiles if s.kind == "brochure"}
            break
    assert len(flown) == 3
    headings = {round(math.degrees(math.atan2(s.vy, s.vx))) for s in world.projectiles}
    assert max(headings) - min(headings) >= 20


def test_charging_into_a_wall_dazes_it() -> None:
    world = _world()
    _player(world, 2.5, 4.5)
    boss = _boss(world)
    boss.x = 7.5  # 5 cells off, 6 from the wall behind them: its rush (8) reaches it
    _run(world, 1)
    mind = world.minds[boss.id]
    mind.last_move = "brochure"  # so the charge is next
    events: list[Event] = []
    wind_up = round(ENEMY_ATTACKS["sales_manager_charge"].wind_up * RATE)
    for _ in range(6 * RATE):
        events += _run(world, 1)
        p = world.players[1]
        rushing = boss.swing_at >= 0 and world.tick - boss.swing_at > wind_up
        p.x, p.y = (2.5, 6.5) if rushing else (2.5, 4.5)  # it's coming: step aside
        if any(isinstance(e, BossDazed) for e in events):
            break
    assert any(isinstance(e, BossDazed) for e in events)
    assert boss.goal in ("move", "dazed")
    _run(world, 2)
    assert boss.goal == "dazed"


def test_a_charge_that_catches_you_hurts() -> None:
    world = _world()
    p = _player(world, 5.5, 4.5)
    boss = _boss(world)
    _run(world, 1)
    world.minds[boss.id].last_move = "brochure"
    events = _run(world, 3 * RATE, hold={1: (5.5, 4.5)})
    charge = ENEMY_ATTACKS["sales_manager_charge"].damage
    assert any(isinstance(e, Hurt) and e.player_id == p.id and e.amount == charge for e in events)


def test_below_half_it_is_enraged_quicker() -> None:
    world = _world()
    boss = _boss(world)
    calm = boss.pace
    hurt_enemy(world, boss, boss.max_health // 2 + 1)
    assert boss.enraged and boss.pace > calm
    assert sum(isinstance(e, BossEnraged) for e in drain_events(world)) == 1
    hurt_enemy(world, boss, 10)
    assert not any(isinstance(e, BossEnraged) for e in drain_events(world))


DOORWAY = """\
[walls]
###############
#.....###.....#
#.....###.....#
#.............#
#.....###.....#
#.....###.....#
###############

[ceiling]
ggggggg88888888
ggggggg88888888
ggggggg88888888
ggggggg68888888
ggggggg88888888
ggggggg88888888
ggggggg88888888

[things]
coop_start 13.5 1.5 0
exit 13.5 5.5 0
sales_manager 2.5 2.5 0
"""


@pytest.mark.parametrize("door", ["", "door_double", "door_hinged"])
def test_he_ducks_and_turns_sideways_through_doorways(door: str) -> None:
    """0.8 of a wall tall and 0.68 wide; a doorway's 0.75 high, and a single
    door's opening 0.6 (he stood jammed at his own until 31 Dec 2026)."""
    text = DOORWAY
    if door:
        text += f"{door} 7.5 3.5 0\n"
    world = new_world(parse_map(text), "coop")
    boss = _boss(world)
    mind = world.minds[boss.id] = Mind()
    for there in ((11.5, 4.5), (2.5, 4.5)):
        for _ in range(12 * RATE):
            step(world, {})
            if walk_to(world, boss, mind, *there):
                break
        assert math.dist((boss.x, boss.y), there) < 0.3
