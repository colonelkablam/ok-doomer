"""How enemies move (GAME.md, NPC design: layer 5). Their goals (shared/
brains.py) say where to go; this gets them there, a tick at a time.

- **The way**: the route to where it's going (shared/routes.py, with the
  climb of a step: enemies don't jump), cut short where the line's clear;
  each goal cell's distances are a flow field, shared by every enemy
  heading there.
- **Turning**: it turns at its type's speed, and walks the way it faces:
  slowed by how far off its heading it's facing (a Drone turned round
  turns before it sets off).
- **Keeping apart**: a nudge away from others of its kind close by, so a
  group doesn't stack up in one spot.
- **Bumping**: walls, steps too high, drops (it won't walk off a balcony
  or a raised floor), furniture, doors, other enemies and players stop it,
  as they stop a player (`collision.move_box`). Getting nowhere for
  STUCK_SECONDS (something in the way the route doesn't know of: a desk),
  it sidesteps a moment, one way or the other, and tries again.
- **Doors**: a shut hinged or double door in front of it, it opens (as a
  player would); a locked one stops it (it has no pass). Sliding doors
  open for it by themselves (shared/sim.py counts enemies by them).
"""

import math

from ok_doomer.shared.collision import Obstacle, ThinWall, move_box, obstacles_in_the_way
from ok_doomer.shared.cubicles import cubicle_door_walls
from ok_doomer.shared.doors import DOUBLE, HINGED, USE_REACH, door_walls
from ok_doomer.shared.enemies import Enemy, Mind
from ok_doomer.shared.routes import Routes
from ok_doomer.shared.sim import all_obstacles, cell_blocks, support_height
from ok_doomer.shared.world import World

ARRIVE = 0.2  # cells: this near where it's going, it's there
STUCK_SECONDS = 0.4  # getting under STUCK_SHARE of the way it means to, this long: stuck
STUCK_SHARE = 0.25
SIDESTEP_SECONDS = 0.6
KEEP_APART = 0.3  # cells between bodies it keeps from others of its kind
NEAR = 2.0  # cells: what's further than this from it can't be in its way this tick
_EPS = 1e-9


def routes(world: World) -> Routes:
    """The floor's routes for enemies (built when first wanted)."""
    if world.routes is None:
        move = world.config.movement
        world.routes = Routes(world.map, climb=move.step_height, radius=move.radius)
    return world.routes


def face(world: World, enemy: Enemy, angle: float, share: float = 1.0) -> float:
    """Turn towards `angle` a tick's worth (at `share` of its turn rate);
    how far off it still is (radians)."""
    turn = math.radians(enemy.kind.turn_degrees) * share * world.config.dt
    off = (angle - enemy.angle + math.pi) % math.tau - math.pi
    enemy.angle = (enemy.angle + max(-turn, min(turn, off))) % math.tau
    return abs((angle - enemy.angle + math.pi) % math.tau - math.pi)


def walk_to(
    world: World, enemy: Enemy, mind: Mind, gx: float, gy: float, stop: float = 0.0
) -> bool:
    """Head for (gx, gy) a tick's worth; True once it's within `stop` (or
    ARRIVE) of it (and it doesn't move)."""
    if math.hypot(gx - enemy.x, gy - enemy.y) <= max(stop, ARRIVE):
        mind.stuck = 0
        return True
    tx, ty = routes(world).toward(enemy.x, enemy.y, gx, gy)
    vx, vy = tx - enemy.x, ty - enemy.y
    length = math.hypot(vx, vy)
    vx, vy = (vx / length, vy / length) if length > _EPS else (0.0, 0.0)
    if world.tick < mind.sidestep_until:
        c, s = math.cos(mind.sidestep), math.sin(mind.sidestep)
        vx, vy = vx * c - vy * s, vx * s + vy * c
    px, py = _apart(world, enemy)
    vx, vy = vx + px, vy + py
    if math.hypot(vx, vy) < _EPS:
        return False
    heading = math.atan2(vy, vx)
    off = face(world, enemy, heading)
    want = enemy.kind.speed * world.config.dt * max(0.0, math.cos(off))
    if want <= _EPS:
        return False  # turning on the spot first
    _open_doors(world, enemy, heading)
    x0, y0 = enemy.x, enemy.y
    _move(world, enemy, math.cos(heading) * want, math.sin(heading) * want)
    moved = math.hypot(enemy.x - x0, enemy.y - y0)
    mind.stuck = mind.stuck + 1 if moved < STUCK_SHARE * want else 0
    if mind.stuck >= round(STUCK_SECONDS * world.config.tick_rate):
        mind.stuck = 0
        mind.sidestep = math.pi / 2 if world.rng.random() < 0.5 else -math.pi / 2
        mind.sidestep_until = world.tick + round(SIDESTEP_SECONDS * world.config.tick_rate)
    return False


def _apart(world: World, enemy: Enemy) -> tuple[float, float]:
    """A nudge away from others of its kind too close (weaker further off)."""
    px = py = 0.0
    for other in world.enemies:
        if other is enemy or other.dead:
            continue
        dx, dy = enemy.x - other.x, enemy.y - other.y
        d = math.hypot(dx, dy)
        room = enemy.kind.radius + other.kind.radius + KEEP_APART
        if d >= room:
            continue
        if d < _EPS:  # on top of each other: apart by id, so it's settled
            dx, dy, d = (1.0, 0.0, 1.0) if enemy.id > other.id else (-1.0, 0.0, 1.0)
        push = (room - d) / room
        px, py = px + dx / d * push, py + dy / d * push
    return px, py


def _open_doors(world: World, enemy: Enemy, heading: float) -> None:
    """Open a shut, unlocked hinged or double door in front of it."""
    for door in world.doors:
        if door.kind not in (HINGED, DOUBLE) or door.opening or door.lock is not None:
            continue
        cx, cy = door.centre
        dx, dy = cx - enemy.x, cy - enemy.y
        d = math.hypot(dx, dy)
        if d < USE_REACH and (
            d < _EPS or (dx * math.cos(heading) + dy * math.sin(heading)) / d > 0.5
        ):
            door.opening = True


def _move(world: World, enemy: Enemy, dx: float, dy: float) -> None:
    """Move it by (dx, dy), stopped as a player is; its feet on what's under
    it (following stairs)."""
    kind, move = enemy.kind, world.config.movement
    x, y, z = enemy.x, enemy.y, enemy.z
    reach = kind.radius + max(abs(dx), abs(dy)) + 0.01

    def near(ox: float, oy: float, half: float) -> bool:
        return abs(ox - x) <= half + reach and abs(oy - y) <= half + reach

    obstacles = [ob for ob in all_obstacles(world) if near(ob.x, ob.y, max(ob.half_x, ob.half_y))]
    obstacles += [
        Obstacle.square(o.x, o.y, o.kind.radius)
        for o in world.enemies
        if o is not enemy and not o.dead and near(o.x, o.y, o.kind.radius)
    ]
    obstacles += [
        Obstacle.square(p.x, p.y, move.radius)
        for p in world.players.values()
        if not p.dead and near(p.x, p.y, move.radius)
    ]
    walls: list[ThinWall] = [
        wall
        for door in world.doors
        if abs(door.x - x) <= NEAR and abs(door.y - y) <= NEAR
        for wall in door_walls(door)
    ]
    walls += cubicle_door_walls(
        [d for d in world.cubicle_doors if math.dist(d.centre(), (x, y)) <= NEAR + 1.0]
    )
    game_map, step = world.map, move.step_height

    def blocked(cx: int, cy: int) -> bool:
        if cell_blocks(game_map, cx, cy, z, kind.height, step, x, y):
            return True
        floor = game_map.floor_at(
            min(max(x, cx + 1e-6), cx + 1 - 1e-6), min(max(y, cy + 1e-6), cy + 1 - 1e-6)
        )
        return floor < z - step - 1e-6  # a drop: it won't walk off it

    enemy.x, enemy.y = move_box(
        game_map,
        x,
        y,
        dx,
        dy,
        kind.radius,
        obstacles_in_the_way(obstacles, z, step),
        blocked,
        walls,
    )
    enemy.z = support_height(game_map, enemy.x, enemy.y, kind.radius)
