"""A projectile's state (flight and firing: shared/projectiles.py). On its
own so the World can hold them without importing what moves them."""

from dataclasses import dataclass


@dataclass(slots=True)
class Projectile:
    id: int
    kind: str  # the weapon that fired it ("staple_gun")
    owner: int  # who fired it (a player's id)
    x: float
    y: float
    z: float  # walls
    vx: float  # cells (or walls) a second
    vy: float
    vz: float
    born: int  # the world tick it was fired
