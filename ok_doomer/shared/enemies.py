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

from ok_doomer.shared.things import PASS_COLOURS, ThingType, register_thing_type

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
    (it stands, open). A hit that stuns it (its pain chance) cancels it.
    Each wind-up is its own length, `wind_up` give or take `wind_up_spread`
    (`wind_up_ticks`: from the enemy and when it started, so the client
    works out the same without being sent it), so you can't learn the beat.

    A throw (`kind` "throw") has the same three parts: the wind-up, the
    throw (a projectile, the attack's name its kind, at `speed`, aimed at
    their middle give or take `aim_spread` degrees: shared/projectiles.py,
    `throw`), the recovery. Started at anyone within `start_within` it can
    see, in front of it within `arc`; `reach` and `sweep` aren't used.
    A throw of `count` (a volley: a boss's) fans them `fan` degrees across.

    A boss's moves (shared/bosses.py) are two more kinds. A charge
    ("charge"): the wind-up (crouched, turning after you), then a rush
    straight ahead at `speed` for up to `reach` cells, `damage` to the
    first player it runs into (and it stops); into a wall, it's dazed
    `daze` seconds. Started at someone it can see between `start_beyond`
    and `start_within` cells. A slam ("slam"): the wind-up, then a ring
    along the floor from its feet at `wave_speed` out to `reach` cells,
    `damage` to each player on the ground it passes under (jump it).
    Started at someone within `start_within`."""

    name: str
    kind: str  # "melee" or "throw"
    damage: int
    reach: float  # cells: from its centre to the edge of your body
    arc: float  # degrees either side of the way it faces
    sweep: tuple[float, float]  # walls above its feet: the swing's low and high
    start_within: float  # cells (as `reach`): starts a swing at you this near
    wind_up: float  # seconds, on average
    recovery: float  # seconds, after the strike
    track: float  # winding up, it turns this share of its type's turn rate
    wind_up_spread: float = 0.0  # seconds either side of `wind_up`, swing to swing
    speed: float = 0.0  # a throw's: cells a second
    aim_spread: float = 0.0  # a throw's: degrees off their middle, at most, either way
    count: int = 1  # a throw's: how many at once (a volley)
    fan: float = 0.0  # a volley's: degrees across, first to last
    enraged_count: int = 0  # a volley's: this many more, enraged
    start_beyond: float = 0.0  # a charge's: not at anyone nearer
    daze: float = 0.0  # a charge's: seconds dazed, run into a wall
    wave_speed: float = 0.0  # a slam's: cells a second, its ring


ENEMY_ATTACKS: dict[str, EnemyAttack] = {}


def register_enemy_attack(attack: EnemyAttack) -> EnemyAttack:
    if attack.name in ENEMY_ATTACKS:
        raise ValueError(f"enemy attack already registered: {attack.name}")
    ENEMY_ATTACKS[attack.name] = attack
    return attack


# The Drone's: both arms up and down on you (decided 10 Dec 2026). Short of
# the mop's reach (0.85); you walk at twice its speed, so backing off in
# the wind-up makes it miss. Its wind-up 0.25-0.45 s (11 Dec 2026, after
# play: 0.45 every time was too slow and too regular). ~9 health a second
# from one standing still.
SWIPE = register_enemy_attack(
    EnemyAttack(
        "swipe",
        "melee",
        damage=10,
        reach=0.6,
        arc=40.0,
        sweep=(0.15, 0.6),
        start_within=0.5,
        wind_up=0.35,
        recovery=0.7,
        track=0.5,
        wind_up_spread=0.1,
    )
)


# The Middle Manager's (decided 20 Dec 2026): a memo, screwed up and thrown
# overarm. Slow enough to dodge at its range (from 6 cells it takes 0.6 s,
# and the wind-up shows 0.4-0.6 s before), a little less than a staple's
# hurt. About 4 health a second from one throwing at you, all hitting.
MEMO = register_enemy_attack(
    EnemyAttack(
        "memo",
        "throw",
        damage=8,
        reach=0.0,
        arc=15.0,
        sweep=(0.0, 0.0),
        start_within=10.0,
        wind_up=0.5,
        recovery=0.6,
        track=0.8,
        wind_up_spread=0.1,
        speed=10.0,
        aim_spread=3.0,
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
    # How it moves after you (shared/steering.py, `veer`): it swerves up to
    # `weave` degrees either side of straight at you, on its own rhythm and
    # leaning to its own side, so a group comes at you spread out, not in
    # a line; each one's pace is its type's give or take `pace_spread` (a
    # share). Hit, it's shoved back `knock` cells a point of damage.
    weave: float = 0.0
    pace_spread: float = 0.0
    knock: float = 0.0
    # How far a shove moves it (right-click, the mop: shared/weapons.py),
    # times the weapon's `push`: 1, the full push; a heavier enemy less.
    heft: float = 1.0
    # One that throws: chasing someone it can see, it stops `keep_range`
    # cells off (0: it closes in), and nearer than `too_close` it backs off
    # (shared/brains.py, back_off).
    keep_range: float = 0.0
    too_close: float = 0.0
    # Personality, 0..1: how keen to close in, how wary when hurt, how
    # drawn to a noise. The brain's goals read these when they score.
    weights: Mapping[str, float] = field(default_factory=dict)
    # A boss's (shared/bosses.py): more health for each player in the game
    # past the first (counted when it first acts on someone); enraged
    # below `enrage_at` of its most health, it walks `enraged_pace` times
    # as fast and winds up in 1/`enraged_haste` of the time.
    health_per_player: int = 0
    enrage_at: float = 0.0
    enraged_pace: float = 1.0
    enraged_haste: float = 1.0
    boss: bool = False  # its health is shown on a bar (client), its title named


ENEMY_TYPES: dict[str, EnemyType] = {}


def register_enemy_type(enemy: EnemyType) -> EnemyType:
    if enemy.name in ENEMY_TYPES:
        raise ValueError(f"enemy type already registered: {enemy.name}")
    for attack in enemy.attacks:
        if attack not in ENEMY_ATTACKS:
            raise ValueError(f"{enemy.name}: no enemy attack {attack!r}")
    ENEMY_TYPES[enemy.name] = enemy
    drops = {"drops": tuple(f"pass_{c}" for c in PASS_COLOURS)}  # what it carries (a pass)
    register_thing_type(
        ThingType(enemy.name, f"Enemy (co-op): {enemy.description}", properties=drops)
    )
    return enemy


# The basic grunt, Doom's zombieman: a possessed pen-pusher. Melee for now.
DRONE = register_enemy_type(
    EnemyType(
        "drone",
        "the Office Drone, a possessed pen-pusher",
        title="an Office Drone",
        health=30,  # three staples, or two swings of the mop
        radius=0.25,
        height=0.64,  # the players' build, hunched
        speed=1.6,  # a shuffle: under half a player's walk (3.5)
        sight=9.0,  # 12 until 21 Dec 2026: it spotted you from too far (the user)
        dark_sight=2.0,  # its eyes glow; they don't see much (3 until 21 Dec 2026)
        fov_degrees=110.0,
        reaction_seconds=0.6,
        memory_seconds=8.0,
        turn_degrees=240.0,  # slow to turn (a player turns as fast as the mouse)
        pain_chance=0.5,
        attacks=("swipe",),
        brain="grunt",
        weave=30.0,  # decided 11 Dec 2026, after play: it came too straight at you
        pace_spread=0.12,
        knock=0.02,  # a staple shoves it 0.2 cells, the mop 0.5
        weights={"aggression": 0.7, "caution": 0.2, "curiosity": 0.6},
    )
)


# The first ranged enemy (decided 20 Dec 2026; GAME.md, Enemies): the
# soldier. Keeps its distance, throws memos, steps aside after each throw,
# backs off if you close in. Tougher than a Drone, quicker on its feet (a
# brisk walk, still slower than you).
MANAGER = register_enemy_type(
    EnemyType(
        "manager",
        "the Middle Manager, who throws memos",
        title="a Middle Manager",
        health=50,  # five staples, or two mops and a staple
        radius=0.25,
        height=0.7,  # the players' build, upright
        speed=2.4,
        sight=14.0,
        dark_sight=3.0,
        fov_degrees=120.0,
        reaction_seconds=0.5,
        memory_seconds=10.0,
        turn_degrees=300.0,
        pain_chance=0.35,
        attacks=("memo",),
        brain="soldier",
        weave=20.0,
        pace_spread=0.1,
        knock=0.015,
        heft=0.8,  # a shove, 1.2 cells
        keep_range=6.0,
        too_close=2.5,
        weights={"aggression": 0.5, "caution": 0.5, "curiosity": 0.5},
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
    # Its most health (its type's, more for a boss with more players), and
    # the attack its swing (`swing_at`) is (one with several: a boss's).
    max_health: int = 0
    attack: str = ""

    @property
    def dead(self) -> bool:
        return self.dead_at >= 0

    @property
    def kind(self) -> EnemyType:
        return ENEMY_TYPES[self.type]

    def trait(self, n: int) -> float:
        """Its own number n, 0..1, the same every time (from its id): what
        makes one Drone unlike the next (its pace, its rhythm, its side)."""
        return jitter(self.id, n)

    @property
    def pace(self) -> float:
        """Its speed: its type's, give or take its own share (quicker enraged)."""
        kind = self.kind
        pace = kind.speed * (1.0 + kind.pace_spread * (2.0 * self.trait(0) - 1.0))
        return pace * kind.enraged_pace if self.enraged else pace

    @property
    def enraged(self) -> bool:
        """Below its type's `enrage_at` share of its most health (a boss)."""
        top = self.max_health or self.kind.health
        return (
            self.kind.enrage_at > 0.0 and self.health <= top * self.kind.enrage_at and not self.dead
        )

    @property
    def swing(self) -> "EnemyAttack | None":
        """The attack it's swinging (`swing_at`), or would: `attack`, else
        its type's first."""
        name = self.attack or (self.kind.attacks[0] if self.kind.attacks else "")
        return ENEMY_ATTACKS.get(name)


def jitter(*keys: int) -> float:
    """A number 0..1 from integers, the same for the same ones on any
    machine (a hash, not the world's random numbers: the client works it
    out too, and it mustn't shift with what else drew from them)."""
    h = 0x9E3779B97F4A7C15
    for k in keys:
        h = ((h ^ (k & 0xFFFFFFFFFFFFFFFF)) * 0xBF58476D1CE4E5B9) & 0xFFFFFFFFFFFFFFFF
        h ^= h >> 31
    h = (h * 0x94D049BB133111EB) & 0xFFFFFFFFFFFFFFFF
    return ((h ^ (h >> 29)) >> 11) / float(1 << 53)


def wind_up_ticks(enemy: Enemy, attack: EnemyAttack, tick_rate: int) -> int:
    """How many ticks this swing's wind-up lasts (it started at
    `enemy.swing_at`): the attack's, give or take its spread."""
    spread = attack.wind_up_spread * (2.0 * jitter(enemy.id, enemy.swing_at, 7) - 1.0)
    haste = enemy.kind.enraged_haste if enemy.enraged else 1.0
    return max(1, round((attack.wind_up + spread) / haste * tick_rate))


def enemies_from_map(game_map: "GameMap", first_id: int) -> list[Enemy]:
    """An enemy for each enemy thing in the map, ids from `first_id` on."""
    out: list[Enemy] = []
    for t in game_map.things:
        kind = ENEMY_TYPES.get(t.type)
        if kind is None:
            continue
        enemy = Enemy(first_id + len(out), kind.name, t.x, t.y, t.angle, kind.health)
        enemy.max_health = kind.health
        out.append(enemy)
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
    # The way they were going when it last sensed them (radians; None if
    # it doesn't know): searching, it looks that way first.
    heading: float | None = None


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
    crashed_until: int = -1  # by a data burst (shared/brains.py, `crash`)
    chain_by: int = 0  # by this player's, of a kind that bursts it if it dies (0: no)
    search_until: int = -1
    search_at: tuple[float, float] = (0.0, 0.0)
    search_spot: tuple[float, float] | None = None
    # Searching, at each spot it stops and looks round, one way then the
    # other (look_side: +1 or -1) from the way it faced (look_from), until.
    look_until: int = -1
    look_from: float = 0.0
    look_side: float = 1.0
    # Its movement (shared/steering.py): ticks it's been getting nowhere,
    # and a sidestep it's trying to get round something, until a tick.
    stuck: int = 0
    sidestep: float = 0.0  # radians
    sidestep_until: int = -1
    # Shoved by a hit (shared/steering.py, `shove`): its slide, cells a second.
    knock: tuple[float, float] = (0.0, 0.0)
    # After a throw, a step aside (radians off the way it faces) until a
    # tick; backing off, the tick until which it's given up (a wall behind).
    dodge: float = 0.0
    dodge_until: int = -1
    cornered_until: int = -1
    # A boss's (shared/brains.py, its moves): not starting another until a
    # tick; its last move; a charge's way and whether it's hit anyone; dazed
    # (run into a wall) until; its slam's ring: (x, y, tick it began), and
    # who it's hit (shared/ai.py spreads it).
    rest_until: int = -1
    shoved_until: int = -1  # shoved (right-click): a wall it slides into dazes a boss
    # Shoved so hard (WeaponType.slam) that what it runs into, until a tick,
    # hurts them both: how much, and whose shove.
    slam_until: int = -1
    slam: int = 0
    slam_by: int = 0
    last_move: str = ""
    rush: float = 0.0
    rushed_into: bool = False
    daze_until: int = -1
    wave: tuple[float, float, int] | None = None
    wave_hit: set[int] = field(default_factory=set)
    scaled: bool = False  # its health scaled for the players yet

    def target(self, now: int) -> tuple[int, Sighting] | None:
        """Who it's after, and what it knows of them: one in sight first,
        then the freshest; None if it knows of no one it can act on yet."""
        ready = {pid: s for pid, s in self.knows.items() if s.ready_at <= now}
        if not ready:
            return None
        pid = max(ready, key=lambda p: (ready[p].in_sight, ready[p].tick, -p))
        return pid, ready[pid]


# The floor bosses register theirs from the base (shared/bosses.py):
# imported here, last, so any map that places one parses.
import ok_doomer.shared.bosses  # noqa: E402, F401
