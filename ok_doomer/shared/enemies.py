"""Enemies: the world's own things, moved by the server (GAME.md, Enemies
and NPC design). Not bots: a deathmatch bot (ok_doomer/bot/) is a player,
sending a person's inputs; an enemy is an entity the simulation moves with
its own speed, poses and rules.

An enemy type is data (`EnemyType`, registered in ENEMY_TYPES): its numbers,
its attacks (by name: `EnemyAttack`, ENEMY_ATTACKS), the name of its brain
and its personality weights. Registering
one also registers the map thing that places it (same name), so a map puts
an enemy down as it puts a desk. They come in co-op only (`GameMode.
enemies`); other modes ignore their things.

`Enemy` is what changes during play and goes to clients in snapshots, whole,
as players and projectiles do (they come and go: ids say which is which).
What only the server needs to think (memory, a path) will be kept apart
from it, so the wire carries what's drawn and no more.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from ok_doomer.shared.things import ThingType, register_thing_type

if TYPE_CHECKING:  # (mapfile imports things, which imports this)
    from ok_doomer.shared.mapfile import GameMap


@dataclass(frozen=True, slots=True)
class EnemyAttack:
    """What an enemy can do to you (shared/brains.py, the attack goal).
    Melee: a swing in three parts, each so long: the wind-up (it stops
    and raises its arms, still turning to you, slower: the warning you
    can see, and the time to get out of reach), the strike (the hit, at
    the wind-up's end, on everyone then within `reach` and the `arc`,
    by the mop's rules: shared/attacks.py, `in_reach`), and the recovery
    (it stands, open). A hit that stuns it (its pain chance) cancels it."""

    name: str
    kind: str  # "melee" (later "throw": a projectile)
    damage: int
    reach: float  # cells: from its centre to the edge of your body
    arc: float  # degrees either side of the way it faces
    sweep: tuple[float, float]  # walls above its feet: the swing's low and high
    start_within: float  # cells (as `reach`): starts a swing at you this near
    wind_up: float  # seconds
    recovery: float  # seconds, after the strike
    track: float  # winding up, it turns this share of its type's turn rate


ENEMY_ATTACKS: dict[str, EnemyAttack] = {}


def register_enemy_attack(attack: EnemyAttack) -> EnemyAttack:
    if attack.name in ENEMY_ATTACKS:
        raise ValueError(f"enemy attack already registered: {attack.name}")
    ENEMY_ATTACKS[attack.name] = attack
    return attack


# The Drone's: both arms up and down on you (decided 10 Dec 2026). Short of
# the mop's reach (0.85); you walk at twice its speed, so backing off in
# the wind-up makes it miss. ~8 health a second from one standing still.
SWIPE = register_enemy_attack(
    EnemyAttack(
        "swipe",
        "melee",
        damage=10,
        reach=0.6,
        arc=40.0,
        sweep=(0.15, 0.6),
        start_within=0.5,
        wind_up=0.45,
        recovery=0.7,
        track=0.5,
    )
)


@dataclass(frozen=True, slots=True)
class EnemyType:
    name: str  # also its map thing's type
    description: str
    title: str  # who killed you, in messages ("an Office Drone")
    health: int
    radius: float  # cells: half the width of its body (as a player's)
    height: float  # walls: as tall as it's drawn; shots and swings hit it below this
    speed: float  # cells a second, moving (its own gait: the Drone shuffles)
    sight: float  # cells it can see
    dark_sight: float  # in the dark (the power off, away from an exit sign's glow)
    fov_degrees: float  # what it sees across, ahead
    reaction_seconds: float  # seen to acting on it
    memory_seconds: float  # unsensed this long, forgotten (shared/ai.py)
    turn_degrees: float  # a second, turning to face
    pain_chance: float  # a hit stops it in its tracks this often (0..1)
    attacks: tuple[str, ...]  # ENEMY_ATTACKS names: what it can do to you, best first
    brain: str  # which goals it weighs (shared/brains.py, BRAINS)
    # Personality, 0..1: how keen to close in, how wary when hurt, how
    # drawn to a noise. The brain's goals read these when they score.
    weights: Mapping[str, float] = field(default_factory=dict)


ENEMY_TYPES: dict[str, EnemyType] = {}


def register_enemy_type(enemy: EnemyType) -> EnemyType:
    if enemy.name in ENEMY_TYPES:
        raise ValueError(f"enemy type already registered: {enemy.name}")
    for attack in enemy.attacks:
        if attack not in ENEMY_ATTACKS:
            raise ValueError(f"{enemy.name}: no enemy attack {attack!r}")
    ENEMY_TYPES[enemy.name] = enemy
    register_thing_type(ThingType(enemy.name, f"Enemy (co-op): {enemy.description}"))
    return enemy


# The basic grunt, Doom's zombieman: a possessed pen-pusher. Melee for now.
DRONE = register_enemy_type(
    EnemyType(
        "drone",
        "the Office Drone, a possessed pen-pusher",
        title="an Office Drone",
        health=30,  # three staples, or a mop and a staple
        radius=0.25,
        height=0.64,  # the players' build, hunched
        speed=1.6,  # a shuffle: under half a player's walk (3.5)
        sight=12.0,
        dark_sight=3.0,  # its eyes glow; they don't see much
        fov_degrees=110.0,
        reaction_seconds=0.6,
        memory_seconds=8.0,
        turn_degrees=240.0,  # slow to turn (a player turns as fast as the mouse)
        pain_chance=0.5,
        attacks=("swipe",),
        brain="grunt",
        weights={"aggression": 0.7, "caution": 0.2, "curiosity": 0.6},
    )
)


@dataclass(slots=True)
class Enemy:
    id: int  # from World.next_id: never reused on a floor
    type: str  # an ENEMY_TYPES name
    x: float
    y: float
    angle: float  # radians, the way it faces
    health: int
    z: float = 0.0  # its feet (walls)
    goal: str = "idle"  # what it's doing (its brain's current goal): the pose drawn
    hurt_at: int = -1  # the world tick it was last hit (-1: never): the pain pose
    swing_at: int = -1  # the world tick its swing's wind-up began (-1: none): its poses
    dead_at: int = -1  # the world tick it died; -1 alive

    @property
    def dead(self) -> bool:
        return self.dead_at >= 0

    @property
    def kind(self) -> EnemyType:
        return ENEMY_TYPES[self.type]


def enemies_from_map(game_map: "GameMap", first_id: int) -> list[Enemy]:
    """An enemy for each enemy thing in the map, ids from `first_id` on."""
    out: list[Enemy] = []
    for t in game_map.things:
        kind = ENEMY_TYPES.get(t.type)
        if kind is None:
            continue
        out.append(Enemy(first_id + len(out), kind.name, t.x, t.y, t.angle, kind.health))
    return out


# What an enemy knows (shared/ai.py fills it; the server's alone, never
# sent): kept here, with the enemy, so the World can hold it.
@dataclass(slots=True)
class Sighting:
    """What an enemy knows of one player."""

    x: float  # where it last sensed them
    y: float
    tick: int  # when
    sense: str  # how: "sight", "sound" or "pain"
    ready_at: int  # the tick it can act on it (seen: after its reaction)
    in_sight: bool = False  # seen at its last look
    checked: bool = False  # it's been to (x, y) and they weren't there


@dataclass(slots=True)
class Mind:
    """One enemy's memory (World.minds, by enemy id)."""

    knows: dict[int, Sighting] = field(default_factory=dict)  # by player id
    aware: bool = False  # acting on someone (EnemyAlerted when it starts)
    # Its goals (shared/brains.py): where it started (it goes back there),
    # since when it's had the goal it has (Enemy.goal), and the goals' own
    # state: stunned by a hit until; searching round a point until, and
    # the spot it's heading for.
    home: tuple[float, float, float] = (0.0, 0.0, 0.0)  # x, y, angle
    goal_since: int = 0
    pain_until: int = -1
    search_until: int = -1
    search_at: tuple[float, float] = (0.0, 0.0)
    search_spot: tuple[float, float] | None = None
    # Its movement (shared/steering.py): ticks it's been getting nowhere,
    # and a sidestep it's trying to get round something, until a tick.
    stuck: int = 0
    sidestep: float = 0.0  # radians
    sidestep_until: int = -1

    def target(self, now: int) -> tuple[int, Sighting] | None:
        """Who it's after, and what it knows of them: one in sight first,
        then the freshest; None if it knows of no one it can act on yet."""
        ready = {pid: s for pid, s in self.knows.items() if s.ready_at <= now}
        if not ready:
            return None
        pid = max(ready, key=lambda p: (ready[p].in_sight, ready[p].tick, -p))
        return pid, ready[pid]
