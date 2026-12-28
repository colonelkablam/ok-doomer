"""Weapons: what each does is data (WEAPONS), how a kind of weapon hits is a
function registered by kind (shared/attacks.py).

A player holds weapons (`PlayerState.weapons`, picked up by walking over
them: shared/sim.py), has one in hand (`weapon`), and fires it while the
fire button's held, once each cooldown (`ready_at`, a world tick).
Switching (a number key) costs SWITCH_SECONDS before it fires. You spawn
with your fists (BARE_HANDS), in hand; dying in deathmatch, you lose what
you held but them (11 Dec 2026: "a default punch"). Two weapons can share a number key,
as Doom's fist and chainsaw do: the key takes the better (`rank`), pressed
again the other.

Weapon pickups stay where they are (anyone who hasn't got one takes it, as
in Doom's deathmatch 2.0): nobody can be kept unarmed by someone camping
the spot. Ammo (`PlayerState.ammo`, by type) comes with a weapon and in
boxes, which are taken (and come back, in deathmatch); a use takes
`per_use`, and with none left the weapon won't fire: you're switched to
one that needs none (the mop), if you hold one.
"""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Any

SWITCH_SECONDS = 0.3  # from a number key to firing the weapon switched to

# Right-click (the alternative use, `WeaponType.alt`; the user, 23 Dec 2026:
# "trying to make different mechanics" for the classes' melee weapons).
# A block ("block": the keyboard held up) stops `block` of a blow from in
# front, within GUARD_ARC of where you face, and all of a thrown thing
# (a memo, a brochure, a staple); not a slam's ring along the floor (jump
# that). Blocking, you walk at GUARD_PACE and can't attack.
GUARD_ARC = 60.0  # degrees either side
GUARD_PACE = 0.5
# A shove ("shove": the mop's head in their chest) hurts nobody: it pushes
# the enemies in `alt_reach` and `alt_arc` back `push` cells (times their
# `heft`) and stops them in their tracks for STAGGER_SECONDS; a boss isn't
# staggered, or shoved mid-charge, but shoved into a wall is dazed.
STAGGER_SECONDS = 0.6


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
    # and how far to either side of the crosshair a shot may go (degrees:
    # shared/projectiles.py, `scatter`).
    spread: float = 0.0
    # A burst (a floppy): it goes off where it stops, hurting everyone but
    # whoever it hit (they take `damage`) within `blast` cells: `splash` at
    # its middle, falling to nothing at the edge (shared/attacks.py); never
    # whoever fired it, nor their team mates.
    splash: int = 0
    blast: float = 0.0
    # A data burst's (a floppy's): every enemy its blast reaches, and the one
    # it hit, crashes: stands frozen this many seconds (shared/brains.py,
    # `crash`); 0, it doesn't.
    stun: float = 0.0
    # Before others in its slot (its number key) when it's pressed, and when
    # falling back for want of ammo: higher first (the mop before fists).
    rank: int = 0
    # How hard a hit shoves an enemy, for its damage (an enemy's `knock`:
    # cells a point): 1, as hard as it hurts; fists, much harder.
    shove: float = 1.0
    # Right-click (see GUARD_ARC): "" nothing, "block" or "shove"; a block's
    # share stopped; a shove's push (cells), reach, arc (degrees either
    # side) and cooldown (seconds).
    alt: str = ""
    block: float = 0.0
    push: float = 0.0
    alt_reach: float = 0.0
    alt_arc: float = 0.0
    alt_cooldown: float = 0.0
    # Its level (LEVELS below, which gives the rest of these their values),
    # and what's new at it, in a few words (offered it: client/tips.py).
    level: int = 1
    blurb: str = ""
    count: int = 1  # projectiles a shot, side by side (for one `per_use`)
    pierce: bool = False  # a shot goes through the first enemy it hits
    bounce: bool = False  # and off the first wall (then harmless to players)
    chain: bool = False  # an enemy that dies frozen by it bursts too
    slam: int = 0  # shoved into a wall or another enemy: this hurt, both
    reflect: bool = False  # a throw it blocks flies back at the thrower
    counter: float = 0.0  # a blow it blocks freezes the striker, seconds


WEAPONS: dict[str, WeaponType] = {}


def register_weapon(weapon: WeaponType) -> WeaponType:
    if weapon.name in WEAPONS:
        raise ValueError(f"weapon already registered: {weapon.name}")
    if any(w.slot == weapon.slot and w.rank == weapon.rank for w in WEAPONS.values()):
        raise ValueError(f"slot {weapon.slot} has a weapon of rank {weapon.rank}")
    WEAPONS[weapon.name] = weapon
    return weapon


# Fists: everyone's, always (BARE_HANDS). A jab, short and narrow, at
# chest height, that shoves more than it hurts (the user, 11 Dec 2026):
# 12.5 a second to the mop's 25, six to put down a Drone (30 health), but
# each pushes a Drone back 0.6 cells (the mop 0.5), out of its own reach
# for a moment. Key 1, under the mop. No pickup (no map places one).
FISTS = register_weapon(
    WeaponType(
        "fists",
        "melee",
        slot=1,
        damage=5,
        cooldown=0.4,
        reach=0.6,
        arc=30.0,
        sweep=(0.25, 0.62),
        title="fists",
        shove=6.0,  # 30 points' worth: a Drone 0.6 cells
    )
)
BARE_HANDS = FISTS.name

# The Caretaker's mop (GAME.md): swung in a wide arc in front of you, at
# body height. 15 a hit (25 until 21 Dec 2026, the user: too strong next to
# the staple gun's 10): two put down a Drone, seven a full health bar; it
# shoves as hard as before (25 points' worth: a Drone half a cell).
MOP = register_weapon(
    WeaponType(
        "mop",
        "melee",
        slot=1,
        damage=15,
        cooldown=0.6,
        reach=0.85,
        arc=50.0,
        sweep=(0.05, 0.6),
        title="the mop",
        shove=25 / 15,
        rank=1,  # key 1 takes it before your fists
        # Right-click: a shove (the user, 23 Dec 2026), a Drone 1.5 cells:
        # room to breathe, or the boss into a pillar.
        alt="shove",
        push=1.5,
        alt_reach=1.0,
        alt_arc=45.0,
        alt_cooldown=3.0,
    )
)


# The IT Guy's keyboard (22 Dec 2026): a long, heavy 1980s keyboard,
# brought down two-handed on whoever's in front of you. The mop's opposite:
# narrow and hard where the mop is wide (crowds are the Caretaker's), the
# same damage a second (20 every 0.8 s to the mop's 15 every 0.6). Two put
# down a Drone, as the mop's do; it shoves a little less (20 points' worth).
KEYBOARD = register_weapon(
    WeaponType(
        "keyboard",
        "melee",
        slot=1,
        damage=20,
        cooldown=0.8,
        reach=0.8,
        arc=25.0,
        sweep=(0.2, 0.7),
        title="the keyboard",
        rank=2,  # key 1 takes it before your fists (held with the mop: only alone)
        # Right-click, held: a block (the user, 23 Dec 2026), the keyboard up
        # in front of you: 70% of a blow, all of a thrown thing.
        alt="block",
        block=0.7,
    )
)


# The staple gun (GAME.md): fires staples in a straight line, one every
# 0.87 s (the user, 20 Dec 2026: four a second made short work of
# everything, so one a second; 22 Dec 2026: 15% quicker than that);
# ten hits take a full health bar. Comes with 30 staples.
STAPLE_GUN = register_weapon(
    WeaponType(
        "staple_gun",
        "projectile",
        slot=2,
        damage=10,
        cooldown=0.87,
        title="the staple gun",
        ammo="staples",
        given=30,
        speed=20.0,
    )
)

# The classes' heavy weapons (25 Dec 2026), key 3, each its class's alone
# (shared/roles.py). A box of either's ammo is 200 damage, as a
# box of staples is. To tune in play.
#
# The Caretaker's nail gun: Doom's chaingun. Held down, ten nails a second:
# 50 damage a second to the staple gun's 11 and the mop's 25; six put down a
# Drone. A nail shoves little (a tenth of a Drone's cell a hit would hold a
# whole crowd off for as long as the trigger's down). It sprays, up to 7
# degrees either side (25 Dec 2026): he's the close-range one. On a Drone,
# all of them hit at 2 cells, 89% at 3, half at 8, a quarter at 14.
NAIL_GUN = register_weapon(
    WeaponType(
        "nail_gun",
        "projectile",
        slot=3,
        damage=5,
        cooldown=0.1,
        title="the nail gun",
        ammo="nails",
        given=50,
        speed=24.0,
        spread=7.0,
        shove=0.4,
    )
)
# The IT Guy's disk drive, firing floppies that burst into data. First built
# as Doom's rocket launcher (45, splash 35, hurting you too); the user (25 Dec
# 2026): not explosions but data, that stuns, as he's the weaker one. So it
# holds a crowd rather than clearing it: a Drone it hits is down, those
# round it hurt and frozen 2 s, for the staple gun or the keyboard. In
# scripted fights the freeze cut what he lost by a third to a half
# (GAME.md, "The heavy weapons"). 40, not the 30 a Drone takes, for bosses.
DISK_DRIVE = register_weapon(
    WeaponType(
        "disk_drive",
        "projectile",
        slot=3,
        damage=40,
        cooldown=1.0,
        title="the disk drive",
        ammo="floppies",
        given=6,
        speed=12.0,
        splash=20,
        blast=2.25,
        stun=2.0,
        rank=1,  # (both held, alone: key 3 takes it first)
    )
)

# Weapon levels (GAME.md, "Weapon levels"; agreed with the user 28 Dec
# 2026): got from what bosses drop (shared/loot.py), kept for the run
# (`PlayerState.levels`). What changes at each, on top of the one before.
# Fists are never found, so stay as they are.
MAX_LEVEL = 3
LEVELS: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {
    STAPLE_GUN.name: (
        {"cooldown": 0.6, "blurb": "FIRES FASTER"},
        {"count": 2, "blurb": "TWO AT A TIME"},
    ),
    NAIL_GUN.name: (
        {"pierce": True, "blurb": "GOES THROUGH ONE INTO THE NEXT"},
        {"bounce": True, "blurb": "BOUNCES OFF WALLS"},
    ),
    DISK_DRIVE.name: (
        {"blast": 3.0, "blurb": "BIGGER BURST"},
        {"chain": True, "blurb": "KILL THE FROZEN: THEY BURST TOO"},
    ),
    MOP.name: (
        {"alt_arc": 180.0, "alt_cooldown": 2.0, "blurb": "SHOVES ALL ROUND YOU"},
        {"slam": 30, "blurb": "SHOVING INTO THINGS HURTS"},
    ),
    KEYBOARD.name: (
        {"reflect": True, "blurb": "BLOCKED THROWS FLY BACK"},
        {"counter": 1.0, "blurb": "BLOCKED BLOWS FREEZE THEM"},
    ),
}


def _levelled() -> dict[tuple[str, int], WeaponType]:
    out = {(w.name, 1): w for w in WEAPONS.values()}
    for name, changes in LEVELS.items():
        for level, change in enumerate(changes, start=2):
            out[name, level] = replace(out[name, level - 1], level=level, **change)
    return out


_AT_LEVEL = _levelled()


def at_level(name: str, level: int = 1) -> WeaponType:
    """A weapon as it is at `level`."""
    return _AT_LEVEL.get((name, level)) or WEAPONS[name]


def in_hand(weapon: str, levels: Mapping[str, int]) -> WeaponType | None:
    """A player's weapon at their level of it (None: nothing in hand)."""
    return at_level(weapon, levels.get(weapon, 1)) if weapon in WEAPONS else None


def called(name: str, level: int) -> str:
    """A weapon in words, with its level: "nail gun II"."""
    return WEAPONS[name].title.removeprefix("the ") + numeral(level)


def numeral(level: int) -> str:
    """ " II" (level 1: nothing)."""
    return " " + "I" * level if level > 1 else ""


# Ammo: the most of each a player carries.
AMMO_MAX: dict[str, int] = {"staples": 100, "nails": 200, "floppies": 25}
# Ammo pickups, by thing type: (the ammo, how much).
AMMO_PICKUPS: dict[str, tuple[str, int]] = {
    "staples": ("staples", 20),
    "nails": ("nails", 40),
    "floppies": ("floppies", 5),
}


def held(weapons: str) -> list[str]:
    """`PlayerState.weapons` (names, comma-separated: a snapshot carries
    plain values) as a list."""
    return [w for w in weapons.split(",") if w]


def _order(name: str) -> tuple[int, int]:
    return WEAPONS[name].slot, -WEAPONS[name].rank


def holding(weapons: str, name: str) -> str:
    """`weapons` with `name` added (in slot order, the better first in a slot)."""
    names = set(held(weapons)) | {name}
    return ",".join(sorted(names, key=_order))


def in_slot(weapons: str, slot: int, current: str = "") -> str | None:
    """The weapon number key `slot` takes you to, if you hold one there: the
    better (`rank`), or, with one of that slot's in hand already, the next
    (pressing 1 again goes from the mop to your fists and back)."""
    names = sorted((n for n in held(weapons) if WEAPONS[n].slot == slot), key=_order)
    if current in names:
        return names[(names.index(current) + 1) % len(names)]
    return names[0] if names else None
