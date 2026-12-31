"""Runs: the team's shared lives, a run's end (lost, or the top reached)
and the next one's start, on the start floor (shared/runs.py, and the
server's part in it)."""

from ok_doomer.client.hud import message_for, news_for
from ok_doomer.server.config import ServerConfig
from ok_doomer.server.game import GameServer
from ok_doomer.shared.building import floor_map_text
from ok_doomer.shared.combat import hurt, hurt_enemy, respawn_due
from ok_doomer.shared.config import CombatConfig, SimConfig
from ok_doomer.shared.events import LifeGained
from ok_doomer.shared.mapfile import parse_map
from ok_doomer.shared.mirror import WorldMirror
from ok_doomer.shared.modes import DEATHMATCH
from ok_doomer.shared.player import PlayerInput
from ok_doomer.shared.protocol import (
    PROTOCOL_VERSION,
    Hello,
    Input,
    NewFloor,
    Welcome,
    decode,
    encode,
)
from ok_doomer.shared.runs import in_run
from ok_doomer.shared.sim import RIDE_SECONDS, step
from ok_doomer.shared.spawn import arrive_on_floor, spawn_player
from ok_doomer.shared.world import new_world

SIM = SimConfig(combat=CombatConfig(respawn_seconds=0.1, intermission_seconds=0.5))
OVER = 30  # ticks
CONTRACT_ROOM = """\
storey: 2

[walls]
##########
#........#
##########

[things]
coop_start 1.5 1.5 0
exit 8.5 1.5 0
contract 4.5 1.5 0
"""


def _server(storey: str = "1", **config: object) -> GameServer:
    return GameServer(ServerConfig(storey=storey, sim=SIM, **config))  # type: ignore[arg-type]


def _join(server: GameServer, name: str) -> int:
    welcome = server.join(Hello(PROTOCOL_VERSION, name))
    assert isinstance(welcome, Welcome)
    return welcome.player_id


def _kill(server: GameServer, pid: int) -> None:
    hurt(server.world, server.world.players[pid], 1000, what="a test")


def _tick(server: GameServer, ticks: int) -> None:
    for _ in range(ticks):
        for pid, c in server.clients.items():
            server.receive(pid, Input(c.newest + 1, PlayerInput()))
        server.tick()


def test_each_death_takes_a_life_from_the_team() -> None:
    server = _server()
    ann, bob = _join(server, "ann"), _join(server, "bob")
    assert server.world.lives == 3
    _kill(server, ann)
    _kill(server, bob)
    assert server.world.lives == 1 and server.world.over_until < 0
    _tick(server, 7)
    assert not any(p.dead for p in server.world.players.values())


def test_the_start_floor_costs_no_lives_nor_deathmatch() -> None:
    server = _server("G")
    _kill(server, _join(server, "ann"))
    assert server.world.lives == 3
    arena = GameServer(ServerConfig(mode=DEATHMATCH.name))
    _kill(arena, _join(arena, "ann"))
    assert arena.world.lives == -1 and not in_run(arena.world)


def test_the_last_life_loses_the_run_and_a_new_one_starts_downstairs() -> None:
    server = _server()
    welcome = server.join(Hello(PROTOCOL_VERSION, "ann"))
    assert isinstance(welcome, Welcome)
    ann, bob = welcome.player_id, _join(server, "bob")
    mirror = WorldMirror.from_welcome(welcome)
    server.world.players[bob].role, server.world.players[bob].coffee = "caretaker", 50
    look = server.world.players[bob].look
    server.world.lives = 1
    _kill(server, ann)
    assert server.world.lives == 0
    world = server.world
    _kill(server, bob)  # it's over: nobody else is hurt
    assert not world.players[bob].dead
    floors = []
    for seq in range(1, OVER + 2):
        server.receive(ann, Input(seq, PlayerInput(forward=1.0)))
        server.receive(bob, Input(seq, PlayerInput(forward=1.0)))
        spot = world.players[bob].x, world.players[bob].y
        for message in server.tick()[ann]:
            sent = decode(encode(message))
            floors += [seq] if isinstance(sent, NewFloor) else []
            mirror.handle(sent)
        assert (world.players[bob].x, world.players[bob].y) == spot  # nobody walks
        if not floors:
            assert world.players[ann].dead and mirror.world.over_until > 0
    assert floors == [OVER]
    fresh = server.world
    assert fresh.map.storey == mirror.world.map.storey == "G"
    assert fresh.lives == mirror.world.lives == 3 and fresh.over_until < 0
    back = fresh.players[bob]
    assert (back.role, back.health, back.coffee, back.weapons) == ("", 100, 0, "fists")
    assert back.look == look and not fresh.players[ann].dead


def test_a_lift_going_up_stops_when_the_runs_lost() -> None:
    server = _server()
    ann = _join(server, "ann")
    server.world.lives, server.world.ride = 1, 0.0
    _kill(server, ann)
    for _ in range(round(RIDE_SECONDS * 60) + 5):
        step(server.world, {})
    assert not server.world.complete


def test_lives_go_up_the_lift_with_you() -> None:
    server = _server("G")
    _join(server, "ann")
    server.world.ride = RIDE_SECONDS - server.world.config.dt / 2
    _tick(server, 1)
    assert server.world.map.storey == "1" and server.world.lives == 3  # alone
    server.world.lives = 5
    up = arrive_on_floor(server.world, floor_map_text("1"))  # (there's no floor 2 yet)
    assert up.lives == 5


def test_a_life_more_for_each_player_past_the_first() -> None:
    server = _server("G")
    for name in ("ann", "bob", "cat", "dan"):
        _join(server, name)
    server.world.ride = RIDE_SECONDS - server.world.config.dt / 2
    _tick(server, 1)
    assert server.world.map.storey == "1" and server.world.lives == 6


def test_a_temps_contract_is_a_life_for_each_player_there() -> None:
    for players, more in ((1, "1 more life, 4 left"), (3, "3 more lives, 6 left")):
        world = new_world(parse_map(CONTRACT_ROOM), "coop", SIM)
        for i in range(players):
            spawn_player(world, i + 1, f"p{i + 1}")
        world.players[1].x = 4.5
        for _ in range(3):  # once
            step(world, {})
        assert world.lives == 3 + players
        gained = [e for e in world.events if isinstance(e, LifeGained)]
        assert [message_for(e) for e in gained] == [f"A temp's contract: {more}"]
        assert news_for(gained[0], 2, {1: "Ann"}) == f"Ann got a temp's contract: {more}"


def test_a_contract_is_left_where_lives_dont_count() -> None:
    world = new_world(parse_map(CONTRACT_ROOM.replace("storey: 2", "storey: G")), "coop", SIM)
    spawn_player(world, 1, "ann").x = 4.5
    step(world, {})
    assert world.lives == 3 and not world.pickups[0].taken


def test_a_boss_beaten_gives_no_life() -> None:
    world = new_world(parse_map(floor_map_text("1")), "coop", SIM)
    hurt_enemy(world, next(e for e in world.enemies if e.kind.boss), 10_000)
    assert world.lives == 3


def test_the_top_reached_starts_a_new_run_too() -> None:
    server = _server()
    _join(server, "ann")
    server.world.ride = RIDE_SECONDS - server.world.config.dt / 2
    _tick(server, 1)
    assert server.world.complete and server.world.over_until > 0 and server.world.lives == 3
    _tick(server, OVER)
    assert server.world.map.storey == "G" and not server.world.complete


def test_a_map_thats_no_floor_of_ours_starts_itself_again() -> None:
    text = floor_map_text("1") + "\n"  # (a test room, say)
    server = GameServer(ServerConfig(sim=SIM), map_text=text)
    ann = _join(server, "ann")
    server.world.lives = 1
    _kill(server, ann)
    _tick(server, OVER + 1)
    assert server.map_text == text and server.world.lives == 3


def test_everyone_gone_the_run_waits_then_starts_afresh() -> None:
    server = _server(rejoin_seconds=1.0)
    ann = _join(server, "ann")
    _kill(server, ann)
    server.leave(ann)
    _tick(server, 50)
    ann = _join(server, "ann")  # in time: the same run
    assert server.world.map.storey == "1" and server.world.lives == 2
    _tick(server, 100)
    server.leave(ann)
    _tick(server, 62)
    assert server.world.map.storey == "G" and server.world.lives == 3
    world = server.world
    _tick(server, 100)
    assert server.world is world  # once: it's new already


def test_rejoining_keeps_your_weapons_and_isnt_a_way_out_of_dying() -> None:
    server = _server()
    ann = _join(server, "ann")
    me = server.world.players[ann]
    me.weapons, me.weapon, me.ammo = "fists,staple_gun", "staple_gun", {"staples": 40}
    server.leave(ann)
    ann = _join(server, "ann")
    me = server.world.players[ann]
    assert (me.weapon, me.ammo) == ("staple_gun", {"staples": 40})
    _kill(server, ann)
    server.leave(ann)
    me = server.world.players[_join(server, "ann")]
    assert not me.dead and me.health == 100 and me.ammo == {"staples": 30}
    assert server.world.lives == 2
    respawn_due(server.world)
    assert me.ammo == {"staples": 30}  # charged once
