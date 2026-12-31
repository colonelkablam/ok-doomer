"""The team in a run: fixed as the lift leaves the ground floor (no one new
joins, those in it can always come back), and what the floor has for as
many as they are: enemies, a class's ammo, the boss's health."""

import math

import pytest

from ok_doomer.client.discovery import FoundGame
from ok_doomer.client.menu import JoinGame, Menu, game_line
from ok_doomer.client.session import lying_pickups
from ok_doomer.server.config import ServerConfig
from ok_doomer.server.game import GameServer
from ok_doomer.shared.building import floor_map_text
from ok_doomer.shared.combat import hurt
from ok_doomer.shared.events import PlayerJoined
from ok_doomer.shared.mapfile import parse_map
from ok_doomer.shared.modes import SOLO
from ok_doomer.shared.player import PlayerInput
from ok_doomer.shared.protocol import PROTOCOL_VERSION, GameInfo, Hello, Reject, Welcome
from ok_doomer.shared.reinforce import GAP
from ok_doomer.shared.sim import step
from ok_doomer.shared.snapshot import apply, capture
from ok_doomer.shared.spawn import arrive_on_floor, return_player, spawn_player
from ok_doomer.shared.weapons import AMMO_PICKUPS
from ok_doomer.shared.world import World, new_world


def _join(server: GameServer, name: str) -> int:
    welcome = server.join(Hello(PROTOCOL_VERSION, name))
    assert isinstance(welcome, Welcome), welcome
    return welcome.player_id


def _setting_off(*names: str, **config: object) -> tuple[GameServer, list[int]]:
    """A server on the ground floor, everyone with a class."""
    server = GameServer(ServerConfig(**config))  # type: ignore[arg-type]
    ids = [_join(server, name) for name in names]
    for i in ids:
        server.world.players[i].role = "caretaker"
    return server, ids


def _up(server: GameServer) -> None:
    server._new_floor("1", {pid: [] for pid in server.clients})


# -- who's in it --------------------------------------------------------------------


def test_nobody_new_joins_a_run_and_its_said_why() -> None:
    server, _ = _setting_off("ann", "bob")
    _join(server, "cat")  # on the ground floor: come in
    _up(server)
    refused = server.join(Hello(PROTOCOL_VERSION, "dan"))
    assert refused == Reject("a run's going on (floor 1): join when it's over")
    # (another Ann is not ann)
    assert isinstance(server.join(Hello(PROTOCOL_VERSION, "ann")), Reject)
    assert len(server.clients) == 3


def test_anyone_in_it_comes_back_however_long_it_is() -> None:
    server, (ann, _) = _setting_off("ann", "bob", rejoin_seconds=1.0)
    _up(server)
    me = server.world.players[ann]
    me.x, me.health, me.charge, me.weapons = me.x, 33, 90, "mop,fists"
    me.y -= 1.5  # out of the lift
    server.leave(ann, "timed out")
    server.ticks += 60 * 60 * 10  # ten minutes
    server.clients[2].last_heard = server.ticks
    back = server.world.players[_join(server, "Ann")]
    assert (back.y, back.health, back.charge, back.weapons) == (me.y, 33, 90, "mop,fists")


def test_back_on_a_later_floor_youre_where_it_starts_with_all_you_had() -> None:
    server, (ann, _) = _setting_off("ann", "bob")
    server.world.players[ann].health = 40
    server.leave(ann, "timed out")  # dropped as the lift went: still one of them
    _up(server)
    again = _join(server, "ann")
    back = server.world.players[again]
    (start,) = server.world.map.things_of_type("coop_start")
    assert math.dist((back.x, back.y), (start.x, start.y)) < 1.5
    assert (back.role, back.health) == ("caretaker", 40)
    assert any(isinstance(e, PlayerJoined) and e.rejoined for e in server.world.events)


def test_dropped_on_the_ground_floor_with_no_class_or_long_ago_youre_not_in_it() -> None:
    server, (ann, cat, _) = _setting_off("ann", "cat", "bob", rejoin_seconds=1.0)
    server.leave(cat, "left")
    server.ticks += 120
    server.world.players[ann].role = ""
    server.leave(ann, "left")
    _up(server)
    assert server.team == {"bob"}
    assert isinstance(server.join(Hello(PROTOCOL_VERSION, "ann")), Reject)


def test_the_next_run_is_open_to_all() -> None:
    server, (ann,) = _setting_off("ann", rejoin_seconds=0.1)
    _up(server)
    server.leave(ann, "left")
    for _ in range(10):
        server.tick()
    assert server.world.map.storey == "G" and not server.team and not server.departed
    _join(server, "dan")


def test_a_server_started_up_the_building_lets_people_in() -> None:
    server = GameServer(ServerConfig(storey="1"))  # (for testing)
    _join(server, "ann")
    _join(server, "bob")


# -- what the start screen says ------------------------------------------------------


def test_the_list_says_a_runs_going_on() -> None:
    info = GameInfo(PROTOCOL_VERSION, "id", "pi", "FLOOR 1", "f", "coop", 2, 8, 5029, running=True)
    line = game_line(FoundGame("pi", PROTOCOL_VERSION, "pi", info, 2.0, 0.0))
    assert line == "pi  FLOOR 1 - RUN ON  2/8  2 MS"


def test_from_a_run_rejoin_stays() -> None:
    menu = Menu("ann")
    menu.offer_rejoin(JoinGame("pi", 5029), "gone", 0.0, in_run=True)
    menu.expire(10_000.0)
    assert menu.items()[0].label == "REJOIN" and menu.last_game() == "LAST GAME: pi:5029"


# -- enemies for as many as they are ---------------------------------------------------


def _floor_1(players: int, mode: str = "coop") -> World:
    ground = new_world(parse_map(floor_map_text("G")), mode, seed=2)
    for i in range(players):
        spawn_player(ground, i + 1, f"p{i + 1}").role = "caretaker" if i % 2 == 0 else "it_guy"
    return arrive_on_floor(ground, floor_map_text("1"))


@pytest.mark.parametrize("players", [1, 2, 4])
def test_as_many_enemies_again_for_each_player_more_but_one_boss(players: int) -> None:
    alone = _floor_1(1).enemies
    floor = _floor_1(players)
    assert [e for e in floor.enemies[: len(alone)]] == alone  # the map's own, unchanged
    assert sum(e.kind.boss for e in floor.enemies) == 1
    ordinary = [e.type for e in alone if not e.kind.boss]
    everyone = [e.type for e in floor.enemies if not e.kind.boss]
    assert sorted(everyone) == sorted(ordinary * players)
    ids = [e.id for e in floor.enemies]
    assert ids == sorted(set(ids)) and floor.next_id > ids[-1]


def test_they_stand_clear_near_the_first_and_can_walk() -> None:
    floor = _floor_1(8)
    firsts = [e for e in floor.enemies if e.id <= 8]
    for i, a in enumerate(floor.enemies):
        for b in floor.enemies[i + 1 :]:
            assert math.dist((a.x, a.y), (b.x, b.y)) >= a.kind.radius + b.kind.radius + GAP - 0.05
        near = [f for f in firsts if f.type == a.type]
        assert min(math.dist((a.x, a.y), (f.x, f.y)) for f in near) <= 3.05
        assert not floor.map.is_solid(math.floor(a.x), math.floor(a.y))


def test_the_ground_floor_and_solo_are_as_the_map_has_them() -> None:
    assert len(_floor_1(1, SOLO.name).enemies) == len(_floor_1(1).enemies)
    server, _ = _setting_off("ann", "bob", "cat")
    count = len(server.world.enemies)
    assert count == len(new_world(parse_map(floor_map_text("G")), "coop").enemies)


def test_the_client_has_the_same_floor() -> None:
    floor = _floor_1(3)
    client = new_world(parse_map(floor_map_text("1")), "coop")
    apply(client, capture(floor))
    assert len(client.enemies) == len(floor.enemies) and client.drops == floor.drops


# -- a class's ammo, a box each ---------------------------------------------------------

ROOM = """\
[walls]
##########
#........#
##########

[things]
coop_start 1.5 1.5 0
exit 8.5 1.5 0
nails 4.5 1.5 0
staples 6.5 1.5 0
"""


def _walk_over(world: World, pid: int, x: float) -> None:
    world.players[pid].x = x
    step(world, {i: PlayerInput() for i in world.players})


def test_two_of_a_class_each_get_the_box_the_staples_are_the_teams() -> None:
    world = new_world(parse_map(ROOM), "coop")
    for i, role in enumerate(("caretaker", "caretaker", "it_guy"), start=1):
        spawn_player(world, i, role).role = role
    box, staples = world.pickups
    nails = AMMO_PICKUPS["nails"][1]
    for _ in range(2):  # once each, however often you walk over it
        _walk_over(world, 1, 4.5)
        _walk_over(world, 1, 2.5)
    assert world.players[1].ammo == {"nails": nails} and not box.taken
    assert "nails" not in {s.name for s in lying_pickups(world, 1)}
    assert "nails" in {s.name for s in lying_pickups(world, 2)}
    _walk_over(world, 2, 4.5)
    assert world.players[2].ammo == {"nails": nails}
    _walk_over(world, 3, 4.5)
    assert not world.players[3].ammo
    _walk_over(world, 1, 6.5)
    assert staples.taken
    client = new_world(parse_map(ROOM), "coop")
    apply(client, capture(world))
    assert client.pickups[0].had == {1: 1, 2: 1}


def test_alone_a_box_is_gone_once_its_taken() -> None:
    world = new_world(parse_map(ROOM), SOLO.name)
    spawn_player(world, 1, "ann")
    _walk_over(world, 1, 4.5)
    assert world.pickups[0].taken


def test_rejoining_doesnt_refill_the_floor() -> None:
    world = new_world(parse_map(ROOM + "bin_clinical 3.5 1.5 0\n"), "coop")
    ann = spawn_player(world, 1, "ann")
    ann.role = "caretaker"
    _walk_over(world, 1, 4.5)
    world.dispensers[0].used[1] = 50
    del world.players[1]
    return_player(world, 7, ann)
    assert world.pickups[0].had == {7: 1} and world.dispensers[0].used == {7: 50}


def test_left_dead_and_the_team_gone_on_youre_up_at_the_new_start() -> None:
    server, (ann, _) = _setting_off("ann", "bob")
    _up(server)
    hurt(server.world, server.world.players[ann], 1000, what="a test")
    server.leave(ann, "left")
    for d in server.departed.values():
        d.moved = True
    back = server.world.players[_join(server, "ann")]
    assert not back.dead and back.health == 150
