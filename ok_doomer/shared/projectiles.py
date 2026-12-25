"""Projectiles: things fired that fly until they hit something (staples,
and memos the Middle Manager throws).

An entity in the World (`World.projectiles`), with an id (they come and go,
so snapshots carry them whole, as players), its owner's id (a player's, or
an enemy's as -id: shared/shots.py, `thrower`), where it is and its
velocity. An enemy's (`throw`) leaves its hand aimed at someone's middle. Fired
by the server's tick (shared/attacks.py) from the shooter's eye, the way
they face and look; moved each tick in sub-steps (SUBSTEP: none can pass
through a wall or a player between ticks), and stopped by:

- a full wall, or the map's edge;
- a low block or raised floor, or the floor, if it's below its top (a
  staple flies over a desk, not through it);
- the ceiling;
- furniture, below its top;
- a player (not its owner): a circle of the body's radius, as tall as
  they're drawn (`sim.hit_span`: shorter crouched, the feet tucked up in
  the air). That one's hit (`flight`
  returns who; shared/attacks.py hurts them);
- a living enemy: a circle of its type's radius, from its feet to its
  height. Hit as a player is; an enemy's throw stops there, harmless
  (they don't fight each other).

- a shut door or cubicle door (what of it is shut: a door's jambs always,
  its leaf until it's open; `sim.door_panels`), tested as the line it
  flew this sub-step crossing it (a door's thinner than a sub-step).

One that's flown LIFE_SECONDS is gone.

`flight` says where each stopped, and whom it hit if anyone: an explosive
one (a floppy) goes off there (shared/attacks.py).
"""

import math

from ok_doomer.shared.collision import crosses
from ok_doomer.shared.enemies import Enemy, EnemyAttack, jitter
from ok_doomer.shared.player import PlayerState
from ok_doomer.shared.rounding import kept
from ok_doomer.shared.shots import Projectile, enemy_owner
from ok_doomer.shared.sim import door_panels, eye_height, hit_span, obstacles_near
from ok_doomer.shared.weapons import WeaponType
from ok_doomer.shared.world import World

SUBSTEP = 0.1  # cells (or walls) at most between collision tests
LIFE_SECONDS = 2.0
MUZZLE = 0.05  # cells beyond the body's edge: where a shot starts


def launch(
    x: float, y: float, eye: float, angle: float, pitch: float, speed: float, radius: float
) -> tuple[float, float, float, float, float, float]:
    """Where a shot from an eye at (x, y, eye) starts (just beyond the body,
    `radius`), and its velocity, the way it faces and looks: (x, y, z, vx,
    vy, vz). The server's shots and a client's stand-ins (client/standin.py)
    start alike. Each kept short, as all the simulation sends
    (shared/rounding.py)."""
    cos_p = math.cos(pitch)
    out = radius + MUZZLE  # along the line you look along: on it, so on the crosshair
    return (
        kept(x + math.cos(angle) * cos_p * out),
        kept(y + math.sin(angle) * cos_p * out),
        kept(eye + math.sin(pitch) * out),
        kept(math.cos(angle) * cos_p * speed),
        kept(math.sin(angle) * cos_p * speed),
        kept(math.sin(pitch) * speed),
    )


def scatter(weapon: WeaponType, shooter: int, left: int, angle: float) -> float:
    """The way a shot really goes, aimed at `angle`: off by up to the
    weapon's `spread` either side, more often near the middle. Sideways
    only, as Doom's: aiming level, your eye's barely under the top of a
    Drone's head, and half of any scatter up and down went over it.
    Not the world's random numbers: worked out from who fired and the ammo
    they had `left` after it, which their client knows too, so the shot it
    draws on the click (client/standin.py) goes where the server's does."""
    if not weapon.spread:
        return angle
    off = jitter(shooter, left, 1) + jitter(shooter, left, 2) - 1.0  # -1..1, a peak at 0
    return angle + math.radians(weapon.spread) * off


def fire(world: World, shooter: PlayerState, weapon: WeaponType) -> Projectile:
    """A projectile from `shooter`'s eye, the way they face and look, give
    or take the weapon's spread."""
    move = world.config.movement
    eye = shooter.z + eye_height(shooter, move)
    left = shooter.ammo.get(weapon.ammo, 0)
    angle = scatter(weapon, shooter.id, left, shooter.angle)
    start = launch(shooter.x, shooter.y, eye, angle, shooter.pitch, weapon.speed, move.radius)
    shot = Projectile(world.next_id, weapon.name, shooter.id, *start, world.tick)
    world.next_id += 1
    world.projectiles.append(shot)
    return shot


HAND = 0.8  # of an enemy's height: where a throw leaves its hand


def throw(
    world: World, enemy: Enemy, attack: EnemyAttack, tx: float, ty: float, tz: float
) -> Projectile:
    """`enemy` throws `attack`'s projectile at (tx, ty, tz) (someone's
    middle), off by up to its `aim_spread` either way (the world's random
    numbers: the server's, sent as the shot)."""
    z = enemy.z + enemy.kind.height * HAND
    angle = math.atan2(ty - enemy.y, tx - enemy.x)
    angle += math.radians(attack.aim_spread) * world.rng.uniform(-1.0, 1.0)
    pitch = math.atan2(tz - z, max(1e-6, math.hypot(tx - enemy.x, ty - enemy.y)))
    enemy.angle = angle % math.tau  # it faces where it threw
    start = launch(enemy.x, enemy.y, z, angle, pitch, attack.speed, enemy.kind.radius)
    shot = Projectile(world.next_id, attack.name, enemy_owner(enemy.id), *start, world.tick)
    world.next_id += 1
    world.projectiles.append(shot)
    return shot


def flight(world: World) -> list[tuple[Projectile, PlayerState | Enemy | None]]:
    """Move every projectile one tick; those that hit something are gone.
    The ones that stopped, and the body (a player's or an enemy's) each
    hit; None: a wall, the floor, furniture, or its time was up. One stopped
    by something solid is left just short of it, on the side it came from."""
    dt = world.config.dt
    life = round(LIFE_SECONDS * world.config.tick_rate)
    hits: list[tuple[Projectile, PlayerState | Enemy | None]] = []
    flying = []
    doors = door_panels(world) if world.projectiles else []
    for shot in world.projectiles:
        if world.tick - shot.born >= life:
            hits.append((shot, None))
            continue
        speed = math.sqrt(shot.vx**2 + shot.vy**2 + shot.vz**2)
        steps = max(1, math.ceil(speed * dt / SUBSTEP))
        stopped = False
        for _ in range(steps):
            x0, y0, z0 = shot.x, shot.y, shot.z
            shot.x += shot.vx * dt / steps
            shot.y += shot.vy * dt / steps
            shot.z += shot.vz * dt / steps
            victim = body_hit(world, shot)
            if victim is not None:
                hits.append((shot, victim))
                stopped = True
                break
            if solid(world, shot) or crosses(doors, x0, y0, shot.x, shot.y):
                shot.x, shot.y, shot.z = x0, y0, z0
                hits.append((shot, None))
                stopped = True
                break
        if not stopped:
            shot.x, shot.y, shot.z = kept(shot.x), kept(shot.y), kept(shot.z)  # (rounding.py)
            flying.append(shot)
    world.projectiles = flying
    return hits


def solid(world: World, shot: Projectile) -> bool:
    """Is the point it's at inside something that stops it?"""
    game_map = world.map
    cx, cy = math.floor(shot.x), math.floor(shot.y)
    if not game_map.in_bounds(cx, cy):
        return True
    if shot.z <= game_map.floor_at(shot.x, shot.y) or shot.z >= game_map.ceiling_height(cx, cy):
        return True  # a wall (its floor's infinite), a block, the floor; the ceiling
    return any(
        abs(shot.x - ob.x) <= ob.half_x and abs(shot.y - ob.y) <= ob.half_y and shot.z < ob.top
        for ob in obstacles_near(world, shot.x, shot.y, 0.0)
    )


def body_hit(world: World, shot: Projectile) -> PlayerState | Enemy | None:
    """The player (not its owner) or living enemy whose body it's in, if any:
    players first, each by id."""
    move = world.config.movement
    for p in sorted(world.players.values(), key=lambda p: p.id):
        if p.id == shot.owner or p.dead:
            continue
        if math.hypot(p.x - shot.x, p.y - shot.y) > move.radius:
            continue
        bottom, top = hit_span(p, world.config)
        if p.z + bottom <= shot.z <= p.z + top:
            return p
    for e in world.enemies:
        if e.dead:
            continue
        kind = e.kind
        if math.hypot(e.x - shot.x, e.y - shot.y) <= kind.radius and (
            e.z <= shot.z <= e.z + kind.height
        ):
            return e
    return None
