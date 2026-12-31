"""How enemies move (GAME.md, NPC design: layer 5). Their goals (shared/
brains.py) say where to go; this gets them there, a tick at a time.

- **The way**: the route to where it's going (shared/routes.py, with the
  climb of a step: enemies don't jump), cut short where the line's clear;
  each goal cell's distances are a flow field, shared by every enemy
  heading there.
- **Turning**: it turns at its type's speed, and walks the way it faces:
  slowed by how far off its heading it's facing (a Drone turned round
  turns before it sets off). It walks at its own pace (`Enemy.pace`).
- **Swerving**: chasing someone it can see, in a clear line, it doesn't
  come straight on: it veers (`veer`) to its own side and back on its own
  rhythm, less the nearer it gets (straight at you to swing), never by a
  doorway (it lines up on those).
- **Shoved**: a hit slides it back (`shove`, then `slide` each tick: fast,
  slowing over a fraction of a second; walls and furniture stop it); while
  it slides it doesn't walk.
- **Keeping apart**: a nudge away from others of its kind close by, so a
  group doesn't stack up in one spot.
- **Bumping**: walls, steps too high, drops (it won't walk off a balcony
  or a raised floor), furniture, doors, other enemies and players stop it,
  as they stop a player (`collision.move_box`). Getting nowhere for
  STUCK_SECONDS (something in the way the route doesn't know of: a desk),
  it sidesteps a moment, one way or the other, and tries again.
- **Stepping**: aside after a throw, or backing off (`strafe`), it moves
  without turning to the way it goes: it keeps facing you.
- **Doors**: a shut hinged or double door in front of it, it opens (as a
  player would); a locked one stops it (it has no pass). Sliding doors
  open for it by themselves (shared/sim.py counts enemies by them).
"""

import math

from ok_doomer.shared.collision import Obstacle, ThinWall, move_box, obstacles_in_the_way
from ok_doomer.shared.config import MovementConfig
from ok_doomer.shared.cubicles import cubicle_door_walls
from ok_doomer.shared.doors import DOUBLE, HINGED, USE_REACH, door_walls
from ok_doomer.shared.enemies import ENEMY_TYPES, Enemy, EnemyType, Mind
from ok_doomer.shared.routes import Routes
from ok_doomer.shared.sim import cell_blocks, obstacles_near, support_height
from ok_doomer.shared.world import World

ARRIVE = 0.2  # cells: this near where it's going, it's there
STUCK_SECONDS = 0.4  # getting under STUCK_SHARE of the way it means to, this long: stuck
SQUEEZE = 0.15  # cells before a single door (past its own radius) it turns sideways
STUCK_SHARE = 0.25
SIDESTEP_SECONDS = 0.6
KEEP_APART = 0.3  # cells between bodies it keeps from others of its kind
NEAR = 2.0  # cells: what's further than this from it can't be in its way this tick
WEAVE_PERIOD = (1.6, 2.6)  # seconds, a swerve and back: each its own, in this range
LEAN = 0.6  # of its weave: how far its own side it leans, on top of the swerve
VEER_FROM = (0.8, 2.8)  # cells between bodies: no swerve nearer, all of it further
KNOCK_DECAY = 0.8  # a shove's slide keeps this much of its speed each tick (at 60 a second)
KNOCK_STILL = 0.05  # cells a second: slower than this, the slide's over
_EPS = 1e-9


def veer(world: World, enemy: Enemy, gap: float) -> float:
    """How far (radians) off straight at its quarry it heads, `gap` cells
    between their bodies: its lean to its own side plus a swerve on its own
    rhythm, both fading to nothing as it closes in."""
    weave = math.radians(enemy.kind.weave)
    if weave <= 0.0:
        return 0.0
    near, far = VEER_FROM
    fade = min(1.0, max(0.0, (gap - near) / (far - near)))
    period = WEAVE_PERIOD[0] + (WEAVE_PERIOD[1] - WEAVE_PERIOD[0]) * enemy.trait(1)
    phase = math.tau * (world.tick * world.config.dt / period + enemy.trait(2))
    lean = LEAN * weave * (2.0 * enemy.trait(3) - 1.0)
    return fade * (lean + weave * math.sin(phase))


def shove(world: World, enemy: Enemy, mind: Mind, fx: float, fy: float, damage: float) -> None:
    """A hit from (fx, fy) shoving as hard as `damage` points: it slides
    away from there, its type's `knock` cells a point, all told (`slide`
    moves it)."""
    push(world, enemy, mind, fx, fy, enemy.kind.knock * damage)


def push(world: World, enemy: Enemy, mind: Mind, fx: float, fy: float, cells: float) -> None:
    """Pushed away from (fx, fy) `cells`, all told (`slide` moves it)."""
    dx, dy = enemy.x - fx, enemy.y - fy
    d = math.hypot(dx, dy)
    if d < _EPS or cells <= 0.0:
        return
    # A slide starting at v, keeping KNOCK_DECAY a tick, goes v dt / (1 - KNOCK_DECAY).
    v = cells * (1.0 - KNOCK_DECAY) / world.config.dt
    kx, ky = mind.knock
    mind.knock = (kx + dx / d * v, ky + dy / d * v)


def sliding(mind: Mind) -> bool:
    return math.hypot(*mind.knock) > KNOCK_STILL


def slide(world: World, enemy: Enemy, mind: Mind) -> None:
    """A tick of its shove's slide, if it's been shoved."""
    if not sliding(mind):
        mind.knock = (0.0, 0.0)
        return
    kx, ky = mind.knock
    move_by(world, enemy, kx * world.config.dt, ky * world.config.dt)
    mind.knock = (kx * KNOCK_DECAY, ky * KNOCK_DECAY)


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
    world: World,
    enemy: Enemy,
    mind: Mind,
    gx: float,
    gy: float,
    stop: float = 0.0,
    swerve: float = 0.0,
) -> bool:
    """Head for (gx, gy) a tick's worth; True once it's within `stop` (or
    ARRIVE) of it (and it doesn't move). `swerve` (radians): off the line
    to it, where the line's clear and no doorway's near. Shoved, it slides
    instead (False)."""
    if math.hypot(gx - enemy.x, gy - enemy.y) <= max(stop, ARRIVE):
        mind.stuck = 0
        return True
    if sliding(mind):
        return False
    ways = routes(world)
    tx, ty = ways.toward(enemy.x, enemy.y, gx, gy)
    vx, vy = tx - enemy.x, ty - enemy.y
    length = math.hypot(vx, vy)
    vx, vy = (vx / length, vy / length) if length > _EPS else (0.0, 0.0)
    turn = mind.sidestep if world.tick < mind.sidestep_until else 0.0
    if swerve and (tx, ty) == (gx, gy) and not _by_a_doorway(ways, enemy):
        turn += swerve
    if turn:
        c, s = math.cos(turn), math.sin(turn)
        vx, vy = vx * c - vy * s, vx * s + vy * c
    px, py = _apart(world, enemy)
    vx, vy = vx + px, vy + py
    if math.hypot(vx, vy) < _EPS:
        return False
    heading = math.atan2(vy, vx)
    off = face(world, enemy, heading)
    want = enemy.pace * world.config.dt * max(0.0, math.cos(off))
    if want <= _EPS:
        return False  # turning on the spot first
    _open_doors(world, enemy, heading)
    x0, y0 = enemy.x, enemy.y
    move_by(world, enemy, math.cos(heading) * want, math.sin(heading) * want)
    moved = math.hypot(enemy.x - x0, enemy.y - y0)
    mind.stuck = mind.stuck + 1 if moved < STUCK_SHARE * want else 0
    if mind.stuck >= round(STUCK_SECONDS * world.config.tick_rate):
        mind.stuck = 0
        mind.sidestep = math.pi / 2 if world.rng.random() < 0.5 else -math.pi / 2
        mind.sidestep_until = world.tick + round(SIDESTEP_SECONDS * world.config.tick_rate)
    return False


def strafe(world: World, enemy: Enemy, mind: Mind, heading: float, share: float = 1.0) -> bool:
    """Step along `heading` a tick's worth, at `share` of its pace, without
    turning to it; True if it got most of the way (False: something's in
    the way, or it's sliding from a shove)."""
    if sliding(mind):
        return False
    want = enemy.pace * share * world.config.dt
    x0, y0 = enemy.x, enemy.y
    move_by(world, enemy, math.cos(heading) * want, math.sin(heading) * want)
    return math.hypot(enemy.x - x0, enemy.y - y0) >= STUCK_SHARE * want


def _by_a_doorway(ways: Routes, enemy: Enemy) -> bool:
    """In a doorway's cell or one next to it (round its corners too)."""
    cx, cy = math.floor(enemy.x), math.floor(enemy.y)
    return any(ways.doorway((cx + i, cy + j)) for i in (-1, 0, 1) for j in (-1, 0, 1))


def _widest() -> float:
    """The widest enemy's radius."""
    return max(kind.radius for kind in ENEMY_TYPES.values())


def _apart(world: World, enemy: Enemy) -> tuple[float, float]:
    """A nudge away from others of its kind too close (weaker further off)."""
    px = py = 0.0
    far = enemy.kind.radius + _widest() + KEEP_APART  # (most are: a quick test first)
    for other in world.enemies:
        dx, dy = enemy.x - other.x, enemy.y - other.y
        if abs(dx) >= far or abs(dy) >= far or other is enemy or other.dead:
            continue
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


def clearance(kind: EnemyType, move: MovementConfig) -> float:
    """The headroom it needs to walk: a standing player's at most. A taller
    one ducks: a boss is 0.8 of a wall, a doorway 0.75, and he'd stand
    jammed against his own while you shot him through it."""
    return min(kind.height, move.height)


def _girth(world: World, enemy: Enemy) -> float:
    """Its radius as it moves: its own, but no more than a player's in a
    single door's opening (0.6 of a cell): a broad one turns sideways."""
    wide, slim = enemy.kind.radius, world.config.movement.radius
    if wide <= slim:
        return wide
    for door in world.doors:
        if door.kind != HINGED:
            continue
        across, along = enemy.x - door.plane, enemy.y - door.y
        if not door.across_x:
            across, along = enemy.y - door.plane, enemy.x - door.x
        if abs(across) <= wide + SQUEEZE and abs(along) < 0.5:
            return slim
    return wide


def move_by(world: World, enemy: Enemy, dx: float, dy: float) -> None:
    """Move it by (dx, dy), stopped as a player is; its feet on what's under
    it (following stairs)."""
    kind, move = enemy.kind, world.config.movement
    x, y, z = enemy.x, enemy.y, enemy.z
    reach = kind.radius + max(abs(dx), abs(dy)) + 0.01

    def near(ox: float, oy: float, half: float) -> bool:
        return abs(ox - x) <= half + reach and abs(oy - y) <= half + reach

    widest = _widest()
    obstacles = obstacles_near(world, x, y, reach)
    obstacles += [
        Obstacle.square(o.x, o.y, o.kind.radius)
        for o in world.enemies
        if near(o.x, o.y, widest)
        and o is not enemy
        and not o.dead
        and near(o.x, o.y, o.kind.radius)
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
    game_map, step, body = world.map, move.step_height, clearance(kind, move)

    def blocked(cx: int, cy: int) -> bool:
        if cell_blocks(game_map, cx, cy, z, body, step, x, y):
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
        _girth(world, enemy),
        obstacles_in_the_way(obstacles, z, step),
        blocked,
        walls,
    )
    enemy.z = support_height(game_map, enemy.x, enemy.y, kind.radius)
