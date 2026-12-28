"""What a weapon hits, by its kind: registered functions (ATTACKS).

The simulation decides that a player fired (`Fired`, shared/sim.py); the
server's tick then works out what each shot or swing hit (`resolve_attacks`,
right after `step`, as `respawn_due` is), and hurts them (shared/combat.py).
Kept out of `step` because hurting can kill, and dying respawns through
shared/spawn.py, which the simulation is a dependency of.

Projectiles (staples): fired from the eye (shared/projectiles.py), they
fly on each tick, and whoever one hits is hurt by its weapon's damage.
One that bursts (a floppy: `WeaponType.blast`) goes off where it stops,
on a body or not (`explode`): everyone near is hurt, less the further out,
unless something's between them and it (a wall, a shut door, a desk with
the blast below its top: cover works), and enemies crash (`stun`). Not
whoever fired it, nor in the campaign their team mates.
An enemy's throw (a memo: shared/brains.py) flies the same, and hurts the
player it hits by its attack's damage (an enemy it hits, not at all,
unless a block sent it back).

What a weapon's level changes (weapons.LEVELS) is read off the weapon as it
is at that level (`at_level`).

Melee (the mop): everyone whose body is within reach (cells, from your
centre to the edge of theirs), inside the arc in front of you (widened by
how wide they look from where you are, so someone right in front of you is
hit even a little off centre), whose body the swing's heights overlap, and
not behind a wall (the DDA, as the renderer sees walls) or a block taller
than the swing, or a shut door. A wide arc hits everyone in it. Living
enemies are hit alike, by their type's radius and height. An enemy's swing
(shared/brains.py) is worked out the same way, and hits players only.
"""

import math
from collections.abc import Callable
from typing import Any

from ok_doomer.shared.collision import ThinWall, crosses
from ok_doomer.shared.combat import blocked, hurt, hurt_enemy, strike
from ok_doomer.shared.enemies import ENEMY_ATTACKS, ENEMY_TYPES, Enemy
from ok_doomer.shared.events import EnemyDied, EnemyShoved, EnemyStunned, Exploded, Fired, Shoved
from ok_doomer.shared.mapfile import GameMap
from ok_doomer.shared.modes import GAME_MODES
from ok_doomer.shared.player import PlayerState
from ok_doomer.shared.projectiles import fire, flight, turn_back
from ok_doomer.shared.raycast import cast_ray
from ok_doomer.shared.rounding import kept
from ok_doomer.shared.shots import Projectile, thrower
from ok_doomer.shared.sim import body_height, door_panels, hit_span
from ok_doomer.shared.specials import damage
from ok_doomer.shared.weapons import DISK_DRIVE, MAX_LEVEL, WeaponType, at_level, in_hand
from ok_doomer.shared.world import World

BLAST_BACK = 0.05  # cells

Attack = Callable[[World, PlayerState, WeaponType], None]
ATTACKS: dict[str, Attack] = {}


def register_attack(kind: str) -> Callable[[Attack], Attack]:
    def register(attack: Attack) -> Attack:
        ATTACKS[kind] = attack
        return attack

    return register


def resolve_attacks(world: World) -> None:
    """The hits of everything fired in the step just taken (the server, each
    tick, after `step`), then everything in flight moves on, and hits."""
    _aftermath(world)
    fired = [e for e in world.events if isinstance(e, Fired) and e.tick == world.tick - 1]
    for event in fired:
        attacker = world.players.get(event.player_id)
        if attacker is None or attacker.dead:
            continue  # killed by an earlier swing this same tick
        weapon = at_level(event.weapon, attacker.levels.get(event.weapon, 1))
        ATTACKS[weapon.kind](world, attacker, weapon)
    for shot, victim in flight(world):
        if shot.kind in ENEMY_ATTACKS:
            _thrown(world, shot, victim)
            continue
        weapon = at_level(shot.kind, shot.level)
        owner = world.players.get(shot.owner)
        if victim is not None:
            hit = damage(owner, weapon)
            blockable = _from(shot)
            if weapon.blast:  # a block takes its share of it, not the lot
                blockable["thrown"] = False
            strike(world, victim, hit, by=shot.owner, shove=weapon.shove, **blockable)
            _stun(world, victim, weapon, shot.owner)
        if weapon.blast:
            _burst(world, shot, weapon, victim)
    shoves = [e for e in world.events if isinstance(e, Shoved) and e.tick == world.tick - 1]
    for shoved in shoves:
        attacker = world.players.get(shoved.player_id)
        if attacker is not None and not attacker.dead:
            level = attacker.levels.get(shoved.weapon, 1)
            shove(world, attacker, at_level(shoved.weapon, level))
    _chain(world)


def _aftermath(world: World) -> None:
    """What last tick's thinking left to do (World.aftermath): enemies
    shoved into things (shared/ai.py) and ones whose blow was blocked
    (shared/brains.py). Here, so they're hurt and frozen as by any hit."""
    for enemy_id, by, amount, seconds in world.aftermath:
        enemy = next((e for e in world.enemies if e.id == enemy_id and not e.dead), None)
        if enemy is None:
            continue
        if amount:
            hurt_enemy(world, enemy, amount, by, shove=0.0)
        if seconds and not enemy.dead:
            world.events.append(EnemyStunned(world.tick, enemy.id, enemy.type, by, seconds))
    world.aftermath.clear()


def _thrown(world: World, shot: Projectile, victim: PlayerState | Enemy | None) -> None:
    """An enemy's throw stopped: on a player, its attack's damage, and
    blocked by a keyboard that can (`reflect`), it goes back; on an enemy,
    nothing, unless it had been sent back."""
    amount = ENEMY_ATTACKS[shot.kind].damage
    if isinstance(victim, Enemy):
        if thrower(shot) is None:
            hurt_enemy(world, victim, amount, by=shot.owner)
        return
    if victim is None:
        return
    weapon = in_hand(victim.weapon, victim.levels)
    back = weapon is not None and weapon.reflect and blocked(victim, amount, **_from(shot)) > 0
    hurt(world, victim, amount, what=_title(world, shot), **_from(shot))
    if back:
        turn_back(world, shot, victim)


def _chain(world: World) -> None:
    """Enemies killed while frozen by a drive that chains (WeaponType.chain)
    burst where they stood, as its floppies do; and any that kills, frozen
    too, and so on."""
    done: set[int] = set()
    weapon = at_level(DISK_DRIVE.name, MAX_LEVEL)
    while True:
        fallen = {e.enemy_id for e in world.events if isinstance(e, EnemyDied)} - done
        if not fallen:
            return
        done |= fallen
        for enemy in world.enemies:
            mind = world.minds.get(enemy.id)
            if enemy.id in fallen and mind and mind.chain_by and world.tick < mind.crashed_until:
                middle = kept(enemy.z + enemy.kind.height / 2)
                at = kept(enemy.x), kept(enemy.y), middle
                explode(world, mind.chain_by, weapon, at, None)


def _burst(
    world: World, shot: Projectile, weapon: WeaponType, struck: PlayerState | Enemy | None
) -> None:
    """`shot` goes off where it stopped (`explode`)."""
    # Stopped by a wall, it goes off BLAST_BACK short of it: a hair's breadth
    # off, rounding it (`kept`) put it inside, and the blast went through.
    speed = math.sqrt(shot.vx**2 + shot.vy**2 + shot.vz**2)
    back = BLAST_BACK / speed if struck is None and speed > 0.0 else 0.0
    x, y = kept(shot.x - shot.vx * back), kept(shot.y - shot.vy * back)
    explode(world, shot.owner, weapon, (x, y, kept(shot.z - shot.vz * back)), struck)


def explode(
    world: World,
    by: int,
    weapon: WeaponType,
    at: tuple[float, float, float],
    struck: PlayerState | Enemy | None,
) -> None:
    """Player `by`'s `weapon` bursts `at` (x, y, z): `weapon.splash` to every
    body it can reach there, falling to nothing `weapon.blast` cells from
    its middle to the nearest of the body; but not to `struck`, whom the
    shot hit (they've had its `damage`), nor to whoever fired it, nor to
    players where there are enemies to fight (co-op: he bursts them round
    the Caretaker). Berserk, double. Enemies it reaches crash
    (`WeaponType.stun`)."""
    x, y, z = at
    world.events.append(Exploded(world.tick, by, weapon.name, x, y, z))
    owner = world.players.get(by)
    times = damage(owner, weapon) / weapon.damage
    doors = door_panels(world)
    bodies: list[PlayerState | Enemy] = []
    if not GAME_MODES[world.mode].enemies:
        bodies += sorted(world.players.values(), key=lambda p: p.id)
    for target in (*bodies, *world.enemies):
        if target is struck or target is owner or target.dead:
            continue
        if isinstance(target, Enemy):
            radius, (bottom, top) = target.kind.radius, (0.0, target.kind.height)
        else:
            radius, (bottom, top) = world.config.movement.radius, hit_span(target, world.config)
        across = max(0.0, math.hypot(target.x - x, target.y - y) - radius)
        up = max(0.0, target.z + bottom - z, z - (target.z + top))
        share = 1.0 - math.hypot(across, up) / weapon.blast
        if share <= 0.0 or not _clear(world.map, doors, x, y, target.x, target.y, z):
            continue
        amount = weapon.splash * share * times
        strike(world, target, round(amount), by=by, shove=weapon.shove, source=(x, y))
        _stun(world, target, weapon, by)


def _stun(world: World, target: PlayerState | Enemy, weapon: WeaponType, by: int) -> None:
    if weapon.stun and isinstance(target, Enemy) and not target.dead:
        world.events.append(
            EnemyStunned(world.tick, target.id, target.type, by, weapon.stun, weapon.chain)
        )


def _from(shot: Projectile) -> dict[str, Any]:
    """Where a thrown thing came from (back along its way), to block it."""
    return {"source": (shot.x - shot.vx, shot.y - shot.vy), "thrown": True}


def shove(world: World, attacker: PlayerState, weapon: WeaponType) -> None:
    """A shove (right-click: shared/weapons.py, STAGGER_SECONDS): every
    enemy in its reach and arc pushed back (`EnemyShoved`; shared/ai.py
    moves them). Players aren't shoved."""
    move = world.config.movement
    heights = (attacker.z, attacker.z + body_height(attacker, move) * 0.95)
    for target in in_reach(world, attacker, weapon.alt_reach, weapon.alt_arc, heights):
        if isinstance(target, Enemy):
            push = weapon.push * target.kind.heft
            world.events.append(
                EnemyShoved(world.tick, target.id, target.type, attacker.id, push, weapon.slam)
            )


def _title(world: World, shot: Projectile) -> str:
    """Who threw it, as messages say ("a Middle Manager")."""
    by = thrower(shot)
    enemy = next((e for e in world.enemies if e.id == by), None)
    return ENEMY_TYPES[enemy.type].title if enemy is not None else "something thrown"


@register_attack("projectile")
def projectile(world: World, attacker: PlayerState, weapon: WeaponType) -> None:
    fire(world, attacker, weapon)


@register_attack("melee")
def melee(world: World, attacker: PlayerState, weapon: WeaponType) -> None:
    move = world.config.movement
    top = min(weapon.sweep[1], body_height(attacker, move) * 0.95)
    low, high = attacker.z + weapon.sweep[0], attacker.z + top
    for target in in_reach(world, attacker, weapon.reach, weapon.arc, (low, high)):
        hit = damage(attacker, weapon)
        strike(
            world, target, hit, by=attacker.id, shove=weapon.shove, source=(attacker.x, attacker.y)
        )


def in_reach(
    world: World,
    attacker: PlayerState | Enemy,
    reach: float,
    arc_degrees: float,
    heights: tuple[float, float],
    enemies: bool = True,
) -> list[PlayerState | Enemy]:
    """The living players a swing from `attacker` reaches (see the module
    docstring), by id, then (`enemies`) the living enemies it reaches."""
    doors = door_panels(world)
    out: list[PlayerState | Enemy] = []
    targets: list[PlayerState | Enemy] = sorted(world.players.values(), key=lambda p: p.id)
    if enemies:
        targets += world.enemies
    for target in targets:
        if target is attacker or target.dead:
            continue
        if isinstance(target, Enemy):
            radius, (bottom, top) = target.kind.radius, (0.0, target.kind.height)
        else:
            radius, (bottom, top) = world.config.movement.radius, hit_span(target, world.config)
        dx, dy = target.x - attacker.x, target.y - attacker.y
        distance = math.hypot(dx, dy)
        if distance - radius > reach:
            continue
        if distance > 1e-9:
            off = _angle_between(math.atan2(dy, dx), attacker.angle)
            looks = math.asin(min(1.0, radius / distance))  # half their width, seen from here
            if off > math.radians(arc_degrees) + looks:
                continue
        if target.z + bottom >= heights[1] or target.z + top <= heights[0]:
            continue
        if not _clear(world.map, doors, attacker.x, attacker.y, target.x, target.y, heights[1]):
            continue
        out.append(target)
    return out


def _angle_between(a: float, b: float) -> float:
    return abs((a - b + math.pi) % math.tau - math.pi)


def _clear(
    game_map: GameMap, doors: list[ThinWall], x: float, y: float, tx: float, ty: float, top: float
) -> bool:
    """Nothing between (x, y) and (tx, ty) stops a swing whose top is at
    height `top`: no wall, no block as tall, no shut door."""
    distance = math.hypot(tx - x, ty - y)
    if distance < 1e-9:
        return True
    if crosses(doors, x, y, tx, ty):
        return False
    for hit in cast_ray(game_map, x, y, math.atan2(ty - y, tx - x), max_distance=distance):
        if hit.distance >= distance:
            break
        if hit.full or hit.top >= top:
            return False
    return True
