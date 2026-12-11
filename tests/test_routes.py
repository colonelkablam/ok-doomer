"""Routes for bots (shared/routes.py): cell by cell, round counters and
through doorways."""

import random

from ok_doomer.server.config import ServerConfig
from ok_doomer.server.game import GameServer
from ok_doomer.shared.bots import Fighter
from ok_doomer.shared.building import arena_map_text
from ok_doomer.shared.mapfile import parse_map
from ok_doomer.shared.routes import Routes
from ok_doomer.shared.sim import step
from ok_doomer.shared.world import new_world

MESS_ROOM = (28.5, 3.5)
MESS_DOORWAY = (27, 6)
MESS_ROOM_CELL = (28, 3)


def test_out_of_the_mess_room_is_through_its_doorway() -> None:
    routes = Routes(parse_map(arena_map_text()))
    distance = routes.distances((5, 11))  # the arena's west side
    assert MESS_DOORWAY in distance and (28, 3) in distance
    x, y = routes.toward(*MESS_ROOM, 5.5, 11.5)
    assert x < 28.5 and y > 3.5  # towards the doorway (south-west), not the wall west


def test_desks_join_the_floor_a_counter_doesnt() -> None:
    routes = Routes(parse_map(arena_map_text()))
    assert routes.joined((4, 4), (4, 5))  # floor to a desk pod: jump on
    assert not routes.joined((9, 8), (9, 9))  # floor to the counter: too high
    assert routes.joined((2, 1), (2, 2)) and routes.joined((3, 1), (2, 1))  # the stairs


def test_a_goal_up_on_a_counter_is_reached_from_beside_it() -> None:
    routes = Routes(parse_map(arena_map_text()))
    assert len(routes.distances((26, 1))) > 50  # the mess room's counter


def test_a_bot_in_the_mess_room_finds_its_way_out() -> None:
    server = GameServer(ServerConfig(mode="deathmatch", bots=1), seed=4)
    world = server.world
    (bot_id,) = server.bots
    bot = world.players[bot_id]
    bot.x, bot.y = MESS_ROOM
    for _ in range(60 * 20):
        server.tick()
        if bot.x < 23.0:
            break
    assert bot.x < 23.0  # back in the open plan (by its door, or up to the balcony)


def test_the_balcony_and_the_mess_room_join_by_the_narrow_way() -> None:
    routes = Routes(parse_map(arena_map_text()))
    distance = routes.distances(MESS_ROOM_CELL)
    assert routes.joined((22, 2), (23, 2)) and routes.joined((24, 2), (25, 2))
    assert routes.joined((25, 2), (26, 2))  # the stairs' foot, the mess room's floor
    assert distance[(10, 1)] < distance[(10, 4)]  # the balcony's nearer than the floor under it


def test_routes_are_worked_out_once_a_goal() -> None:
    world = new_world(parse_map(arena_map_text()), "deathmatch")
    brain = Fighter(random.Random(1))
    routes = brain._routes(world)
    assert routes.distances((5, 11)) is routes.distances((5, 11))
    assert brain._routes(world) is routes
    step(world, {})  # (nothing about the map changes as the world goes on)
    assert brain._routes(world) is routes


def test_a_body_lines_up_on_a_doorways_middle_then_goes_straight_through() -> None:
    rooms = """\
[walls]
##############
#.....#......#
#............#
#.....#......#
"""
    routes = Routes(parse_map(rooms), radius=0.25)  # the doorway's (6, 2)
    x, y = routes.toward(7.3, 2.2, 2.5, 2.5)  # before it, off its middle
    assert y == 2.5 and 6.5 < x < 7.3  # to its middle line, a little on
    assert routes.toward(7.4, 2.5, 2.5, 2.5) == (2.5, 2.5)  # on it: straight through
    assert Routes(parse_map(rooms)).toward(7.3, 2.2, 2.5, 2.5) == (2.5, 2.5)  # (a point: no need)
