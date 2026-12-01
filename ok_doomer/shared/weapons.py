"""Weapons: what each does is data (WEAPONS), how a kind of weapon hits is a
function registered by kind (shared/attacks.py).

A player holds weapons (`PlayerState.weapons`, picked up by walking over
them: shared/sim.py), has one in hand (`weapon`), and fires it while the
fire button's held, once each cooldown (`ready_at`, a world tick).
Switching (a number key) costs SWITCH_SECONDS before it fires. You spawn
with nothing; dying, you lose what you held.

Weapon pickups stay where they are (anyone who hasn't got one takes it, as
in Doom's deathmatch 2.0): nobody can be kept unarmed by someone camping
the spot. Ammo (`PlayerState.ammo`, by type) comes with a weapon and in
boxes, which are taken (and come back, in deathmatch); a use takes
`per_use`, and with none left the weapon won't fire: you're switched to
one that needs none (the mop), if you hold one.
"""

from dataclasses import dataclass

SWITCH_SECONDS = 0.3  # from a number key to firing the weapon switched to


@dataclass(frozen=True, slots=True)
class WeaponType:
    name: str  # also the pickup's thing type
    kind: str  # how it hits: "melee" (shared/attacks.py), later "projectile"
    slot: int  # its number key
    damage: int
    cooldown: float  # seconds between uses
    # Melee: how far it reaches (cells, from your centre to their body's
    # edge), the arc either side of where you face (degrees), and the
    # heights it sweeps (walls above your feet).
    reach: float = 0.0
    arc: float = 0.0
    sweep: tuple[float, float] = (0.0, 0.0)
    title: str = ""  # in messages: "the mop"
    # Ammo: its type ("": none, as the mop), how much a use takes, how much
    # comes with the weapon when it's picked up.
    ammo: str = ""
    per_use: int = 1
    given: int = 0
    # Projectile: its speed (cells or walls a second: the same length).
    speed: float = 0.0


WEAPONS: dict[str, WeaponType] = {}


def register_weapon(weapon: WeaponType) -> WeaponType:
    if weapon.name in WEAPONS:
        raise ValueError(f"weapon already registered: {weapon.name}")
    if any(w.slot == weapon.slot for w in WEAPONS.values()):
        raise ValueError(f"slot {weapon.slot} is taken")
    WEAPONS[weapon.name] = weapon
    return weapon


# The Caretaker's mop (GAME.md): swung in a wide arc in front of you, at
# body height; four hits take a full health bar (less with coffee).
MOP = register_weapon(
    WeaponType(
        "mop",
        "melee",
        slot=1,
        damage=25,
        cooldown=0.6,
        reach=0.85,
        arc=50.0,
        sweep=(0.05, 0.6),
        title="the mop",
    )
)


# The staple gun (GAME.md): fires staples, fast, in a straight line; ten
# hits take a full health bar. Comes with 30 staples.
STAPLE_GUN = register_weapon(
    WeaponType(
        "staple_gun",
        "projectile",
        slot=2,
        damage=10,
        cooldown=0.25,
        title="the staple gun",
        ammo="staples",
        given=30,
        speed=20.0,
    )
)

# Ammo: the most of each a player carries.
AMMO_MAX: dict[str, int] = {"staples": 100}
# Ammo pickups, by thing type: (the ammo, how much).
AMMO_PICKUPS: dict[str, tuple[str, int]] = {"staples": ("staples", 20)}


def held(weapons: str) -> list[str]:
    """`PlayerState.weapons` (names, comma-separated: a snapshot carries
    plain values) as a list."""
    return [w for w in weapons.split(",") if w]


def holding(weapons: str, name: str) -> str:
    """`weapons` with `name` added (in slot order)."""
    names = set(held(weapons)) | {name}
    return ",".join(sorted(names, key=lambda n: WEAPONS[n].slot))


def in_slot(weapons: str, slot: int) -> str | None:
    """The weapon held in number key `slot`, if any."""
    return next((n for n in held(weapons) if WEAPONS[n].slot == slot), None)
