"""The World: everything that changes during play, plus the static map."""

import random
from dataclasses import dataclass, field, replace

from ok_doomer.shared.collision import Obstacle
from ok_doomer.shared.config import SimConfig
from ok_doomer.shared.cubicles import CubicleDoor, cubicle_doors_from_map
from ok_doomer.shared.dispensers import Dispenser, dispensers_from_map
from ok_doomer.shared.doors import Door, doors_from_map
from ok_doomer.shared.enemies import ENEMY_TYPES, Enemy, Mind, enemies_from_map
from ok_doomer.shared.events import Event
from ok_doomer.shared.furniture import footprint_obstacles
from ok_doomer.shared.mapfile import GameMap
from ok_doomer.shared.modes import GAME_MODES, missing_requirements
from ok_doomer.shared.pickups import Loot, Pickup, pickups_from_map
from ok_doomer.shared.player import PlayerState
from ok_doomer.shared.routes import Routes
from ok_doomer.shared.screens import Screen, desk_screens
from ok_doomer.shared.shots import Projectile
from ok_doomer.shared.switches import Switch, initial_flags, switches_from_map
from ok_doomer.shared.things import PASS_COLOURS, THING_TYPES


@dataclass(slots=True)
class World:
    map: GameMap
    mode: str
    config: SimConfig
    rng: random.Random
    players: dict[int, PlayerState] = field(default_factory=dict)
    tick: int = 0
    # Events emitted since the last drain_events(). Consumers drain each frame/tick.
    events: list[Event] = field(default_factory=list)
    # Footprints of blocking things placed in the map (static; enemies are
    # bodies of their own: sim.enemy_bodies).
    obstacles: tuple[Obstacle, ...] = ()
    # Cubicle screens on desk tops (static, part of the map).
    screens: tuple[Screen, ...] = ()
    # Doors and how far open each is (ok_doomer/shared/doors.py).
    doors: list[Door] = field(default_factory=list)
    # Pickups (ID passes) and the passes the team holds (ok_doomer/shared/pickups.py).
    pickups: list[Pickup] = field(default_factory=list)
    passes: set[str] = field(default_factory=set)
    # Switches and the level flags they set (ok_doomer/shared/switches.py): power.
    switches: list[Switch] = field(default_factory=list)
    # Dispensers (the water cooler) and what each has given whom
    # (ok_doomer/shared/dispensers.py).
    dispensers: list[Dispenser] = field(default_factory=list)
    # Toilet cubicle doors, open or shut (ok_doomer/shared/cubicles.py).
    cubicle_doors: list[CubicleDoor] = field(default_factory=list)
    flags: set[str] = field(default_factory=set)
    # The lift ride up: seconds into it, or -1 (not riding). It starts when
    # everyone's in a lift car with its doors shut (ok_doomer/shared/sim.py).
    ride: float = -1.0
    complete: bool = False  # everyone left by lift (LevelComplete)
    # Things fired, in flight (shared/projectiles.py); ids for them (and,
    # later, other things that come and go), never reused on a floor.
    projectiles: list[Projectile] = field(default_factory=list)
    next_id: int = 1
    # Enemies (shared/enemies.py), alive and dead (the dead lie where they
    # fell), in id order: co-op's, placed by the map.
    enemies: list[Enemy] = field(default_factory=list)
    # What each enemy knows (shared/ai.py), by enemy id: the server's alone.
    minds: dict[int, Mind] = field(default_factory=dict)
    # The enemies' routes over this floor (shared/steering.py): built when
    # first wanted, kept (each goal's flow field worked out once).
    routes: Routes | None = None
    # `obstacles` by the map cells each covers (indices into it), for
    # finding those near a point: built when first wanted (sim.obstacles_near).
    obstacle_cells: dict[tuple[int, int], list[int]] | None = None
    # The team's lives left (shared/runs.py); -1: not counted (deathmatch).
    lives: int = -1
    # The deathmatch round, or the campaign's run (shared/runs.py), is over,
    # and the next starts at this tick; -1 playing.
    over_until: int = -1
    # Taken pickups coming back (deathmatch ammo): pickup id -> world tick.
    returns: dict[int, int] = field(default_factory=dict)
    # What enemies carry (a map's `drops=`): enemy id -> its pickup's id. The
    # pickup's taken (out of sight) until the enemy dies, then lies where it
    # fell (combat.hurt_enemy). Where that is isn't sent: each end puts it by
    # the body (`place_drops`), which is.
    drops: dict[int, int] = field(default_factory=dict)
    # Weapons a boss dropped, each one player's (shared/loot.py), by id.
    loot: list[Loot] = field(default_factory=list)
    # What the enemies' own moves did to them, for the next tick's hits
    # (attacks.resolve_attacks): (enemy id, by player, damage, seconds frozen).
    aftermath: list[tuple[int, int, int, float]] = field(default_factory=list)
    # When everyone may next be told who the lift's waiting for (sim.py).
    tell_waiting: int = 0


class ModeNotSupported(ValueError):
    pass


def for_mode(game_map: GameMap, mode: str) -> GameMap:
    """The map as `mode` plays it: without what's only there playing alone
    (`alone=yes`), or, alone, what isn't (`alone=no`)."""
    unwanted = "no" if GAME_MODES[mode].single else "yes"
    things = tuple(t for t in game_map.things if t.prop("alone") != unwanted)
    return game_map if len(things) == len(game_map.things) else replace(game_map, things=things)


def new_world(
    game_map: GameMap, mode: str, config: SimConfig | None = None, seed: int = 0
) -> World:
    game_map = for_mode(game_map, mode)
    missing = missing_requirements(game_map, mode)
    if missing:
        raise ModeNotSupported(f"{game_map.name!r} can't be played as {mode}: {', '.join(missing)}")
    obstacles = tuple(
        ob
        for t in game_map.things
        if THING_TYPES[t.type].blocking
        for ob in (
            footprint_obstacles(t)
            if THING_TYPES[t.type].footprints
            else [Obstacle.square(t.x, t.y, THING_TYPES[t.type].radius)]
        )
    )
    enemies = enemies_from_map(game_map, first_id=1) if GAME_MODES[mode].enemies else []
    pickups = pickups_from_map(game_map)
    drops = {}
    enemy_things = [t for t in game_map.things if t.type in ENEMY_TYPES] if enemies else []
    for enemy, thing in zip(enemies, enemy_things, strict=True):
        carried = thing.prop("drops")
        if carried is not None:  # with it, out of sight, until it's dropped
            drops[enemy.id] = len(pickups)
            pickups.append(Pickup(len(pickups), carried, enemy.x, enemy.y, enemy.z, taken=True))
    config = config or SimConfig()
    return World(
        game_map,
        mode,
        config,
        random.Random(seed),
        obstacles=obstacles,
        screens=tuple(desk_screens(game_map)),
        doors=doors_from_map(game_map),
        pickups=pickups,
        switches=switches_from_map(game_map),
        dispensers=dispensers_from_map(game_map),
        cubicle_doors=cubicle_doors_from_map(game_map),
        flags=initial_flags(game_map),
        passes=set(PASS_COLOURS) if GAME_MODES[mode].all_passes else set(),
        enemies=enemies,
        lives=config.combat.lives if GAME_MODES[mode].runs else -1,
        next_id=1 + len(enemies),
        drops=drops,
    )


# A drop lies on the body, not under it: at the floor, the body's sprite
# (drawn over boxes at the same spot) hid it (the user, 22 Dec 2026).
# 0.1 rests it on a lying body; within the pickup's reach (HEIGHT_REACH).
DROP_ON_BODY = 0.1


def place_drops(world: World) -> None:
    """Each dead enemy's drop where its body lies (alive, it's carried: its
    pickup's taken, so where it is doesn't matter)."""
    for enemy in world.enemies:
        pickup_id = world.drops.get(enemy.id)
        if pickup_id is not None and enemy.dead:
            pickup = world.pickups[pickup_id]
            pickup.x, pickup.y = enemy.x, enemy.y
            pickup.z = world.map.floor_at(enemy.x, enemy.y) + DROP_ON_BODY


def drain_events(world: World) -> list[Event]:
    events, world.events = world.events, []
    return events
