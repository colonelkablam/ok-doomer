"""A projectile's state (flight and firing: shared/projectiles.py). On its
own so the World can hold them without importing what moves them."""

from dataclasses import dataclass


@dataclass(slots=True)
class Projectile:
    id: int
    kind: str  # the weapon that fired it ("staple_gun")
    owner: int  # who fired it: a player's id, or an enemy's as -id (`thrower`)
    x: float
    y: float
    z: float  # walls
    vx: float  # cells (or walls) a second
    vy: float
    vz: float
    born: int  # the world tick it was fired
    level: int = 1  # its weapon's (weapons.LEVELS)
    passed: int = 0  # the enemy it's gone through (0: none)
    # Off a wall, or thrown back by a block: it goes through players now.
    bounced: bool = False


def enemy_owner(enemy_id: int) -> int:
    """A projectile's `owner` when an enemy threw it: its id, negative (an
    enemy's ids and players' are counted apart, so they can coincide)."""
    return -enemy_id


def thrower(shot: Projectile) -> int | None:
    """The id of the enemy that threw it; None if a player fired it."""
    return -shot.owner if shot.owner < 0 else None
