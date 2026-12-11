"""The automap: a see-through green corner map of what you've seen."""

import math

import numpy as np

from ok_doomer.client.automap import (
    BORDER,
    DOOR,
    LOW,
    MARGIN,
    SIZE,
    WALL,
    WALL_FILL,
    YOU,
    ZOOMS,
    Automap,
    floor_image,
)
from ok_doomer.client.palette import BRICK
from ok_doomer.shared.mapfile import parse_map
from ok_doomer.shared.world import World

# Two rooms joined by a red-locked doorway at (3, 2); a desk in the north room.
ROOMS = parse_map(
    "[walls]\n#######\n#..d..#\n###.###\n#.....#\n#######\n\n"
    "[floor]\n0000000\n0002000\n0000000\n0000000\n0000000\n\n"
    "[things]\ncoop_start 1.5 1.5 0\nexit 5.5 3.5 0\ndoor_hinged 3.5 2.5 90 lock=red\n"
)


def test_the_floor_image_draws_walls_desks_and_locked_doors() -> None:
    image = floor_image(ROOMS, 4)
    assert image.shape == (5 * 4, 7 * 4)
    assert (image == WALL).any() and (image == LOW).any()
    # The wall between the rooms is solid: its middle filled, its faces bright.
    middle = image[2 * 4 + 1 : 3 * 4 - 1, 1 * 4 + 1 : 2 * 4 - 1]
    assert (middle == WALL_FILL).all()
    assert (image == (BRICK << 4) | 13).any()  # the red-locked door, in red
    assert not (image == DOOR).any()  # it's the only door, and it's locked
    assert (image[1 * 4 + 1 : 2 * 4 - 1, 1 * 4 + 1 : 2 * 4 - 1] == 0).all()  # open floor: nothing


def test_seeing_stops_just_past_what_you_hit() -> None:
    m = Automap(ROOMS)
    # Looking east along the north room from (1.5, 1.5): a desk 1.5 away.
    m.observe(1.5, 1.5, np.array([0.0]), np.array([1.5]))
    assert m.seen[1, 1] and m.seen[1, 2] and m.seen[1, 3]  # up to and including it
    assert not m.seen[1, 5]  # not beyond
    assert not m.seen[3].any()  # nor the other room


def test_only_what_you_have_seen_is_drawn_and_the_rest_shows_through() -> None:
    m = Automap(ROOMS)
    frame = np.full((320, 200), 0x55, dtype=np.uint8)
    m.draw(frame, 1.5, 1.5, 0.0)
    x0 = 320 - SIZE - MARGIN
    view = frame[x0 : x0 + SIZE, MARGIN : MARGIN + SIZE]
    assert not (view == WALL).any()  # nothing seen yet: no walls
    assert (view == YOU).any() and (view == BORDER).any()
    assert (frame[:x0] == 0x55).all()  # the rest of the frame untouched
    m.seen[:] = True
    m.draw(frame, 1.5, 1.5, 0.0)
    assert (view == WALL).any()
    assert (view == 0x55).mean() > 0.2  # see-through where you can walk


def test_you_are_in_the_middle_facing_the_way_you_look() -> None:
    m = Automap(ROOMS)
    frame = np.zeros((320, 200), dtype=np.uint8)
    m.draw(frame, 3.0, 2.0, math.pi / 2)  # facing south: y down
    x0 = 320 - SIZE - MARGIN
    mid = SIZE // 2
    assert frame[x0 + mid, MARGIN + mid] == YOU
    column = frame[x0 + mid, MARGIN + mid + 3 : MARGIN + mid + 8]
    assert (column != 0).all()  # the facing line runs down from you


def test_zoom_stays_within_its_steps() -> None:
    m = Automap(ROOMS, zoom_index=0)
    m.change_zoom(-1)
    assert m.zoom == ZOOMS[0]
    for _ in range(5):
        m.change_zoom(1)
    assert m.zoom == ZOOMS[-1]


def test_wall_faces_join_round_corners_without_a_gap() -> None:
    # A pillar in a room: its outline must be a closed ring, corners and all.
    walls = "[walls]\n#####\n#...#\n#.#.#\n#...#\n#####\n\n"
    room = parse_map(walls + "[things]\ncoop_start 1.5 1.5 0\nexit 3.5 3.5 0\n")
    for z in ZOOMS:
        image = floor_image(room, z)
        ring = image[2 * z : 3 * z, 2 * z : 3 * z]  # the pillar's cell
        edge = np.zeros_like(ring, dtype=bool)
        edge[[0, -1], :] = True
        edge[:, [0, -1]] = True
        assert (ring[edge] == WALL).all(), z  # its whole outline, corners included


# -- the AI debug overlay (F4) ----------------------------------------------------

ROOMS_WITH_A_DRONE = (
    "[walls]\n##############\n#.....#......#\n#.....#......#\n#............#\n"
    "#.....#......#\n#.....#......#\n##############\n\n"
    "[things]\ncoop_start 1.5 1.5 0\nexit 12.5 5.5 0\ndrone 9.5 3.5 180\n"
)


def _chased(seconds: float, power: bool = True) -> World:
    """A Drone that's seen you in the west room and set off after you."""
    from ok_doomer.shared.ai import think
    from ok_doomer.shared.attacks import resolve_attacks
    from ok_doomer.shared.player import PlayerState
    from ok_doomer.shared.sim import step
    from ok_doomer.shared.switches import POWER
    from ok_doomer.shared.world import drain_events, new_world

    world = new_world(parse_map(ROOMS_WITH_A_DRONE), "coop")
    if power:
        world.flags.add(POWER)
    else:
        world.flags.discard(POWER)
    world.players[1] = PlayerState(1, "p", 4.5, 3.5, 0.0)
    for _ in range(round(seconds * 60)):
        step(world, {})
        resolve_attacks(world)
        think(world, world.events)
        drain_events(world)
    return world


def test_the_overlay_shows_where_a_drone_is_going_and_what_it_knows() -> None:
    from ok_doomer.shared.ai import enemy_views
    from ok_doomer.shared.enemies import DRONE

    world = _chased(1.5)
    (view,) = enemy_views(world)
    assert view.goal == "chase"
    assert view.route[0] == (world.enemies[0].x, world.enemies[0].y)
    assert view.route[-1] == (4.5, 3.5)  # to you: it can see you
    assert view.knows == ((4.5, 3.5, True),)
    assert view.sight == DRONE.sight and math.isclose(view.fov, math.radians(DRONE.fov_degrees))


def test_its_route_goes_round_the_wall_through_the_doorway() -> None:
    from ok_doomer.shared.ai import enemy_views

    world = _chased(1.5)
    world.players[1].x, world.players[1].y = 3.0, 1.5  # gone round the corner, still seen
    world.minds[world.enemies[0].id].knows[1].x = 3.0
    world.minds[world.enemies[0].id].knows[1].y = 1.5
    (view,) = enemy_views(world)
    assert len(view.route) > 2  # not straight through the wall
    assert any(math.floor(x) == 6 and math.floor(y) == 3 for x, y in view.route)  # the doorway


def test_a_clients_copy_has_no_minds_so_no_routes() -> None:
    from ok_doomer.shared.ai import enemy_views

    world = _chased(1.5)
    world.minds.clear()  # as a client's copy of the world: snapshots carry no minds
    (view,) = enemy_views(world)
    assert view.goal == "chase" and view.route == () and view.knows == ()


def test_in_a_power_cut_its_cone_is_its_dark_sight() -> None:
    from ok_doomer.shared.ai import enemy_views
    from ok_doomer.shared.enemies import DRONE

    (view,) = enemy_views(_chased(0.1, power=False))
    assert view.sight == DRONE.dark_sight


def test_the_overlay_draws_each_drone_in_its_goals_colour_with_a_key() -> None:
    from ok_doomer.client.automap import AI_SIZE, GOAL_COLOURS
    from ok_doomer.shared.ai import EnemyView

    m = Automap(parse_map(ROOMS_WITH_A_DRONE))
    frame = np.zeros((320, 200), dtype=np.uint8)
    m.draw(frame, 6.5, 3.5, 0.0, reveal=True, size=AI_SIZE)
    assert (frame == WALL).any()  # all of it, seen or not
    views = [EnemyView(9.5, 3.5, math.pi, "chase", 12.0, 2.0, ((9.5, 3.5), (4.5, 3.5)))]
    m.draw_enemies(frame, 6.5, 3.5, views)
    x0 = 320 - AI_SIZE - MARGIN
    z, mid = m.zoom, AI_SIZE // 2
    at = (x0 + mid + round((9.5 - 6.5) * z), MARGIN + mid + round((3.5 - 3.5) * z))
    assert frame[at] == GOAL_COLOURS["chase"]  # the Drone
    route = frame[x0 + mid - 2 * z : x0 + mid + 2 * z, MARGIN + mid]
    assert (route == GOAL_COLOURS["chase"]).any()  # its way to you, dashed
    key = frame[: x0 - 2, MARGIN : MARGIN + 7 * len(GOAL_COLOURS)]
    assert all((key == colour).any() for colour in GOAL_COLOURS.values())  # the key
