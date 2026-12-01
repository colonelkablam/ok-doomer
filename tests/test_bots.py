"""Bots (shared/bots.py, run by server/game.py): office workers' names,
players with no connection, a brain that arms itself and fights."""

import math
import random

import pytest

from ok_doomer.client.local import LocalSession
from ok_doomer.server.config import ServerConfig
from ok_doomer.server.game import GameServer
from ok_doomer.shared.bots import OFFICE_NAMES, REACTION, Fighter, bot_names
from ok_doomer.shared.building import arena_map_text
from ok_doomer.shared.events import Event, Fired, Hurt
from ok_doomer.shared.mapfile import parse_map
from ok_doomer.shared.player import PlayerInput, PlayerState
from ok_doomer.shared.protocol import PROTOCOL_VERSION, Hello, Welcome
from ok_doomer.shared.sim import step
from ok_doomer.shared.world import World, new_world

# A room; a mop at its west end, the bot beside it, someone east.
ROOM = """\
[walls]
############
#..........#
#..........#
#..........#
############

[things]
dm_spawn 1.5 1.5 0
dm_spawn 10.5 1.5 0
dm_spawn 1.5 3.5 0
dm_spawn 10.5 3.5 0
mop 2.5 2.5 0
"""


def test_names_are_office_workers_none_taken_none_twice() -> None:
    names = bot_names(5, {"gary", "sharon"}, random.Random(3))
    assert len(set(names)) == 5 and set(names) <= set(OFFICE_NAMES)
    assert "Gary" not in names and "Sharon" not in names


def test_a_deathmatch_server_starts_with_its_bots() -> None:
    server = GameServer(ServerConfig(mode="deathmatch", bots=3), seed=2)
    assert len(server.bots) == 3 and len(server.world.players) == 3
    assert {p.name for p in server.world.players.values()} <= set(OFFICE_NAMES)
    coop = GameServer(ServerConfig(mode="coop", bots=3))
    assert coop.bots == {}  # deathmatch only


def test_a_human_named_like_a_bot_is_numbered() -> None:
    server = GameServer(ServerConfig(mode="deathmatch", bots=1), seed=2)
    (bot,) = server.world.players.values()
    welcome = server.join(Hello(PROTOCOL_VERSION, bot.name))
    assert isinstance(welcome, Welcome)
    assert server.world.players[welcome.player_id].name != bot.name


def test_single_player_deathmatch_with_bots() -> None:
    session = LocalSession(arena_map_text(), "ann", "deathmatch", bots=3)
    assert len(session.world.players) == 4
    for _ in range(30):
        session.update(1 / 60, PlayerInput())
    assert any(math.hypot(p.x, p.y) for p in session.world.players.values())


def test_a_bot_arms_itself_and_hurts_someone() -> None:
    server = GameServer(ServerConfig(mode="deathmatch"), map_text=ROOM, seed=4)
    (bot_id,) = server.add_bots(1, seed=4)
    bot = server.world.players[bot_id]
    bot.x, bot.y, bot.angle = 1.5, 2.5, 0.0
    victim = server.world.players[99] = PlayerState(99, "ann", 6.5, 2.5, math.pi)
    for _ in range(60 * 10):
        server.tick()
        if victim.health < 100:
            break
    assert "mop" in bot.weapons  # it fetched the mop first
    assert victim.health < 100  # then came over and hit her


def test_it_waits_before_it_fires_and_turns_at_a_limited_rate() -> None:
    world = new_world(parse_map(ROOM), "deathmatch")
    me = world.players[1] = PlayerState(1, "gary", 2.0, 2.5, math.pi)  # facing away
    me.weapons, me.weapon = "mop", "mop"
    world.players[2] = PlayerState(2, "ann", 2.5, 2.5, 0.0)  # right behind it, in reach
    brain = Fighter(random.Random(1))
    first = brain.think(world, me)
    assert not first.fire  # it hasn't seen you long enough
    assert abs(first.angle - math.pi) < 0.1  # it can't spin round in a tick
    fired = False
    for tick in range(60):
        inp = brain.think(world, me)
        me.angle = inp.angle
        if inp.fire:
            fired = True
            assert tick / 60 >= REACTION - 1 / 60
            break
    assert fired


def test_server_bots_fight_each_other(monkeypatch: pytest.MonkeyPatch) -> None:
    """Three bots alone in the arena for a minute: they arm and hit each other."""
    import ok_doomer.server.game as game
    from ok_doomer.shared.world import drain_events

    seen: list[object] = []

    def spy(world: World) -> list[Event]:
        out = drain_events(world)
        seen.extend(out)
        return out

    monkeypatch.setattr(game, "drain_events", spy)
    server = GameServer(ServerConfig(mode="deathmatch", bots=3), seed=1)
    for _ in range(60 * 60):
        server.tick()
    assert sum(isinstance(e, Fired) for e in seen) > 20
    assert sum(isinstance(e, Hurt) for e in seen) > 5


def test_bots_hop_and_duck_now_and_then() -> None:
    """Over a minute three bots spend some of it in the air and some crouched."""
    server = GameServer(ServerConfig(mode="deathmatch", bots=3), seed=1)
    airborne = crouched = alive = 0
    for _ in range(60 * 60):
        server.tick()
        for p in server.world.players.values():
            if not p.dead:
                alive += 1
                airborne += not p.on_ground
                crouched += p.crouching
    assert 0.02 < airborne / alive < 0.4
    assert 0.01 < crouched / alive < 0.3


def test_bots_walk_slower_than_a_player() -> None:
    from ok_doomer.shared.bots import SPEED

    server = GameServer(ServerConfig(mode="deathmatch", bots=1), seed=2)
    (bot_id,) = server.bots
    bot = server.world.players[bot_id]
    brain = server.bots[bot_id]
    strengths = []
    for _ in range(300):
        given = brain.think(server.world, bot)
        strengths.append(math.hypot(given.forward, given.strafe))
        server.tick()
    assert max(strengths) <= SPEED + 1e-9 < 1.0 and max(strengths) > 0.5


def test_low_on_staples_with_a_box_near_it_breaks_off_to_fetch_it() -> None:
    world = new_world(parse_map(arena_map_text()), "deathmatch")
    bot = world.players[1] = PlayerState(1, "gary", 2.5, 11.5, 0.0)
    world.players[2] = PlayerState(2, "ann", 8.5, 11.5, math.pi)  # in sight, east
    bot.weapons, bot.weapon, bot.ammo = "staple_gun", "staple_gun", {"staples": 2}
    brain = Fighter(random.Random(1))

    def run(ticks: int) -> list[PlayerInput]:
        out = []
        for _ in range(ticks):
            out.append(brain.think(world, bot))
            step(world, {1: out[-1]})
        return out

    staples = next(p for p in world.pickups if (p.x, p.y) == (1.5, 9.5))  # by the west pillar
    for _ in range(150):
        assert not run(1)[0].fire  # no shooting itself dry
        if staples.taken:
            break
    assert staples.taken and bot.ammo["staples"] > 2  # fetched
    staples.taken = False
    bot.x, bot.y = 2.5, 11.5
    bot.ammo = {"staples": 50}  # plenty: it fights
    assert any(g.fire for g in run(120))
