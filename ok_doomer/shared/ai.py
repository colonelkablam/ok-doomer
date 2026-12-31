"""What enemies notice and remember (GAME.md, NPC design: layers 2 and 3).

The server runs `think` each tick, after the hits (as `respawn_due`), with
the tick's events. Nothing here is sent: what an enemy knows is the
server's alone (`World.minds`), and what it does about it shows in its
`Enemy` fields (`goal`, `angle`), which are.

**Senses.**
- *Sight*: a living player within the type's `sight` (cells), inside its
  field of view (`fov_degrees`, ahead), with nothing in the way (a full
  wall, a shut door: `line_of_sight`). In the dark (the power off, and
  you not in an exit sign's glow, EXIT_GLOW) only within its `dark_sight`.
  Right beside it (FEEL) it notices you whichever way it faces, dark or
  not. Looked for on its think ticks only (every
  THINK_TICKS, staggered by id: ~10 a second), as Doom's monsters did.
  Seen, it takes the type's `reaction_seconds` to act on it.
- *Hearing*: a noise (a shot, a swing, a door: NOISES) carries so many
  cells, measured along the way a sound goes (`noise_reach`: round
  through doorways, never through walls; a shut door muffles it, costing
  MUFFLE cells more). One that reaches an enemy tells it someone's there,
  and roughly where: no reaction time (it turns to look).
- *Pain*: a hit tells it who did it, and where they are, at once (and
  may stop it in its tracks a moment: shared/brains.py, `stun`).

**Memory.** Per enemy, per player it knows of: where it last sensed them,
when, how (`Sighting`); whether it saw them at its last look. What it
knows fades: a sighting older than the type's `memory_seconds` is
forgotten. Its target is the freshest it knows of (one in sight first).

Then it decides what to do about it, and does it: shared/brains.py
(goals), shared/steering.py (moving). The moment it first acts on someone:
`EnemyAlerted` (for its bark, later).
"""

import heapq
import math
from collections.abc import Iterable
from dataclasses import dataclass

from ok_doomer.shared.brains import GOALS, crash, decide, stun
from ok_doomer.shared.collision import crosses
from ok_doomer.shared.combat import hurt
from ok_doomer.shared.doors import DOUBLE, HINGED
from ok_doomer.shared.enemies import ENEMY_ATTACKS, Enemy, Mind, Sighting
from ok_doomer.shared.events import (
    BossDazed,
    DoorToggled,
    EnemyAlerted,
    EnemyHurt,
    EnemyShoved,
    EnemyStunned,
    Event,
    Exploded,
    Fired,
)
from ok_doomer.shared.mapfile import GameMap
from ok_doomer.shared.raycast import cast_ray
from ok_doomer.shared.sim import door_panels
from ok_doomer.shared.steering import push, routes, shove, slide
from ok_doomer.shared.switches import POWER
from ok_doomer.shared.things import EXIT_SIGN
from ok_doomer.shared.weapons import STAGGER_SECONDS
from ok_doomer.shared.world import World

SHOVED_SECONDS = 0.5  # a shoved boss's slide: a wall in it, this soon, dazes it
SHOVE_DAZE = 1.2  # seconds dazed, shoved into a wall
WAVE_WIDTH = 0.35  # cells: a slam ring's band, behind its front (and a tick's travel)
THINK_TICKS = 6  # an enemy looks round once in this many ticks (10 a second at 60)
FEEL = 1.0  # cells: this near, it notices you behind it
EXIT_GLOW = 2.5  # cells: an exit sign lights you this far, in the dark
MOVED = 0.02  # cells between sensings: they were going somewhere (Sighting.heading)
MUFFLE = 6  # cells: what going through a shut door adds to a noise's way
# How far each noise carries (cells along the way): a weapon's use, by its
# name; a door opening or shutting; a blast, heard where it went off, not
# where it was fired from (so a floppy down a corridor draws them there).
NOISES: dict[str, int] = {
    "staple_gun": 14,
    "nail_gun": 16,
    "disk_drive": 6,
    "mop": 6,
    "keyboard": 7,
    "fists": 4,
    "door": 8,
    "blast": 18,
}


def think(world: World, events: Iterable[Event]) -> None:
    """The server, each tick, after the hits: every living enemy takes in
    the tick's `events` (noises, hits), looks round on its think tick,
    forgets what's too old, and turns towards whoever it's after."""
    if not world.enemies:
        return
    events = list(events)
    for enemy in world.enemies:
        if enemy.dead:
            world.minds.pop(enemy.id, None)
            continue
        mind = world.minds.get(enemy.id)
        if mind is None:
            mind = world.minds[enemy.id] = Mind(home=(enemy.x, enemy.y, enemy.angle))
        _feel_pain(world, enemy, mind, events)
        x0, y0, knock = enemy.x, enemy.y, mind.knock
        slide(world, enemy, mind)
        if world.tick < mind.slam_until:
            _slams(world, enemy, mind, x0, y0, knock)
        if enemy.kind.boss:
            _slid_into(world, enemy, mind, x0, y0, knock)
        _spread(world, enemy, mind)
        if (world.tick + enemy.id) % THINK_TICKS == 0:
            _look(world, enemy, mind)
            _forget(world, enemy, mind)
    for noise in _noises(world, events):
        _hear(world, *noise)
    for enemy in world.enemies:
        if not enemy.dead:
            mind = world.minds[enemy.id]
            _alert(world, enemy, mind)
            decide(world, enemy, mind)


def target(world: World, enemy: Enemy) -> tuple[int, Sighting] | None:
    """Who it's after, and what it knows of them: one in sight first, then
    the freshest; None if it knows of no one (or hasn't reacted yet)."""
    mind = world.minds.get(enemy.id)
    return None if mind is None else mind.target(world.tick)


def line_of_sight(world: World, x: float, y: float, tx: float, ty: float) -> bool:
    """Nothing between (x, y) and (tx, ty) to see past: no full wall (as the
    renderer sees walls), no shut door. Low blocks and furniture don't
    hide anyone (they're below the eye)."""
    distance = math.hypot(tx - x, ty - y)
    if distance < 1e-9:
        return True
    if (world.doors or world.cubicle_doors) and crosses(door_panels(world), x, y, tx, ty):
        return False
    for hit in cast_ray(world.map, x, y, math.atan2(ty - y, tx - x), max_distance=distance):
        if hit.distance >= distance:
            break
        if hit.full:
            return False
    return True


def noise_reach(world: World, x: float, y: float, loudness: int) -> dict[tuple[int, int], int]:
    """The cells a noise at (x, y) carries to, and how far along the way it
    went (cells; a shut door's cell costs MUFFLE more), up to `loudness`."""
    game_map = world.map
    shut = {
        (math.floor(d.x), math.floor(d.y)) for d in world.doors if d.open < 1.0 and not d.opening
    }
    start = (math.floor(x), math.floor(y))
    if not _open(game_map, *start):
        return {}
    out = {start: 0}
    queue = [(0, start)]
    while queue:
        cost, cell = heapq.heappop(queue)
        if cost > out.get(cell, math.inf):
            continue
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nxt = (cell[0] + dx, cell[1] + dy)
            if not _open(game_map, *nxt):
                continue
            step = cost + 1 + (MUFFLE if nxt in shut else 0)
            if step <= loudness and step < out.get(nxt, math.inf):
                out[nxt] = step
                heapq.heappush(queue, (step, nxt))
    return out


def _open(game_map: GameMap, cx: int, cy: int) -> bool:
    return game_map.in_bounds(cx, cy) and not game_map.is_full_wall(cx, cy)


def _feel_pain(world: World, enemy: Enemy, mind: Mind, events: list[Event]) -> None:
    for e in events:
        if isinstance(e, EnemyHurt) and e.enemy_id == enemy.id:
            by = world.players.get(e.by)
            if by is not None and not by.dead:
                _know(world, enemy, mind, e.by, by.x, by.y, "pain")
                shove(world, enemy, mind, by.x, by.y, e.shove)
            stun(world, enemy, mind)
        elif isinstance(e, EnemyShoved) and e.enemy_id == enemy.id:
            _shoved(world, enemy, mind, e)
        elif isinstance(e, EnemyStunned) and e.enemy_id == enemy.id:
            crash(world, enemy, mind, e.seconds, e.by if e.chain else 0)


def _shoved(world: World, enemy: Enemy, mind: Mind, e: EnemyShoved) -> None:
    """Shoved (right-click, the mop: shared/weapons.py, STAGGER_SECONDS):
    pushed back and stopped in its tracks; a boss isn't stopped, nor
    shoved at all mid-charge (it's braced), but its slide into a wall
    dazes it (`_slid_into`)."""
    by = world.players.get(e.by)
    if by is None or by.dead:
        return
    _know(world, enemy, mind, e.by, by.x, by.y, "pain")
    rate = world.config.tick_rate
    if e.slam:
        mind.slam_until = world.tick + round(SHOVED_SECONDS * rate)
        mind.slam, mind.slam_by = e.slam, e.by
    if enemy.kind.boss:
        swing = enemy.swing
        if enemy.swing_at >= 0 and swing is not None and swing.kind == "charge":
            return
        mind.shoved_until = world.tick + round(SHOVED_SECONDS * rate)
    else:
        mind.pain_until = world.tick + round(STAGGER_SECONDS * rate)
    push(world, enemy, mind, by.x, by.y, e.push)


def _slid_into(
    world: World, enemy: Enemy, mind: Mind, x0: float, y0: float, knock: tuple[float, float]
) -> None:
    """A shoved boss whose slide this tick (`knock`, from (x0, y0)) was
    stopped short by a wall: dazed, as a charge into one leaves it
    (SHOVE_DAZE seconds)."""
    if world.tick >= mind.shoved_until or world.tick < mind.daze_until:
        return
    if _stopped_short(world, enemy, x0, y0, knock):
        mind.daze_until = world.tick + round(SHOVE_DAZE * world.config.tick_rate)
        mind.knock, mind.shoved_until = (0.0, 0.0), -1
        world.events.append(BossDazed(world.tick, enemy.id, enemy.type))


def _stopped_short(
    world: World, enemy: Enemy, x0: float, y0: float, knock: tuple[float, float]
) -> bool:
    """Did a wall (or furniture) stop its slide this tick (`knock`, from
    (x0, y0))?"""
    kx, ky = knock
    speed = math.hypot(kx, ky)
    if speed * world.config.dt < 0.01:  # (all but stopped anyway)
        return False
    went = ((enemy.x - x0) * kx + (enemy.y - y0) * ky) / speed
    return went < 0.5 * speed * world.config.dt


def _slams(
    world: World, enemy: Enemy, mind: Mind, x0: float, y0: float, knock: tuple[float, float]
) -> None:
    """Shoved with a mop that slams (WeaponType.slam): into another enemy
    ahead of it, both are hurt; into a wall, it is. Once a shove, by the
    next tick's hits (World.aftermath)."""
    kx, ky = knock
    speed = math.hypot(kx, ky)
    if speed * world.config.dt < 0.01:
        return
    into = [
        e
        for e in world.enemies
        if e is not enemy
        and not e.dead
        and (d := math.hypot(e.x - enemy.x, e.y - enemy.y)) <= enemy.kind.radius + e.kind.radius
        and (e.x - enemy.x) * kx + (e.y - enemy.y) * ky >= 0.5 * d * speed  # within 60 degrees
    ]
    if not into and not _stopped_short(world, enemy, x0, y0, knock):
        return
    mind.slam_until = -1
    for hurt_one in (enemy, *into[:1]):
        world.aftermath.append((hurt_one.id, mind.slam_by, mind.slam, 0.0))


def _look(world: World, enemy: Enemy, mind: Mind) -> None:
    kind = enemy.kind
    half_fov = math.radians(kind.fov_degrees) / 2
    dark = POWER not in world.flags
    signs = [(t.x, t.y) for t in world.map.things_of_type(EXIT_SIGN.name)] if dark else []
    seen = []
    for p in sorted(world.players.values(), key=lambda p: p.id):
        if p.dead:
            continue
        dx, dy = p.x - enemy.x, p.y - enemy.y
        distance = math.hypot(dx, dy)
        lit = not dark or any(math.dist(sign, (p.x, p.y)) <= EXIT_GLOW for sign in signs)
        if distance > (kind.sight if lit else max(kind.dark_sight, FEEL)):
            continue
        if distance > FEEL and _off(math.atan2(dy, dx), enemy.angle) > half_fov:
            continue
        if not line_of_sight(world, enemy.x, enemy.y, p.x, p.y):
            continue
        seen.append(p)
    for pid, s in mind.knows.items():
        s.in_sight = s.in_sight and any(p.id == pid for p in seen)
    for p in seen:
        _know(world, enemy, mind, p.id, p.x, p.y, "sight")


def _know(world: World, enemy: Enemy, mind: Mind, pid: int, x: float, y: float, sense: str) -> None:
    """It senses player `pid` at (x, y). Seen, it acts on it after its
    reaction; heard or hurt, at once. One it already knew of (and could act
    on) it goes on acting on. Heard while in sight: nothing new."""
    old = mind.knows.get(pid)
    if sense == "sound" and old is not None and old.in_sight:
        return
    if sense == "sound" and old is not None and old.sense == "pain" and old.tick == world.tick:
        return  # hurt by the blast it's hearing: it knows who did it, not just where it was
    reaction = round(enemy.kind.reaction_seconds * world.config.tick_rate)
    ready = world.tick + (reaction if sense == "sight" else 0)
    if old is not None:
        ready = min(ready, old.ready_at)
    in_sight = sense == "sight" or (old is not None and old.in_sight)
    heading = old.heading if old is not None else None
    if old is not None and math.hypot(x - old.x, y - old.y) > MOVED:
        heading = math.atan2(y - old.y, x - old.x)  # the way they've gone since
    mind.knows[pid] = Sighting(x, y, world.tick, sense, ready, in_sight, heading=heading)


def _forget(world: World, enemy: Enemy, mind: Mind) -> None:
    """Drop what's older than its memory, and players gone or dead."""
    memory = round(enemy.kind.memory_seconds * world.config.tick_rate)
    for pid in [
        pid
        for pid, s in mind.knows.items()
        if world.tick - s.tick > memory or pid not in world.players or world.players[pid].dead
    ]:
        del mind.knows[pid]


def _noises(world: World, events: list[Event]) -> list[tuple[int, float, float, int]]:
    """The tick's noises: (who made it, x, y, how far it carries)."""
    out = []
    for e in events:
        if isinstance(e, Fired) and e.weapon in NOISES:
            p = world.players.get(e.player_id)
            if p is not None:
                out.append((p.id, p.x, p.y, NOISES[e.weapon]))
        elif isinstance(e, Exploded):
            if e.player_id in world.players:
                out.append((e.player_id, e.x, e.y, NOISES["blast"]))
        elif isinstance(e, DoorToggled):
            p = world.players.get(e.player_id)
            door = next((d for d in world.doors if d.id == e.door_id), None)
            if p is not None and door is not None and door.kind in (HINGED, DOUBLE):
                out.append((p.id, door.x, door.y, NOISES["door"]))
    return out


def _hear(world: World, pid: int, x: float, y: float, loudness: int) -> None:
    listeners = [
        e
        for e in world.enemies
        if not e.dead and math.hypot(e.x - x, e.y - y) <= loudness  # can't be nearer by the way
    ]
    if not listeners:
        return
    reach = noise_reach(world, x, y, loudness)
    for enemy in listeners:
        if (math.floor(enemy.x), math.floor(enemy.y)) in reach:
            _know(world, enemy, world.minds[enemy.id], pid, x, y, "sound")


def _alert(world: World, enemy: Enemy, mind: Mind) -> None:
    """`EnemyAlerted` the moment it first acts on someone; then a boss's
    health is scaled for the players in the game (once)."""
    after = mind.target(world.tick)
    if after is not None and not mind.aware:
        pid, s = after
        world.events.append(EnemyAlerted(world.tick, enemy.id, enemy.type, pid, s.sense))
        if enemy.kind.health_per_player and not mind.scaled:
            mind.scaled = True
            more = enemy.kind.health_per_player * max(0, len(world.players) - 1)
            enemy.max_health += more
            enemy.health += more
    mind.aware = after is not None


def _spread(world: World, enemy: Enemy, mind: Mind) -> None:
    """A tick of a boss's slam ring (`Mind.wave`): out from where it
    slammed at its slam's `wave_speed`; each player on the ground it
    passes under, in sight of the slam, is hit once. Gone past its reach."""
    if mind.wave is None:
        return
    attack = next(
        (ENEMY_ATTACKS[a] for a in enemy.kind.attacks if ENEMY_ATTACKS[a].kind == "slam"), None
    )
    if attack is None:
        mind.wave = None
        return
    x, y, began = mind.wave
    ring = attack.wave_speed * (world.tick - began) * world.config.dt
    if ring > attack.reach:
        mind.wave = None
        return
    width = attack.wave_speed * world.config.dt + WAVE_WIDTH
    for p in world.players.values():
        if p.dead or p.id in mind.wave_hit or not p.on_ground:
            continue
        d = math.hypot(p.x - x, p.y - y) - world.config.movement.radius
        if ring - width <= d <= ring and line_of_sight(world, x, y, p.x, p.y):
            mind.wave_hit.add(p.id)
            hurt(world, p, attack.damage, what=enemy.kind.title)


def _off(a: float, b: float) -> float:
    return abs((a - b + math.pi) % math.tau - math.pi)


# -- what the debug overlay draws (client/automap.py) ---------------------------

ROUTE_STEPS = 40  # the most points of a route drawn


@dataclass(frozen=True, slots=True)
class EnemyView:
    """One enemy as the debug overlay draws it: what it's doing and, where
    the world has its mind (the server's own, as single-player's is: a
    client's copy has none), where it's going and what it remembers."""

    x: float
    y: float
    angle: float
    goal: str
    sight: float  # cells it sees: its dark sight with the power off (you in no exit sign's glow)
    fov: float  # radians, across
    route: tuple[tuple[float, float], ...] = ()  # from it to where it's heading
    knows: tuple[tuple[float, float, bool], ...] = ()  # each player where it thinks; in sight


def enemy_views(world: World) -> list[EnemyView]:
    """The living enemies, for the debug overlay."""
    dark = POWER not in world.flags
    out = []
    for e in world.enemies:
        if e.dead:
            continue
        kind, mind = e.kind, world.minds.get(e.id)
        route: tuple[tuple[float, float], ...] = ()
        knows: tuple[tuple[float, float, bool], ...] = ()
        if mind is not None:
            knows = tuple((s.x, s.y, s.in_sight) for s in mind.knows.values())
            goal = GOALS.get(e.goal)
            where = goal.where(world, e, mind) if goal is not None and goal.where else None
            if where is not None:
                route = _route(world, e.x, e.y, *where)
        sight = kind.dark_sight if dark else kind.sight
        out.append(
            EnemyView(
                e.x, e.y, e.angle, e.goal, sight, math.radians(kind.fov_degrees), route, knows
            )
        )
    return out


def _route(
    world: World, x: float, y: float, gx: float, gy: float
) -> tuple[tuple[float, float], ...]:
    """The way from (x, y) to (gx, gy), as enemies go it (steering.walk_to's
    points, one after another): where it's at, each turn, where it's going."""
    ways = routes(world)
    points = [(x, y)]
    for _ in range(ROUTE_STEPS):
        nx, ny = ways.toward(x, y, gx, gy)
        if math.hypot(nx - x, ny - y) < 1e-6 or (nx, ny) in points:
            break
        points.append((nx, ny))
        if (nx, ny) == (gx, gy):
            break
        x, y = nx, ny
    if points[-1] != (gx, gy):
        points.append((gx, gy))
    return tuple(points)
