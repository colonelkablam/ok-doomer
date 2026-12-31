"""Events emitted by the simulation.

The simulation never calls out to sound, HUD or networking. It appends events
to a list, and those systems consume them. Add new event types here.
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Event:
    tick: int


@dataclass(frozen=True, slots=True)
class DoorToggled(Event):
    """A player pressed use on a door: it's now opening (or closing)."""

    door_id: int
    player_id: int
    opening: bool


@dataclass(frozen=True, slots=True)
class CubicleDoorUsed(Event):
    """A player used a toilet cubicle's door: it's now `opening` (or
    shutting); or it's `engaged` (locked: someone's in) and didn't move."""

    door_id: int
    player_id: int
    opening: bool
    engaged: bool = False


@dataclass(frozen=True, slots=True)
class DoorLocked(Event):
    """A player tried a locked door without its pass."""

    door_id: int
    player_id: int
    lock: str  # the pass colour it needs


@dataclass(frozen=True, slots=True)
class Dispensed(Event):
    """A player used a dispenser (the water cooler): `amount` added to their
    `meter`; if nothing, why: "full" (their meter), "empty" (nothing's
    `left` for them) or "no power"."""

    player_id: int
    dispenser: str  # its thing type
    meter: str
    amount: int
    left: int  # for this player, after this use
    reason: str = ""


@dataclass(frozen=True, slots=True)
class Refreshed(Event):
    """A player took a pickup that tops up a meter (a coffee cup)."""

    player_id: int
    pickup: str  # its thing type
    meter: str
    amount: int  # what it added (less if the meter filled up)


@dataclass(frozen=True, slots=True)
class PassPickedUp(Event):
    """A player picked up an ID pass; the whole team now holds it."""

    player_id: int
    colour: str


@dataclass(frozen=True, slots=True)
class SwitchThrown(Event):
    """A player threw a switch, setting a level flag (the breaker: power)."""

    switch_id: int
    player_id: int
    flag: str


@dataclass(frozen=True, slots=True)
class LiftWaiting(Event):
    """Everyone's aboard, but the lift won't leave the start floor until
    these players have a class."""

    names: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class LiftNoPower(Event):
    """A player pressed a lift's call button with the power off."""

    door_id: int
    player_id: int


@dataclass(frozen=True, slots=True)
class LevelComplete(Event):
    """Everyone rode a lift up: the floor is done. `next_floor`: the floor
    the lift arrives at (its label), if it has a map; None at the top of
    what's built."""

    next_floor: str | None = None


@dataclass(frozen=True, slots=True)
class LiftCalled(Event):
    """A player called a lift whose car is on another floor: it's coming."""

    door_id: int
    player_id: int


@dataclass(frozen=True, slots=True)
class LiftDeparting(Event):
    """Everyone's aboard with the doors shut: the lift sets off up."""


@dataclass(frozen=True, slots=True)
class PlayerSpawned(Event):
    player_id: int
    x: float
    y: float


@dataclass(frozen=True, slots=True)
class Hurt(Event):
    """A player took a hit: `amount` before coffee soaked some (`soaked`);
    `by` who did it (0: nobody, the world); `health` what's left."""

    player_id: int
    amount: int
    soaked: int
    by: int
    health: int


@dataclass(frozen=True, slots=True)
class Died(Event):
    """A player died. `by` killed them (0: the world; themselves: a
    suicide); `by_name` too, as they may have left by the time it's read."""

    player_id: int
    name: str
    by: int
    by_name: str


@dataclass(frozen=True, slots=True)
class LifeGained(Event):
    """A player found a temp's contract: the team has `gained` lives more,
    `lives` now."""

    player_id: int
    lives: int
    gained: int


@dataclass(frozen=True, slots=True)
class TokensGained(Event):
    """A boss beaten: everyone has an upgrade token more (shared/tokens.py)."""


@dataclass(frozen=True, slots=True)
class Upgraded(Event):
    """A player spent tokens: `weapon` is at `level` now."""

    player_id: int
    weapon: str
    level: int


@dataclass(frozen=True, slots=True)
class EnemyHurt(Event):
    """An enemy took a hit of `amount` from player `by`; `health` what's
    left (0: it's dead, and an EnemyDied follows). `shove`: how hard it
    was pushed, in points of damage (as hard as it was hurt, but for a
    weapon that shoves more: fists)."""

    enemy_id: int
    enemy: str  # its type
    amount: int
    by: int
    health: int
    shove: float = 0.0


@dataclass(frozen=True, slots=True)
class EnemyStunned(Event):
    """A data burst of player `by`'s reached an enemy, to crash it for
    `seconds` (if it isn't just over the last: shared/brains.py, `crash`)."""

    enemy_id: int
    enemy: str  # its type
    by: int
    seconds: float
    chain: bool = False  # frozen by this, it bursts if it dies (WeaponType.chain)


@dataclass(frozen=True, slots=True)
class EnemyAlerted(Event):
    """An enemy started acting on player `player_id`, sensed by `sense`
    ("sight", "sound", "pain"): for its bark, later."""

    enemy_id: int
    enemy: str  # its type
    player_id: int
    sense: str


@dataclass(frozen=True, slots=True)
class EnemyAttacked(Event):
    """An enemy started an attack (`attack`, an ENEMY_ATTACKS name) on
    player `player_id`: its wind-up began (for its sound, later; the pose
    is drawn from `Enemy.swing_at`)."""

    enemy_id: int
    enemy: str  # its type
    attack: str
    player_id: int


@dataclass(frozen=True, slots=True)
class BossSlammed(Event):
    """A boss thumped the floor at (x, y): its ring spreads from there at
    its slam's `wave_speed` (the client draws it from this; the server
    hurts those it passes under: shared/ai.py)."""

    enemy_id: int
    enemy: str
    attack: str
    x: float
    y: float


@dataclass(frozen=True, slots=True)
class BossDazed(Event):
    """A boss ran into a wall, charging: dazed a moment."""

    enemy_id: int
    enemy: str


@dataclass(frozen=True, slots=True)
class BossEnraged(Event):
    """A boss's health fell below its `enrage_at`: quicker from now."""

    enemy_id: int
    enemy: str


@dataclass(frozen=True, slots=True)
class EnemyDied(Event):
    """An enemy died, killed by player `by` (0: nobody)."""

    enemy_id: int
    enemy: str  # its type
    by: int


@dataclass(frozen=True, slots=True)
class WeaponPickedUp(Event):
    """A player picked up a weapon they hadn't got (it stays for others).
    `became`: the class it made them (shared/roles.py), if it did."""

    player_id: int
    weapon: str
    became: str = ""


@dataclass(frozen=True, slots=True)
class Shoved(Event):
    """A player shoved (right-click, a weapon with `alt` "shove"): the server
    then works out whom (shared/attacks.py, `EnemyShoved`)."""

    player_id: int
    weapon: str


@dataclass(frozen=True, slots=True)
class EnemyShoved(Event):
    """An enemy shoved back `push` cells by player `by`."""

    enemy_id: int
    enemy: str
    by: int
    push: float
    slam: int = 0  # what running into something on the way does (WeaponType.slam)


@dataclass(frozen=True, slots=True)
class Blocked(Event):
    """A player's block took `stopped` off a hit (all of it: a thrown thing)."""

    player_id: int
    stopped: int


@dataclass(frozen=True, slots=True)
class Fired(Event):
    """A player used their weapon (swung the mop): the server then works out
    what it hit (shared/attacks.py); the client animates it."""

    player_id: int
    weapon: str


@dataclass(frozen=True, slots=True)
class Exploded(Event):
    """A projectile of player `player_id`'s burst at (x, y, z) (a floppy:
    a weapon with a `blast`). Whom it hurt comes as their `Hurt`s."""

    player_id: int
    weapon: str
    x: float
    y: float
    z: float


@dataclass(frozen=True, slots=True)
class MatchWon(Event):
    """Deathmatch: someone reached the frag limit. The round's over; the next
    starts after the intermission (`World.over_until`)."""

    player_id: int
    name: str
    frags: int


@dataclass(frozen=True, slots=True)
class MatchStarted(Event):
    """Deathmatch: a new round, everyone back to nothing."""


@dataclass(frozen=True, slots=True)
class PlayerJoined(Event):
    """Someone joined the game (the server says; the HUD tells the rest).
    `rejoined`: they'd left a moment ago and have their player back."""

    player_id: int
    name: str
    rejoined: bool = False


@dataclass(frozen=True, slots=True)
class PlayerLeft(Event):
    """Someone left: `reason` "left" (they quit), "timed out", "disconnected",
    "too far behind", "reconnected" (back on a new connection: the old one's
    dropped, and a PlayerJoined, rejoined, follows)."""

    player_id: int
    name: str
    reason: str = "left"


@dataclass(frozen=True, slots=True)
class Chat(Event):
    """Someone said something (T, in the game), to everyone: the server
    passes on a Say, tidied."""

    player_id: int
    name: str
    text: str


@dataclass(frozen=True, slots=True)
class PlayersHere(Event):
    """Who was already in the game when you joined (the client says, from
    the first update: for the HUD)."""

    names: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class BoostStarted(Event):
    """A player went berserk (shared/specials.py): their class's special."""

    player_id: int
    role: str


@dataclass(frozen=True, slots=True)
class BoostEnded(Event):
    """Their charge ran out: berserk's over."""

    player_id: int
    role: str


@dataclass(frozen=True, slots=True)
class BoostRefused(Event):
    """The boost key pressed without enough charge (specials.BOOST_MIN)."""

    player_id: int
    charge: int


@dataclass(frozen=True, slots=True)
class RummageStarted(Event):
    """A player started holding E at a charge source (a dispenser whose
    type has a `hold`): downloading, rummaging. Its end: a `Dispensed`, or
    the player's `rummaging` back to -1 (let go, moved, fired, hurt)."""

    player_id: int
    dispenser: str  # its thing type
